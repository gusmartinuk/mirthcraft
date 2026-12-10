"""Deterministic coding-standards gate for workspace channel scripts."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field

LintProfile = Literal["standard", "java17_migration"]

# Java 17 / OIE 4.7 upgrade migration rules (opt-in via profile="java17_migration").
_JAVA17_MIGRATION_RULES: tuple[tuple[str, re.Pattern[str], str, str], ...] = (
    (
        "java17_jaxb_removed",
        re.compile(r"\b(?:Packages\.)?javax\.xml\.bind\b"),
        "error",
        (
            "javax.xml.bind (JAXB) was removed in Java 11+. Replace DatatypeConverter "
            "Base64 calls with java.util.Base64 or Jakarta XML bindings."
        ),
    ),
    (
        "java17_sun_internal",
        re.compile(r"\b(?:Packages\.)?(?:sun\.|com\.sun\.)"),
        "error",
        (
            "Internal JDK packages (sun.* / com.sun.*) fail under Java 17 strong "
            "encapsulation. Replace sun.misc.BASE64Encoder with java.util.Base64."
        ),
    ),
    (
        "java17_ee_removed",
        re.compile(r"\b(?:Packages\.)?(?:javax\.activation\.|javax\.xml\.ws\.|javax\.annotation\.)"),
        "error",
        (
            "Removed Java EE module (javax.activation / javax.xml.ws / javax.annotation) "
            "will fail on Java 17 / OIE 4.7 unless replaced or bundled."
        ),
    ),
    (
        "rhino_import_package",
        re.compile(r"\bimportPackage\s*\("),
        "warning",
        "Deprecated Rhino importPackage(); prefer explicit Packages.* or JavaImporter.",
    ),
    (
        "jdbc_jtds_legacy",
        re.compile(r"(?:net\.sourceforge\.jtds|jdbc:jtds:)", re.IGNORECASE),
        "warning",
        (
            "Legacy jTDS driver often fails TLS 1.2+/Java 17 handshakes; migrate to "
            "com.microsoft.sqlserver.jdbc.SQLServerDriver."
        ),
    ),
    (
        "commons_lang2_legacy",
        re.compile(r"\b(?:Packages\.)?org\.apache\.commons\.lang\.(?!3\b)"),
        "warning",
        "Apache Commons Lang 2 (org.apache.commons.lang.*) is replaced by lang3 in Mirth 4.x/OIE.",
    ),
)


class LintFinding(BaseModel):
    path: str
    line: int | None = None
    rule: str
    severity: str = "error"
    message: str


class LintReport(BaseModel):
    ok: bool
    findings: list[LintFinding] = Field(default_factory=list)
    files_scanned: int = 0

    def as_dict(self) -> dict[str, Any]:
        return self.model_dump()


class ForbiddenPattern(BaseModel):
    pattern: str
    message: str


class CodingStandards(BaseModel):
    version: int = 1
    rules: dict[str, Any] = Field(default_factory=dict)
    forbidden_patterns: list[ForbiddenPattern] = Field(default_factory=list)
    naming: dict[str, str] = Field(default_factory=dict)
    team_guidelines: list[str] = Field(default_factory=list)


def load_coding_standards(path: Path) -> CodingStandards:
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    patterns = [
        ForbiddenPattern.model_validate(item) for item in raw.get("forbidden_patterns") or []
    ]
    guidelines = [str(item) for item in (raw.get("team_guidelines") or []) if str(item).strip()]
    return CodingStandards(
        version=int(raw.get("version") or 1),
        rules=dict(raw.get("rules") or {}),
        forbidden_patterns=patterns,
        naming=dict(raw.get("naming") or {}),
        team_guidelines=guidelines,
    )


# Standard namespaces / schemas that must not trip the hardcoded-URL rule.
_URL_ALLOWLIST_RE = re.compile(
    r"^https?://(?:"
    r"www\.w3\.org/"
    r"|hl7\.org/"
    r"|schemas\.xmlsoap\.org/"
    r"|purl\.org/"
    r"|xmlns\."
    r")",
    re.IGNORECASE,
)
# Avoid treating the // in https:// as a line comment.
_JS_LINE_COMMENT_RE = re.compile(r"(?<!:)//.*?$", re.MULTILINE)
_JS_BLOCK_COMMENT_RE = re.compile(r"/\*.*?\*/", re.DOTALL)


class WorkspaceLinter:
    def __init__(
        self,
        standards: CodingStandards,
        *,
        profile: LintProfile = "standard",
    ) -> None:
        self.standards = standards
        self.profile: LintProfile = profile
        self._forbidden = [
            (re.compile(item.pattern), item.message) for item in standards.forbidden_patterns
        ]
        key_pat = standards.rules.get("channel_map_key_pattern")
        self._channel_map_key_re = re.compile(str(key_pat)) if key_pat else None
        self._channel_map_put_re = re.compile(
            r"channelMap\s*\.\s*put\s*\(\s*['\"]([^'\"]+)['\"]",
            re.IGNORECASE,
        )
        self._url_find_re = re.compile(r"https?://[^\s'\"]+", re.IGNORECASE)

    @classmethod
    def from_yaml(cls, path: Path, *, profile: LintProfile = "standard") -> WorkspaceLinter:
        return cls(load_coding_standards(path), profile=profile)

    def lint_workspace(self, workspace: Path) -> LintReport:
        findings: list[LintFinding] = []
        files_scanned = 0
        channels_root = workspace / "channels"
        if channels_root.is_dir():
            for channel_dir in sorted(p for p in channels_root.iterdir() if p.is_dir()):
                channel_report = self.lint_channel_dir(channel_dir, workspace=workspace)
                findings.extend(channel_report.findings)
                files_scanned += channel_report.files_scanned

        # Lint code template libraries even when no channels/ tree exists.
        templates_root = workspace / "code_templates"
        if templates_root.is_dir():
            for lib_dir in sorted(p for p in templates_root.iterdir() if p.is_dir()):
                for js_file in sorted(lib_dir.rglob("*.js")):
                    if _is_convenience_js(js_file):
                        continue
                    files_scanned += 1
                    findings.extend(self._lint_js_file(js_file, workspace))

        global_root = workspace / "global_scripts"
        if global_root.is_dir():
            for js_file in sorted(global_root.glob("*.js")):
                files_scanned += 1
                findings.extend(self._lint_js_file(js_file, workspace))

        if files_scanned == 0:
            findings.append(
                LintFinding(
                    path=_rel(workspace, workspace),
                    rule="no_scripts_scanned",
                    severity="warning",
                    message=(
                        "No channel, code-template, or global-script files found to lint. "
                        "Pull a workspace first (mirthcraft pull) before treating "
                        "validate as a clean pass."
                    ),
                )
            )

        errors = [f for f in findings if f.severity == "error"]
        # Empty workspaces must not report ok=True (false confidence for agents).
        ok = len(errors) == 0 and files_scanned > 0
        return LintReport(ok=ok, findings=findings, files_scanned=files_scanned)

    def lint_channel_dir(
        self, channel_dir: Path, *, workspace: Path | None = None
    ) -> LintReport:
        root = workspace or channel_dir.parent.parent
        findings = self._lint_channel_dir(channel_dir, root)
        files_scanned = 0
        for js_file in sorted(channel_dir.rglob("*.js")):
            if _is_convenience_js(js_file):
                continue
            files_scanned += 1
            findings.extend(self._lint_js_file(js_file, root))
        errors = [f for f in findings if f.severity == "error"]
        return LintReport(ok=len(errors) == 0, findings=findings, files_scanned=files_scanned)

    def lint_text(self, text: str, *, path: str = "<memory>") -> list[LintFinding]:
        return self._lint_js_content(text, path)

    def _lint_channel_dir(self, channel_dir: Path, workspace: Path) -> list[LintFinding]:
        findings: list[LintFinding] = []
        rel_channel = _rel(channel_dir, workspace)
        slug_pat = self.standards.naming.get("channel_slug")
        if slug_pat:
            name = channel_dir.name
            if not re.fullmatch(slug_pat.lstrip("^").rstrip("$"), name):
                findings.append(
                    LintFinding(
                        path=rel_channel,
                        rule="naming.channel_slug",
                        message=f"Channel directory {name!r} does not match naming.channel_slug",
                    )
                )
        dest_prefix = self.standards.naming.get("destination_prefix")
        dest_root = channel_dir / "scripts" / "destinations"
        if dest_prefix and dest_root.is_dir():
            for dest in dest_root.iterdir():
                if dest.is_dir() and not re.match(dest_prefix, dest.name):
                    findings.append(
                        LintFinding(
                            path=_rel(dest, workspace),
                            rule="naming.destination_prefix",
                            message=(
                                f"Destination folder {dest.name!r} must match "
                                f"{dest_prefix!r}"
                            ),
                        )
                    )

        # Structural checks against pulled/compiled base XML (when present).
        base = channel_dir / ".mirth_base.xml"
        if base.is_file():
            from mirthcraft.core.channel_compat import (
                count_destination_connectors,
                find_legacy_bad_fqcns,
            )

            raw = base.read_bytes()
            # Mirth 4.5.2 Administrator Edit requires >=1 destination.
            if (
                bool(self.standards.rules.get("require_destination_connector", True))
                and count_destination_connectors(raw) < 1
            ):
                findings.append(
                    LintFinding(
                        path=_rel(base, workspace),
                        rule="require_destination_connector",
                        message=(
                            "Channel has zero destinations. Administrator 4.5.2 "
                            "cannot Edit empty destination tables; add a destination "
                            "(no-op JavaScript Writer with `return;` is fine for "
                            "source-only flows)."
                        ),
                    )
                )
            # Always flag known-invalid legacy JS FQCNs (independent of dest rule).
            bad = find_legacy_bad_fqcns(raw)
            if bad:
                findings.append(
                    LintFinding(
                        path=_rel(base, workspace),
                        rule="forbid_legacy_javascript_fqcn",
                        message=(
                            "Channel XML uses invalid legacy FQCNs: "
                            + ", ".join(bad)
                            + ". Use com.mirth.connect.plugins.javascriptstep."
                            "JavaScriptStep."
                        ),
                    )
                )
            # Style warning: non-empty channel <description> for maintainability.
            if bool(
                self.standards.rules.get("require_channel_description", False)
            ) and not _has_channel_description(channel_dir, raw):
                findings.append(
                    LintFinding(
                        path=_rel(base, workspace),
                        rule="require_channel_description",
                        severity="warning",
                        message=(
                            "Channel description is empty. Document purpose, owner, "
                            "and data flow in the channel Description field."
                        ),
                    )
                )
        return findings

    def _lint_js_file(self, path: Path, workspace: Path) -> list[LintFinding]:
        text = path.read_text(encoding="utf-8")
        rel = _rel(path, workspace)
        findings = self._lint_js_content(text, rel)
        is_transformer = path.parent.name in {
            "source_transformer",
            "transformer",
            "response_transformer",
        } or path.parent.name.endswith("_transformer")
        if (
            self.standards.rules.get("require_try_catch_in_transformers")
            and is_transformer
            and text.strip()
            and "try" not in text
        ):
            findings.append(
                LintFinding(
                    path=rel,
                    rule="require_try_catch_in_transformers",
                    message="Transformer scripts should wrap logic in try/catch.",
                    severity="warning",
                )
            )
        if (
            self.standards.rules.get("require_logger_on_catch")
            and "catch" in text
            and "logger." not in text
        ):
            findings.append(
                LintFinding(
                    path=rel,
                    rule="require_logger_on_catch",
                    message="catch blocks should log via logger.*",
                    severity="warning",
                )
            )
        if (
            self.standards.rules.get("require_script_header_comment")
            and text.strip()
            and not _starts_with_js_comment(text)
        ):
            findings.append(
                LintFinding(
                    path=rel,
                    rule="require_script_header_comment",
                    message=(
                        "Add a brief header comment (// or /* ... */) explaining script intent."
                    ),
                    severity="warning",
                )
            )
        if self.profile == "java17_migration":
            stripped = _JS_BLOCK_COMMENT_RE.sub("", _JS_LINE_COMMENT_RE.sub("", text))
            for rule_name, regex, severity, msg in _JAVA17_MIGRATION_RULES:
                for match in regex.finditer(stripped):
                    line_no = stripped[: match.start()].count("\n") + 1
                    findings.append(
                        LintFinding(
                            path=rel,
                            line=line_no,
                            rule=rule_name,
                            severity=severity,
                            message=msg,
                        )
                    )
        return findings


    def _lint_js_content(self, text: str, path: str) -> list[LintFinding]:
        findings: list[LintFinding] = []
        # Strip block comments before line scan so // inside blocks don't confuse offsets.
        scrubbed = _JS_BLOCK_COMMENT_RE.sub(lambda m: "\n" * m.group(0).count("\n"), text)
        lines = scrubbed.splitlines()
        for line_no, line in enumerate(lines, start=1):
            code = _JS_LINE_COMMENT_RE.sub("", line)
            for pattern, message in self._forbidden:
                if "Hardcoded external URLs" in message:
                    for url in self._url_find_re.findall(code):
                        if _URL_ALLOWLIST_RE.match(url):
                            continue
                        if re.search(r"https?://(?:localhost|127\.0\.0\.1)", url, re.I):
                            continue
                        findings.append(
                            LintFinding(
                                path=path,
                                line=line_no,
                                rule="forbid_hardcoded_prod_urls",
                                message=message,
                            )
                        )
                    continue
                if pattern.search(code):
                    rule = "forbidden_pattern"
                    if "System.exit" in message:
                        rule = "forbid_system_exit"
                    elif "Hardcoded secrets" in message:
                        rule = "forbid_hardcoded_credentials"
                    findings.append(
                        LintFinding(
                            path=path,
                            line=line_no,
                            rule=rule,
                            message=message,
                        )
                    )
            if self._channel_map_key_re:
                for match in self._channel_map_put_re.finditer(code):
                    key = match.group(1)
                    if not self._channel_map_key_re.match(key):
                        findings.append(
                            LintFinding(
                                path=path,
                                line=line_no,
                                rule="channel_map_key_pattern",
                                message=(
                                    f"channelMap key {key!r} does not match "
                                    f"{self.standards.rules.get('channel_map_key_pattern')}"
                                ),
                            )
                        )
        # Tree-sitter structural syntax (MC-025/061); brace heuristics remain warnings.
        from mirthcraft.core.js_syntax import check_js_syntax

        allow_e4x = bool(self.standards.rules.get("allow_rhino_e4x", True))
        js_sev = str(self.standards.rules.get("js_syntax_severity") or "error")
        if js_sev not in {"error", "warning", "off"}:
            js_sev = "error"
        if js_sev != "off":
            findings.extend(
                check_js_syntax(
                    text,
                    path,
                    allow_rhino_e4x=allow_e4x,
                    severity=js_sev,
                )
            )
        stripped = _strip_js_noise(text)
        if stripped.strip():
            if stripped.count("{") != stripped.count("}"):
                findings.append(
                    LintFinding(
                        path=path,
                        rule="js_brace_balance",
                        message="Unbalanced curly braces in script.",
                        severity="warning",
                    )
                )
            if stripped.count("(") != stripped.count(")"):
                findings.append(
                    LintFinding(
                        path=path,
                        rule="js_paren_balance",
                        message="Unbalanced parentheses in script.",
                        severity="warning",
                    )
                )
        return findings


_CONVENIENCE_JS_NAMES = frozenset(
    {
        "source_filter.js",
        "source_transformer.js",
        "source_response_transformer.js",
        "filter.js",
        "transformer.js",
        "response_transformer.js",
    }
)
_JS_STRING_RE = re.compile(
    r"'(?:\\.|[^'\\])*'|\"(?:\\.|[^\"\\])*\"|`(?:\\.|[^`\\])*`",
    re.DOTALL,
)
_JS_REGEX_LIT_RE = re.compile(r"(?<![\w$])/((?:\\.|[^/\n\\])+)/[gimsuy]*")


def _is_convenience_js(path: Path) -> bool:
    """Legacy concatenated views (ADR-0008); never authoritative for lint/compile."""
    return path.name in _CONVENIENCE_JS_NAMES


def _strip_js_noise(text: str) -> str:
    scrubbed = _JS_BLOCK_COMMENT_RE.sub(lambda m: "\n" * m.group(0).count("\n"), text)
    scrubbed = _JS_LINE_COMMENT_RE.sub("", scrubbed)
    scrubbed = _JS_STRING_RE.sub('""', scrubbed)
    scrubbed = _JS_REGEX_LIT_RE.sub('""', scrubbed)
    return scrubbed


def _starts_with_js_comment(text: str) -> bool:
    stripped = text.lstrip()
    return stripped.startswith("//") or stripped.startswith("/*")


def _has_channel_description(channel_dir: Path, base_xml: bytes) -> bool:
    meta_path = channel_dir / "channel.meta.json"
    if meta_path.is_file():
        try:
            import json

            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            if isinstance(meta, dict) and str(meta.get("description") or "").strip():
                return True
        except Exception:
            pass
    try:
        from mirthcraft.core.xml_safe import fromstring_safe, local_name

        root = fromstring_safe(base_xml)
        channel = root if local_name(root.tag) == "channel" else None
        if channel is not None:
            for child in channel:
                if local_name(child.tag) == "description":
                    return bool((child.text or "").strip())
    except Exception:
        pass
    return False


def _rel(path: Path, root: Path) -> str:
    try:
        return str(path.resolve().relative_to(root.resolve()))
    except ValueError:
        return str(path)
