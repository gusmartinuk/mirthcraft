"""Channel deploy / control helpers (DEV policy)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from mirthcraft.client.mirth_api import MirthApiError, MirthClient

ControlAction = Literal["start", "stop", "pause", "resume", "halt"]
DeployAction = Literal["deploy", "undeploy"]


class LifecycleResult(BaseModel):
    ok: bool
    action: str
    channel_ids: list[str] = Field(default_factory=list)
    target: str | None = None
    dry_run: bool = True
    detail: str | None = None
    states: list[dict[str, Any]] = Field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return self.model_dump()


async def deploy_channels(
    client: MirthClient,
    channel_ids: list[str],
    *,
    undeploy: bool = False,
    return_errors: bool = True,
    dry_run: bool = True,
) -> LifecycleResult:
    ids = [cid for cid in channel_ids if cid]
    if not ids:
        return LifecycleResult(
            ok=False,
            action="undeploy" if undeploy else "deploy",
            target=client.profile.key,
            dry_run=dry_run,
            detail="channel_ids required",
        )
    action: DeployAction = "undeploy" if undeploy else "deploy"
    if dry_run:
        return LifecycleResult(
            ok=True,
            action=action,
            channel_ids=ids,
            target=client.profile.key,
            dry_run=True,
            detail="Dry-run only; server not modified",
        )
    try:
        if undeploy:
            await client.undeploy_channels(ids, return_errors=return_errors)
        else:
            await client.deploy_channels(ids, return_errors=return_errors)
    except (MirthApiError, PermissionError) as exc:
        detail = (
            f"MirthApiError status={exc.status_code}: {exc}"
            if isinstance(exc, MirthApiError)
            else str(exc)
        )
        return LifecycleResult(
            ok=False,
            action=action,
            channel_ids=ids,
            target=client.profile.key,
            dry_run=False,
            detail=detail,
        )
    states = await _statuses_for(client, ids)
    return LifecycleResult(
        ok=True,
        action=action,
        channel_ids=ids,
        target=client.profile.key,
        dry_run=False,
        states=states,
    )


async def control_channel(
    client: MirthClient,
    channel_id: str,
    action: str,
    *,
    return_errors: bool = True,
    dry_run: bool = True,
) -> LifecycleResult:
    normalized = action.strip().lower()
    if normalized not in {"start", "stop", "pause", "resume", "halt"}:
        return LifecycleResult(
            ok=False,
            action=action,
            channel_ids=[channel_id],
            target=client.profile.key,
            dry_run=dry_run,
            detail=f"Unsupported action {action!r}",
        )
    if dry_run:
        return LifecycleResult(
            ok=True,
            action=normalized,
            channel_ids=[channel_id],
            target=client.profile.key,
            dry_run=True,
            detail="Dry-run only; server not modified",
        )
    try:
        await client.control_channel(channel_id, normalized, return_errors=return_errors)
    except (MirthApiError, PermissionError) as exc:
        detail = (
            f"MirthApiError status={exc.status_code}: {exc}"
            if isinstance(exc, MirthApiError)
            else str(exc)
        )
        return LifecycleResult(
            ok=False,
            action=normalized,
            channel_ids=[channel_id],
            target=client.profile.key,
            dry_run=False,
            detail=detail,
        )
    states = await _statuses_for(client, [channel_id])
    return LifecycleResult(
        ok=True,
        action=normalized,
        channel_ids=[channel_id],
        target=client.profile.key,
        dry_run=False,
        states=states,
    )


async def _statuses_for(client: MirthClient, channel_ids: list[str]) -> list[dict[str, Any]]:
    try:
        statuses = await client.get_channel_statuses()
    except Exception:  # noqa: BLE001 — status refresh is best-effort after control
        return []
    wanted = set(channel_ids)
    out: list[dict[str, Any]] = []
    for item in statuses:
        cid = str(item.get("channelId") or item.get("channel_id") or item.get("id") or "")
        if cid in wanted:
            out.append(
                {
                    "channel_id": cid,
                    "name": item.get("name"),
                    "state": item.get("state") or item.get("deployedState"),
                }
            )
    return out
