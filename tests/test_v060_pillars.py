"""Tests for v0.6.0 pillars: synthetic messages, impact analysis, and Java 17 linter."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from mirthcraft.core.connections import resolve_safe_config_map
from mirthcraft.core.impact import ImpactAnalyzer
from mirthcraft.core.redactor import Redactor, is_valid_nhs_number
from mirthcraft.core.synthetic import (
    generate_valid_test_nhs_number,
    synthesize_test_message,
)
from mirthcraft.core.workflows import WorkflowStore
from mirthcraft.tools.workspace import validate_workspace

STANDARDS = Path(__file__).resolve().parents[1] / "config" / "coding_standards.yaml"
RULES = (
    Path(__file__).resolve().parents[1] / "src" / "mirthcraft" / "data" / "redaction_rules.yaml"
)


def test_synthetic_nhs_number_is_999_range_and_mod11_valid() -> None:
    for seed in (100001, 234567, 555123, 888999):
        nhs = generate_valid_test_nhs_number(seed=seed)
        assert len(nhs) == 10
        assert nhs.startswith("999")
        assert is_valid_nhs_number(nhs) is True


def test_synthesize_from_redacted_hl7_preserves_structure_and_z_segments(tmp_path: Path) -> None:
    redacted_hl7 = (
        "MSH|^~\\&|EHR|FAC|MIRTH|DEST|20250101000000||ADT^A01|OLD_CTRL|P|2.5\r"
        "PID|1||[REDACTED_NHS]^^^NHS^NH||[REDACTED_NAME]||[REDACTED_DOB]|F|||[REDACTED_ADDR]\r"
        "ZPD|1|CUSTOM_CLINIC_CODE|KEEP_ME\r"
    )
    res = synthesize_test_message(
        redacted_message=redacted_hl7,
        workspace=tmp_path,
        save_filename="syn_adt.hl7",
    )
    assert res["ok"] is True
    assert res["format"] == "hl7v2"
    assert is_valid_nhs_number(res["synthetic_nhs_number"]) is True
    payload = res["payload"]
    assert "[REDACTED" not in payload
    assert "ZPD|1|CUSTOM_CLINIC_CODE|KEEP_ME" in payload
    assert "OLD_CTRL" not in payload
    assert res["saved_path"] is not None
    assert Path(res["saved_path"]).is_file()

    # Path traversal refused
    with pytest.raises(ValueError, match="simple filename"):
        synthesize_test_message(
            template_type="hl7_adt_a01",
            workspace=tmp_path,
            save_filename="../escape.hl7",
        )


def test_synthesize_fhir_and_builtin_templates() -> None:
    redacted_fhir = json.dumps(
        {
            "resourceType": "Patient",
            "identifier": [{"value": "[REDACTED_NHS]"}],
            "name": [{"family": "[REDACTED_NAME]"}],
        }
    )
    res_fhir = synthesize_test_message(redacted_message=redacted_fhir)
    assert res_fhir["format"] == "fhir_json"
    parsed = json.loads(res_fhir["payload"])
    assert is_valid_nhs_number(parsed["identifier"][0]["value"]) is True

    res_oru = synthesize_test_message(template_type="hl7_oru_r01")
    assert "ORU^R01" in res_oru["payload"]

    res_obs = synthesize_test_message(template_type="fhir_observation")
    assert json.loads(res_obs["payload"])["resourceType"] == "Observation"


def test_impact_analyzer_channel_chain_template_config_and_global_map() -> None:
    ch1 = """<?xml version="1.0" encoding="UTF-8"?>
<channel version="4.5.2">
  <id>ch-1</id>
  <name>ADT Inbound</name>
  <deployScript>globalMap.put('syncToken', 'init');</deployScript>
  <sourceConnector>
    <name>sourceConnector</name>
    <transportName>TCP Listener</transportName>
    <enabled>true</enabled>
    <properties class="com.mirth.connect.connectors.tcp.TcpReceiverProperties">
      <listenerConnectorProperties><host>0.0.0.0</host><port>6661</port></listenerConnectorProperties>
    </properties>
    <transformer>
      <elements>
        <com.mirth.connect.plugins.javascriptstep.JavaScriptStep>
          <name>Format</name>
          <script>var d = formatNhsDate(msg); var h = $cfg('sftp.host');</script>
        </com.mirth.connect.plugins.javascriptstep.JavaScriptStep>
      </elements>
    </transformer>
  </sourceConnector>
  <destinationConnectors>
    <connector>
      <name>To Router</name>
      <transportName>Channel Writer</transportName>
      <enabled>true</enabled>
      <properties class="com.mirth.connect.connectors.vm.VmDispatcherProperties">
        <channelId>ch-2</channelId>
      </properties>
    </connector>
  </destinationConnectors>
</channel>
"""
    ch2 = """<?xml version="1.0" encoding="UTF-8"?>
<channel version="4.5.2">
  <id>ch-2</id>
  <name>ADT Router</name>
  <sourceConnector>
    <name>sourceConnector</name>
    <transportName>Channel Reader</transportName>
    <enabled>true</enabled>
    <properties class="com.mirth.connect.connectors.vm.VmReceiverProperties"/>
  </sourceConnector>
  <destinationConnectors>
    <connector>
      <name>JS Forward</name>
      <transportName>JavaScript Writer</transportName>
      <enabled>true</enabled>
      <properties class="com.mirth.connect.connectors.js.JavaScriptDispatcherProperties">
        <script>
          var tok = globalMap.get('syncToken');
          router.routeMessageByChannelId($cfg('leaf.channel.id'), tok);
        </script>
      </properties>
    </connector>
  </destinationConnectors>
</channel>
"""
    ch3 = """<?xml version="1.0" encoding="UTF-8"?>
<channel version="4.5.2">
  <id>ch-3</id>
  <name>SFTP Leaf</name>
  <sourceConnector>
    <name>sourceConnector</name>
    <transportName>Channel Reader</transportName>
    <enabled>true</enabled>
    <properties class="com.mirth.connect.connectors.vm.VmReceiverProperties"/>
  </sourceConnector>
  <destinationConnectors>
    <connector>
      <name>SFTP Out</name>
      <transportName>File Writer</transportName>
      <enabled>true</enabled>
      <properties class="com.mirth.connect.connectors.file.FileDispatcherProperties">
        <scheme>SFTP</scheme>
        <host>${sftp.host}/out</host>
      </properties>
    </connector>
  </destinationConnectors>
</channel>
"""
    redactor = Redactor.from_yaml(RULES)
    safe_cfg = resolve_safe_config_map(
        {"sftp.host": {"value": "sftp.partner.test"}, "leaf.channel.id": {"value": "ch-3"}},
        redactor,
    )
    res = ImpactAnalyzer().analyze(
        {"ch-1": ch1, "ch-2": ch2, "ch-3": ch3},
        statuses_by_id={
            "ch-1": {"state": "STARTED"},
            "ch-2": {"state": "STARTED"},
            "ch-3": {"state": "STARTED"},
        },
        safe_config_map=safe_cfg,
        channel_id="ch-1",
        code_template="formatNhsDate",
        config_map_key="sftp.host",
        global_map_key="syncToken",
    )

    # Transitive downstream chain: ch-1 -> ch-2 (depth 1) -> ch-3 (depth 2)
    ch_imp = res["channel_impact"]
    assert ch_imp["downstream_count"] == 2
    by_id = {d["channel_id"]: d for d in ch_imp["downstream_dependents"]}
    assert by_id["ch-2"]["depth"] == 1
    assert by_id["ch-3"]["depth"] == 2

    # Code template impact
    assert res["code_template_impact"]["affected_channel_count"] == 1
    assert res["code_template_impact"]["affected_channels"][0]["channel_id"] == "ch-1"

    # ConfigMap key impact (both JS $cfg in ch-1 and connector ${sftp.host} in ch-3)
    cfg_ids = {c["channel_id"] for c in res["config_map_impact"]["affected_channels"]}
    assert cfg_ids == {"ch-1", "ch-3"}

    # globalMap writers vs readers
    gm = res["global_map_impact"]
    assert [w["channel_id"] for w in gm["writers"]] == ["ch-1"]
    assert [r["channel_id"] for r in gm["readers"]] == ["ch-2"]


def test_java17_migration_linter_profile_catches_upgrade_traps(tmp_path: Path) -> None:
    scripts_dir = tmp_path / "channels" / "legacy-ch" / "scripts"
    scripts_dir.mkdir(parents=True)
    (scripts_dir / "deploy.js").write_text(
        (
            "// Legacy Mirth 3.x script\n"
            "importPackage(Packages.javax.xml.bind);\n"
            "var b64 = new Packages.sun.misc.BASE64Encoder();\n"
            "var dh = Packages.javax.activation.DataHandler;\n"
            "var drv = 'net.sourceforge.jtds.jdbc.Driver';\n"
            "var s = Packages.org.apache.commons.lang.StringUtils.trim('a');\n"
            "var ok3 = Packages.org.apache.commons.lang3.StringUtils.trim('b');\n"
        ),
        encoding="utf-8",
    )

    std = validate_workspace(tmp_path, standards_path=STANDARDS, profile="standard")
    std_rules = {f["rule"] for f in std["findings"]}
    assert "java17_jaxb_removed" not in std_rules

    mig = validate_workspace(tmp_path, standards_path=STANDARDS, profile="java17_migration")
    assert mig["ok"] is False
    mig_rules = {f["rule"] for f in mig["findings"]}
    assert {
        "java17_jaxb_removed",
        "java17_sun_internal",
        "java17_ee_removed",
        "rhino_import_package",
        "jdbc_jtds_legacy",
        "commons_lang2_legacy",
    }.issubset(mig_rules)


def test_workflow_menu_includes_all_18_builtin_workflows(tmp_path: Path) -> None:
    store = WorkflowStore(tmp_path)
    codes = {w.code for w in store.list_all()}
    assert len(codes) == 18
    assert {"1F", "2D", "4E"}.issubset(codes)


def test_synthesize_pre_redacts_raw_unredacted_phi_and_blocks_prod_save(tmp_path: Path) -> None:
    """Cursor audit M1 & M2: raw PHI never passes through; PROD refuses save_filename."""
    raw_hl7 = (
        "MSH|^~\\&|EHR|FAC|MIRTH|DEST|20250101000000||ADT^A01|CTRL1|P|2.5\r"
        "PID|1||9434765919^^^NHS^NH||SMITH^JANE^M||19750412|F|||"
        "42 HIGH STREET^^POOLE^^BH15 1AA||07700900123\r"
    )
    res = synthesize_test_message(redacted_message=raw_hl7)
    out = res["payload"]
    assert "SMITH" not in out
    assert "9434765919" not in out
    assert "BH15 1AA" not in out
    assert "19750412" not in out
    assert is_valid_nhs_number(res["synthetic_nhs_number"]) is True

    with pytest.raises(PermissionError, match="PROD"):
        synthesize_test_message(
            template_type="hl7_adt_a01",
            workspace=tmp_path,
            save_filename="prod_write.hl7",
            allow_save=False,
        )
