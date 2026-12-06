"""Channel XML compatibility checks for dual-lab Mirth / OIE targets."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from mirthcraft.core.xml_safe import fromstring_safe, local_name

# FQCNs that appear in hand-written / old demo XML but are not real XStream aliases.
LEGACY_BAD_FQCN_MARKERS: tuple[str, ...] = (
    "com.mirth.connect.model.transformers.JavaScriptStep",
    "com.mirth.connect.model.filters.JavaScriptFilter",
    "com.mirth.connect.model.filters.JavaScriptRule",
)

_VERSION_RE = re.compile(r"^(\d+)\.(\d+)(?:\.(\d+))?")


def parse_mirth_version(raw: str | None) -> tuple[int, int, int] | None:
    """Parse ``major.minor[.patch]`` from a Mirth/OIE version string."""
    if not raw:
        return None
    match = _VERSION_RE.search(str(raw).strip())
    if not match:
        return None
    major = int(match.group(1))
    minor = int(match.group(2))
    patch = int(match.group(3) or 0)
    return major, minor, patch


def channel_xml_version(xml: bytes | str) -> str | None:
    """Return the top-level ``<channel version="...">`` attribute if present."""
    root = fromstring_safe(xml if isinstance(xml, bytes) else xml.encode("utf-8"))
    channel = root if local_name(root.tag) == "channel" else None
    if channel is None:
        for elem in root.iter():
            if local_name(elem.tag) == "channel":
                channel = elem
                break
    if channel is None:
        return None
    return channel.get("version")


def count_destination_connectors(xml: bytes | str) -> int:
    """Count ``<connector>`` children under ``<destinationConnectors>``."""
    root = fromstring_safe(xml if isinstance(xml, bytes) else xml.encode("utf-8"))
    for elem in root.iter():
        if local_name(elem.tag) != "destinationConnectors":
            continue
        return sum(1 for child in elem if local_name(child.tag) == "connector")
    return 0


def find_legacy_bad_fqcns(xml: bytes | str) -> list[str]:
    text = xml.decode("utf-8", errors="replace") if isinstance(xml, bytes) else xml
    return [marker for marker in LEGACY_BAD_FQCN_MARKERS if marker in text]


def template_newer_than_server(
    *,
    channel_version: str | None,
    server_version: str | None,
) -> bool:
    """True when the channel XML major.minor is strictly newer than the server."""
    ch = parse_mirth_version(channel_version)
    srv = parse_mirth_version(server_version)
    if ch is None or srv is None:
        return False
    return (ch[0], ch[1]) > (srv[0], srv[1])


@dataclass(frozen=True)
class ChannelReadbackAssessment:
    ok: bool
    destination_count: int
    has_source_connector: bool
    legacy_bad_fqcns: list[str]
    detail: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "destination_count": self.destination_count,
            "has_source_connector": self.has_source_connector,
            "legacy_bad_fqcns": list(self.legacy_bad_fqcns),
            "detail": self.detail,
        }


def assess_channel_readback(xml: bytes | str) -> ChannelReadbackAssessment:
    """Heuristic validity after push: empty connectors / legacy FQCNs fail."""
    root = fromstring_safe(xml if isinstance(xml, bytes) else xml.encode("utf-8"))
    channel = root if local_name(root.tag) == "channel" else None
    if channel is None:
        for elem in root.iter():
            if local_name(elem.tag) == "channel":
                channel = elem
                break
    if channel is None:
        return ChannelReadbackAssessment(
            ok=False,
            destination_count=0,
            has_source_connector=False,
            legacy_bad_fqcns=[],
            detail="Read-back XML missing <channel> root",
        )

    has_source = False
    source_has_properties = False
    for child in channel:
        if local_name(child.tag) != "sourceConnector":
            continue
        has_source = True
        for sch in child:
            if local_name(sch.tag) == "properties":
                # Empty <properties/> or missing transport class is a fallback/invalid shape.
                if sch.get("class") or len(list(sch)) > 0:
                    source_has_properties = True
                break
        break

    dest_count = count_destination_connectors(xml)
    bad = find_legacy_bad_fqcns(xml)
    problems: list[str] = []
    if not has_source:
        problems.append("missing <sourceConnector>")
    elif not source_has_properties:
        problems.append("sourceConnector has empty/missing properties (likely invalid fallback)")
    if dest_count < 1:
        problems.append("zero destinations (Administrator Edit breaks on Mirth 4.5.2)")
    if bad:
        problems.append("legacy invalid FQCNs: " + ", ".join(bad))

    ok = not problems
    return ChannelReadbackAssessment(
        ok=ok,
        destination_count=dest_count,
        has_source_connector=has_source and source_has_properties,
        legacy_bad_fqcns=bad,
        detail="; ".join(problems) if problems else None,
    )


def server_version_from_about(about: dict[str, Any] | None) -> str | None:
    """Extract a version string from ``GET /api/server/about`` JSON shapes."""
    if not about:
        return None
    for key in ("mirthVersion", "version", "serverVersion", "connectVersion"):
        value = about.get(key)
        if value is not None and str(value).strip():
            return str(value).strip()
    # Nested maps sometimes wrap scalars.
    for key, value in about.items():
        if (
            isinstance(value, str)
            and "version" in key.lower()
            and parse_mirth_version(value)
        ):
            return value.strip()
    return None
