"""Synthetic test scenario runner (MLLP / HL7) for DEV and TEST labs."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field

from mirthcraft.client.mirth_api import MirthClient
from mirthcraft.core.mllp import ack_is_accept, send_hl7_mllp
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


def resolve_scenario_file(
    workspace: Path,
    *,
    channel_dir: str | None = None,
    scenarios_path: str | None = None,
) -> Path:
    if scenarios_path:
        path = Path(scenarios_path)
        if not path.is_absolute():
            for candidate in (
                Path.cwd() / path,
                workspace / path,
                workspace / "channels" / path,
            ):
                if candidate.is_file():
                    return candidate.resolve()
        if path.is_file():
            return path.resolve()
        raise FileNotFoundError(f"scenarios file not found: {scenarios_path}")

    if channel_dir:
        base = Path(channel_dir)
        if not base.is_absolute():
            under = workspace / "channels" / channel_dir
            base = under if under.is_dir() else workspace / channel_dir
        candidate = base / "tests" / "scenarios.yaml"
        if candidate.is_file():
            return candidate.resolve()
        raise FileNotFoundError(f"No scenarios.yaml under {base}")

    raise ValueError("Provide channel_dir or scenarios_path")


def _load_message(spec: ScenarioSpec, scenarios_file: Path) -> bytes:
    if spec.message is not None:
        return spec.message.encode("utf-8")
    if not spec.message_file:
        raise ValueError(f"Scenario {spec.name!r} needs message or message_file")
    msg_path = Path(spec.message_file)
    if not msg_path.is_absolute():
        for root in (scenarios_file.parent, scenarios_file.parent.parent, Path.cwd()):
            candidate = root / msg_path
            if candidate.is_file():
                return candidate.read_bytes()
        # Also allow repo fixtures path relative to package root
        pkg_root = Path(__file__).resolve().parents[3]
        fixture = pkg_root / "tests" / "fixtures" / msg_path.name
        if fixture.is_file():
            return fixture.read_bytes()
        raise FileNotFoundError(f"message_file not found: {spec.message_file}")
    return msg_path.read_bytes()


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

    effective_host = host or spec.host
    effective_port = port or spec.port
    message = _load_message(spec, path)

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
