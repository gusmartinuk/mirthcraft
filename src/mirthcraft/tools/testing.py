"""Synthetic test scenario runner (MLLP / HL7) for DEV and TEST labs."""

from __future__ import annotations

import asyncio
from collections.abc import Collection
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field

from mirthcraft.client.mirth_api import MirthClient
from mirthcraft.config import DEFAULT_TEST_HOSTS
from mirthcraft.core.mllp import ack_is_accept, send_hl7_mllp
from mirthcraft.core.paths import ensure_under, fixtures_root, resolve_readable_file
from mirthcraft.core.redactor import Redactor


class ScenarioSpec(BaseModel):
    name: str
    transport: str = "mllp"
    host: str = "127.0.0.1"
    port: int = 16661
    message_file: str | None = None
    message: str | None = None
    expect_ack: bool = True
    channel_id: str | None = None
    timeout_seconds: float = 10.0


class ScenarioFile(BaseModel):
    scenarios: list[ScenarioSpec] = Field(default_factory=list)


class ScenarioRunResult(BaseModel):
    ok: bool
    scenario: str
    transport: str
    host: str
    port: int
    bytes_sent: int = 0
    ack: str | None = None
    ack_accepted: bool | None = None
    detail: str | None = None
    channel_id: str | None = None
    stats_before: dict[str, Any] | None = None
    stats_after: dict[str, Any] | None = None

    def as_dict(self) -> dict[str, Any]:
        return self.model_dump()


def load_scenarios(path: Path) -> list[ScenarioSpec]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return ScenarioFile.model_validate(raw).scenarios


def assert_allowed_test_host(
    host: str, allowed: Collection[str] | None = None
) -> str:
    normalized = host.strip().lower()
    allow = {h.strip().lower() for h in (allowed or DEFAULT_TEST_HOSTS) if h}
    if normalized not in allow:
        raise PermissionError(
            f"MLLP host {host!r} not in allowlist {sorted(allow)}. "
            "Set profile allowed_test_hosts for lab hosts only."
        )
    return normalized


def resolve_scenario_file(
    workspace: Path,
    *,
    channel_dir: str | None = None,
    scenarios_path: str | None = None,
) -> Path:
    workspace = workspace.resolve()
    if scenarios_path:
        raw = Path(scenarios_path)
        candidates: list[Path] = []
        if raw.is_absolute():
            candidates.append(raw)
        else:
            candidates.extend(
                [
                    workspace / scenarios_path,
                    workspace / "channels" / scenarios_path,
                ]
            )
        for candidate in candidates:
            try:
                path = ensure_under(candidate, workspace, label="scenarios_path")
            except PermissionError:
                continue
            if path.is_file():
                return path
        raise FileNotFoundError(
            f"scenarios file not found under workspace: {scenarios_path}"
        )

    if channel_dir:
        raw = Path(channel_dir)
        if raw.is_absolute():
            base = ensure_under(raw, workspace, label="channel_dir")
        else:
            under = workspace / "channels" / channel_dir
            alt = workspace / channel_dir
            if under.is_dir():
                base = ensure_under(under, workspace, label="channel_dir")
            elif alt.is_dir():
                base = ensure_under(alt, workspace, label="channel_dir")
            else:
                raise FileNotFoundError(
                    f"Channel directory not found under workspace: {channel_dir}"
                )
        if not base.is_dir():
            raise FileNotFoundError(f"Channel directory not found: {base}")
        candidate = ensure_under(
            base / "tests" / "scenarios.yaml", workspace, label="scenarios.yaml"
        )
        if candidate.is_file():
            return candidate
        raise FileNotFoundError(f"No scenarios.yaml under {base}")

    raise ValueError("Provide channel_dir or scenarios_path")


def _load_message(spec: ScenarioSpec, scenarios_file: Path, workspace: Path) -> bytes:
    if spec.message is not None:
        return spec.message.encode("utf-8")
    if not spec.message_file:
        raise ValueError(f"Scenario {spec.name!r} needs message or message_file")

    # Relative message_file may live next to scenarios.yaml (under workspace)
    # or resolve into the repo tests/fixtures allowlist (editable checkout).
    rel = Path(spec.message_file)
    fixtures = fixtures_root()
    if not rel.is_absolute():
        beside = (scenarios_file.parent / rel).resolve()
        if beside.is_file():
            try:
                return ensure_under(beside, workspace, label="message_file").read_bytes()
            except PermissionError:
                if fixtures is not None:
                    try:
                        return ensure_under(
                            beside, fixtures, label="message_file"
                        ).read_bytes()
                    except PermissionError:
                        pass
    extra_roots: list[Path] = []
    if fixtures is not None:
        extra_roots.append(fixtures)
    path = resolve_readable_file(
        workspace,
        spec.message_file,
        label="message_file",
        extra_roots=extra_roots,
    )
    return path.read_bytes()


async def run_test_scenario(
    client: MirthClient | None,
    workspace: Path,
    *,
    scenario_name: str,
    channel_dir: str | None = None,
    scenarios_path: str | None = None,
    host: str | None = None,
    port: int | None = None,
    redactor: Redactor | None = None,
    allowed_hosts: Collection[str] | None = None,
) -> ScenarioRunResult:
    path = resolve_scenario_file(
        workspace, channel_dir=channel_dir, scenarios_path=scenarios_path
    )
    scenarios = {s.name: s for s in load_scenarios(path)}
    if scenario_name not in scenarios:
        known = ", ".join(sorted(scenarios)) or "(none)"
        raise KeyError(f"Unknown scenario {scenario_name!r}. Known: {known}")
    spec = scenarios[scenario_name]
    if spec.transport.lower() != "mllp":
        return ScenarioRunResult(
            ok=False,
            scenario=spec.name,
            transport=spec.transport,
            host=host or spec.host,
            port=port or spec.port,
            detail=f"Unsupported transport {spec.transport!r} (only mllp)",
        )

    effective_host = assert_allowed_test_host(host or spec.host, allowed_hosts)
    effective_port = port or spec.port
    if not (1 <= int(effective_port) <= 65535):
        raise ValueError(f"Invalid MLLP port: {effective_port}")
    message = _load_message(spec, path, workspace.resolve())

    stats_before: dict[str, Any] | None = None
    channel_id = spec.channel_id
    if client is not None and channel_id:
        try:
            stats_before = await client.get_channel_statistics(channel_id)
        except Exception as exc:  # noqa: BLE001
            stats_before = {"error": str(exc)}

    send_result = await asyncio.to_thread(
        send_hl7_mllp,
        effective_host,
        effective_port,
        message,
        timeout_seconds=spec.timeout_seconds,
    )
    ack_body = send_result.ack_body or None
    accepted = ack_is_accept(send_result.ack_body) if send_result.ack_body else False
    if redactor and ack_body:
        ack_body = redactor.redact_hl7(ack_body)

    stats_after: dict[str, Any] | None = None
    if client is not None and channel_id:
        try:
            stats_after = await client.get_channel_statistics(channel_id)
        except Exception as exc:  # noqa: BLE001
            stats_after = {"error": str(exc)}

    ok = True
    detail = None
    if spec.expect_ack and not accepted:
        ok = False
        detail = "Expected accepting MSA (AA/CA) but ACK missing or negative"

    return ScenarioRunResult(
        ok=ok,
        scenario=spec.name,
        transport=spec.transport,
        host=effective_host,
        port=effective_port,
        bytes_sent=send_result.bytes_sent,
        ack=ack_body,
        ack_accepted=accepted if send_result.ack_body else None,
        detail=detail,
        channel_id=channel_id,
        stats_before=stats_before,
        stats_after=stats_after,
    )
