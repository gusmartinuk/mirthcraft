"""Tree-sitter JavaScript syntax checks for workspace scripts (MC-025 / MC-061)."""

from __future__ import annotations

import re

import tree_sitter_javascript as tsjavascript
from tree_sitter import Language, Node, Parser

from mirthcraft.core.linter import LintFinding

_PARSER: Parser | None = None

# Rhino E4X constructs that are valid in Mirth/OIE but invalid ECMAScript.
_E4X_DEFAULT_NS_RE = re.compile(
    r"\bdefault\s+xml\s+namespace\s*=\s*(?:'[^']*'|\"[^\"]*\"|[^\s;]+)\s*;?",
    re.IGNORECASE,
)
_E4X_ATTR_RE = re.compile(r"\.@\*|\.@([A-Za-z_][\w.-]*)")
_E4X_DESC_RE = re.compile(r"\.\.([A-Za-z_][\w]*)")
_E4X_MARKER_RE = re.compile(
    r"(?:default\s+xml\s+namespace|\.@|\.\.[A-Za-z_]|\.\()",
    re.IGNORECASE,
)


def _parser() -> Parser:
    global _PARSER
    if _PARSER is None:
        language = Language(tsjavascript.language())
        _PARSER = Parser(language)
    return _PARSER


def has_rhino_e4x(text: str) -> bool:
    return bool(_E4X_MARKER_RE.search(text))


def normalize_rhino_e4x(text: str) -> str:
    """Mask Rhino E4X constructs so tree-sitter can parse surrounding JS."""

    def _replace_filters(source: str) -> str:
        out: list[str] = []
        i = 0
        while i < len(source):
            if source.startswith(".(", i):
                depth = 1
                j = i + 2
                while j < len(source) and depth:
                    ch = source[j]
                    if ch == "(":
                        depth += 1
                    elif ch == ")":
                        depth -= 1
                    j += 1
                out.append(".__e4x_filter()")
                i = j
                continue
            out.append(source[i])
            i += 1
        return "".join(out)

    def _attr(match: re.Match[str]) -> str:
        if match.group(0) == ".@*":
            return ".__e4x_attr"
        name = (match.group(1) or "x").replace(".", "_")
        return f".__e4x_attr_{name}"

    masked = _E4X_DEFAULT_NS_RE.sub("/* e4x-default-xml-namespace */", text)
    masked = _replace_filters(masked)
    masked = _E4X_ATTR_RE.sub(_attr, masked)
    masked = _E4X_DESC_RE.sub(r".__e4x_desc_\1", masked)
    return masked


def check_js_syntax(
    text: str,
    path: str,
    *,
    allow_rhino_e4x: bool = True,
    severity: str = "error",
) -> list[LintFinding]:
    """Return findings for ERROR / missing nodes in JS source."""
    if not text.strip():
        return []
    source = normalize_rhino_e4x(text) if allow_rhino_e4x else text
    tree = _parser().parse(source.encode("utf-8"))
    findings: list[LintFinding] = []
    stack: list[Node] = [tree.root_node]
    while stack:
        node = stack.pop()
        if node.type == "ERROR" or node.is_missing:
            row, _col = node.start_point
            detail = "missing token" if node.is_missing else "syntax error"
            findings.append(
                LintFinding(
                    path=path,
                    line=row + 1,
                    rule="js_syntax",
                    severity=severity,
                    message=f"JavaScript {detail} near line {row + 1}",
                )
            )
        stack.extend(reversed(node.children))
    return findings
