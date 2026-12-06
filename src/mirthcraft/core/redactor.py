"""Deterministic PHI/PII redaction for HL7 v2, JSON, XML, and plain text."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import yaml
from lxml import etree
from pydantic import BaseModel, Field

from mirthcraft.core.xml_safe import fromstring_safe, local_name

# Message / connector content containers used by Mirth/OIE ConnectorMessage.
CONTENT_CONTAINER_KEYS = frozenset(
    {
        "raw",
        "processed",
        "processedRaw",
        "transformed",
        "encoded",
        "sent",
        "response",
        "responseTransformed",
        "processedResponse",
        "error",
        "processingErrorContent",
        "postProcessorErrorContent",
        "responseErrorContent",
    }
)
MAP_CONTAINER_KEYS = frozenset(
    {
        "sourceMapContent",
        "connectorMapContent",
        "channelMapContent",
        "responseMapContent",
        "metaDataMap",
        "mapContent",
    }
)


class Hl7FieldRule(BaseModel):
    field: int
    token: str


class ValueRegexRule(BaseModel):
    pattern: str
    token: str


class RedactionRules(BaseModel):
    hl7_segments: dict[str, list[Hl7FieldRule]] = Field(default_factory=dict)
    field_name_patterns: list[str] = Field(default_factory=list)
    value_regexes: list[ValueRegexRule] = Field(default_factory=list)
    sensitive_key_substrings: list[str] = Field(default_factory=list)


def load_redaction_rules(path: Path) -> RedactionRules:
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    hl7_raw = raw.get("hl7_v2") or {}
    segments: dict[str, list[Hl7FieldRule]] = {}
    for segment, rules in hl7_raw.items():
        segments[segment] = [Hl7FieldRule.model_validate(rule) for rule in rules]
    jxt = raw.get("json_xml_text") or {}
    cfg = raw.get("config_map") or {}
    return RedactionRules(
        hl7_segments=segments,
        field_name_patterns=list(jxt.get("field_name_patterns") or []),
        value_regexes=[
            ValueRegexRule.model_validate(item) for item in jxt.get("value_regexes") or []
        ],
        sensitive_key_substrings=list(cfg.get("sensitive_key_substrings") or []),
    )


# HL7-style XPN fragments often leak into free-text error messages.
_HL7_NAME_RE = re.compile(r"\b[A-Z][A-Z0-9]+(?:\^[A-Z][A-Z0-9]+){1,5}\b")
# UK NHS numbers: 10 digits; validate with Modulus 11 before redacting.
_NHS_CANDIDATE_RE = re.compile(r"\b(\d{10})\b")
# Embedded HL7 snippets inside free-text log lines.
_EMBEDDED_HL7_RE = re.compile(r"(?:^|[\s:])((?:MSH|PID|PV1)\|[^\n\r]*)")
# Control / ANSI sequences that should never reach the model.
# ANSI sequences first: ESC (\x1b) is also in the C0 range, so the CSI form must win.
_CONTROL_ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]|[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def is_valid_nhs_number(digits: str) -> bool:
    """Return True when ``digits`` is a 10-digit Modulus-11 NHS number."""
    if len(digits) != 10 or not digits.isdigit():
        return False
    total = sum(
        int(d) * weight for d, weight in zip(digits[:9], range(10, 1, -1), strict=True)
    )
    check = 11 - (total % 11)
    if check == 11:
        check = 0
    if check == 10:
        return False
    return check == int(digits[9])


class Redactor:
    def __init__(self, rules: RedactionRules) -> None:
        self.rules = rules
        self._field_name_res = [re.compile(p) for p in rules.field_name_patterns]
        self._value_res = [(re.compile(r.pattern), r.token) for r in rules.value_regexes]

    @classmethod
    def from_yaml(cls, path: Path) -> Redactor:
        return cls(load_redaction_rules(path))

    def redact_hl7(self, message: str) -> str:
        # Strip optional MLLP framing for detection; preserve body redaction on original chars.
        body = message.replace("\x0b", "").replace("\x1c", "").replace("\x0d\x0a", "\r")
        use_cr = "\r" in body and "\n" not in body.replace("\r\n", "")
        lines = body.replace("\r\n", "\n").replace("\r", "\n").split("\n")
        out: list[str] = []
        for line in lines:
            if not line.strip():
                out.append(line)
                continue
            fields = line.split("|")
            segment = fields[0]
            # Apply configured segment rules
            for rule in self.rules.hl7_segments.get(segment, []):
                if rule.field < len(fields):
                    fields[rule.field] = rule.token
            # Always run text regexes on non-MSH free-text segments (OBX, NTE, etc.)
            joined_fields = "|".join(fields)
            # Pattern-only (no embed re-entry): avoids redact_text ↔ redact_hl7 recursion.
            joined_fields = self._redact_text_patterns(joined_fields)
            out.append(joined_fields)
        joined = "\r".join(out) if use_cr else "\n".join(out)
        if message.endswith("\r") and not joined.endswith("\r"):
            joined += "\r"
        # Re-apply MLLP start byte if present originally
        if message.startswith("\x0b") and not joined.startswith("\x0b"):
            joined = "\x0b" + joined
        return joined

    def redact_text(self, text: str) -> str:
        result = _CONTROL_ANSI_RE.sub("", text)
        result = self._redact_embedded_json(result)
        result = self._redact_embedded_hl7(result)
        return self._redact_text_patterns(result)

    def _redact_text_patterns(self, text: str) -> str:
        result = text
        for pattern, token in self._value_res:
            result = pattern.sub(token, result)
        # Defense in depth for free-text errors that embed HL7 XPNs (DOE^JOHN)
        result = _HL7_NAME_RE.sub("[REDACTED_NAME]", result)
        result = self._redact_nhs_numbers(result)
        return result

    def _redact_nhs_numbers(self, text: str) -> str:
        def _replace(match: re.Match[str]) -> str:
            candidate = match.group(1)
            if is_valid_nhs_number(candidate):
                return "[REDACTED_NHS]"
            return candidate

        return _NHS_CANDIDATE_RE.sub(_replace, text)

    def _redact_embedded_hl7(self, text: str) -> str:
        if "MSH|" not in text and "PID|" not in text and "PV1|" not in text:
            return text

        def _replace(match: re.Match[str]) -> str:
            full = match.group(0)
            snippet = match.group(1)
            return full[: -len(snippet)] + self.redact_hl7(snippet)

        return _EMBEDDED_HL7_RE.sub(_replace, text)

    def _redact_embedded_json(self, text: str) -> str:
        """Parse balanced ``{...}`` / ``[...]`` blobs and key-redact them in place."""
        if "{" not in text and "[" not in text:
            return text
        out: list[str] = []
        i = 0
        n = len(text)
        while i < n:
            ch = text[i]
            if ch not in "{[":
                out.append(ch)
                i += 1
                continue
            end = _find_json_end(text, i)
            if end is None:
                out.append(ch)
                i += 1
                continue
            blob = text[i : end + 1]
            try:
                parsed = json.loads(blob)
            except json.JSONDecodeError:
                out.append(ch)
                i += 1
                continue
            redacted = self.redact_json(parsed)
            out.append(json.dumps(redacted, ensure_ascii=False, separators=(",", ":")))
            i = end + 1
        return "".join(out)

    def redact_json(self, data: Any) -> Any:
        """Deep redact; auto-detect HL7/XML strings inside arbitrary JSON values."""
        if isinstance(data, dict):
            redacted: dict[str, Any] = {}
            for key, value in data.items():
                if self._is_sensitive_key(str(key)):
                    redacted[key] = "[REDACTED]"
                else:
                    redacted[key] = self.redact_json(value)
            return redacted
        if isinstance(data, list):
            return [self.redact_json(item) for item in data]
        if isinstance(data, str):
            return self.redact_message_content(data)
        return data

    def redact_xml(self, xml_text: str) -> str:
        try:
            root = fromstring_safe(xml_text.encode("utf-8"))
        except etree.XMLSyntaxError:
            return self.redact_text(xml_text)
        self._redact_xml_element(root)
        return etree.tostring(root, encoding="unicode")

    def redact_message_content(self, content: str, content_type: str | None = None) -> str:
        kind = (content_type or "").lower()
        stripped = content.lstrip("\x0b\x1c\r\n\t ")
        if "hl7" in kind or self._looks_like_hl7(stripped):
            return self.redact_hl7(content)
        if "json" in kind or stripped.startswith("{") or stripped.startswith("["):
            try:
                return json.dumps(self.redact_json(json.loads(content)), ensure_ascii=False)
            except json.JSONDecodeError:
                return self.redact_text(content)
        if "xml" in kind or stripped.startswith("<"):
            return self.redact_xml(content)
        return self.redact_text(content)

    def redact_mirth_payload(self, payload: Any) -> Any:
        """Recursively redact OIE/Mirth Message JSON including XStream wrappers."""
        if isinstance(payload, dict):
            result: dict[str, Any] = {}
            for key, value in payload.items():
                if key in CONTENT_CONTAINER_KEYS:
                    result[key] = self._redact_content_node(value)
                elif key in MAP_CONTAINER_KEYS or key.endswith("MapContent"):
                    result[key] = self._redact_map_node(value)
                elif key == "attachments":
                    result[key] = self.redact_mirth_payload(value)
                elif self._is_sensitive_key(str(key)):
                    result[key] = "[REDACTED]"
                else:
                    result[key] = self.redact_mirth_payload(value)
            return result
        if isinstance(payload, list):
            return [self.redact_mirth_payload(item) for item in payload]
        if isinstance(payload, str):
            return self.redact_message_content(payload)
        return payload

    def mask_config_map(self, config_map: dict[str, Any]) -> dict[str, Any]:
        """Normalize and mask configuration map entries (flat or XStream entry list)."""
        normalized = normalize_xstream_string_map(config_map)
        result: dict[str, Any] = {}
        for key, value in normalized.items():
            sensitive = self._is_sensitive_key(str(key))
            if isinstance(value, dict):
                entry = dict(value)
                if sensitive:
                    entry["value"] = "[REDACTED]"
                    if "comment" in entry and entry["comment"]:
                        comment = self.redact_text(str(entry["comment"]))
                        if "pass" in comment.lower():
                            comment = "[REDACTED]"
                        entry["comment"] = comment
                else:
                    present = entry.get("value") not in (None, "")
                    entry["value"] = "[PRESENT]" if present else ""
                    if "comment" in entry and entry["comment"]:
                        entry["comment"] = self.redact_text(str(entry["comment"]))
                result[str(key)] = entry
            elif sensitive:
                result[str(key)] = "[REDACTED]"
            else:
                result[str(key)] = "[PRESENT]" if value not in (None, "") else ""
        return result

    def scrub_for_audit(self, value: Any) -> Any:
        """Best-effort scrub of exception text / params before audit JSONL."""
        if isinstance(value, dict):
            return {str(k): self.scrub_for_audit(v) for k, v in value.items()}
        if isinstance(value, list):
            return [self.scrub_for_audit(v) for v in value]
        if isinstance(value, str):
            return self.redact_message_content(value)[:2000]
        return value

    def _redact_content_node(self, node: Any) -> Any:
        if isinstance(node, str):
            return self.redact_message_content(node)
        if isinstance(node, dict):
            data_type = node.get("dataType") or node.get("datatype")
            content = node.get("content")
            out = dict(node)
            if isinstance(content, str):
                out["content"] = self.redact_message_content(
                    content, content_type=str(data_type) if data_type else None
                )
            else:
                out = self.redact_mirth_payload(out)
            return out
        return self.redact_mirth_payload(node)

    def _redact_map_node(self, node: Any) -> Any:
        if isinstance(node, dict):
            # MapContent often: {"content": {"entry": [...]}, "encrypted": false} or map directly
            if "content" in node:
                out = dict(node)
                out["content"] = self.redact_mirth_payload(node.get("content"))
                return out
            return self.redact_mirth_payload(node)
        return self.redact_mirth_payload(node)

    def _looks_like_hl7(self, stripped: str) -> bool:
        return (
            stripped.startswith("MSH|")
            or stripped.startswith("FHS|")
            or stripped.startswith("BHS|")
            or stripped.startswith("\x0bMSH|")
        )

    def _is_sensitive_key(self, key: str) -> bool:
        lower = key.lower()
        if any(sub in lower for sub in self.rules.sensitive_key_substrings):
            return True
        return any(pattern.search(key) for pattern in self._field_name_res)

    def _redact_xml_element(self, elem: etree._Element) -> None:
        tag = local_name(elem.tag)
        sensitive = self._is_sensitive_key(tag)
        if sensitive:
            # Wipe nested text under sensitive parents
            if elem.text:
                elem.text = "[REDACTED]"
            for child in list(elem):
                if child.text:
                    child.text = "[REDACTED]"
                if child.tail:
                    child.tail = "[REDACTED]"
                self._wipe_element_text(child)
        else:
            if elem.text:
                elem.text = self.redact_text(elem.text)
            if elem.tail:
                elem.tail = self.redact_text(elem.tail)
        for key, value in list(elem.attrib.items()):
            if self._is_sensitive_key(key):
                elem.attrib[key] = "[REDACTED]"
            else:
                elem.attrib[key] = self.redact_text(value)
        if not sensitive:
            for child in elem:
                self._redact_xml_element(child)

    def _wipe_element_text(self, elem: etree._Element) -> None:
        if elem.text:
            elem.text = "[REDACTED]"
        if elem.tail:
            elem.tail = self.redact_text(elem.tail)
        for key in list(elem.attrib):
            elem.attrib[key] = "[REDACTED]"
        for child in elem:
            self._wipe_element_text(child)


def _find_json_end(text: str, start: int) -> int | None:
    """Return index of matching closer for JSON value starting at ``start``."""
    stack: list[str] = []
    pairs = {"{": "}", "[": "]"}
    in_string = False
    escape = False
    for idx in range(start, len(text)):
        ch = text[idx]
        if in_string:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
            continue
        if ch in pairs:
            stack.append(pairs[ch])
            continue
        if stack and ch == stack[-1]:
            stack.pop()
            if not stack:
                return idx
            continue
    return None


def normalize_xstream_string_map(raw: Any) -> dict[str, Any]:
    """
    Convert OIE/XStream map JSON into {key: value_or_property_dict}.

    Accepts:
      - already-flat dict of key -> value/ConfigurationProperty
      - {"map": {"entry": [...]}} / {"entry": [...]}
      - single entry dict
    """
    if raw is None:
        return {}
    if isinstance(raw, dict) and "map" in raw:
        return normalize_xstream_string_map(raw["map"])
    if isinstance(raw, dict) and "entry" in raw:
        entries = raw["entry"]
        if entries is None:
            return {}
        if isinstance(entries, dict):
            entries = [entries]
        result: dict[str, Any] = {}
        if isinstance(entries, list):
            for entry in entries:
                if not isinstance(entry, dict):
                    continue
                key, value = _split_xstream_entry(entry)
                if key is not None:
                    result[key] = value
        return result
    if isinstance(raw, dict):
        # Flat map already
        return {str(k): v for k, v in raw.items()}
    return {}


def _split_xstream_entry(entry: dict[str, Any]) -> tuple[str | None, Any]:
    # Common shapes:
    # {"string": ["KEY", "value"]}
    # {"string": "KEY", "com.mirth.connect.util.ConfigurationProperty": {...}}
    # {"string": "KEY", "string": ...} invalid duplicate, handled via list values
    keys = [k for k in entry if k == "string" or k.endswith("string")]
    prop_keys = [k for k in entry if "ConfigurationProperty" in k or k in {"value", "comment"}]
    if "string" in entry:
        string_val = entry["string"]
        if isinstance(string_val, list) and len(string_val) >= 2:
            return str(string_val[0]), string_val[1]
        if isinstance(string_val, str):
            for key, value in entry.items():
                if key == "string":
                    continue
                return string_val, value
            return string_val, None
    # Fallback: first scalar string-like key
    if keys:
        key_name = str(entry.get(keys[0]))
        for pk in prop_keys:
            return key_name, entry.get(pk)
    return None, None
