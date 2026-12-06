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


def test_embedded_json_nhs_number_underscore() -> None:
    redactor = Redactor.from_yaml(RULES)
    text = 'validators response: {"fields":{"NHS_NUMBER":{"value":"9990000018"}}}'
    out = redactor.redact_text(text)
    assert "9990000018" not in out
    assert "REDACTED" in out


def test_modulus11_nhs_in_free_text() -> None:
    redactor = Redactor.from_yaml(RULES)
    out = redactor.redact_text("patient nhs 9434765919 and bogus 9990000019")
    assert "9434765919" not in out
    assert "[REDACTED_NHS]" in out
    assert "9990000019" in out  # invalid check digit kept


def test_ansi_and_secret_patterns() -> None:
    redactor = Redactor.from_yaml(RULES)
    ansi = redactor.redact_text("\x1b[31mERROR\x1b[0m ok")
    assert ansi == "ERROR ok"
    secrets = redactor.redact_text(
        "Authorization: Bearer abc.def-ghi password=hunter2 "
        "jdbc:postgresql://db/app?user=u&password=p"
    )
    assert "abc.def-ghi" not in secrets
    assert "hunter2" not in secrets
    assert "jdbc:postgresql" not in secrets
    assert "REDACTED" in secrets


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
