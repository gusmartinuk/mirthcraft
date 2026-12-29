"""Comprehensive tests for MirthCraft v0.7.0 (MC-158..MC-162)."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult, TextContent

from mirthcraft.client.mirth_api import MirthApiError, MirthClient
from mirthcraft.config import AppDefaults, EnvironmentProfile, PolicyProfile, Settings
from mirthcraft.core.cert_rotation import (
    apply_certificate_rotation,
    patch_channel_certificate_alias,
    plan_certificate_rotation,
)
from mirthcraft.core.control_center import create_control_center_app
from mirthcraft.core.hub_mcp import PINNED_TARGET_VAR, create_hub_mcp_server
from mirthcraft.core.redactor import Redactor
from mirthcraft.core.secrets_scrub import detect_hardcoded_secrets, scrub_sensitive_text
from mirthcraft.core.ssl_audit import audit_certificates, audit_ssl_posture
from mirthcraft.core.workflows import WorkflowStore
from mirthcraft.core.workspace_search import search_workspace
from mirthcraft.tools.discovery import list_channels
from mirthcraft.tools.workspace import pull_channels


def _redactor() -> Redactor:
    return Redactor.from_yaml(Settings().redaction_rules_path())


def _channel_xml(
    channel_id: str,
    name: str,
    *,
    revision: int = 1,
    channel_enabled: bool = True,
    dest_name: str = "Partner HTTPS Sender",
    dest_enabled: bool = True,
    ssl_enabled: bool = True,
    local_alias: str = "partner-live-2025",
    trusted_aliases: list[str] | None = None,
    protocols: list[str] | None = None,
    ciphers: list[str] | None = None,
    trust_all: bool = False,
    allow_expired: bool = False,
    hostname_verify: bool = True,
    dest_password: str = "${PARTNER_PASS}",
    script_body: str = "logger.info('ok');",
) -> str:
    trusted = trusted_aliases if trusted_aliases is not None else ["[Java Truststore]", "ca-root-1"]
    protos = protocols if protocols is not None else ["TLSv1.2", "TLSv1.3"]
    ciph_list = ciphers if ciphers is not None else ["TLS_ECDHE_RSA_WITH_AES_256_GCM_SHA384"]
    trusted_xml = "".join(f"<string>{a}</string>" for a in trusted)
    proto_xml = "".join(f"<string>{p}</string>" for p in protos)
    ciph_xml = "".join(f"<string>{c}</string>" for c in ciph_list)
    trust_all_s = "true" if trust_all else "false"
    allow_exp_s = "true" if allow_expired else "false"
    host_ver_s = "true" if hostname_verify else "false"
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<channel version="4.5.2">
  <id>{channel_id}</id>
  <name>{name}</name>
  <description>Test SSL channel</description>
  <revision>{revision}</revision>
  <sourceConnector version="4.5.2">
    <metaDataId>0</metaDataId>
    <name>sourceConnector</name>
    <properties class="com.mirth.connect.connectors.tcp.TcpReceiverProperties" version="4.5.2">
      <listenerConnectorProperties version="4.5.2">
        <host>0.0.0.0</host>
        <port>6661</port>
      </listenerConnectorProperties>
    </properties>
    <transformer version="4.5.2">
      <steps>
        <com.mirth.connect.plugins.javascriptstep.JavaScriptStep version="4.5.2">
          <name>Main</name>
          <sequenceNumber>0</sequenceNumber>
          <enabled>true</enabled>
          <script>{script_body}</script>
        </com.mirth.connect.plugins.javascriptstep.JavaScriptStep>
      </steps>
      <inboundDataType>HL7V2</inboundDataType>
      <outboundDataType>HL7V2</outboundDataType>
    </transformer>
    <filter version="4.5.2"><rules/></filter>
    <transportName>TCP Listener</transportName>
    <mode>SOURCE</mode>
    <enabled>true</enabled>
  </sourceConnector>
  <destinationConnectors>
    <connector version="4.5.2">
      <metaDataId>1</metaDataId>
      <name>{dest_name}</name>
      <properties class="com.mirth.connect.connectors.http.HttpDispatcherProperties"
          version="4.5.2">
        <host>https://partner.example.invalid/ingest</host>
        <password>{dest_password}</password>
        <pluginProperties>
          <com.mirth.connect.plugins.ssl.model.SSLConnectorPluginProperties version="4.5.2">
            <enabled>{"true" if ssl_enabled else "false"}</enabled>
            <sslProperties>
              <keyStore>Default System Keystore</keyStore>
              <localCertificateAlias>{local_alias}</localCertificateAlias>
              <privateKeyPass>super-secret-keypass</privateKeyPass>
              <enabledProtocols>{proto_xml}</enabledProtocols>
              <enabledCiphers>{ciph_xml}</enabledCiphers>
              <trustedCertificates>{trusted_xml}</trustedCertificates>
              <trustAllCertificates>{trust_all_s}</trustAllCertificates>
              <allowExpiredCertificates>{allow_exp_s}</allowExpiredCertificates>
              <hostnameVerificationEnabled>{host_ver_s}</hostnameVerificationEnabled>
            </sslProperties>
          </com.mirth.connect.plugins.ssl.model.SSLConnectorPluginProperties>
        </pluginProperties>
      </properties>
      <transformer version="4.5.2"><steps/></transformer>
      <filter version="4.5.2"><rules/></filter>
      <transportName>HTTP Sender</transportName>
      <mode>DESTINATION</mode>
      <enabled>{"true" if dest_enabled else "false"}</enabled>
    </connector>
  </destinationConnectors>
  <exportData>
    <metadata>
      <enabled>{"true" if channel_enabled else "false"}</enabled>
    </metadata>
  </exportData>
</channel>
"""


class _FakeMirthClient:
    def __init__(
        self,
        channels: dict[str, tuple[str, int, str, str]],
        *,
        policy: PolicyProfile = PolicyProfile.DEV,
        key: str = "dev",
        fail_xml_ids: set[str] | None = None,
        ssl_api_response: dict[str, Any] | None = None,
        config_map: dict[str, Any] | None = None,
    ) -> None:
        # channels[id] = (name, revision, state, xml)
        self.channels = dict(channels)
        self.profile = EnvironmentProfile(
            key=key,
            display_name=key,
            base_url=f"https://{key}.example.test",
            policy=policy,
        )
        self.fail_xml_ids = fail_xml_ids or set()
        self.xml_fetches: list[str] = []
        self.updates: list[tuple[str, bytes, bool]] = []
        self._ssl_api_response = ssl_api_response or {
            "available": False,
            "source_paths": [],
            "certificates": [],
            "detail": "SSL Manager REST endpoint unavailable (HTTP 404).",
        }
        self._config_map = config_map or {}

    async def list_channel_summaries(self) -> list[dict[str, str]]:
        return [{"id": cid, "name": meta[0]} for cid, meta in self.channels.items()]

    async def get_channel_statuses(self) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for cid, (_name, rev, state, _xml) in self.channels.items():
            if state == "UNDEPLOYED":
                continue
            rows.append({"channelId": cid, "revision": rev, "state": state})
        return rows

    async def get_channel_xml(self, channel_id: str) -> str:
        self.xml_fetches.append(channel_id)
        if channel_id in self.fail_xml_ids:
            raise MirthApiError(
                "GET failed",
                status_code=500,
                method="GET",
                path=f"/api/channels/{channel_id}",
            )
        return self.channels[channel_id][3]

    async def update_channel(
        self, channel_id: str, xml: bytes | str, *, override: bool = False
    ) -> bool:
        if self.profile.policy != PolicyProfile.DEV:
            raise PermissionError("DEV only")
        raw = xml.encode("utf-8") if isinstance(xml, str) else xml
        self.updates.append((channel_id, raw, override))
        name, rev, state, _old = self.channels[channel_id]
        bumped = raw.decode("utf-8").replace(
            f"<revision>{rev}</revision>", f"<revision>{rev + 1}</revision>"
        )
        self.channels[channel_id] = (name, rev + 1, state, bumped)
        return True

    async def get_ssl_certificates(self) -> dict[str, Any]:
        return self._ssl_api_response

    async def get_configuration_map(self) -> dict[str, Any]:
        return self._config_map


@pytest.mark.asyncio
async def test_incremental_pull_compact_and_error_isolation(tmp_path: Path) -> None:
    channels = {
        f"ch-{i:02d}": (
            f"Relay_{i:02d}",
            1,
            "STARTED",
            _channel_xml(f"ch-{i:02d}", f"Relay_{i:02d}", revision=1),
        )
        for i in range(25)
    }
    client = _FakeMirthClient(channels, fail_xml_ids={"ch-24"})

    first = await pull_channels(client, tmp_path, incremental=True)  # type: ignore[arg-type]
    assert first["total_channels"] == 25
    assert first["pulled"] == 24
    assert first["failed"] == 1
    assert "channels" not in first  # compact default for >20 channels
    assert first["channels_omitted"] == 24
    assert (tmp_path / "manifest.json").is_file()
    assert len(client.xml_fetches) == 25

    # Fix failing channel and bump only ch-01 to rev 2
    client.fail_xml_ids.clear()
    client.xml_fetches.clear()
    client.channels["ch-01"] = (
        "Relay_01",
        2,
        "STARTED",
        _channel_xml("ch-01", "Relay_01", revision=2, local_alias="new-alias"),
    )

    second = await pull_channels(client, tmp_path, incremental=True)  # type: ignore[arg-type]
    assert second["unchanged"] == 23
    assert second["updated"] == 1
    assert second["pulled"] == 1
    assert second["failed"] == 0
    assert set(client.xml_fetches) == {"ch-01", "ch-24"}

    full = await pull_channels(client, tmp_path, incremental=True, verbose=True)  # type: ignore[arg-type]
    assert len(full["channels"]) == 25


@pytest.mark.asyncio
async def test_list_channels_filtering_and_pagination() -> None:
    client = _FakeMirthClient(
        {
            "c1": ("ADT_Live", 3, "STARTED", ""),
            "c2": ("ADT_Test", 2, "STOPPED", ""),
            "c3": ("ORU_Archive", 1, "UNDEPLOYED", ""),
        }
    )
    started = await list_channels(client, state="started")  # type: ignore[arg-type]
    assert [r["id"] for r in started] == ["c1"]

    undep = await list_channels(client, state="UNDEPLOYED")  # type: ignore[arg-type]
    assert [r["id"] for r in undep] == ["c3"]

    adt_page = await list_channels(client, name_contains="adt", limit=1, offset=1)  # type: ignore[arg-type]
    assert [r["id"] for r in adt_page] == ["c2"]

    with pytest.raises(ValueError, match="offset"):
        await list_channels(client, offset=-1)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="limit"):
        await list_channels(client, limit=0)  # type: ignore[arg-type]


def test_secret_scrubber_and_hardcoded_detector() -> None:
    redactor = _redactor()
    sample = (
        "-----BEGIN RSA PRIVATE KEY-----\n"
        "MIIEowIBAAKCAQEAsecretdata\n"
        "-----END RSA PRIVATE KEY-----\n"
        "<password>PlainSecret123</password>\n"
        "<privateKeyPass>${KEY_PASS_REF}</privateKeyPass>\n"
        "<host>https://svc:topsecret@api.example.test/fhir</host>\n"
        "Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9\n"
        'var apiKey = "sk_live_verysecretvalue";\n'
    )
    scrubbed = scrub_sensitive_text(sample, redactor=redactor)
    assert "secretdata" not in scrubbed
    assert "[REDACTED_PRIVATE_KEY]" in scrubbed
    assert "PlainSecret123" not in scrubbed
    assert "<password>[REDACTED]</password>" in scrubbed
    assert "${KEY_PASS_REF}" in scrubbed
    assert "topsecret" not in scrubbed
    assert "eyJhbGciOi" not in scrubbed
    assert "sk_live_verysecretvalue" not in scrubbed

    findings = detect_hardcoded_secrets(sample, location="test.xml", is_xml=True)
    kinds = {f["kind"] for f in findings}
    expected_kinds = {
        "pem_private_key",
        "xml_secret_tag",
        "inline_credential",
        "authorization_header",
        "js_secret_literal",
    }
    assert expected_kinds <= kinds
    serialized = json.dumps(findings)
    assert "PlainSecret123" not in serialized
    assert "topsecret" not in serialized
    assert "sk_live_verysecretvalue" not in serialized
    assert "eyJhbGciOi" not in serialized


@pytest.mark.asyncio
async def test_search_workspace_scopes_regex_enabled_and_redaction(tmp_path: Path) -> None:
    redactor = _redactor()
    client = _FakeMirthClient(
        {
            "c-live": (
                "hl7_relay_live",
                1,
                "STARTED",
                _channel_xml(
                    "c-live",
                    "hl7_relay_live",
                    local_alias="partner-live-2025",
                    protocols=["TLSv1.1", "TLSv1.2"],
                    dest_password="XmlLeakPassword99",
                    script_body='var token = "js-secret-token-888"; // TLSv1.1 note',
                ),
            ),
            "c-stop": (
                "hl7_relay_stopped",
                1,
                "STOPPED",
                _channel_xml(
                    "c-stop",
                    "hl7_relay_stopped",
                    dest_enabled=False,
                    local_alias="partner-dormant-2025",
                    protocols=["TLSv1.1"],
                ),
            ),
        },
        config_map={
            "map": {
                "entry": [
                    {"string": ["PARTNER_HOST", "partner.internal.invalid"]},
                    {"string": ["PARTNER_PASS", "SuperCfgSecret"]},
                ]
            }
        },
    )

    ssl_hits = await search_workspace(
        tmp_path,
        redactor,
        r"TLSv1\.[01]",
        client=client,  # type: ignore[arg-type]
        regex=True,
        scopes="ssl",
        state="STARTED",
        enabled_only=True,
    )
    assert ssl_hits["total_matches"] == 1
    assert ssl_hits["matches"][0]["channel_id"] == "c-live"
    assert ssl_hits["matches"][0]["connector_enabled"] is True

    # Secret XML password value must NOT be searchable (no secret oracle)
    pw_oracle_hits = await search_workspace(
        tmp_path,
        redactor,
        "XmlLeakPassword99",
        client=client,  # type: ignore[arg-type]
        scopes=["connectors"],
        auto_sync=False,
    )
    assert pw_oracle_hits["total_matches"] == 0

    # Searching the tag finds the redacted snippet without leaking the secret
    pw_tag_hits = await search_workspace(
        tmp_path,
        redactor,
        "<password>",
        client=client,  # type: ignore[arg-type]
        scopes=["connectors"],
        state="STARTED",
        enabled_only=True,
        auto_sync=False,
    )
    assert pw_tag_hits["total_matches"] == 1
    assert "XmlLeakPassword99" not in pw_tag_hits["matches"][0]["snippet"]
    assert "[REDACTED]" in pw_tag_hits["matches"][0]["snippet"]

    # Masked configMap secret value must NOT be searchable or leaked
    cfg_secret_hits = await search_workspace(
        tmp_path,
        redactor,
        "SuperCfgSecret",
        client=client,  # type: ignore[arg-type]
        scopes=["config_map"],
        auto_sync=False,
    )
    assert cfg_secret_hits["total_matches"] == 0

    cfg_key_hits = await search_workspace(
        tmp_path,
        redactor,
        "PARTNER_HOST",
        client=client,  # type: ignore[arg-type]
        scopes=["config_map"],
        auto_sync=False,
    )
    assert cfg_key_hits["total_matches"] == 1
    assert "partner.internal.invalid" in cfg_key_hits["matches"][0]["snippet"]

    cfg_val_hits = await search_workspace(
        tmp_path,
        redactor,
        "partner.internal.invalid",
        client=client,  # type: ignore[arg-type]
        scopes=["config_map"],
        auto_sync=False,
    )
    assert cfg_val_hits["total_matches"] == 1
    assert "PARTNER_HOST" in cfg_val_hits["matches"][0]["snippet"]

    with pytest.raises(ValueError, match="Unknown search scope"):
        await search_workspace(tmp_path, redactor, "x", scopes=["bogus"])


@pytest.mark.asyncio
async def test_audit_certificates_and_ssl_posture(tmp_path: Path) -> None:
    redactor = _redactor()
    exp_soon = (datetime.now(UTC) + timedelta(days=10)).isoformat().replace("+00:00", "Z")
    exp_past = (datetime.now(UTC) - timedelta(days=5)).isoformat().replace("+00:00", "Z")
    client = _FakeMirthClient(
        {
            "c-live": (
                "Relay Live",
                1,
                "STARTED",
                _channel_xml(
                    "c-live",
                    "Relay Live",
                    local_alias="live-cert",
                    trusted_aliases=["[Java Truststore]", "partner-ca"],
                    protocols=["SSLv2Hello", "TLSv1", "TLSv1.2"],
                    ciphers=["TLS_RSA_WITH_3DES_EDE_CBC_SHA"],
                    trust_all=True,
                    allow_expired=True,
                    hostname_verify=False,
                    dest_password="HardcodedXmlValue!",
                ),
            ),
            "c-dorm": (
                "Relay Dormant",
                1,
                "STOPPED",
                _channel_xml(
                    "c-dorm",
                    "Relay Dormant",
                    dest_enabled=False,
                    local_alias="dormant-cert",
                    trusted_aliases=["[Java Truststore]"],
                ),
            ),
        },
        ssl_api_response={
            "available": True,
            "source_paths": ["/api/extensions/ssl/certificates"],
            "certificates": [
                {"alias": "live-cert", "store": "local", "not_after": exp_soon},
                {"alias": "orphan-cert", "store": "local", "not_after": exp_past},
            ],
            "detail": None,
        },
    )

    matrix = await audit_certificates(
        client,  # type: ignore[arg-type]
        tmp_path,
        known_aliases=["manual-orphan"],
    )
    by_alias = {row["alias"]: row for row in matrix["certificates"]}
    assert by_alias["live-cert"]["blast_radius"] == "CRITICAL"
    assert by_alias["live-cert"]["usage_roles"] == ["local_certificate"]
    assert by_alias["partner-ca"]["usage_roles"] == ["trusted_certificate"]
    assert by_alias["dormant-cert"]["blast_radius"] == "DORMANT"
    assert by_alias["orphan-cert"]["blast_radius"] == "ORPHAN"
    assert by_alias["manual-orphan"]["blast_radius"] == "ORPHAN"
    assert "[Java Truststore]" not in by_alias

    expiring_only = await audit_certificates(
        client,  # type: ignore[arg-type]
        tmp_path,
        expiring_within_days=30,
        auto_sync=False,
    )
    assert {r["alias"] for r in expiring_only["certificates"]} == {"live-cert", "orphan-cert"}

    posture = await audit_ssl_posture(
        client,  # type: ignore[arg-type]
        tmp_path,
        redactor,
        expiring_within_days=30,
        auto_sync=False,
    )
    rules = {f["rule"] for f in posture["findings"]}
    assert {
        "EXPIRED_CERTIFICATE",
        "EXPIRING_CERTIFICATE",
        "WEAK_TLS_PROTOCOL",
        "TRUST_ALL_CERTIFICATES",
        "ALLOW_EXPIRED_CERTIFICATES",
        "HOSTNAME_VERIFICATION_DISABLED",
        "WEAK_TLS_CIPHER",
        "HARDCODED_SECRET",
    } <= rules
    assert "HardcodedXmlValue!" not in json.dumps(posture)


@respx.mock
@pytest.mark.asyncio
async def test_mirth_client_get_ssl_certificates_404_fallback() -> None:
    profile = EnvironmentProfile(
        key="dev",
        display_name="dev",
        base_url="https://mirth.test",
        policy=PolicyProfile.DEV,
    )
    respx.post("https://mirth.test/api/users/_login").mock(return_value=httpx.Response(200))
    respx.post("https://mirth.test/api/users/_logout").mock(return_value=httpx.Response(204))
    respx.get("https://mirth.test/api/extensions/ssl/certificates").mock(
        return_value=httpx.Response(404)
    )
    respx.get("https://mirth.test/api/extensions/ssl/keyStore").mock(
        return_value=httpx.Response(404)
    )
    respx.get("https://mirth.test/api/extensions/ssl/trustStore").mock(
        return_value=httpx.Response(404)
    )
    async with MirthClient(profile, AppDefaults(), password="pw") as client:
        info = await client.get_ssl_certificates()
    assert info["available"] is False
    assert info["certificates"] == []


@pytest.mark.asyncio
async def test_cert_rotation_plan_apply_dedup_rollback_and_prod_refusal(tmp_path: Path) -> None:
    redactor = _redactor()
    # Dedup test when new_alias is already in trustedCertificates
    raw_xml = _channel_xml(
        "c-dedup",
        "Dedup",
        local_alias="old-2025",
        trusted_aliases=["[Java Truststore]", "old-2025", "new-2026"],
    )
    patched, changes = patch_channel_certificate_alias(
        raw_xml, old_alias="old-2025", new_alias="new-2026", usage_type="both"
    )
    assert len(changes) == 2
    assert patched.decode("utf-8").count("<string>new-2026</string>") == 1
    assert "<string>old-2025</string>" not in patched.decode("utf-8")
    assert "<localCertificateAlias>new-2026</localCertificateAlias>" in patched.decode("utf-8")

    # Full plan -> dry-run -> apply -> rollback cycle on DEV
    dev_client = _FakeMirthClient(
        {
            "c1": (
                "Relay One",
                5,
                "STARTED",
                _channel_xml("c1", "Relay One", revision=5, local_alias="old-2025"),
            )
        },
        policy=PolicyProfile.DEV,
    )
    plan = await plan_certificate_rotation(
        dev_client,  # type: ignore[arg-type]
        tmp_path,
        redactor,
        old_alias="old-2025",
        new_alias="new-2026",
    )
    assert plan["channels_affected"] == 1
    assert plan["critical_connectors"] == 1
    assert "super-secret-keypass" not in plan["changes"][0]["xml_diff"]

    dry = await apply_certificate_rotation(
        dev_client,  # type: ignore[arg-type]
        tmp_path,
        redactor,
        old_alias="old-2025",
        new_alias="new-2026",
        dry_run=True,
    )
    assert dry["action"] == "dry_run"
    assert dev_client.updates == []

    applied = await apply_certificate_rotation(
        dev_client,  # type: ignore[arg-type]
        tmp_path,
        redactor,
        old_alias="old-2025",
        new_alias="new-2026",
        dry_run=False,
    )
    assert applied["ok"] is True
    assert applied["action"] == "applied"
    assert applied["channels_updated"] == 1
    batch_id = applied["batch_id"]
    assert "new-2026" in dev_client.channels["c1"][3]
    assert dev_client.channels["c1"][1] == 6
    assert (tmp_path / ".history" / "rotations" / f"{batch_id}.json").is_file()

    rolled = await apply_certificate_rotation(
        dev_client,  # type: ignore[arg-type]
        tmp_path,
        redactor,
        rollback_batch_id=batch_id,
        dry_run=False,
    )
    assert rolled["ok"] is True
    assert rolled["action"] == "rolled_back"
    assert "old-2025" in dev_client.channels["c1"][3]

    # PROD client must refuse apply_certificate_rotation
    prod_client = _FakeMirthClient(
        {
            "c1": (
                "Relay One",
                5,
                "STARTED",
                _channel_xml("c1", "Relay One", revision=5, local_alias="old-2025"),
            )
        },
        policy=PolicyProfile.PROD,
        key="prod",
    )
    with pytest.raises(PermissionError, match="DEV policy"):
        await apply_certificate_rotation(
            prod_client,  # type: ignore[arg-type]
            tmp_path,
            redactor,
            old_alias="old-2025",
            new_alias="new-2026",
            dry_run=False,
        )


@respx.mock
@pytest.mark.asyncio
async def test_hub_mcp_multi_target_sweep_and_pin_isolation(tmp_path: Path) -> None:
    _app, state = create_control_center_app(home_dir=tmp_path)
    state.session.setup_and_unlock("master-pass-12345")
    state.session.upsert_profile(
        key="dev-a",
        display_name="DEV A",
        base_url="https://dev-a.test",
        username="svc",
        password="pw",
        policy=PolicyProfile.DEV,
    )
    state.session.upsert_profile(
        key="prod-b",
        display_name="PROD B",
        base_url="https://prod-b.test",
        username="svc",
        password="pw",
        policy=PolicyProfile.PROD,
    )

    for host, cid, alias in (
        ("dev-a.test", "ch-a", "cert-dev"),
        ("prod-b.test", "ch-b", "cert-prod"),
    ):
        xml = _channel_xml(cid, f"Channel {cid}", local_alias=alias)
        respx.post(f"https://{host}/api/users/_login").mock(return_value=httpx.Response(200))
        respx.post(f"https://{host}/api/users/_logout").mock(return_value=httpx.Response(204))
        respx.get(f"https://{host}/api/channels/idsAndNames").mock(
            return_value=httpx.Response(200, json={cid: f"Channel {cid}"})
        )
        respx.get(f"https://{host}/api/channels/statuses").mock(
            return_value=httpx.Response(
                200, json=[{"channelId": cid, "revision": 1, "state": "STARTED"}]
            )
        )
        respx.get(f"https://{host}/api/channels/{cid}").mock(
            return_value=httpx.Response(200, text=xml)
        )
        respx.get(f"https://{host}/api/extensions/ssl/certificates").mock(
            return_value=httpx.Response(404)
        )
        respx.get(f"https://{host}/api/extensions/ssl/keyStore").mock(
            return_value=httpx.Response(404)
        )
        respx.get(f"https://{host}/api/extensions/ssl/trustStore").mock(
            return_value=httpx.Response(404)
        )

    mcp = create_hub_mcp_server(state.hub)
    res = await mcp.call_tool("audit_certificates", {"targets": ["*"]})
    assert isinstance(res, CallToolResult)
    first_block = res.content[0]
    assert isinstance(first_block, TextContent)
    payload = json.loads(first_block.text)
    assert payload["ok"] is True
    assert payload["multi_target"] is True
    assert set(payload["targets_succeeded"]) == {"dev-a", "prod-b"}
    assert "cert-dev" in {c["alias"] for c in payload["by_target"]["dev-a"]["certificates"]}
    assert "cert-prod" in {c["alias"] for c in payload["by_target"]["prod-b"]["certificates"]}

    # Pinned endpoint refuses cross-target multi-target sweep
    tok = PINNED_TARGET_VAR.set("prod-b")
    try:
        with pytest.raises(ToolError, match="pinned"):
            await mcp.call_tool("audit_certificates", {"targets": ["dev-a", "prod-b"]})
        prod_tools = {t.name for t in await mcp.list_tools()}
        assert "apply_certificate_rotation" not in prod_tools
        assert "plan_certificate_rotation" in prod_tools
    finally:
        PINNED_TARGET_VAR.reset(tok)
        await state.hub.close_all_clients()


def test_workflow_menu_includes_21_builtin_workflows_v070(tmp_path: Path) -> None:
    store = WorkflowStore(tmp_path)
    codes = {w.code for w in store.list_all()}
    assert len(codes) == 21
    assert {"1G", "4F", "4G"}.issubset(codes)
