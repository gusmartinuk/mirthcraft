from __future__ import annotations

from pathlib import Path

from mirthcraft.core.redactor import Redactor

ROOT = Path(__file__).resolve().parents[1]
RULES = ROOT / "config" / "redaction_rules.yaml"
HL7 = ROOT / "tests" / "fixtures" / "sample_adt.hl7"


def test_hl7_redacts_pid_fields() -> None:
    redactor = Redactor.from_yaml(RULES)
    raw = HL7.read_text(encoding="utf-8")
    redacted = redactor.redact_hl7(raw)
    assert "DOE^JOHN" not in redacted
    assert "[REDACTED_NAME]" in redacted
    assert "123-45-6789" not in redacted
    assert "MSH|" in redacted
    assert "PID|" in redacted


def test_json_sensitive_keys() -> None:
    redactor = Redactor.from_yaml(RULES)
    data = {"patient": {"nhsNumber": "999", "ward": "A1"}, "apiKey": "secret"}
    out = redactor.redact_json(data)
    assert out["apiKey"] == "[REDACTED]"
    assert out["patient"]["nhsNumber"] == "[REDACTED]"
    assert out["patient"]["ward"] == "A1"


def test_config_map_masking() -> None:
    redactor = Redactor.from_yaml(RULES)
    masked = redactor.mask_config_map(
        {
            "dbPassword": {"value": "super-secret"},
            "outputPath": {"value": "/tmp/out"},
        }
    )
    assert masked["dbPassword"]["value"] == "[REDACTED]"
    assert masked["outputPath"]["value"] == "[PRESENT]"


def test_xstream_config_map_entries() -> None:
    redactor = Redactor.from_yaml(RULES)
    raw = {
        "map": {
            "entry": [
                {
                    "string": "dbPassword",
                    "com.mirth.connect.util.ConfigurationProperty": {
                        "value": "secret",
                        "comment": "db",
                    },
                },
                {
                    "string": "outputPath",
                    "com.mirth.connect.util.ConfigurationProperty": {
                        "value": "/tmp",
                        "comment": "ok",
                    },
                },
            ]
        }
    }
    masked = redactor.mask_config_map(raw)
    assert masked["dbPassword"]["value"] == "[REDACTED]"
    assert masked["outputPath"]["value"] == "[PRESENT]"


def test_mllp_framed_hl7() -> None:
    redactor = Redactor.from_yaml(RULES)
    framed = "\x0b" + HL7.read_text(encoding="utf-8").replace("\n", "\r")
    out = redactor.redact_message_content(framed, content_type="HL7V2")
    assert "DOE^JOHN" not in out
    assert out.startswith("\x0b")
