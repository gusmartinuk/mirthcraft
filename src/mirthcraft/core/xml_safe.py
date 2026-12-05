"""Hardened lxml helpers (XXE / entity expansion / network disabled)."""

from __future__ import annotations

from lxml import etree

SAFE_PARSER = etree.XMLParser(
    resolve_entities=False,
    no_network=True,
    huge_tree=False,
    recover=False,
)


def fromstring_safe(data: bytes | str) -> etree._Element:
    payload = data.encode("utf-8") if isinstance(data, str) else data
    return etree.fromstring(payload, parser=SAFE_PARSER)


def local_name(tag: object) -> str:
    if isinstance(tag, bytes):
        tag = tag.decode("utf-8", errors="replace")
    if isinstance(tag, etree.QName):
        return tag.localname
    text = str(tag)
    if "}" in text:
        return text.rsplit("}", 1)[-1]
    return text
