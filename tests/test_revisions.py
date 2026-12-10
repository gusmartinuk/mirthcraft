"""Unit tests for MC-143: revision sync, snapshot history, semantic diff, and rollback."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import respx

from mirthcraft.client.mirth_api import MirthClient
from mirthcraft.config import (
    AppDefaults,
    EnvironmentProfile,
    PolicyProfile,
    registered_tools_for_profile,
)
from mirthcraft.core.revisions import (
    RevisionHistoryStore,
    compare_live_channels,
    diff_channel_revisions,
    diff_channel_xml_semantic,
    extract_channel_revision,
    list_channel_revisions,
    rollback_channel_revision,
    set_channel_revision,
)
from mirthcraft.core.xml_engine import XmlEngine
from mirthcraft.tools.authoring import push_channel

FIXTURE_XML = Path("tests/fixtures/sample_channel.xml")
STANDARDS = Path("config/coding_standards.yaml")
CID = "11111111-1111-1111-1111-111111111111"


def _dev_profile() -> EnvironmentProfile:
    return EnvironmentProfile(
        key="dev",
        display_name="DEV Lab",
        base_url="https://mirth.test",
        username="mirthcraft_dev",
        policy=PolicyProfile.DEV,
        verify_ssl=True,
    )


def _prod_profile() -> EnvironmentProfile:
    return EnvironmentProfile(
        key="prod",
        display_name="PROD Target",
        base_url="https://mirth.prod",
        username="mirthcraft_ro",
        policy=PolicyProfile.PROD,
        verify_ssl=True,
    )


def test_extract_and_set_revision() -> None:
    xml = FIXTURE_XML.read_bytes()
    orig = extract_channel_revision(xml)
    assert orig == 1
    patched = set_channel_revision(xml, 7)
    assert extract_channel_revision(patched) == 7


def test_revision_snapshot_store_deduplicates(tmp_path: Path) -> None:
    store = RevisionHistoryStore(tmp_path)
    xml1 = FIXTURE_XML.read_bytes()
    s1 = store.record_snapshot(CID, xml1, source="pull", target="dev")
    s1_dup = store.record_snapshot(CID, xml1, source="pull", target="dev")
    assert s1.sha256 == s1_dup.sha256
    assert len(store.list_snapshots(CID)) == 1

    xml2 = set_channel_revision(xml1, 2)
    store.record_snapshot(CID, xml2, source="post_push", target="dev")
    snaps = store.list_snapshots(CID)
    assert [s.revision for s in snaps] == [1, 2]


def test_semantic_diff_shows_readable_script_and_port_diff() -> None:
    xml1 = FIXTURE_XML.read_bytes()
    xml2 = set_channel_revision(
        xml1.replace(b"<port>6661</port>", b"<port>6672</port>").replace(
            b"return;", b"logger.info('v2');\nreturn;"
        ),
        2,
    )
    diff = diff_channel_xml_semantic(
        xml1, xml2, channel_id=CID, from_label="rev-1", to_label="rev-2"
    )
    assert diff.ok is True
    assert diff.identical is False
    assert diff.from_revision == 1
    assert diff.to_revision == 2
    assert diff.files_changed >= 1
    all_diffs = "\n".join(c.unified_diff for c in diff.changes)
    assert "6661" in all_diffs or "v2" in all_diffs
    assert "-    " in all_diffs or "+" in all_diffs


def test_prod_policy_registers_read_revision_tools_but_not_rollback() -> None:
    prod_tools = registered_tools_for_profile(_prod_profile())
    assert "list_channel_revisions" in prod_tools
    assert "diff_channel_revisions" in prod_tools
    assert "rollback_channel_revision" not in prod_tools

    dev_tools = registered_tools_for_profile(_dev_profile())
    assert "rollback_channel_revision" in dev_tools


@respx.mock
async def test_consecutive_pushes_increment_and_sync_revision_without_override(
    tmp_path: Path,
) -> None:
    """Two consecutive push_channel calls bump 1 -> 2 -> 3 cleanly without override=True."""
    server_xml = FIXTURE_XML.read_text(encoding="utf-8")
    server_rev = 1

    # Decompile initial rev 1 into local workspace
    ch_dir = XmlEngine().decompile_channel(server_xml, tmp_path)

    respx.post("https://mirth.test/api/users/_login").mock(return_value=httpx.Response(200))
    respx.post("https://mirth.test/api/users/_logout").mock(return_value=httpx.Response(204))
    respx.get("https://mirth.test/api/server/about").mock(
        return_value=httpx.Response(200, json={"version": "4.7.0"})
    )

    def _get_xml(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text=server_xml)

    def _put_xml(req: httpx.Request) -> httpx.Response:
        nonlocal server_xml, server_rev
        incoming_rev = extract_channel_revision(req.content)
        override = req.url.params.get("override") == "true"
        if not override and incoming_rev != server_rev:
            return httpx.Response(200, text="false")
        server_rev += 1
        server_xml = set_channel_revision(req.content, server_rev).decode("utf-8")
        return httpx.Response(200, text="true")

    respx.get(f"https://mirth.test/api/channels/{CID}").mock(side_effect=_get_xml)
    respx.put(f"https://mirth.test/api/channels/{CID}").mock(side_effect=_put_xml)

    post_js = ch_dir / "scripts" / "postprocessor.js"
    async with MirthClient(_dev_profile(), AppDefaults(), password="secret") as client:
        # Push #1: rev 1 -> 2
        post_js.write_text("logger.info('edit 1');\nreturn;", encoding="utf-8")
        r1 = await push_channel(
            client, tmp_path, standards_path=STANDARDS, channel_dir=str(ch_dir), dry_run=False
        )
        assert r1.ok is True
        assert r1.previous_revision == 1
        assert r1.new_revision == 2
        assert r1.base_synced is True
        assert r1.snapshot_recorded is True
        meta = json.loads((ch_dir / "channel.meta.json").read_text(encoding="utf-8"))
        assert meta["revision"] == "2"

        # Push #2 without override=True: succeeds because .mirth_base.xml was synced to rev 2!
        post_js.write_text("logger.info('edit 2');\nreturn;", encoding="utf-8")
        r2 = await push_channel(
            client, tmp_path, standards_path=STANDARDS, channel_dir=str(ch_dir), dry_run=False
        )
        assert r2.ok is True
        assert r2.previous_revision == 2
        assert r2.new_revision == 3

        # List & diff revisions 1 vs 3
        listed = await list_channel_revisions(client, tmp_path, CID)
        assert listed["live_revision"] == 3
        assert [r["revision"] for r in listed["revisions"]] == [1, 2, 3]

        diff = await diff_channel_revisions(client, tmp_path, CID, from_revision=1, to_revision=3)
        assert diff["ok"] is True
        assert diff["identical"] is False
        assert any("postprocessor.js" in c["path"] for c in diff["changes"])

        # Rollback dry-run and apply to rev 1 -> bumps server rev 3 -> 4
        rb_dry = await rollback_channel_revision(client, tmp_path, CID, to_revision=1, dry_run=True)
        assert rb_dry["ok"] is True
        assert rb_dry["action"] == "dry_run"
        assert server_rev == 3

        rb = await rollback_channel_revision(
            client,
            tmp_path,
            CID,
            to_revision=1,
            dry_run=False,
            standards_path=STANDARDS,
        )
        assert rb["ok"] is True
        assert rb["action"] == "rolled_back"
        assert rb["previous_revision"] == 3
        assert rb["new_revision"] == 4
        assert server_rev == 4


def test_snapshot_index_path_traversal_is_blocked(tmp_path: Path) -> None:
    """H2: Tampered index.json xml_file cannot escape the channel history directory."""
    import pytest

    outside = tmp_path / "outside_secret.txt"
    outside.write_text("TOP_SECRET_DATA", encoding="utf-8")

    store = RevisionHistoryStore(tmp_path / "ws")
    store.record_snapshot(CID, FIXTURE_XML.read_bytes(), source="pull", target="dev")
    idx_path = tmp_path / "ws" / ".history" / CID / "index.json"
    entries = json.loads(idx_path.read_text(encoding="utf-8"))
    entries[0]["xml_file"] = "../../../outside_secret.txt"
    idx_path.write_text(json.dumps(entries), encoding="utf-8")

    with pytest.raises(PermissionError):
        store.load_snapshot_xml(CID, 1)


@respx.mock
async def test_rollback_blocked_by_workspace_linter(tmp_path: Path) -> None:
    """M2: Rollback refuses snapshots that fail WorkspaceLinter coding standards."""
    bad_xml = FIXTURE_XML.read_text(encoding="utf-8").replace(
        "</postprocessingScript>", "function broken( {</postprocessingScript>"
    )
    assert "function broken(" in bad_xml
    store = RevisionHistoryStore(tmp_path)
    store.record_snapshot(CID, bad_xml, source="pull", target="dev")

    async with MirthClient(_dev_profile(), AppDefaults(), password="secret") as client:
        res = await rollback_channel_revision(
            client,
            tmp_path,
            CID,
            to_revision=1,
            dry_run=False,
            standards_path=STANDARDS,
        )
    assert res["ok"] is False
    assert res["action"] == "blocked"
    assert "linter" in (res.get("detail") or "").lower()


@respx.mock
async def test_compare_live_channels_cross_server_in_ram() -> None:
    """MC-145: compare_live_channels diffs two servers in RAM with concise summary."""
    xml_a = FIXTURE_XML.read_text(encoding="utf-8")
    xml_b = xml_a.replace("<port>6661</port>", "<port>6672</port>")

    respx.post("https://mirth.test/api/users/_login").mock(return_value=httpx.Response(200))
    respx.post("https://mirth.test/api/users/_logout").mock(return_value=httpx.Response(204))
    respx.get(f"https://mirth.test/api/channels/{CID}").mock(
        return_value=httpx.Response(200, text=xml_a)
    )

    respx.post("https://mirth.prod/api/users/_login").mock(return_value=httpx.Response(200))
    respx.post("https://mirth.prod/api/users/_logout").mock(return_value=httpx.Response(204))
    respx.get(f"https://mirth.prod/api/channels/{CID}").mock(
        return_value=httpx.Response(200, text=xml_b)
    )

    async with (
        MirthClient(_dev_profile(), AppDefaults(), password="secret") as left,
        MirthClient(_prod_profile(), AppDefaults(), password="secret") as right,
    ):
        diff = await compare_live_channels(left, CID, right, CID)
    assert diff["ok"] is True
    assert diff["identical"] is False
    assert diff["files_changed"] >= 1
    assert any("+1/-1" in line for line in diff["summary"])


def test_semantic_diff_redacts_embedded_script_secrets() -> None:
    """Cursor audit M2: unified JS/JSON diffs scrub embedded passwords and Bearer tokens."""
    xml_a = FIXTURE_XML.read_text(encoding="utf-8")
    xml_b = xml_a.replace(
        "deploy sample",
        (
            'deploy sample\nvar apiKey = "SuperSecretApiKey999";\n'
            'var hdr = "Bearer tok_prod_abcdefghij";'
        ),
    )
    diff = diff_channel_xml_semantic(xml_a, xml_b, channel_id=CID)
    joined = "\n".join(c.unified_diff for c in diff.changes)
    assert "SuperSecretApiKey999" not in joined
    assert "tok_prod_abcdefghij" not in joined
    assert "[REDACTED]" in joined
