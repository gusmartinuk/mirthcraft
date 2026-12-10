"""Synthetic HL7v2 / FHIR test payload generator from redacted messages or templates (MC-152)."""

from __future__ import annotations

import json
import re
import secrets
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from mirthcraft.core.redactor import Redactor

TemplateType = Literal[
    "hl7_adt_a01",
    "hl7_adt_a08",
    "hl7_oru_r01",
    "hl7_orm_o01",
    "fhir_patient",
    "fhir_observation",
]

_REDACTED_TOKEN_RE = re.compile(r"\[REDACTED(?:_[A-Z0-9]+)?\]")
_CACHED_DEFAULT_REDACTOR: Redactor | None = None


def _default_redactor() -> Redactor:
    global _CACHED_DEFAULT_REDACTOR
    if _CACHED_DEFAULT_REDACTOR is None:
        from mirthcraft.config import bundled_config_dir

        _CACHED_DEFAULT_REDACTOR = Redactor.from_yaml(
            bundled_config_dir() / "redaction_rules.yaml"
        )
    return _CACHED_DEFAULT_REDACTOR


def generate_valid_test_nhs_number(seed: int | None = None) -> str:
    """Generate a synthetic 10-digit Modulus-11 valid NHS number in the 999 test range."""
    rng_start = seed if seed is not None else secrets.randbelow(899_999) + 100_000
    for offset in range(100):
        body = f"999{(rng_start + offset) % 1_000_000:06d}"
        total = sum(int(d) * w for d, w in zip(body, range(10, 1, -1), strict=True))
        rem = 11 - (total % 11)
        check = 0 if rem == 11 else rem
        if check != 10:
            return f"{body}{check}"
    return "9990000018"  # Fallback Mod-11 valid test number


def _fresh_hl7_timestamp() -> str:
    return datetime.now(UTC).strftime("%Y%m%d%H%M%S")


def _fresh_control_id() -> str:
    return f"SYN{datetime.now(UTC).strftime('%Y%m%d%H%M%S')}{secrets.token_hex(2).upper()}"


def _synth_value_for_token(token: str, nhs: str) -> str:
    upper = token.upper()
    if "NHS" in upper or "MRN" in upper or "ID" in upper:
        return nhs
    if "DOB" in upper or "DATE" in upper or "BIRTH" in upper:
        return "19800115"
    if "NAME" in upper:
        return "TEST^SYNTHETIC^J"
    if "PHONE" in upper or "TEL" in upper:
        return "01202000111"
    if "EMAIL" in upper:
        return "synthetic.patient@example.test"
    if "ADDR" in upper or "POST" in upper:
        return "1 TEST STREET^^TESTVILLE^^TE1 1ST"
    if "SSN" in upper:
        return "900-00-0001"
    return "SYNTHETIC_VALUE"


def _synthesize_hl7_from_redacted(redacted: str, *, nhs: str, control_id: str) -> str:
    """Replace [REDACTED*] tokens in an HL7v2 message while preserving segment/field structure."""
    use_cr = "\r" in redacted and "\n" not in redacted.replace("\r\n", "")
    lines = redacted.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    ts = _fresh_hl7_timestamp()
    out_lines: list[str] = []

    for line in lines:
        if not line.strip():
            out_lines.append(line)
            continue
        fields = line.split("|")
        seg = fields[0].strip().lstrip("\x0b")

        if seg == "MSH":
            if len(fields) > 6:
                fields[6] = ts
            if len(fields) > 9:
                fields[9] = control_id
        elif seg == "PID":
            # PID-3 (Patient Identifier), PID-5 (Patient Name), PID-7 (DOB), PID-11 (Addr), PID-13
            if len(fields) > 3 and "[REDACTED" in fields[3]:
                fields[3] = f"{nhs}^^^NHS^NH"
            if len(fields) > 5 and "[REDACTED" in fields[5]:
                fields[5] = "TEST^SYNTHETIC^J^^MR"
            if len(fields) > 7 and "[REDACTED" in fields[7]:
                fields[7] = "19800115"
            if len(fields) > 11 and "[REDACTED" in fields[11]:
                fields[11] = "1 TEST STREET^^TESTVILLE^^TE1 1ST"
            if len(fields) > 13 and "[REDACTED" in fields[13]:
                fields[13] = "01202000111"

        rebuilt = "|".join(fields)
        rebuilt = _REDACTED_TOKEN_RE.sub(
            lambda m: _synth_value_for_token(m.group(0), nhs),
            rebuilt,
        )
        out_lines.append(rebuilt)

    sep = "\r" if use_cr else "\n"
    return sep.join(out_lines)


def _synthesize_json_value(obj: Any, nhs: str) -> Any:
    if isinstance(obj, dict):
        return {k: _synthesize_json_value(v, nhs) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_synthesize_json_value(v, nhs) for v in obj]
    if isinstance(obj, str):
        return _REDACTED_TOKEN_RE.sub(
            lambda m: _synth_value_for_token(m.group(0), nhs),
            obj,
        )
    return obj


def generate_template_payload(
    template_type: TemplateType,
    *,
    nhs: str,
    control_id: str,
) -> tuple[str, str]:
    """Return ``(payload_text, format_name)`` for a clean built-in synthetic template."""
    ts = _fresh_hl7_timestamp()
    if template_type == "hl7_adt_a01":
        msg = (
            f"MSH|^~\\&|MIRTHCRAFT_SYN|SYN_FAC|MIRTH|DEST|{ts}||ADT^A01^ADT_A01|{control_id}|P|2.5\r"
            f"EVN|A01|{ts}\r"
            f"PID|1||{nhs}^^^NHS^NH||TEST^SYNTHETIC^J^^MR||19800115|U|||"
            "1 TEST STREET^^TESTVILLE^^TE1 1ST||01202000111\r"
            "PV1|1|I|WARD1^BED01^01||||123456^DOCTOR^SYNTHETIC|||MED||||1|||123456^DOCTOR^SYNTHETIC"
            f"|INP|ENC-{control_id}|||||||||||||||||||||||||{ts}\r"
        )
        return msg, "hl7v2"
    if template_type == "hl7_adt_a08":
        msg = (
            f"MSH|^~\\&|MIRTHCRAFT_SYN|SYN_FAC|MIRTH|DEST|{ts}||ADT^A08^ADT_A01|{control_id}|P|2.5\r"
            f"EVN|A08|{ts}\r"
            f"PID|1||{nhs}^^^NHS^NH||TEST^SYNTHETIC^J^^MR||19800115|U|||"
            "2 UPDATED LANE^^TESTVILLE^^TE1 2ND||01202000222\r"
            f"PV1|1|O|CLINIC1||||123456^DOCTOR^SYNTHETIC|||||||||||||||||||{ts}\r"
        )
        return msg, "hl7v2"
    if template_type == "hl7_oru_r01":
        msg = (
            f"MSH|^~\\&|SYN_LAB|SYN_FAC|MIRTH|DEST|{ts}||ORU^R01^ORU_R01|{control_id}|P|2.5\r"
            f"PID|1||{nhs}^^^NHS^NH||TEST^SYNTHETIC^J^^MR||19800115|U\r"
            f"OBR|1|ORD-{control_id}|LAB-{control_id}|718-7^Hemoglobin^LN|||{ts}\r"
            f"OBX|1|NM|718-7^Hemoglobin^LN||13.8|g/dL|12.0-16.0|N|||F|||{ts}\r"
        )
        return msg, "hl7v2"
    if template_type == "hl7_orm_o01":
        msg = (
            f"MSH|^~\\&|SYN_EHR|SYN_FAC|MIRTH|DEST|{ts}||ORM^O01|{control_id}|P|2.5\r"
            f"PID|1||{nhs}^^^NHS^NH||TEST^SYNTHETIC^J^^MR||19800115|U\r"
            f"ORC|NW|ORD-{control_id}|||||||{ts}\r"
            f"OBR|1|ORD-{control_id}||24323-8^Comprehensive Metabolic Panel^LN|||{ts}\r"
        )
        return msg, "hl7v2"
    if template_type == "fhir_patient":
        doc = {
            "resourceType": "Patient",
            "id": f"syn-{control_id.lower()}",
            "identifier": [
                {"system": "https://fhir.nhs.uk/Id/nhs-number", "value": nhs},
            ],
            "active": True,
            "name": [{"use": "official", "family": "TEST", "given": ["Synthetic"]}],
            "gender": "unknown",
            "birthDate": "1980-01-15",
            "address": [
                {
                    "line": ["1 Test Street"],
                    "city": "Testville",
                    "postalCode": "TE1 1ST",
                }
            ],
        }
        return json.dumps(doc, indent=2) + "\n", "fhir_json"
    # fhir_observation
    doc = {
        "resourceType": "Observation",
        "id": f"obs-{control_id.lower()}",
        "status": "final",
        "code": {
            "coding": [{"system": "http://loinc.org", "code": "718-7", "display": "Hemoglobin"}]
        },
        "subject": {"identifier": {"system": "https://fhir.nhs.uk/Id/nhs-number", "value": nhs}},
        "effectiveDateTime": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "valueQuantity": {"value": 13.8, "unit": "g/dL", "system": "http://unitsofmeasure.org"},
    }
    return json.dumps(doc, indent=2) + "\n", "fhir_json"


def synthesize_test_message(
    *,
    redacted_message: str | None = None,
    template_type: TemplateType = "hl7_adt_a01",
    workspace: Path | None = None,
    save_filename: str | None = None,
    redactor: Redactor | None = None,
    allow_save: bool = True,
) -> dict[str, Any]:
    """
    Generate a PHI-free synthetic HL7v2 or FHIR test payload.

    Always runs ``Redactor`` over ``redacted_message`` first so raw/unredacted PHI can
    never pass through, then replaces ``[REDACTED*]`` tokens with valid synthetic values
    (or builds a fresh payload from ``template_type``).
    """
    if save_filename and not allow_save:
        raise PermissionError(
            "Saving synthetic test fixtures to disk is disabled on PROD; "
            "omit save_filename or target a DEV/TEST profile."
        )

    nhs = generate_valid_test_nhs_number()
    control_id = _fresh_control_id()

    if redacted_message and redacted_message.strip():
        eff_redactor = redactor or _default_redactor()
        pre_redacted = eff_redactor.redact_message_content(redacted_message)
        stripped = pre_redacted.strip()
        if stripped.startswith(("MSH|", "\x0bMSH|", "FHS|", "BHS|")):
            payload = _synthesize_hl7_from_redacted(
                pre_redacted, nhs=nhs, control_id=control_id
            )
            fmt = "hl7v2"
            source = "from_redacted_hl7"
        elif stripped.startswith(("{", "[")):
            try:
                parsed = json.loads(stripped)
                replaced = _synthesize_json_value(parsed, nhs)
                payload = json.dumps(replaced, indent=2) + "\n"
                is_fhir = isinstance(replaced, dict) and "resourceType" in replaced
                fmt = "fhir_json" if is_fhir else "json"
                source = "from_redacted_json"
            except json.JSONDecodeError:
                payload = _REDACTED_TOKEN_RE.sub(
                    lambda m: _synth_value_for_token(m.group(0), nhs),
                    pre_redacted,
                )
                fmt = "text"
                source = "from_redacted_text"
        else:
            payload = _REDACTED_TOKEN_RE.sub(
                lambda m: _synth_value_for_token(m.group(0), nhs),
                pre_redacted,
            )
            fmt = "xml" if stripped.startswith("<") else "text"
            source = "from_redacted_text"
    else:
        payload, fmt = generate_template_payload(template_type, nhs=nhs, control_id=control_id)
        source = f"template:{template_type}"

    saved_path: str | None = None
    if save_filename and workspace is not None:
        clean_name = re.sub(r"[^a-zA-Z0-9._-]+", "-", save_filename.strip()).strip(".-")
        if not clean_name or "/" in save_filename or "\\" in save_filename or ".." in save_filename:
            raise ValueError("save_filename must be a simple filename (no path separators or '..')")
        tests_dir = (workspace / "tests").resolve()
        tests_dir.mkdir(parents=True, exist_ok=True)
        dest = (tests_dir / clean_name).resolve()
        if not dest.is_relative_to(tests_dir):
            raise PermissionError("Refusing to write synthetic fixture outside workspace/tests/")
        dest.write_text(payload, encoding="utf-8")
        saved_path = str(dest)

    return {
        "ok": True,
        "source": source,
        "format": fmt,
        "synthetic_nhs_number": nhs,
        "control_id": control_id,
        "payload": payload,
        "saved_path": saved_path,
        "note": (
            "100% synthetic test payload (Modulus-11 valid 999-range test NHS number, zero PHI). "
            "Safe to replay against DEV/TEST via run_test_scenario."
        ),
    }
