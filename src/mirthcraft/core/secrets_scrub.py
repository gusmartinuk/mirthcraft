"""Shared secret scrubbing and hardcoded-secret detection for reads, searches, and diffs."""

from __future__ import annotations

import re
from typing import Any

from mirthcraft.core.connections import sanitize_endpoint_value
from mirthcraft.core.redactor import Redactor

_PEM_PRIVATE_KEY_RE = re.compile(
    r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----"
)

_SECRET_XML_TAG_NAMES = (
    "password",
    "passwd",
    "pwd",
    "privateKeyPass",
    "keyPass",
    "keyStorePassword",
    "trustStorePassword",
    "storePass",
    "smtpPassword",
    "authPassword",
    "clientSecret",
    "secret",
    "apiKey",
    "passphrase",
    "accessKey",
    "secretKey",
)
_XML_TAG_ALT = "|".join(_SECRET_XML_TAG_NAMES)
_XML_SECRET_TAG_RE = re.compile(
    rf"(?is)(<(?P<tag>(?:[A-Za-z0-9_.-]+:)?(?:{_XML_TAG_ALT}))(?:\s[^>]*)?>)"
    rf"(?P<val>[^<]*)"
    rf"(</(?P=tag)>)"
)

_AUTH_HEADER_RE = re.compile(
    r"(?i)(Authorization[\"']?\s*[:=]\s*[\"']?\s*(Bearer|Basic|Token)\s+)([^\s\"'\r\n<>]+)"
)
_BEARER_RE = re.compile(r"(?i)(Bearer\s+)([A-Za-z0-9._~+/=-]{8,})")
_SECRET_ASSIGN_RE = re.compile(
    r"""(?i)((?:password|passwd|pwd|secret|api_?key|access_?token|auth_?token"""
    r"""|private_?key|passphrase|signing_?key)\s*["']?\s*[:=]\s*["'])([^"'\r\n]{3,})(["'])"""
)
_INLINE_URL_CRED_RE = re.compile(r"([a-zA-Z][a-zA-Z0-9+.-]*://)([^/\s@:]+):([^/\s@]+)@")
_INLINE_JDBC_CRED_RE = re.compile(
    r"(?i)(?:^|[;&?])(?:password|pwd|passwd|secret|token|apikey)\s*=\s*([^;&\s\"'<>]+)"
)

_CONFIG_PLACEHOLDER_RE = re.compile(r"^\s*\$\{[A-Za-z0-9_.-]+\}\s*$")
_BENIGN_VALUES = frozenset({"", "none", "null", "false", "true", "[redacted]"})


def _is_placeholder_or_benign(raw: str) -> bool:
    stripped = raw.strip()
    if stripped.lower() in _BENIGN_VALUES:
        return True
    return bool(_CONFIG_PLACEHOLDER_RE.match(stripped))


def _line_number(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def _replace_xml_secret(match: re.Match[str]) -> str:
    val = match.group("val")
    if not val.strip() or _is_placeholder_or_benign(val):
        return match.group(0)
    return f"{match.group(1)}[REDACTED]{match.group(4)}"


def _replace_auth_header(match: re.Match[str]) -> str:
    token = match.group(3)
    if _is_placeholder_or_benign(token):
        return match.group(0)
    return f"{match.group(1)}[REDACTED]"


def _replace_bearer(match: re.Match[str]) -> str:
    token = match.group(2)
    if _is_placeholder_or_benign(token):
        return match.group(0)
    return f"{match.group(1)}[REDACTED]"


def _replace_secret_assign(match: re.Match[str]) -> str:
    val = match.group(2)
    if _is_placeholder_or_benign(val):
        return match.group(0)
    return f"{match.group(1)}[REDACTED]{match.group(3)}"


def scrub_sensitive_text(text: str, redactor: Redactor | None = None) -> str:
    """Scrub PEM private keys, XML secret tags, auth headers, credentials, and PHI."""
    if not text:
        return text
    cleaned = _PEM_PRIVATE_KEY_RE.sub("[REDACTED_PRIVATE_KEY]", text)
    cleaned = _XML_SECRET_TAG_RE.sub(_replace_xml_secret, cleaned)
    cleaned = _AUTH_HEADER_RE.sub(_replace_auth_header, cleaned)
    cleaned = _BEARER_RE.sub(_replace_bearer, cleaned)
    cleaned = _SECRET_ASSIGN_RE.sub(_replace_secret_assign, cleaned)
    cleaned = sanitize_endpoint_value(cleaned)
    if redactor is not None:
        cleaned = redactor.redact_text(cleaned)
    return cleaned


def detect_hardcoded_secrets(
    text: str,
    *,
    location: str,
    is_xml: bool = False,
) -> list[dict[str, Any]]:
    """Detect probable hardcoded secrets without ever returning raw secret values."""
    if not text:
        return []
    findings: list[dict[str, Any]] = []
    seen: set[tuple[str, int]] = set()

    def _add(kind: str, line: int, detail: str) -> None:
        key = (kind, line)
        if key in seen:
            return
        seen.add(key)
        findings.append(
            {
                "rule": "HARDCODED_SECRET",
                "severity": "HIGH",
                "location": location,
                "kind": kind,
                "line": line,
                "detail": detail,
            }
        )

    for match in _PEM_PRIVATE_KEY_RE.finditer(text):
        _add(
            "pem_private_key",
            _line_number(text, match.start()),
            "Embedded PEM private key block detected.",
        )

    if is_xml:
        for match in _XML_SECRET_TAG_RE.finditer(text):
            val = match.group("val")
            if _is_placeholder_or_benign(val):
                continue
            tag = match.group("tag")
            _add(
                "xml_secret_tag",
                _line_number(text, match.start()),
                f"Non-parameterized value in <{tag}>; consider a ConfigMap placeholder.",
            )

    for match in _AUTH_HEADER_RE.finditer(text):
        token = match.group(3)
        if _is_placeholder_or_benign(token):
            continue
        scheme = match.group(2)
        _add(
            "authorization_header",
            _line_number(text, match.start()),
            f"Hardcoded Authorization {scheme} header credential detected.",
        )

    for match in _INLINE_URL_CRED_RE.finditer(text):
        pw = match.group(3)
        if _is_placeholder_or_benign(pw):
            continue
        _add(
            "inline_credential",
            _line_number(text, match.start()),
            "Inline URL user:password credential detected.",
        )

    for match in _INLINE_JDBC_CRED_RE.finditer(text):
        val = match.group(1)
        if _is_placeholder_or_benign(val):
            continue
        _add(
            "inline_credential",
            _line_number(text, match.start()),
            "Inline JDBC/query credential parameter detected.",
        )

    for match in _SECRET_ASSIGN_RE.finditer(text):
        val = match.group(2)
        if _is_placeholder_or_benign(val):
            continue
        # Skip RHS expressions that reference ConfigMap helpers (already unquoted usually).
        _add(
            "js_secret_literal",
            _line_number(text, match.start()),
            "Hardcoded credential literal assignment detected.",
        )

    return findings
