from __future__ import annotations

import json
from pathlib import Path

from mirthcraft.core.redactor import Redactor
from mirthcraft.tools.diagnostics import redact_message

ROOT = Path(__file__).resolve().parents[1]
RULES = ROOT / "config" / "redaction_rules.yaml"
FIXTURE = ROOT / "tests" / "fixtures" / "oie_message_trace.json"


def test_oie_nested_message_redacts_hl7_and_errors() -> None:
    redactor = Redactor.from_yaml(RULES)
    payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
    redacted = redact_message(payload, redactor)
    blob = json.dumps(redacted)
    assert "DOE^JOHN" not in blob
    assert "DOE^JANE" not in blob
    assert "john.doe@example.com" not in blob
    assert "[REDACTED_NAME]" in blob
    assert "[REDACTED_EMAIL]" in blob
    raw_content = redacted["message"]["connectorMessages"]["entry"][0]["connectorMessage"]["raw"][
        "content"
    ]
    assert "[REDACTED_ID]" in raw_content


def test_single_entry_dict_shape() -> None:
    redactor = Redactor.from_yaml(RULES)
    payload = {
        "message": {
            "connectorMessages": {
                "entry": {
                    "int": 0,
                    "connectorMessage": {
                        "raw": {
                            "content": "MSH|^~\\&|A|B|C|D|20260101||ADT^A01|1|P|2.5\r"
                            "PID|1||ABC||SECRET^NAME||19800101\r",
                            "dataType": "HL7V2",
                        }
                    },
                }
            }
        }
    }
    out = redact_message(payload, redactor)
    content = out["message"]["connectorMessages"]["entry"]["connectorMessage"]["raw"]["content"]
    assert "SECRET^NAME" not in content
