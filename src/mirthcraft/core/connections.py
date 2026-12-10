"""Structured Mirth/OIE connector, endpoint, and JS-routing inventory (MC-148)."""

from __future__ import annotations

import re
from typing import Any

from lxml import etree

from mirthcraft.core.redactor import Redactor, normalize_xstream_string_map
from mirthcraft.core.xml_engine import _find_child, _local, _text
from mirthcraft.core.xml_safe import fromstring_safe

# Match ${varName} placeholders used in Mirth/OIE connector fields.
_VAR_PLACEHOLDER_RE = re.compile(r"\$\{([A-Za-z0-9_.-]+)\}")

# Extra credential/identity substrings beyond Redactor._is_sensitive_key.
_CONFIG_SECRET_SUBSTRINGS = (
    "pass",
    "pwd",
    "secret",
    "token",
    "apikey",
    "api_key",
    "auth",
    "cred",
    "private",
    "keystore",
    "truststore",
    "user",
    "username",
    "login",
    "uid",
    "bearer",
    "cookie",
    "cert",
    "keyfile",
    "sign",
    "hmac",
    "webhook",
    "salt",
    "oauth",
    "jwt",
    "sas",
    "pem",
    "pfx",
    "jks",
    "pgp",
    "gpg",
    "cipher",
    "encrypt",
    "ssh",
    "dsn",
)

# Scrub inline URL credentials: scheme://user:pass@host -> scheme://[REDACTED]@host
_URL_CREDS_RE = re.compile(r"([a-zA-Z][a-zA-Z0-9+.-]*://)([^/\s@]+)@")
# Scrub JDBC key=value credentials: ;password=foo;user=bar
_JDBC_CRED_RE = re.compile(
    r"(?i)((?:^|[;&?])(?:password|pwd|passwd|user|username|uid|secret|token|apikey)\s*=\s*)([^;&\s]+)"
)

# JS channel routing patterns (VMRouter: routeMessage / routeMessageByChannelId)
_JS_VAR_ASSIGN_RE = re.compile(
    r"""(?:var|let|const)?\s*([A-Za-z_$][A-Za-z0-9_$]*)\s*=\s*(?:"""
    r"""(?:configurationMap\.get|\$cfg)\s*\(\s*['"]([^'"]+)['"]\s*\)"""
    r"""|['"]([^'"]+)['"]"""
    r""")\s*;?""",
    re.IGNORECASE,
)
_JS_ROUTE_BY_ID_RE = re.compile(
    r"""\brouteMessageByChannelId\s*\(\s*(?:"""
    r"""(?:configurationMap\.get|\$cfg)\s*\(\s*['"]([^'"]+)['"]\s*\)"""
    r"""|['"]([^'"]+)['"]"""
    r"""|([A-Za-z_$][A-Za-z0-9_$]*)"""
    r""")\s*,""",
    re.IGNORECASE,
)
_JS_ROUTE_BY_NAME_RE = re.compile(
    r"""\brouteMessage\s*\(\s*(?:"""
    r"""(?:configurationMap\.get|\$cfg)\s*\(\s*['"]([^'"]+)['"]\s*\)"""
    r"""|['"]([^'"]+)['"]"""
    r"""|([A-Za-z_$][A-Za-z0-9_$]*)"""
    r""")\s*,""",
    re.IGNORECASE,
)
_JS_HTTP_URL_RE = re.compile(r"https?://[^\s'\"<>]+", re.IGNORECASE)
_JS_JDBC_URL_RE = re.compile(r"jdbc:[^\s'\"<>]+", re.IGNORECASE)


def is_sensitive_config_key(key: str, redactor: Redactor | None = None) -> bool:
    """Return True if a Configuration Map key looks like a credential or username."""
    if redactor is not None and redactor._is_sensitive_key(key):
        return True
    lower = key.lower()
    return any(sub in lower for sub in _CONFIG_SECRET_SUBSTRINGS)


def sanitize_endpoint_value(value: str) -> str:
    """Remove inline URL/JDBC credentials while preserving host, port, path, and DB name."""
    cleaned = _URL_CREDS_RE.sub(r"\1[REDACTED]@", value)
    cleaned = _JDBC_CRED_RE.sub(r"\1[REDACTED]", cleaned)
    return cleaned


def resolve_safe_config_map(
    raw_config_map: Any,
    redactor: Redactor | None = None,
) -> dict[str, dict[str, Any]]:
    """
    Normalize server Configuration Map into ``{key: {value, redacted}}``.

    Non-secret values (channel IDs, file paths, hosts, ports, defaults) are returned
    so endpoint and routing resolution can report real targets; usernames, passwords,
    tokens, and keys are always masked as ``[REDACTED]``.
    """
    normalized = normalize_xstream_string_map(raw_config_map)
    resolved: dict[str, dict[str, Any]] = {}
    for key, raw_val in normalized.items():
        key_str = str(key)
        if isinstance(raw_val, dict) and "value" in raw_val:
            val_text = "" if raw_val.get("value") is None else str(raw_val.get("value"))
        elif raw_val is None:
            val_text = ""
        else:
            val_text = str(raw_val)

        if is_sensitive_config_key(key_str, redactor):
            resolved[key_str] = {"value": "[REDACTED]", "redacted": True}
        else:
            resolved[key_str] = {
                "value": sanitize_endpoint_value(val_text),
                "redacted": False,
            }
    return resolved


def extract_js_routes(
    scripts: list[str],
    *,
    safe_config_map: dict[str, dict[str, Any]] | None = None,
    name_to_id: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    """
    Detect ``routeMessage`` and ``routeMessageByChannelId`` calls in JS scripts.

    Handles string literals, direct ``$cfg('k')`` / ``configurationMap.get('k')`` calls,
    and single-hop local variables assigned from literals or ConfigMap lookups.
    """
    cfg = safe_config_map or {}
    names = name_to_id or {}
    routes: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str | None, str | None]] = set()

    for script in scripts:
        if not script:
            continue
        # Collect simple local variable bindings: varName -> ("cfg"|"literal", value)
        local_vars: dict[str, tuple[str, str]] = {}
        for m in _JS_VAR_ASSIGN_RE.finditer(script):
            var_name = m.group(1)
            cfg_key = m.group(2)
            lit_val = m.group(3)
            if cfg_key:
                local_vars[var_name] = ("cfg", cfg_key.strip())
            elif lit_val:
                local_vars[var_name] = ("literal", lit_val.strip())

        for method, pattern in (
            ("routeMessageByChannelId", _JS_ROUTE_BY_ID_RE),
            ("routeMessage", _JS_ROUTE_BY_NAME_RE),
        ):
            for match in pattern.finditer(script):
                cfg_key = match.group(1)
                literal = match.group(2)
                ident = match.group(3)

                config_map_key: str | None = None
                raw_target: str | None = None
                resolved_target: str | None = None
                defined_in_cfg: bool | None = None

                if cfg_key:
                    config_map_key = cfg_key.strip()
                elif literal:
                    raw_target = literal.strip()
                elif ident and ident in local_vars:
                    kind, val = local_vars[ident]
                    if kind == "cfg":
                        config_map_key = val
                    else:
                        raw_target = val
                elif ident:
                    raw_target = f"<var:{ident}>"

                if config_map_key is not None:
                    entry = cfg.get(config_map_key)
                    if entry is not None:
                        defined_in_cfg = True
                        if not entry.get("redacted"):
                            resolved_target = str(entry.get("value") or "").strip() or None
                    else:
                        defined_in_cfg = False
                    raw_target = f"${{{config_map_key}}}"

                effective = resolved_target or (
                    raw_target if raw_target and not raw_target.startswith("<var:") else None
                )
                target_channel_id: str | None = None
                target_channel_name: str | None = None
                if method == "routeMessageByChannelId":
                    if effective and not effective.startswith("${"):
                        target_channel_id = effective
                else:
                    if effective and not effective.startswith("${"):
                        target_channel_name = effective
                        target_channel_id = names.get(effective)

                dedup_key = (method, raw_target or "", config_map_key, target_channel_id)
                if dedup_key in seen:
                    continue
                seen.add(dedup_key)

                item: dict[str, Any] = {
                    "method": method,
                    "raw_target": raw_target,
                    "target_channel_id": target_channel_id,
                    "target_channel_name": target_channel_name,
                }
                if config_map_key is not None:
                    item["config_map_key"] = config_map_key
                    item["defined_in_config_map"] = defined_in_cfg
                routes.append(item)

    return routes


def _classify_transport(transport_name: str, props: etree._Element | None) -> tuple[str, str]:
    """Return ``(category, scheme)`` for a Mirth/OIE connector."""
    tl = transport_name.lower()

    if "tcp" in tl or "llp" in tl:
        tx_mode = _child_text_any(props, "pluginPointName")
        scheme = "MLLP" if tx_mode and "mllp" in tx_mode.lower() else "TCP"
        return "tcp", scheme

    if "web service" in tl or "soap" in tl:
        url = _child_text_direct(props, "wsdlUrl") or _child_text_direct(props, "locationURI")
        if url.lower().startswith("https://"):
            return "ws", "HTTPS"
        return "ws", "SOAP"

    if "http" in tl:
        url = _child_text_direct(props, "host")
        if url.lower().startswith("https://"):
            return "http", "HTTPS"
        return "http", "HTTP"

    if "file" in tl:
        raw_scheme = _child_text_direct(props, "scheme").upper() or "FILE"
        secure = _child_text_direct(props, "secure").lower() == "true"
        if raw_scheme == "FTP" and secure:
            return "file", "FTPS"
        return "file", raw_scheme

    if "document" in tl:
        output_mode = _child_text_direct(props, "output").upper() or "FILE"
        return "file", "FILE" if output_mode == "FILE" else output_mode

    if "database" in tl or "jdbc" in tl:
        return "database", "JDBC"

    if "jms" in tl:
        use_jndi = _child_text_direct(props, "useJndi").lower() == "true"
        return "jms", "JNDI" if use_jndi else "JMS"

    if "smtp" in tl:
        enc = _child_text_direct(props, "encryption").lower()
        return "smtp", "SMTPS" if enc in {"ssl", "tls"} else "SMTP"

    if "dicom" in tl or "dimse" in tl:
        tls = _child_text_direct(props, "tls").lower()
        return "dicom", "DICOM_TLS" if tls and tls not in {"notls", "none", "false"} else "DICOM"

    if "channel" in tl or "vm" in tl:
        return "channel", "VM"

    if "javascript" in tl:
        return "script", "JS"

    return "other", transport_name.upper()


def _detect_db_engine(url: str, driver: str) -> str | None:
    combined = f"{url} {driver}".lower()
    for engine, hints in (
        ("mssql", ("sqlserver", "jtds", "mssql")),
        ("postgresql", ("postgresql", "postgres")),
        ("mysql", ("mysql", "mariadb")),
        ("oracle", ("oracle",)),
        ("h2", ("jdbc:h2", "org.h2")),
        ("derby", ("derby",)),
        ("sqlite", ("sqlite",)),
    ):
        if any(h in combined for h in hints):
            return engine
    return None


def _child_text_direct(parent: etree._Element | None, tag: str) -> str:
    if parent is None:
        return ""
    node = _find_child(parent, tag)
    return _text(node).strip()


def _child_text_any(parent: etree._Element | None, tag: str) -> str:
    if parent is None:
        return ""
    for elem in parent.iter():
        if _local(elem.tag) == tag and elem.text:
            return elem.text.strip()
    return ""


def _resolve_field_config_vars(
    field_name: str,
    raw_value: str,
    safe_config_map: dict[str, dict[str, Any]],
) -> tuple[str, list[dict[str, Any]]]:
    """Find ``${var}`` references in a field value and resolve non-secret ConfigMap values."""
    hits: list[dict[str, Any]] = []
    if "${" not in raw_value:
        return raw_value, hits

    def _replace(match: re.Match[str]) -> str:
        var_name = match.group(1)
        entry = safe_config_map.get(var_name)
        if entry is None:
            hits.append(
                {
                    "field": field_name,
                    "var": var_name,
                    "defined_in_config_map": False,
                    "resolved_value": None,
                    "redacted": False,
                }
            )
            return match.group(0)
        redacted = bool(entry.get("redacted"))
        val = str(entry.get("value") or "")
        hits.append(
            {
                "field": field_name,
                "var": var_name,
                "defined_in_config_map": True,
                "resolved_value": val,
                "redacted": redacted,
            }
        )
        return val if not redacted else "[REDACTED]"

    resolved = _VAR_PLACEHOLDER_RE.sub(_replace, raw_value)
    return sanitize_endpoint_value(resolved), hits


def _extract_connector_endpoint(
    category: str,
    transport_name: str,
    role: str,
    props: etree._Element | None,
    *,
    safe_config_map: dict[str, dict[str, Any]],
    id_to_name: dict[str, str],
    name_to_id: dict[str, str],
) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]]]:
    """Return ``(raw_endpoint, resolved_endpoint, config_map_vars)`` for one connector."""
    raw: dict[str, Any] = {}
    if props is None:
        return raw, {}, []

    listener = _find_child(props, "listenerConnectorProperties")
    scheme_props = _find_child(props, "schemeProperties")

    if category == "tcp":
        server_mode = _child_text_direct(props, "serverMode").lower()
        if server_mode in {"true", "false"}:
            raw["mode"] = "server" if server_mode == "true" else "client"
        tx_mode = _child_text_any(props, "pluginPointName")
        if tx_mode:
            raw["transmission_mode"] = tx_mode
        if role == "source":
            lhost = _child_text_direct(listener, "host")
            lport = _child_text_direct(listener, "port")
            if lhost:
                raw["local_address"] = lhost
            if lport:
                raw["local_port"] = lport
            raddr = _child_text_direct(props, "remoteAddress")
            rport = _child_text_direct(props, "remotePort")
            if raddr:
                raw["remote_address"] = raddr
            if rport:
                raw["remote_port"] = rport
            resp_addr = _child_text_direct(props, "responseAddress")
            resp_port = _child_text_direct(props, "responsePort")
            if resp_addr:
                raw["response_address"] = resp_addr
            if resp_port:
                raw["response_port"] = resp_port
        else:
            raddr = _child_text_direct(props, "remoteAddress")
            rport = _child_text_direct(props, "remotePort")
            if raddr:
                raw["remote_address"] = raddr
            if rport:
                raw["remote_port"] = rport
            if _child_text_direct(props, "overrideLocalBinding").lower() == "true":
                laddr = _child_text_direct(props, "localAddress")
                lport = _child_text_direct(props, "localPort")
                if laddr:
                    raw["local_address"] = laddr
                if lport:
                    raw["local_port"] = lport

    elif category == "http":
        if role == "source":
            lhost = _child_text_direct(listener, "host")
            lport = _child_text_direct(listener, "port")
            ctx = _child_text_direct(props, "contextPath")
            if lhost:
                raw["local_address"] = lhost
            if lport:
                raw["local_port"] = lport
            if ctx:
                raw["context_path"] = ctx
        else:
            url = _child_text_direct(props, "host")
            method = _child_text_direct(props, "method")
            if url:
                raw["url"] = sanitize_endpoint_value(url)
            if method:
                raw["method"] = method
            if _child_text_direct(props, "useProxyServer").lower() == "true":
                paddr = _child_text_direct(props, "proxyAddress")
                pport = _child_text_direct(props, "proxyPort")
                if paddr:
                    raw["proxy_address"] = paddr
                if pport:
                    raw["proxy_port"] = pport
            if _child_text_direct(props, "useAuthentication").lower() == "true":
                raw["use_authentication"] = True

    elif category == "ws":
        if role == "source":
            lhost = _child_text_direct(listener, "host")
            lport = _child_text_direct(listener, "port")
            svc = _child_text_direct(props, "serviceName")
            if lhost:
                raw["local_address"] = lhost
            if lport:
                raw["local_port"] = lport
            if svc:
                raw["service_name"] = svc
        else:
            for xml_tag, out_key in (
                ("wsdlUrl", "wsdl_url"),
                ("locationURI", "location_uri"),
                ("service", "service"),
                ("port", "port_name"),
                ("operation", "operation"),
                ("soapAction", "soap_action"),
            ):
                val = _child_text_direct(props, xml_tag)
                if val:
                    raw[out_key] = sanitize_endpoint_value(val)

    elif category == "file":
        host_or_path = _child_text_direct(props, "host")
        if host_or_path:
            raw["host_or_path"] = sanitize_endpoint_value(host_or_path)
        for xml_tag, out_key in (
            ("fileFilter", "file_filter"),
            ("moveToDirectory", "move_to_directory"),
            ("errorMoveToDirectory", "error_move_to_directory"),
            ("outputPattern", "output_pattern"),
            ("documentType", "document_type"),
            ("output", "document_output"),
        ):
            val = _child_text_direct(props, xml_tag)
            if val:
                raw[out_key] = val
        if _child_text_direct(props, "secure").lower() == "true":
            raw["secure"] = True
        if _child_text_direct(props, "passive").lower() == "true":
            raw["passive"] = True
        if _child_text_direct(props, "anonymous").lower() == "true":
            raw["anonymous"] = True
        if scheme_props is not None:
            region = _child_text_direct(scheme_props, "region")
            if region:
                raw["s3_region"] = region
            smb_min = _child_text_direct(scheme_props, "smbMinVersion")
            smb_max = _child_text_direct(scheme_props, "smbMaxVersion")
            if smb_min or smb_max:
                raw["smb_versions"] = f"{smb_min}..{smb_max}".strip(".")

    elif category == "database":
        driver = _child_text_direct(props, "driver")
        url = _child_text_direct(props, "url")
        use_script = _child_text_direct(props, "useScript").lower() == "true"
        if driver:
            raw["driver"] = driver
        if url:
            raw["url"] = sanitize_endpoint_value(url)
        if use_script:
            raw["use_script"] = True

    elif category == "jms":
        use_jndi = _child_text_direct(props, "useJndi").lower() == "true"
        raw["use_jndi"] = use_jndi
        for xml_tag, out_key in (
            ("jndiProviderUrl", "jndi_provider_url"),
            ("jndiConnectionFactoryName", "jndi_connection_factory"),
            ("connectionFactoryClass", "connection_factory_class"),
            ("destinationName", "destination_name"),
            ("clientId", "client_id"),
        ):
            val = _child_text_direct(props, xml_tag)
            if val:
                raw[out_key] = sanitize_endpoint_value(val)
        if _child_text_direct(props, "topic").lower() == "true":
            raw["is_topic"] = True

    elif category == "smtp":
        for xml_tag, out_key in (
            ("smtpHost", "smtp_host"),
            ("smtpPort", "smtp_port"),
            ("encryption", "encryption"),
            ("from", "from"),
            ("to", "to"),
        ):
            val = _child_text_direct(props, xml_tag)
            if val:
                raw[out_key] = val

    elif category == "dicom":
        if role == "source":
            lhost = _child_text_direct(listener, "host") or _child_text_direct(props, "localHost")
            lport = _child_text_direct(listener, "port") or _child_text_direct(props, "localPort")
            if lhost:
                raw["local_address"] = lhost
            if lport:
                raw["local_port"] = lport
        else:
            host = _child_text_direct(props, "host")
            port = _child_text_direct(props, "port")
            if host:
                raw["remote_address"] = host
            if port:
                raw["remote_port"] = port
        for xml_tag, out_key in (
            ("applicationEntity", "application_entity"),
            ("localApplicationEntity", "local_application_entity"),
            ("tls", "tls"),
        ):
            val = _child_text_direct(props, xml_tag)
            if val and val.lower() != "notls":
                raw[out_key] = val

    elif category == "channel":
        target_id = _child_text_direct(props, "channelId")
        if target_id and target_id.lower() != "none":
            raw["target_channel_id"] = target_id

    elif category == "script":
        script = _child_text_direct(props, "script")
        if script:
            js_routes = extract_js_routes(
                [script],
                safe_config_map=safe_config_map,
                name_to_id=name_to_id,
            )
            if js_routes:
                raw["js_routes"] = js_routes
            jdbc_hits = sorted(
                {sanitize_endpoint_value(m.group(0)) for m in _JS_JDBC_URL_RE.finditer(script)}
            )
            if jdbc_hits:
                raw["js_jdbc_urls"] = jdbc_hits
            http_hits = sorted(
                {sanitize_endpoint_value(m.group(0)) for m in _JS_HTTP_URL_RE.finditer(script)}
            )
            if http_hits:
                raw["js_http_urls"] = http_hits

    # Resolve ConfigMap placeholders across string fields
    resolved: dict[str, Any] = {}
    config_vars: list[dict[str, Any]] = []
    for key, val in raw.items():
        if isinstance(val, str):
            res_val, hits = _resolve_field_config_vars(key, val, safe_config_map)
            resolved[key] = res_val
            config_vars.extend(hits)
        else:
            resolved[key] = val

    # Post-enrichment on resolved fields
    if category == "database":
        db_engine = _detect_db_engine(
            str(resolved.get("url") or ""),
            str(resolved.get("driver") or ""),
        )
        if db_engine:
            raw["db_engine"] = db_engine
            resolved["db_engine"] = db_engine

    if category == "channel":
        eff_id = str(resolved.get("target_channel_id") or "")
        if eff_id and eff_id in id_to_name:
            resolved["target_channel_name"] = id_to_name[eff_id]

    return raw, resolved, config_vars


class ConnectionMapBuilder:
    """Build a normalized, filterable inventory of every connector across Mirth/OIE channels."""

    def build(
        self,
        channel_xmls: dict[str, str],
        *,
        statuses_by_id: dict[str, dict[str, Any]] | None = None,
        safe_config_map: dict[str, dict[str, Any]] | None = None,
        channel_names_by_id: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        cfg = safe_config_map or {}
        statuses = statuses_by_id or {}
        id_to_name: dict[str, str] = dict(channel_names_by_id or {})
        name_to_id: dict[str, str] = {}

        # First pass: collect channel names/IDs
        parsed_channels: list[tuple[str, str, bool, etree._Element]] = []
        for channel_id, xml_text in channel_xmls.items():
            root = fromstring_safe(xml_text.encode("utf-8"))
            channel = root if _local(root.tag) == "channel" else root.find(".//channel")
            if channel is None:
                continue
            cname = _text(_find_child(channel, "name")) or id_to_name.get(channel_id) or channel_id
            id_to_name[channel_id] = cname
            name_to_id[cname] = channel_id

            # Channel enabled flag lives in <exportData><metadata><enabled> or <enabled>
            enabled_txt = ""
            export_data = _find_child(channel, "exportData")
            if export_data is not None:
                metadata = _find_child(export_data, "metadata")
                if metadata is not None:
                    enabled_txt = _text(_find_child(metadata, "enabled")).strip().lower()
            if not enabled_txt:
                enabled_txt = _text(_find_child(channel, "enabled")).strip().lower()
            ch_enabled = enabled_txt != "false"
            parsed_channels.append((channel_id, cname, ch_enabled, channel))

        connections: list[dict[str, Any]] = []
        js_routes_all: list[dict[str, Any]] = []

        for channel_id, cname, ch_enabled, channel in parsed_channels:
            st = statuses.get(channel_id) or {}
            state = st.get("state") or "UNDEPLOYED"

            # Source connector
            src = _find_child(channel, "sourceConnector")
            if src is not None:
                connections.append(
                    self._build_connector_record(
                        channel_id=channel_id,
                        channel_name=cname,
                        channel_enabled=ch_enabled,
                        state=state,
                        role="source",
                        connector=src,
                        safe_config_map=cfg,
                        id_to_name=id_to_name,
                        name_to_id=name_to_id,
                    )
                )

            # Destination connectors
            dest_wrap = _find_child(channel, "destinationConnectors")
            if dest_wrap is not None:
                for dest in dest_wrap:
                    if _local(dest.tag) != "connector":
                        continue
                    connections.append(
                        self._build_connector_record(
                            channel_id=channel_id,
                            channel_name=cname,
                            channel_enabled=ch_enabled,
                            state=state,
                            role="destination",
                            connector=dest,
                            safe_config_map=cfg,
                            id_to_name=id_to_name,
                            name_to_id=name_to_id,
                        )
                    )

            # Collect JS routing across ALL scripts in this channel
            scripts: list[str] = []
            for elem in channel.iter():
                if _local(elem.tag) in {
                    "script",
                    "code",
                    "deployScript",
                    "undeployScript",
                    "preprocessorScript",
                    "preprocessingScript",
                    "postprocessorScript",
                    "postprocessingScript",
                } and elem.text:
                    scripts.append(elem.text)
            for route in extract_js_routes(
                scripts,
                safe_config_map=cfg,
                name_to_id=name_to_id,
            ):
                route_entry = {
                    "channel_id": channel_id,
                    "channel_name": cname,
                    "state": state,
                    **route,
                }
                tid = route_entry.get("target_channel_id")
                if tid and not route_entry.get("target_channel_name") and tid in id_to_name:
                    route_entry["target_channel_name"] = id_to_name[tid]
                js_routes_all.append(route_entry)

        # Summary counts by category and scheme
        by_category: dict[str, int] = {}
        by_scheme: dict[str, int] = {}
        for rec in connections:
            cat = str(rec["category"])
            sch = str(rec["scheme"])
            by_category[cat] = by_category.get(cat, 0) + 1
            by_scheme[sch] = by_scheme.get(sch, 0) + 1

        return {
            "channel_count": len(parsed_channels),
            "connection_count": len(connections),
            "by_category": dict(sorted(by_category.items())),
            "by_scheme": dict(sorted(by_scheme.items())),
            "connections": connections,
            "js_routes": js_routes_all,
        }

    def _build_connector_record(
        self,
        *,
        channel_id: str,
        channel_name: str,
        channel_enabled: bool,
        state: str,
        role: str,
        connector: etree._Element,
        safe_config_map: dict[str, dict[str, Any]],
        id_to_name: dict[str, str],
        name_to_id: dict[str, str],
    ) -> dict[str, Any]:
        transport_name = _text(_find_child(connector, "transportName")).strip() or "Unknown"
        conn_name = _text(_find_child(connector, "name")).strip() or (
            "Source" if role == "source" else "Destination"
        )
        conn_enabled = _text(_find_child(connector, "enabled")).strip().lower() != "false"
        props = _find_child(connector, "properties")

        category, scheme = _classify_transport(transport_name, props)
        raw_ep, resolved_ep, cfg_vars = _extract_connector_endpoint(
            category,
            transport_name,
            role,
            props,
            safe_config_map=safe_config_map,
            id_to_name=id_to_name,
            name_to_id=name_to_id,
        )

        # If a resolved HTTP/WS URL turned out to be https:// via ConfigMap, upgrade scheme
        if category in {"http", "ws"}:
            eff_url = str(resolved_ep.get("url") or resolved_ep.get("wsdl_url") or "").lower()
            if eff_url.startswith("https://"):
                scheme = "HTTPS"

        record: dict[str, Any] = {
            "channel_id": channel_id,
            "channel_name": channel_name,
            "channel_enabled": channel_enabled,
            "state": state,
            "role": role,
            "connector_name": conn_name,
            "connector_enabled": conn_enabled,
            "transport_name": transport_name,
            "category": category,
            "scheme": scheme,
            "endpoint": raw_ep,
            "uses_config_map": bool(cfg_vars),
        }
        if cfg_vars:
            record["resolved_endpoint"] = resolved_ep
            record["config_map_vars"] = cfg_vars
        elif resolved_ep != raw_ep:
            record["resolved_endpoint"] = resolved_ep
        return record


def filter_connections(
    connections: list[dict[str, Any]],
    *,
    role: str | None = None,
    category: str | None = None,
    scheme: str | None = None,
    transport: str | None = None,
    state: str | None = None,
    enabled_only: bool = False,
    uses_config_map: bool | None = None,
    query: str | None = None,
) -> list[dict[str, Any]]:
    """Apply rich multi-criteria filters to normalized connector records."""
    roles = {r.strip().lower() for r in role.split(",") if r.strip()} if role else None
    cats = {c.strip().lower() for c in category.split(",") if c.strip()} if category else None
    schemes = {s.strip().upper() for s in scheme.split(",") if s.strip()} if scheme else None
    states = {s.strip().upper() for s in state.split(",") if s.strip()} if state else None
    tx_sub = transport.strip().lower() if transport else None
    q_sub = query.strip().lower() if query else None

    out: list[dict[str, Any]] = []
    for rec in connections:
        if roles and str(rec.get("role", "")).lower() not in roles:
            continue
        if cats and str(rec.get("category", "")).lower() not in cats:
            continue
        if schemes and str(rec.get("scheme", "")).upper() not in schemes:
            continue
        if states and str(rec.get("state", "")).upper() not in states:
            continue
        if enabled_only and not (rec.get("channel_enabled") and rec.get("connector_enabled")):
            continue
        if tx_sub and tx_sub not in str(rec.get("transport_name", "")).lower():
            continue
        if uses_config_map is not None and bool(rec.get("uses_config_map")) != uses_config_map:
            continue
        if q_sub:
            haystack = " ".join(
                [
                    str(rec.get("channel_name", "")),
                    str(rec.get("channel_id", "")),
                    str(rec.get("connector_name", "")),
                    str(rec.get("transport_name", "")),
                    str(rec.get("scheme", "")),
                    str(rec.get("endpoint", "")),
                    str(rec.get("resolved_endpoint", "")),
                    str(rec.get("config_map_vars", "")),
                ]
            ).lower()
            if q_sub not in haystack:
                continue
        out.append(rec)
    return out
