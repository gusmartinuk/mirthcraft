"""Tree-sitter JavaScript syntax checks for workspace scripts (MC-025)."""

from __future__ import annotations

import tree_sitter_javascript as tsjavascript
from tree_sitter import Language, Node, Parser

from mirthcraft.core.linter import LintFinding

_PARSER: Parser | None = None


def _parser() -> Parser:
    global _PARSER
    if _PARSER is None:
        language = Language(tsjavascript.language())
        _PARSER = Parser(language)
    return _PARSER


def check_js_syntax(text: str, path: str) -> list[LintFinding]:
    """Return error findings for ERROR / missing nodes in JS source."""
    if not text.strip():
        return []
    tree = _parser().parse(text.encode("utf-8"))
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
                    severity="error",
                    message=f"JavaScript {detail} near line {row + 1}",
                )
            )
        stack.extend(reversed(node.children))
    return findings
