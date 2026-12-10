"""Tests for MC-148: Mirth/OIE connection map, safe ConfigMap resolution, and JS routing."""

from __future__ import annotations

from pathlib import Path

import httpx
import respx

from mirthcraft.client.mirth_api import MirthClient
from mirthcraft.config import EnvironmentProfile, PolicyProfile
from mirthcraft.core.connections import (
    ConnectionMapBuilder,
    filter_connections,
    resolve_safe_config_map,
    sanitize_endpoint_value,
)
from mirthcraft.core.redactor import Redactor
from mirthcraft.core.topology import TopologyBuilder
from mirthcraft.tools.discovery import get_connection_map

RULES_PATH = (
    Path(__file__).resolve().parents[1] / "src" / "mirthcraft" / "data" / "redaction_rules.yaml"
)


def _sample_channel_xml_all_connectors() -> dict[str, str]:
    ch1 = """<?xml version="1.0" encoding="UTF-8"?>
<channel version="4.5.2">
  <id>ch-adt-001</id>
  <name>ADT Inbound Hub</name>
  <exportData><metadata><enabled>true</enabled></metadata></exportData>
  <sourceConnector>
    <name>sourceConnector</name>
    <transportName>TCP Listener</transportName>
    <enabled>true</enabled>
    <properties class="com.mirth.connect.connectors.tcp.TcpReceiverProperties">
      <listenerConnectorProperties>
        <host>0.0.0.0</host>
        <port>${adt.mllp.port}</port>
      </listenerConnectorProperties>
      <transmissionModeProperties>
        <pluginPointName>MLLP</pluginPointName>
      </transmissionModeProperties>
      <serverMode>true</serverMode>
    </properties>
    <transformer><elements/></transformer>
  </sourceConnector>
  <destinationConnectors>
    <connector>
      <name>SFTP Archive Writer</name>
      <transportName>File Writer</transportName>
      <enabled>true</enabled>
      <properties class="com.mirth.connect.connectors.file.FileDispatcherProperties">
        <scheme>SFTP</scheme>
        <host>${sftp.archive.host}/outbound/adt</host>
        <outputPattern>adt_${UUID}.hl7</outputPattern>
        <username>${sftp.username}</username>
        <password>${sftp.password}</password>
      </properties>
    </connector>
    <connector>
      <name>FTPS Partner Drop</name>
      <transportName>File Writer</transportName>
      <enabled>false</enabled>
      <properties class="com.mirth.connect.connectors.file.FileDispatcherProperties">
        <scheme>FTP</scheme>
        <secure>true</secure>
        <passive>true</passive>
        <host>ftp.partner.test/incoming</host>
      </properties>
    </connector>
    <connector>
      <name>SMB Share Writer</name>
      <transportName>File Writer</transportName>
      <enabled>true</enabled>
      <properties class="com.mirth.connect.connectors.file.FileDispatcherProperties">
        <scheme>SMB</scheme>
        <host>//fileserver.test/clinical-share/out</host>
        <schemeProperties class="com.mirth.connect.connectors.file.SmbSchemeProperties">
          <smbMinVersion>SMB202</smbMinVersion>
          <smbMaxVersion>SMB311</smbMaxVersion>
        </schemeProperties>
      </properties>
    </connector>
    <connector>
      <name>MSSQL Audit Writer</name>
      <transportName>Database Writer</transportName>
      <enabled>true</enabled>
      <properties class="com.mirth.connect.connectors.jdbc.DatabaseDispatcherProperties">
        <driver>com.microsoft.sqlserver.jdbc.SQLServerDriver</driver>
        <url>jdbc:sqlserver://sql01.test:1433;databaseName=MirthAudit;user=sa;password=TopSecret!</url>
        <username>sa</username>
        <password>TopSecret!</password>
      </properties>
    </connector>
    <connector>
      <name>Route To Downstream</name>
      <transportName>Channel Writer</transportName>
      <enabled>true</enabled>
      <properties class="com.mirth.connect.connectors.vm.VmDispatcherProperties">
        <channelId>${downstream.channel.id}</channelId>
      </properties>
    </connector>
    <connector>
      <name>JS Dynamic Router</name>
      <transportName>JavaScript Writer</transportName>
      <enabled>true</enabled>
      <properties class="com.mirth.connect.connectors.js.JavaScriptDispatcherProperties">
        <script>
          var targetId = $cfg('downstream.channel.id');
          router.routeMessageByChannelId(targetId, connectorMessage.getRawData());
          router.routeMessage('HTTP Downstream API', 'ping');
          router.routeMessageByChannelId(configurationMap.get('missing.route.key'), 'x');
        </script>
      </properties>
    </connector>
  </destinationConnectors>
</channel>
"""

    ch2 = """<?xml version="1.0" encoding="UTF-8"?>
<channel version="4.5.2">
  <id>ch-http-002</id>
  <name>HTTP Downstream API</name>
  <exportData><metadata><enabled>true</enabled></metadata></exportData>
  <sourceConnector>
    <name>sourceConnector</name>
    <transportName>HTTP Listener</transportName>
    <enabled>true</enabled>
    <properties class="com.mirth.connect.connectors.http.HttpReceiverProperties">
      <listenerConnectorProperties>
        <host>0.0.0.0</host>
        <port>8091</port>
      </listenerConnectorProperties>
      <contextPath>/fhir/inbound</contextPath>
    </properties>
  </sourceConnector>
  <destinationConnectors>
    <connector>
      <name>HTTPS FHIR Sender</name>
      <transportName>HTTP Sender</transportName>
      <enabled>true</enabled>
      <properties class="com.mirth.connect.connectors.http.HttpDispatcherProperties">
        <host>https://apiuser:SuperSecret@fhir.partner.test/r4/Patient</host>
        <method>POST</method>
        <useProxyServer>true</useProxyServer>
        <proxyAddress>proxy.internal.test</proxyAddress>
        <proxyPort>3128</proxyPort>
      </properties>
    </connector>
    <connector>
      <name>SMTP Alert</name>
      <transportName>SMTP Sender</transportName>
      <enabled>true</enabled>
      <properties class="com.mirth.connect.connectors.smtp.SmtpDispatcherProperties">
        <smtpHost>smtp.internal.test</smtpHost>
        <smtpPort>587</smtpPort>
        <encryption>TLS</encryption>
        <from>mirth@internal.test</from>
        <to>ops@internal.test</to>
      </properties>
    </connector>
    <connector>
      <name>JMS Queue Out</name>
      <transportName>JMS Sender</transportName>
      <enabled>true</enabled>
      <properties class="com.mirth.connect.connectors.jms.JmsDispatcherProperties">
        <useJndi>true</useJndi>
        <jndiProviderUrl>tcp://mq.internal.test:61616</jndiProviderUrl>
        <destinationName>queue.adt.events</destinationName>
      </properties>
    </connector>
    <connector>
      <name>SOAP Export</name>
      <transportName>Web Service Sender</transportName>
      <enabled>true</enabled>
      <properties class="com.mirth.connect.connectors.ws.WebServiceDispatcherProperties">
        <wsdlUrl>https://soap.partner.test/service?wsdl</wsdlUrl>
        <operation>SubmitOrder</operation>
      </properties>
    </connector>
    <connector>
      <name>DICOM Archive</name>
      <transportName>DICOM Sender</transportName>
      <enabled>true</enabled>
      <properties class="com.mirth.connect.connectors.dimse.DICOMDispatcherProperties">
        <host>pacs.internal.test</host>
        <port>11112</port>
        <applicationEntity>PACS_AE</applicationEntity>
        <tls>aes</tls>
      </properties>
    </connector>
  </destinationConnectors>
</channel>
"""

    ch3 = """<?xml version="1.0" encoding="UTF-8"?>
<channel version="4.5.2">
  <id>ch-file-003</id>
  <name>Local Disk Reader</name>
  <exportData><metadata><enabled>false</enabled></metadata></exportData>
  <sourceConnector>
    <name>sourceConnector</name>
    <transportName>File Reader</transportName>
    <enabled>true</enabled>
    <properties class="com.mirth.connect.connectors.file.FileReceiverProperties">
      <scheme>FILE</scheme>
      <host>${inbound.disk.dir}</host>
      <moveToDirectory>/data/processed</moveToDirectory>
      <errorMoveToDirectory>/data/errors</errorMoveToDirectory>
      <fileFilter>*.hl7</fileFilter>
    </properties>
  </sourceConnector>
  <destinationConnectors>
    <connector>
      <name>PDF Generator</name>
      <transportName>Document Writer</transportName>
      <enabled>true</enabled>
      <properties class="com.mirth.connect.connectors.doc.DocumentDispatcherProperties">
        <output>FILE</output>
        <host>/data/pdfs</host>
        <documentType>PDF</documentType>
      </properties>
    </connector>
  </destinationConnectors>
</channel>
"""
    return {"ch-adt-001": ch1, "ch-http-002": ch2, "ch-file-003": ch3}


def test_safe_config_map_resolves_non_secrets_and_redacts_credentials() -> None:
    redactor = Redactor.from_yaml(RULES_PATH)
    raw = {
        "adt.mllp.port": {"value": "6661", "comment": "MLLP port"},
        "sftp.archive.host": {"value": "sftp.partner.test"},
        "downstream.channel.id": {"value": "ch-http-002"},
        "inbound.disk.dir": {"value": "/mnt/shares/inbound"},
        "sftp.username": {"value": "svc_sftp"},
        "sftp.password": {"value": "MegaSecretPass!"},
        "api.bearer.token": {"value": "tok_live_999"},
        "webhook.signing": {"value": "whsec_live_12345"},
        "hmac.digest.salt": {"value": "salt_999"},
        "oauth.jwt": {"value": "eyJhbGciOiJIUzI1NiJ9"},
    }
    safe = resolve_safe_config_map(raw, redactor)
    assert safe["adt.mllp.port"] == {"value": "6661", "redacted": False}
    assert safe["downstream.channel.id"] == {"value": "ch-http-002", "redacted": False}
    assert safe["inbound.disk.dir"] == {"value": "/mnt/shares/inbound", "redacted": False}
    assert safe["sftp.username"] == {"value": "[REDACTED]", "redacted": True}
    assert safe["sftp.password"] == {"value": "[REDACTED]", "redacted": True}
    assert safe["api.bearer.token"] == {"value": "[REDACTED]", "redacted": True}
    assert safe["webhook.signing"] == {"value": "[REDACTED]", "redacted": True}
    assert safe["hmac.digest.salt"] == {"value": "[REDACTED]", "redacted": True}
    assert safe["oauth.jwt"] == {"value": "[REDACTED]", "redacted": True}

    assert "TopSecret" not in sanitize_endpoint_value(
        "jdbc:sqlserver://sql01.test:1433;user=sa;password=TopSecret!"
    )
    assert "SuperSecret" not in sanitize_endpoint_value(
        "https://apiuser:SuperSecret@fhir.partner.test/r4"
    )


def test_connection_map_all_categories_and_five_queries() -> None:
    redactor = Redactor.from_yaml(RULES_PATH)
    safe_cfg = resolve_safe_config_map(
        {
            "adt.mllp.port": {"value": "6661"},
            "sftp.archive.host": {"value": "sftp.partner.test"},
            "downstream.channel.id": {"value": "ch-http-002"},
            "inbound.disk.dir": {"value": "/mnt/shares/inbound"},
            "sftp.username": {"value": "svc_sftp"},
            "sftp.password": {"value": "MegaSecretPass!"},
        },
        redactor,
    )
    built = ConnectionMapBuilder().build(
        _sample_channel_xml_all_connectors(),
        statuses_by_id={
            "ch-adt-001": {"channelId": "ch-adt-001", "state": "STARTED"},
            "ch-http-002": {"channelId": "ch-http-002", "state": "STARTED"},
        },
        safe_config_map=safe_cfg,
    )

    assert built["channel_count"] == 3
    conns = built["connections"]
    # Secrets never appear anywhere in serialized output
    blob = str(built)
    assert "TopSecret!" not in blob
    assert "SuperSecret" not in blob
    assert "MegaSecretPass!" not in blob
    assert "svc_sftp" not in blob

    # Query 1: FTP / SFTP / FTPS connections
    ftp_all = filter_connections(conns, category="file", scheme="FTP,SFTP,FTPS")
    assert {c["connector_name"] for c in ftp_all} == {"SFTP Archive Writer", "FTPS Partner Drop"}
    sftp = next(c for c in ftp_all if c["scheme"] == "SFTP")
    assert sftp["uses_config_map"] is True
    assert sftp["resolved_endpoint"]["host_or_path"] == "sftp.partner.test/outbound/adt"

    # Query 2: TCP Listener / HTTP Listener sources (active/inactive)
    listeners = filter_connections(conns, role="source", category="tcp,http")
    assert len(listeners) == 2
    tcp_src = next(c for c in listeners if c["category"] == "tcp")
    assert tcp_src["scheme"] == "MLLP"
    assert tcp_src["resolved_endpoint"]["local_port"] == "6661"
    http_src = next(c for c in listeners if c["category"] == "http")
    assert http_src["endpoint"]["local_port"] == "8091"
    assert http_src["endpoint"]["context_path"] == "/fhir/inbound"

    # Query 3: DB / SQL connections
    dbs = filter_connections(conns, category="database")
    assert len(dbs) == 1
    assert dbs[0]["endpoint"]["db_engine"] == "mssql"
    assert "sql01.test:1433" in dbs[0]["endpoint"]["url"]

    # Query 4: Disk / SMB shares
    disk = filter_connections(conns, category="file", scheme="FILE,SMB")
    assert {c["connector_name"] for c in disk} == {
        "sourceConnector",
        "PDF Generator",
        "SMB Share Writer",
    }
    reader = next(c for c in disk if c["transport_name"] == "File Reader")
    assert reader["resolved_endpoint"]["host_or_path"] == "/mnt/shares/inbound"
    assert reader["state"] == "UNDEPLOYED"
    assert reader["channel_enabled"] is False

    # Query 5: Only FTP/SFTP/FTPS File Writer destinations (enabled only)
    ftp_writers_enabled = filter_connections(
        conns,
        role="destination",
        transport="File Writer",
        scheme="FTP,SFTP,FTPS",
        enabled_only=True,
    )
    assert [c["connector_name"] for c in ftp_writers_enabled] == ["SFTP Archive Writer"]

    # Channel Writer ConfigMap resolution -> resolves UUID + channel name
    vm_writers = filter_connections(conns, category="channel")
    assert len(vm_writers) == 1
    assert vm_writers[0]["resolved_endpoint"]["target_channel_id"] == "ch-http-002"
    assert vm_writers[0]["resolved_endpoint"]["target_channel_name"] == "HTTP Downstream API"

    # JS routes detected (local var + ConfigMap, literal name, and undefined ConfigMap key)
    js_routes = built["js_routes"]
    assert any(
        r["method"] == "routeMessageByChannelId"
        and r["target_channel_id"] == "ch-http-002"
        and r.get("config_map_key") == "downstream.channel.id"
        for r in js_routes
    )
    assert any(
        r["method"] == "routeMessage"
        and r["target_channel_id"] == "ch-http-002"
        and r["target_channel_name"] == "HTTP Downstream API"
        for r in js_routes
    )
    assert any(
        r.get("config_map_key") == "missing.route.key"
        and r.get("defined_in_config_map") is False
        for r in js_routes
    )

    # TopologyBuilder also emits JS router + resolved Channel Writer edges
    topo = TopologyBuilder().build_from_channel_xml(
        _sample_channel_xml_all_connectors(),
        safe_config_map=safe_cfg,
    )
    js_edges = [e for e in topo["edges"] if e["type"] == "js_router"]
    assert len(js_edges) >= 2
    assert any(e["from"] == "ch-adt-001" and e["to"] == "ch-http-002" for e in js_edges)
    cw_edges = [e for e in topo["edges"] if e["type"] == "channel_writer"]
    assert any(
        e["to"] == "ch-http-002" and e.get("config_map_key") == "downstream.channel.id"
        for e in cw_edges
    )


@respx.mock
async def test_live_get_connection_map_survives_single_corrupt_channel() -> None:
    """One channel returning HTTP 500 on XML fetch is recorded in errors without aborting others."""
    respx.post("https://mirth.test/api/users/_login").mock(return_value=httpx.Response(200))
    respx.post("https://mirth.test/api/users/_logout").mock(return_value=httpx.Response(204))
    respx.get("https://mirth.test/api/channels/idsAndNames").mock(
        return_value=httpx.Response(
            200,
            json={"ch-http-002": "HTTP Downstream API", "ch-bad-999": "Corrupt XML Channel"},
        )
    )
    respx.get("https://mirth.test/api/channels/statuses").mock(
        return_value=httpx.Response(
            200,
            json={"list": {"dashboardStatus": [{"channelId": "ch-http-002", "state": "STARTED"}]}},
        )
    )
    respx.get("https://mirth.test/api/server/configurationMap").mock(
        return_value=httpx.Response(200, json={})
    )
    respx.get("https://mirth.test/api/channels/ch-http-002").mock(
        return_value=httpx.Response(200, text=_sample_channel_xml_all_connectors()["ch-http-002"])
    )
    respx.get("https://mirth.test/api/channels/ch-bad-999").mock(
        return_value=httpx.Response(500, text="Invalid UTF-8 middle byte 0x3f")
    )

    profile = EnvironmentProfile(
        key="dev",
        display_name="Dev",
        base_url="https://mirth.test",
        username="mirthcraft_dev",
        verify_ssl=True,
        policy=PolicyProfile.DEV,
    )
    redactor = Redactor.from_yaml(RULES_PATH)
    async with MirthClient(profile, password="dev-password") as client:
        res = await get_connection_map(client, redactor, category="http")
        assert res["channel_count"] == 1
        assert res["matched_connections"] == 2
        assert len(res["errors"]) == 1
        assert res["errors"][0]["channel_id"] == "ch-bad-999"
        assert res["errors"][0]["status_code"] == 500
