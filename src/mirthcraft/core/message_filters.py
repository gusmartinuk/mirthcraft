"""Shared fail-closed filters for Mirth message list/count tools (ADR-0012)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

ALLOWED_STATUSES = frozenset(
    {"SENT", "ERROR", "RECEIVED", "FILTERED", "QUEUED", "TRANSFORMED"}
)
ALLOWED_KEYS = frozenset(
    {
        "channel_id",
        "status",
        "since",
        "until",
        "text",
        "control_id",
        "include_content",
        "limit",
        "offset",
        "require_since",
        # Trap aliases (declared on MCP tools so pydantic cannot strip them silently).
        "start_date",
        "end_date",
        "startDate",
        "endDate",
        "maxResults",
        "patient_id",
    }
)
# MCP SDK builds ArgModels with extra="ignore", so undeclared keys never reach the
# tool body. Declare these traps on the tool signature and reject when set (ADR-0012).
FORBIDDEN_ALIAS_HINTS: dict[str, str] = {
    "start_date": "since",
    "end_date": "until",
    "startDate": "since",
    "endDate": "until",
    "from_date": "since",
    "date_from": "since",
    "beginDate": "since",
    "start": "since",
    "till": "until",
    "maxResults": "limit",
    "patient_id": "text (patient_id is not a Mirth message filter)",
}
MAX_LIMIT = 100
DEFAULT_LIMIT = 20
MAX_CALL_CHARS = 256 * 1024
_RELATIVE_RE = re.compile(r"^(\d+)\s*([hdw])$", re.IGNORECASE)
# Mirth 4.5.2 rejected bare Z / date-only; numeric offset works.
_MIRTH_DT = "%Y-%m-%dT%H:%M:%S.%f%z"


class MessageFilterError(ValueError):
    """Raised for unknown keys, bad dates, or policy violations."""


def reject_forbidden_aliases(**aliases: Any) -> None:
    """Fail closed when a known-bad filter alias is present (non-None)."""
    used = [key for key, value in aliases.items() if value is not None]
    if not used:
        return
    hints = ", ".join(
        f"{key} -> use {FORBIDDEN_ALIAS_HINTS.get(key, 'a supported filter')}"
        for key in sorted(used)
    )
    raise MessageFilterError(
        "Unsupported filter key(s): "
        + hints
        + ". Mirth silently ignores unknown query params; MirthCraft refuses them."
    )


@dataclass(frozen=True)
class MessageQueryFilters:
    channel_id: str
    statuses: tuple[str, ...] = ()
    start_date: str | None = None
    end_date: str | None = None
    text_search: str | None = None
    include_content: bool = False
    limit: int = DEFAULT_LIMIT
    offset: int = 0
    timezone: str = "Etc/UTC"
    since_raw: str | None = None
    until_raw: str | None = None
    mirth_params: dict[str, Any] = field(default_factory=dict)

    def as_httpx_params(self) -> list[tuple[str, str]]:
        """Build query pairs Mirth understands (repeatable status)."""
        pairs: list[tuple[str, str]] = [
            ("limit", str(self.limit)),
            ("offset", str(self.offset)),
            ("includeContent", "true" if self.include_content else "false"),
        ]
        if self.start_date:
            pairs.append(("startDate", self.start_date))
        if self.end_date:
            pairs.append(("endDate", self.end_date))
        if self.text_search:
            pairs.append(("textSearch", self.text_search))
        for status in self.statuses:
            pairs.append(("status", status))
        return pairs

    def as_count_params(self) -> list[tuple[str, str]]:
        """Count endpoint: same filters without pagination/content."""
        pairs: list[tuple[str, str]] = []
        if self.start_date:
            pairs.append(("startDate", self.start_date))
        if self.end_date:
            pairs.append(("endDate", self.end_date))
        if self.text_search:
            pairs.append(("textSearch", self.text_search))
        for status in self.statuses:
            pairs.append(("status", status))
        return pairs


def _format_mirth(dt: datetime) -> str:
    aware = dt.astimezone(UTC)
    # Mirth wants three fractional digits + +0000 (not Z).
    return aware.strftime("%Y-%m-%dT%H:%M:%S.") + f"{int(aware.microsecond / 1000):03d}+0000"


def _parse_absolute(value: str) -> datetime:
    text = value.strip()
    candidates = [
        text,
        text.replace("Z", "+0000"),
        text.replace("Z", "+00:00"),
    ]
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        candidates.append(f"{text}T00:00:00+00:00")
    for candidate in candidates:
        for fmt in (
            "%Y-%m-%dT%H:%M:%S.%f%z",
            "%Y-%m-%dT%H:%M:%S%z",
            "%Y-%m-%dT%H:%M:%S.%f",
            "%Y-%m-%dT%H:%M:%S",
            "%Y-%m-%d",
        ):
            try:
                parsed = datetime.strptime(candidate, fmt)
            except ValueError:
                continue
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=UTC)
            return parsed.astimezone(UTC)
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=UTC)
        return parsed.astimezone(UTC)
    except ValueError as exc:
        raise MessageFilterError(f"Invalid date value: {value!r}") from exc


def resolve_time_bound_dt(value: str | None, *, end_of_day: bool = False) -> datetime | None:
    """Parse a since/until token to an aware UTC datetime (or None)."""
    if value is None:
        return None
    raw = str(value).strip()
    if not raw:
        return None
    now = datetime.now(UTC)
    lower = raw.lower()
    if lower in {"today"}:
        start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        if end_of_day:
            return start + timedelta(days=1) - timedelta(milliseconds=1)
        return start
    if lower in {"yesterday"}:
        day = (now - timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        if end_of_day:
            return day + timedelta(days=1) - timedelta(milliseconds=1)
        return day
    match = _RELATIVE_RE.fullmatch(raw.replace(" ", ""))
    if match:
        amount = int(match.group(1))
        unit = match.group(2).lower()
        delta = {
            "h": timedelta(hours=amount),
            "d": timedelta(days=amount),
            "w": timedelta(weeks=amount),
        }[unit]
        return now - delta
    return _parse_absolute(raw)


def resolve_time_bound(value: str | None, *, end_of_day: bool = False) -> str | None:
    dt = resolve_time_bound_dt(value, end_of_day=end_of_day)
    return _format_mirth(dt) if dt is not None else None


def _normalize_statuses(status: Any) -> tuple[str, ...]:
    if status is None:
        return ()
    if isinstance(status, str):
        parts = [p.strip() for p in status.split(",") if p.strip()]
    elif isinstance(status, (list, tuple, set)):
        parts = [str(p).strip() for p in status if str(p).strip()]
    else:
        raise MessageFilterError(f"Invalid status type: {type(status).__name__}")
    out: list[str] = []
    for part in parts:
        upper = part.upper()
        if upper not in ALLOWED_STATUSES:
            raise MessageFilterError(
                f"Invalid status {part!r}; allowed: {', '.join(sorted(ALLOWED_STATUSES))}"
            )
        if upper not in out:
            out.append(upper)
    return tuple(out)


def _cap_limit(limit: Any) -> int:
    """Cap high limits; reject non-positive / non-integer (MC-128)."""
    try:
        value = int(limit)
    except (TypeError, ValueError) as exc:
        raise MessageFilterError(f"Invalid limit: {limit!r}") from exc
    if value <= 0:
        raise MessageFilterError(
            f"limit must be >= 1 (got {value}); refusing silent clamp"
        )
    return min(value, MAX_LIMIT)


def _normalize_offset(offset: Any) -> int:
    """Accept offset >= 0; reject negatives / non-integers (MC-128)."""
    try:
        value = int(offset)
    except (TypeError, ValueError) as exc:
        raise MessageFilterError(f"Invalid offset: {offset!r}") from exc
    if value < 0:
        raise MessageFilterError(
            f"offset must be >= 0 (got {value}); refusing silent clamp"
        )
    return value


def build_message_filters(
    *,
    channel_id: str,
    status: Any = None,
    since: str | None = None,
    until: str | None = None,
    text: str | None = None,
    control_id: str | None = None,
    include_content: bool = False,
    limit: int = DEFAULT_LIMIT,
    offset: int = 0,
    require_since: bool = False,
    extra: dict[str, Any] | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    startDate: str | None = None,
    endDate: str | None = None,
    maxResults: int | None = None,
    patient_id: str | None = None,
) -> MessageQueryFilters:
    """Validate caller filters and produce Mirth-safe params."""
    reject_forbidden_aliases(
        start_date=start_date,
        end_date=end_date,
        startDate=startDate,
        endDate=endDate,
        maxResults=maxResults,
        patient_id=patient_id,
    )
    if extra:
        # Trap aliases inside extra still reject with hints.
        trap = {k: extra[k] for k in FORBIDDEN_ALIAS_HINTS if k in extra}
        if trap:
            reject_forbidden_aliases(**trap)
        unknown = sorted(set(extra) - ALLOWED_KEYS)
        if unknown:
            raise MessageFilterError(
                "Unknown filter key(s): "
                + ", ".join(unknown)
                + ". Mirth silently ignores unknown query params; MirthCraft refuses them."
            )

    channel = (channel_id or "").strip()
    if not channel:
        raise MessageFilterError("channel_id is required")

    if require_since and not (since and str(since).strip()):
        raise MessageFilterError(
            "since is required under this policy profile (unbounded message history scans "
            "are not allowed)"
        )

    start_dt = resolve_time_bound_dt(since, end_of_day=False)
    end_dt = resolve_time_bound_dt(until, end_of_day=True)
    if start_dt is not None and end_dt is not None and end_dt < start_dt:
        raise MessageFilterError(
            f"until must be on or after since (got since={since!r}, until={until!r})"
        )
    start = _format_mirth(start_dt) if start_dt is not None else None
    end = _format_mirth(end_dt) if end_dt is not None else None
    # Prefer explicit text; control_id is a convenience alias for textSearch.
    text_search: str | None = None
    if text and str(text).strip():
        text_search = str(text).strip()
    elif control_id and str(control_id).strip():
        text_search = str(control_id).strip()

    statuses = _normalize_statuses(status)
    capped = _cap_limit(limit)
    off = _normalize_offset(offset)

    filters = MessageQueryFilters(
        channel_id=channel,
        statuses=statuses,
        start_date=start,
        end_date=end,
        text_search=text_search,
        include_content=bool(include_content),
        limit=capped,
        offset=off,
        since_raw=since,
        until_raw=until,
    )
    return filters
