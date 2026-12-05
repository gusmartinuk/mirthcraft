"""Tree-sitter JavaScript syntax checks for workspace scripts (MC-025 / MC-061 / MC-084)."""

from __future__ import annotations

import re
from collections.abc import Callable
from re import Match

import tree_sitter_javascript as tsjavascript
from tree_sitter import Language, Node, Parser

from mirthcraft.core.linter import LintFinding

_PARSER: Parser | None = None

# Rhino E4X constructs that are valid in Mirth/OIE but invalid ECMAScript.
_E4X_DEFAULT_NS_RE = re.compile(
    r"\bdefault\s+xml\s+namespace\s*=\s*(?:'[^']*'|\"[^\"]*\"|[^\s;]+)\s*;?",
    re.IGNORECASE,
)
_E4X_ATTR_NAME_RE = re.compile(r"\.@\*|\.@([A-Za-z_][\w.-]*)")
_E4X_ATTR_BRACKET_RE = re.compile(r'\.@\[[\'"][^\'"]+[\'"]\]|\.@\[[^\]]+\]')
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


def _string_or_comment_mask(source: str) -> list[bool]:
    """True where characters are inside strings or comments (skip E4X rewrites)."""
    masked = [False] * len(source)
    i = 0
    n = len(source)
    while i < n:
        ch = source[i]
        nxt = source[i + 1] if i + 1 < n else ""
        if ch == "/" and nxt == "/":
            while i < n and source[i] != "\n":
                masked[i] = True
                i += 1
            continue
        if ch == "/" and nxt == "*":
            masked[i] = True
            masked[i + 1] = True
            i += 2
            while i < n:
                masked[i] = True
                if source[i] == "*" and i + 1 < n and source[i + 1] == "/":
                    masked[i + 1] = True
                    i += 2
                    break
                i += 1
            continue
        if ch in {'"', "'"}:
            quote = ch
            masked[i] = True
            i += 1
            while i < n:
                masked[i] = True
                if source[i] == "\\" and i + 1 < n:
                    masked[i + 1] = True
                    i += 2
                    continue
                if source[i] == quote:
                    i += 1
                    break
                i += 1
            continue
        i += 1
    return masked


def _replace_filters(source: str, in_string: list[bool]) -> str:
    out: list[str] = []
    i = 0
    n = len(source)
    while i < n:
        if not in_string[i] and source.startswith(".(", i):
            depth = 1
            j = i + 2
            newlines = 0
            closed = False
            while j < n and depth:
                if source[j] == "\n":
                    newlines += 1
                if in_string[j]:
                    j += 1
                    continue
                ch = source[j]
                if ch == "(":
                    depth += 1
                elif ch == ")":
                    depth -= 1
                    if depth == 0:
                        closed = True
                        j += 1
                        break
                j += 1
            if not closed:
                # Leave untouched so tree-sitter can flag the unclosed paren.
                out.append(source[i])
                i += 1
                continue
            out.append(".__e4x_filter()")
            out.append("\n" * newlines)
            i = j
            continue
        out.append(source[i])
        i += 1
    return "".join(out)


def _apply_outside(
    pattern: re.Pattern[str],
    repl_fn: Callable[[Match[str]], str],
    source: str,
) -> str:
    mask = _string_or_comment_mask(source)
    pieces: list[str] = []
    last = 0
    for match in pattern.finditer(source):
        if mask[match.start()]:
            continue
        pieces.append(source[last : match.start()])
        pieces.append(repl_fn(match))
        last = match.end()
    pieces.append(source[last:])
    return "".join(pieces)


def normalize_rhino_e4x(text: str) -> str:
    """Mask Rhino E4X constructs so tree-sitter can parse surrounding JS."""

    def _attr(match: Match[str]) -> str:
        if match.group(0) == ".@*":
            return ".__e4x_attr"
        name = (match.group(1) or "x").replace(".", "_")
        return f".__e4x_attr_{name}"

    in_string = _string_or_comment_mask(text)
    pieces: list[str] = []
    last = 0
    for match in _E4X_DEFAULT_NS_RE.finditer(text):
        if in_string[match.start()]:
            continue
        pieces.append(text[last : match.start()])
        pieces.append("/* e4x-default-xml-namespace */")
        last = match.end()
    pieces.append(text[last:])
    masked = "".join(pieces)

    in_string = _string_or_comment_mask(masked)
    masked = _replace_filters(masked, in_string)
    masked = _apply_outside(
        _E4X_ATTR_BRACKET_RE, lambda _m: ".__e4x_attr_bracket", masked
    )
    masked = _apply_outside(_E4X_ATTR_NAME_RE, _attr, masked)
    masked = _apply_outside(
        _E4X_DESC_RE, lambda m: f".__e4x_desc_{m.group(1)}", masked
    )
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
