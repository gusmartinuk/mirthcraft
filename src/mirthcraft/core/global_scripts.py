"""Parse / patch Mirth server globalScripts XStream ``<map>`` XML."""

from __future__ import annotations

from typing import Any

from lxml import etree

from mirthcraft.core.xml_safe import fromstring_safe, local_name

# Mirth UI / API keys → workspace file basenames (no .js).
SCRIPT_KEY_TO_SLUG: dict[str, str] = {
    "Deploy": "deploy",
    "Undeploy": "undeploy",
    "Preprocessor": "preprocessor",
    "Postprocessor": "postprocessor",
}

SLUG_TO_SCRIPT_KEY: dict[str, str] = {v: k for k, v in SCRIPT_KEY_TO_SLUG.items()}


def slug_for_key(key: str) -> str:
    return SCRIPT_KEY_TO_SLUG.get(key, key.strip().lower().replace(" ", "_"))


def parse_global_scripts_map(xml: bytes | str) -> dict[str, str]:
    """Return Mirth key → script body from ``GET /api/server/globalScripts`` XML."""
    root = fromstring_safe(xml.encode("utf-8") if isinstance(xml, str) else xml)
    if local_name(root.tag) != "map":
        raise ValueError(f"Expected <map> root for globalScripts, got <{local_name(root.tag)}>")
    out: dict[str, str] = {}
    for entry in root:
        if local_name(entry.tag) != "entry":
            continue
        strings = [c for c in entry if local_name(c.tag) == "string"]
        if len(strings) < 2:
            continue
        key = (strings[0].text or "").strip()
        if not key:
            continue
        out[key] = strings[1].text or ""
    return out


def patch_global_scripts_map(
    base_xml: bytes | str,
    scripts_by_slug: dict[str, str],
) -> bytes:
    """Patch script bodies in ``.mirth_base.xml`` by workspace slug; preserve map order."""
    root = fromstring_safe(base_xml.encode("utf-8") if isinstance(base_xml, str) else base_xml)
    if local_name(root.tag) != "map":
        raise ValueError(f"Expected <map> root for globalScripts, got <{local_name(root.tag)}>")

    by_key: dict[str, str] = {}
    for slug, body in scripts_by_slug.items():
        key = SLUG_TO_SCRIPT_KEY.get(slug, slug)
        by_key[key] = body

    for entry in root:
        if local_name(entry.tag) != "entry":
            continue
        strings = [c for c in entry if local_name(c.tag) == "string"]
        if len(strings) < 2:
            continue
        key = (strings[0].text or "").strip()
        if key in by_key:
            strings[1].text = by_key[key]

    return etree.tostring(root, encoding="utf-8", xml_declaration=True)


def scripts_meta(scripts_by_key: dict[str, str]) -> list[dict[str, Any]]:
    """Stable meta rows for ``global_scripts.meta.json``."""
    rows: list[dict[str, Any]] = []
    for key in sorted(scripts_by_key.keys(), key=lambda k: slug_for_key(k)):
        slug = slug_for_key(key)
        rows.append({"key": key, "slug": slug, "file": f"{slug}.js"})
    return rows
