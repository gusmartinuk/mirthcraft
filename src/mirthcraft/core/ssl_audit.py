"""SSL/TLS certificate inventory, blast-radius matrix, and security posture audit (MC-160)."""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from lxml import etree

from mirthcraft.client.mirth_api import MirthClient
from mirthcraft.core.redactor import Redactor
from mirthcraft.core.secrets_scrub import detect_hardcoded_secrets
from mirthcraft.core.workspace_search import (
    _channel_enabled_flag,
    _iter_connectors,
    _load_live_states,
)
from mirthcraft.core.xml_engine import _find_child, _local, _text
from mirthcraft.core.xml_safe import fromstring_safe
from mirthcraft.tools.workspace import pull_channels

_WEAK_PROTOCOLS = frozenset({"sslv2hello", "sslv2", "sslv3", "tlsv1", "tlsv1.0", "tlsv1.1"})
_WEAK_CIPHER_RE = re.compile(
    r"(?:RC4|_DES_|3DES|DES_CBC|MD5|_NULL_|EXPORT|_anon_)",
    re.IGNORECASE,
)
_LOCAL_ALIAS_TAGS = frozenset({"localcertificatealias", "keyalias", "clientcertificatealias"})
_JAVA_TRUSTSTORE_SENTINEL = "[java truststore]"
_BLAST_ORDER = {"CRITICAL": 0, "DORMANT": 1, "ORPHAN": 2}
_SEVERITY_ORDER = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}


def _find_ssl_blocks(props: etree._Element) -> list[etree._Element]:
    blocks: list[etree._Element] = []
    plugin_props = _find_child(props, "pluginProperties")
    if plugin_props is not None:
        for child in plugin_props:
            if "ssl" in _local(child.tag).lower():
                blocks.append(child)
    for tag in ("sslProperties", "sslConfiguration"):
        direct = _find_child(props, tag)
        if direct is not None and direct not in blocks:
            blocks.append(direct)
    return blocks


def _extract_string_list(parent: etree._Element, tag_lower: str) -> list[str]:
    values: list[str] = []
    for elem in parent.iter():
        if _local(elem.tag).lower() != tag_lower:
            continue
        found_child = False
        for child in elem:
            if _local(child.tag).lower() == "string" and child.text and child.text.strip():
                values.append(child.text.strip())
                found_child = True
        if not found_child and elem.text and elem.text.strip():
            values.append(elem.text.strip())
    # Deduplicate preserving order
    return list(dict.fromkeys(values))


def _first_text_in_blocks(blocks: list[etree._Element], tag_names: set[str]) -> str | None:
    for block in blocks:
        for elem in block.iter():
            if _local(elem.tag).lower() in tag_names and elem.text is not None:
                val = elem.text.strip()
                if val:
                    return val
    return None


def _transport_implies_ssl(props: etree._Element) -> bool:
    for url_tag in ("host", "wsdlUrl", "locationURI"):
        node = _find_child(props, url_tag)
        if node is not None and (node.text or "").strip().lower().startswith("https://"):
            return True
    secure = _text(_find_child(props, "secure")).strip().lower()
    if secure == "true":
        return True
    enc = _text(_find_child(props, "encryption")).strip().lower()
    if enc in {"ssl", "tls"}:
        return True
    tls = _text(_find_child(props, "tls")).strip().lower()
    return bool(tls and tls not in {"notls", "none", "false"})


def _compute_blast_radius(
    *,
    channel_state: str,
    channel_enabled: bool,
    connector_enabled: bool,
    ssl_enabled: bool,
) -> str:
    if (
        channel_state.upper() == "STARTED"
        and channel_enabled
        and connector_enabled
        and ssl_enabled
    ):
        return "CRITICAL"
    return "DORMANT"


def extract_channel_ssl_records(
    xml_text: str | bytes,
    *,
    channel_id: str,
    channel_name: str,
    channel_state: str,
) -> list[dict[str, Any]]:
    """Extract normalized SSL/TLS configuration records from every connector in a channel XML."""
    raw = xml_text.encode("utf-8") if isinstance(xml_text, str) else xml_text
    root = fromstring_safe(raw)
    channel_elem = root if _local(root.tag) == "channel" else root.find(".//channel")
    if channel_elem is None:
        return []

    ch_enabled = _channel_enabled_flag(channel_elem)
    records: list[dict[str, Any]] = []

    for role, conn_name, conn_enabled, conn_elem in _iter_connectors(channel_elem):
        transport_name = _text(_find_child(conn_elem, "transportName")).strip() or "Unknown"
        props = _find_child(conn_elem, "properties")
        if props is None:
            continue

        ssl_blocks = _find_ssl_blocks(props)
        transport_ssl = _transport_implies_ssl(props)
        if not ssl_blocks and not transport_ssl:
            continue

        ssl_enabled = transport_ssl
        if ssl_blocks:
            enabled_val = _first_text_in_blocks(ssl_blocks, {"enabled"})
            mode_val = _first_text_in_blocks(ssl_blocks, {"mode"})
            if enabled_val is not None:
                ssl_enabled = enabled_val.lower() != "false"
            elif mode_val is not None and mode_val.upper() == "NONE":
                ssl_enabled = False
            else:
                ssl_enabled = True

        local_aliases: list[str] = []
        trusted_aliases: list[str] = []
        trusts_java_truststore = False
        enabled_protocols: list[str] = []
        enabled_ciphers: list[str] = []
        trust_all = False
        allow_expired = False
        hostname_verify: bool | None = None
        require_client_auth = False
        key_store = _first_text_in_blocks(ssl_blocks, {"keystore"}) if ssl_blocks else None

        search_roots = ssl_blocks if ssl_blocks else [props]
        for blk in search_roots:
            for elem in blk.iter():
                tag_low = _local(elem.tag).lower()
                text_val = (elem.text or "").strip()
                if tag_low in _LOCAL_ALIAS_TAGS and text_val:
                    local_aliases.append(text_val)
                elif tag_low == "protocol" and text_val:
                    enabled_protocols.append(text_val)
                elif tag_low == "trustallcertificates" and text_val.lower() == "true":
                    trust_all = True
                elif tag_low == "allowexpiredcertificates" and text_val.lower() == "true":
                    allow_expired = True
                elif tag_low in {"hostnameverificationenabled", "verifyhostname"} and text_val:
                    hostname_verify = text_val.lower() != "false"
                elif tag_low == "requireclientauth" and text_val.lower() == "true":
                    require_client_auth = True

            for trusted in _extract_string_list(blk, "trustedcertificates"):
                if trusted.lower() == _JAVA_TRUSTSTORE_SENTINEL:
                    trusts_java_truststore = True
                else:
                    trusted_aliases.append(trusted)
            enabled_protocols.extend(_extract_string_list(blk, "enabledprotocols"))
            enabled_ciphers.extend(_extract_string_list(blk, "enabledciphers"))

        local_aliases = list(dict.fromkeys(local_aliases))
        trusted_aliases = list(dict.fromkeys(trusted_aliases))
        enabled_protocols = list(dict.fromkeys(enabled_protocols))
        enabled_ciphers = list(dict.fromkeys(enabled_ciphers))

        blast = _compute_blast_radius(
            channel_state=channel_state,
            channel_enabled=ch_enabled,
            connector_enabled=conn_enabled,
            ssl_enabled=ssl_enabled,
        )
        records.append(
            {
                "channel_id": channel_id,
                "channel_name": channel_name,
                "channel_state": channel_state,
                "channel_enabled": ch_enabled,
                "connector_name": conn_name,
                "connector_role": role,
                "connector_enabled": conn_enabled,
                "transport_name": transport_name,
                "has_ssl_plugin": bool(ssl_blocks),
                "ssl_enabled": ssl_enabled,
                "blast_radius": blast,
                "local_aliases": local_aliases,
                "trusted_aliases": trusted_aliases,
                "trusts_java_truststore": trusts_java_truststore,
                "enabled_protocols": enabled_protocols,
                "enabled_ciphers": enabled_ciphers,
                "trust_all_certificates": trust_all,
                "allow_expired_certificates": allow_expired,
                "hostname_verification_enabled": hostname_verify,
                "require_client_auth": require_client_auth,
                "key_store": key_store,
            }
        )
    return records


def _compute_expiry_info(not_after: str | None) -> dict[str, Any] | None:
    if not not_after:
        return None
    try:
        dt = datetime.fromisoformat(not_after.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        now = datetime.now(UTC)
        days = int((dt - now).total_seconds() // 86400)
        return {
            "not_after": dt.astimezone(UTC).isoformat().replace("+00:00", "Z"),
            "days_until_expiry": days,
            "expired": dt < now,
        }
    except ValueError:
        return {"not_after": not_after, "days_until_expiry": None, "expired": None}


def _iter_workspace_channels(
    ws: Path,
    states_by_id: dict[str, str],
    channel_ids: list[str] | None,
) -> list[tuple[Path, str, str, str, bytes]]:
    channels_dir = ws / "channels"
    if not channels_dir.is_dir():
        return []
    wanted = set(channel_ids) if channel_ids else None
    items: list[tuple[Path, str, str, str, bytes]] = []
    for ch_dir in sorted(channels_dir.iterdir()):
        if not ch_dir.is_dir():
            continue
        base_xml = ch_dir / ".mirth_base.xml"
        if not base_xml.is_file():
            continue
        meta: dict[str, Any] = {}
        meta_path = ch_dir / "channel.meta.json"
        if meta_path.is_file():
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                meta = {}
        cid = str(meta.get("id") or ch_dir.name)
        if wanted is not None and cid not in wanted:
            continue
        cname = str(meta.get("name") or ch_dir.name)
        ch_state = states_by_id.get(cid, "UNDEPLOYED")
        try:
            xml_bytes = base_xml.read_bytes()
        except OSError:
            continue
        items.append((ch_dir, cid, cname, ch_state, xml_bytes))
    return items


async def _fetch_ssl_manager_info(client: MirthClient | None) -> dict[str, Any]:
    if client is None or not hasattr(client, "get_ssl_certificates"):
        return {
            "available": False,
            "source_paths": [],
            "certificates": [],
            "detail": "Offline scan (no live Mirth client).",
        }
    try:
        return await client.get_ssl_certificates()
    except Exception as exc:  # noqa: BLE001 - best-effort probe
        return {
            "available": False,
            "source_paths": [],
            "certificates": [],
            "detail": str(exc),
        }


async def audit_certificates(
    client: MirthClient | None,
    workspace: Path,
    *,
    alias_filter: str | None = None,
    usage_type: Literal["all", "local", "trusted"] = "all",
    blast_radius: str | None = None,
    expiring_within_days: int | None = None,
    known_aliases: list[str] | None = None,
    channel_ids: list[str] | None = None,
    auto_sync: bool = True,
) -> dict[str, Any]:
    """Cross-reference SSL certificate aliases against all channel connectors and blast radius."""
    if usage_type not in {"all", "local", "trusted"}:
        raise ValueError("usage_type must be one of: all, local, trusted")
    if expiring_within_days is not None and expiring_within_days < 0:
        raise ValueError("expiring_within_days must be >= 0")

    ws = workspace.resolve()
    sync_summary: dict[str, Any] | None = None
    if auto_sync and client is not None:
        pulled = await pull_channels(
            client,
            ws,
            channel_ids=channel_ids,
            incremental=True,
            verbose=False,
        )
        sync_summary = {
            "total_channels": pulled.get("total_channels"),
            "pulled": pulled.get("pulled"),
            "updated": pulled.get("updated"),
            "unchanged": pulled.get("unchanged"),
            "failed": pulled.get("failed"),
            "duration_ms": pulled.get("duration_ms"),
        }

    states_by_id = await _load_live_states(client, ws)
    ssl_api = await _fetch_ssl_manager_info(client)
    server_certs_by_alias: dict[str, dict[str, Any]] = {}
    for row in ssl_api.get("certificates") or []:
        if isinstance(row, dict) and row.get("alias"):
            server_certs_by_alias[str(row["alias"])] = row

    certs_agg: dict[str, dict[str, Any]] = {}

    def _ensure_alias(alias: str) -> dict[str, Any]:
        if alias not in certs_agg:
            server_meta = server_certs_by_alias.get(alias) or {}
            certs_agg[alias] = {
                "alias": alias,
                "store": server_meta.get("store"),
                "in_ssl_manager": alias in server_certs_by_alias,
                "usage_roles": set(),
                "critical_count": 0,
                "dormant_count": 0,
                "expiry": _compute_expiry_info(server_meta.get("not_after")),
                "usages": [],
            }
        return certs_agg[alias]

    for alias in server_certs_by_alias:
        _ensure_alias(alias)
    for alias in known_aliases or []:
        clean = alias.strip()
        if clean:
            _ensure_alias(clean)

    channels = _iter_workspace_channels(ws, states_by_id, channel_ids)
    channels_scanned = 0
    for _ch_dir, cid, cname, ch_state, xml_bytes in channels:
        channels_scanned += 1
        try:
            ssl_records = extract_channel_ssl_records(
                xml_bytes,
                channel_id=cid,
                channel_name=cname,
                channel_state=ch_state,
            )
        except Exception:  # noqa: BLE001 - skip corrupt XML
            continue
        for rec in ssl_records:
            for alias in rec["local_aliases"]:
                entry = _ensure_alias(alias)
                entry["usage_roles"].add("local_certificate")
                if rec["blast_radius"] == "CRITICAL":
                    entry["critical_count"] += 1
                else:
                    entry["dormant_count"] += 1
                entry["usages"].append(
                    {
                        "channel_id": rec["channel_id"],
                        "channel_name": rec["channel_name"],
                        "channel_state": rec["channel_state"],
                        "connector_name": rec["connector_name"],
                        "connector_role": rec["connector_role"],
                        "connector_enabled": rec["connector_enabled"],
                        "ssl_enabled": rec["ssl_enabled"],
                        "usage_role": "local_certificate",
                        "blast_radius": rec["blast_radius"],
                    }
                )
            for alias in rec["trusted_aliases"]:
                entry = _ensure_alias(alias)
                entry["usage_roles"].add("trusted_certificate")
                if rec["blast_radius"] == "CRITICAL":
                    entry["critical_count"] += 1
                else:
                    entry["dormant_count"] += 1
                entry["usages"].append(
                    {
                        "channel_id": rec["channel_id"],
                        "channel_name": rec["channel_name"],
                        "channel_state": rec["channel_state"],
                        "connector_name": rec["connector_name"],
                        "connector_role": rec["connector_role"],
                        "connector_enabled": rec["connector_enabled"],
                        "ssl_enabled": rec["ssl_enabled"],
                        "usage_role": "trusted_certificate",
                        "blast_radius": rec["blast_radius"],
                    }
                )

    alias_needles = (
        [tok.strip().lower() for tok in alias_filter.split(",") if tok.strip()]
        if alias_filter and alias_filter.strip()
        else None
    )
    wanted_blast = (
        {tok.strip().upper() for tok in blast_radius.split(",") if tok.strip()}
        if blast_radius and blast_radius.strip()
        else None
    )

    items: list[dict[str, Any]] = []
    by_blast = {"CRITICAL": 0, "DORMANT": 0, "ORPHAN": 0}
    for entry in certs_agg.values():
        roles = sorted(entry["usage_roles"])
        if entry["critical_count"] > 0:
            br = "CRITICAL"
        elif entry["dormant_count"] > 0:
            br = "DORMANT"
        else:
            br = "ORPHAN"

        if alias_needles is not None and not any(
            needle in entry["alias"].lower() for needle in alias_needles
        ):
            continue
        if usage_type == "local" and "local_certificate" not in roles:
            continue
        if usage_type == "trusted" and "trusted_certificate" not in roles:
            continue
        if wanted_blast is not None and br not in wanted_blast:
            continue
        exp = entry["expiry"]
        if expiring_within_days is not None:
            if exp is None or exp.get("days_until_expiry") is None:
                continue
            if int(exp["days_until_expiry"]) > expiring_within_days:
                continue

        by_blast[br] = by_blast.get(br, 0) + 1
        items.append(
            {
                "alias": entry["alias"],
                "blast_radius": br,
                "usage_roles": roles,
                "store": entry["store"],
                "in_ssl_manager": entry["in_ssl_manager"],
                "critical_count": entry["critical_count"],
                "dormant_count": entry["dormant_count"],
                "total_usages": len(entry["usages"]),
                "expiry": exp,
                "usages": entry["usages"],
            }
        )

    def _sort_key(row: dict[str, Any]) -> tuple[int, int, str]:
        exp_obj = row.get("expiry")
        days = (
            int(exp_obj["days_until_expiry"])
            if isinstance(exp_obj, dict) and exp_obj.get("days_until_expiry") is not None
            else 999999
        )
        return (_BLAST_ORDER.get(str(row["blast_radius"]), 9), days, str(row["alias"]).lower())

    items.sort(key=_sort_key)

    return {
        "ok": True,
        "channels_scanned": channels_scanned,
        "total_certificates": len(items),
        "by_blast_radius": by_blast,
        "ssl_manager_api": {
            "available": bool(ssl_api.get("available")),
            "source_paths": list(ssl_api.get("source_paths") or []),
            "detail": ssl_api.get("detail"),
        },
        "sync_summary": sync_summary,
        "certificates": items,
    }


async def audit_ssl_posture(
    client: MirthClient | None,
    workspace: Path,
    redactor: Redactor,
    *,
    severity: str | None = None,
    include_hardcoded_secrets: bool = True,
    expiring_within_days: int = 30,
    channel_ids: list[str] | None = None,
    auto_sync: bool = True,
) -> dict[str, Any]:
    """Audit TLS protocols, ciphers, trust bypass flags, cert expiry, and hardcoded secrets."""
    if expiring_within_days < 0:
        raise ValueError("expiring_within_days must be >= 0")
    ws = workspace.resolve()
    if auto_sync and client is not None:
        await pull_channels(
            client,
            ws,
            channel_ids=channel_ids,
            incremental=True,
            verbose=False,
        )

    states_by_id = await _load_live_states(client, ws)
    ssl_api = await _fetch_ssl_manager_info(client)
    findings: list[dict[str, Any]] = []

    # 1. Server certificate expiry checks (when SSL Manager API responds)
    for cert in ssl_api.get("certificates") or []:
        if not isinstance(cert, dict):
            continue
        alias = str(cert.get("alias") or "").strip()
        exp = _compute_expiry_info(cert.get("not_after"))
        if not alias or exp is None or exp.get("days_until_expiry") is None:
            continue
        days = int(exp["days_until_expiry"])
        if exp.get("expired") or days < 0:
            findings.append(
                {
                    "rule": "EXPIRED_CERTIFICATE",
                    "severity": "CRITICAL",
                    "alias": alias,
                    "not_after": exp["not_after"],
                    "days_until_expiry": days,
                    "detail": f"Certificate {alias!r} expired ({days} days).",
                }
            )
        elif days <= expiring_within_days:
            findings.append(
                {
                    "rule": "EXPIRING_CERTIFICATE",
                    "severity": "HIGH",
                    "alias": alias,
                    "not_after": exp["not_after"],
                    "days_until_expiry": days,
                    "detail": f"Certificate {alias!r} expires in {days} day(s).",
                }
            )

    channels = _iter_workspace_channels(ws, states_by_id, channel_ids)
    channels_scanned = 0
    ssl_connectors_scanned = 0

    for ch_dir, cid, cname, ch_state, xml_bytes in channels:
        channels_scanned += 1
        try:
            ssl_records = extract_channel_ssl_records(
                xml_bytes,
                channel_id=cid,
                channel_name=cname,
                channel_state=ch_state,
            )
        except Exception:  # noqa: BLE001
            continue

        for rec in ssl_records:
            ssl_connectors_scanned += 1
            active = rec["blast_radius"] == "CRITICAL"
            base = {
                "channel_id": cid,
                "channel_name": cname,
                "channel_state": ch_state,
                "connector_name": rec["connector_name"],
                "connector_role": rec["connector_role"],
                "connector_enabled": rec["connector_enabled"],
                "blast_radius": rec["blast_radius"],
            }

            weak_protos = [
                p for p in rec["enabled_protocols"] if p.lower() in _WEAK_PROTOCOLS
            ]
            if weak_protos:
                findings.append(
                    {
                        **base,
                        "rule": "WEAK_TLS_PROTOCOL",
                        "severity": "HIGH" if active else "MEDIUM",
                        "protocols": weak_protos,
                        "detail": (
                            f"Deprecated TLS/SSL protocol(s) enabled: {', '.join(weak_protos)}."
                        ),
                    }
                )

            if rec["trust_all_certificates"]:
                findings.append(
                    {
                        **base,
                        "rule": "TRUST_ALL_CERTIFICATES",
                        "severity": "CRITICAL" if active else "HIGH",
                        "detail": (
                            "trustAllCertificates is enabled (disables certificate validation)."
                        ),
                    }
                )

            if rec["allow_expired_certificates"]:
                findings.append(
                    {
                        **base,
                        "rule": "ALLOW_EXPIRED_CERTIFICATES",
                        "severity": "HIGH" if active else "MEDIUM",
                        "detail": "allowExpiredCertificates is enabled.",
                    }
                )

            if rec["hostname_verification_enabled"] is False:
                findings.append(
                    {
                        **base,
                        "rule": "HOSTNAME_VERIFICATION_DISABLED",
                        "severity": "HIGH" if active else "MEDIUM",
                        "detail": "Hostname verification is disabled for TLS connections.",
                    }
                )

            weak_ciphers = [c for c in rec["enabled_ciphers"] if _WEAK_CIPHER_RE.search(c)]
            if weak_ciphers:
                findings.append(
                    {
                        **base,
                        "rule": "WEAK_TLS_CIPHER",
                        "severity": "HIGH" if active else "MEDIUM",
                        "ciphers": weak_ciphers,
                        "detail": f"Weak cipher suite(s) enabled: {', '.join(weak_ciphers[:5])}.",
                    }
                )

        if include_hardcoded_secrets:
            try:
                root = fromstring_safe(xml_bytes)
                ch_elem = root if _local(root.tag) == "channel" else root.find(".//channel")
                if ch_elem is not None:
                    for role, conn_name, conn_enabled, conn_elem in _iter_connectors(ch_elem):
                        props = _find_child(conn_elem, "properties")
                        if props is None:
                            continue
                        props_xml = etree.tostring(props, encoding="unicode", pretty_print=True)
                        for f in detect_hardcoded_secrets(
                            props_xml,
                            location=f"channels/{ch_dir.name}/{role}:{conn_name}",
                            is_xml=True,
                        ):
                            findings.append(
                                {
                                    **f,
                                    "channel_id": cid,
                                    "channel_name": cname,
                                    "channel_state": ch_state,
                                    "connector_name": conn_name,
                                    "connector_role": role,
                                    "connector_enabled": conn_enabled,
                                }
                            )
            except Exception:  # noqa: BLE001
                pass

            scripts_dir = ch_dir / "scripts"
            if scripts_dir.is_dir():
                for js_file in sorted(scripts_dir.rglob("*.js")):
                    try:
                        js_text = js_file.read_text(encoding="utf-8", errors="replace")
                    except OSError:
                        continue
                    rel = js_file.relative_to(ws).as_posix()
                    for f in detect_hardcoded_secrets(js_text, location=rel, is_xml=False):
                        findings.append(
                            {
                                **f,
                                "channel_id": cid,
                                "channel_name": cname,
                                "channel_state": ch_state,
                            }
                        )

    wanted_sev = (
        {tok.strip().upper() for tok in severity.split(",") if tok.strip()}
        if severity and severity.strip()
        else None
    )
    if wanted_sev is not None:
        findings = [f for f in findings if str(f.get("severity", "")).upper() in wanted_sev]

    findings.sort(
        key=lambda f: (
            _SEVERITY_ORDER.get(str(f.get("severity", "")).upper(), 9),
            str(f.get("rule", "")),
            str(f.get("channel_name", f.get("alias", ""))),
        )
    )

    by_severity: dict[str, int] = {}
    by_rule: dict[str, int] = {}
    for f in findings:
        sev = str(f.get("severity") or "UNKNOWN")
        rule = str(f.get("rule") or "UNKNOWN")
        by_severity[sev] = by_severity.get(sev, 0) + 1
        by_rule[rule] = by_rule.get(rule, 0) + 1

    # Ensure no detail accidentally contains sensitive literal data or PHI.
    for f in findings:
        if f.get("detail"):
            f["detail"] = redactor.redact_text(str(f["detail"]))

    return {
        "ok": True,
        "channels_scanned": channels_scanned,
        "ssl_connectors_scanned": ssl_connectors_scanned,
        "total_findings": len(findings),
        "by_severity": by_severity,
        "by_rule": by_rule,
        "ssl_manager_api": {
            "available": bool(ssl_api.get("available")),
            "source_paths": list(ssl_api.get("source_paths") or []),
            "detail": ssl_api.get("detail"),
        },
        "findings": findings,
    }
