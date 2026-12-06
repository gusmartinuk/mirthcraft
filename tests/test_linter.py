from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from mirthcraft.cli import main
from mirthcraft.core.linter import WorkspaceLinter
from mirthcraft.tools.workspace import validate_workspace

STANDARDS = Path(__file__).resolve().parents[1] / "config" / "coding_standards.yaml"


@pytest.fixture
def linter() -> WorkspaceLinter:
    return WorkspaceLinter.from_yaml(STANDARDS)


def test_forbidden_system_exit(linter: WorkspaceLinter) -> None:
    findings = linter.lint_text("System.exit(1);\n")
    assert any(f.rule == "forbid_system_exit" for f in findings)


def test_hardcoded_secret(linter: WorkspaceLinter) -> None:
    findings = linter.lint_text("var password = 'hunter2';\n")
    assert any(f.rule == "forbid_hardcoded_credentials" for f in findings)


def test_external_url_flagged_but_namespace_allowed(linter: WorkspaceLinter) -> None:
    bad = linter.lint_text("var u = 'https://api.vendor.com/v1';\n")
    assert any(f.rule == "forbid_hardcoded_prod_urls" for f in bad)
    ok = linter.lint_text("var ns = 'http://www.w3.org/2001/XMLSchema';\n")
    assert not any(f.rule == "forbid_hardcoded_prod_urls" for f in ok)
    comment = linter.lint_text("// see https://evil.example.com\nvar x = 1;\n")
    assert not any(f.rule == "forbid_hardcoded_prod_urls" for f in comment)


def test_channel_map_key_pattern(linter: WorkspaceLinter) -> None:
    findings = linter.lint_text("channelMap.put('Bad-Key', 1);\n")
    assert any(f.rule == "channel_map_key_pattern" for f in findings)
    ok = linter.lint_text("channelMap.put('patientId', 1);\n")
    assert not any(f.rule == "channel_map_key_pattern" for f in ok)


def test_brace_imbalance_is_warning(linter: WorkspaceLinter) -> None:
    findings = linter.lint_text("if (true) {\n")
    brace = [f for f in findings if f.rule == "js_brace_balance"]
    assert brace and brace[0].severity == "warning"


def test_tree_sitter_syntax_error(linter: WorkspaceLinter) -> None:
    findings = linter.lint_text("var x = ;\n")
    syntax = [f for f in findings if f.rule == "js_syntax"]
    assert syntax and syntax[0].severity == "error"


def test_tree_sitter_accepts_valid_js(linter: WorkspaceLinter) -> None:
    findings = linter.lint_text("var x = 1;\nlogger.info('ok');\n")
    assert not any(f.rule == "js_syntax" for f in findings)


@pytest.mark.parametrize(
    "snippet",
    [
        "var v = msg.PID['PID.5'];\n",
        "var v = msg.PID.@id;\n",
        "var v = msg..PID;\n",
        "var x = msg.OBX.(OBX.2 == 'NM');\n",
        "default xml namespace = 'urn:hl7-org:v3';\nvar v = msg.PID.@id;\n",
    ],
)
def test_rhino_e4x_does_not_hard_fail(linter: WorkspaceLinter, snippet: str) -> None:
    findings = linter.lint_text(snippet)
    assert not any(f.rule == "js_syntax" and f.severity == "error" for f in findings)


def test_e4x_string_literal_dot_paren_not_false_positive(linter: WorkspaceLinter) -> None:
    findings = linter.lint_text('var s = "v1.(draft";\nvar y = 1;\n')
    assert not any(f.rule == "js_syntax" for f in findings)


def test_e4x_unclosed_filter_still_reports_syntax(linter: WorkspaceLinter) -> None:
    findings = linter.lint_text(
        "var x = msg.OBX.(OBX.2 == 1;\nfunction broken( { return;; }\n"
    )
    assert any(f.rule == "js_syntax" for f in findings)


def test_e4x_filter_paren_in_string_and_bracket_attr(linter: WorkspaceLinter) -> None:
    findings = linter.lint_text(
        'var a = msg.OBX.(OBX.5 == "a)b");\nvar b = msg.@["id"];\n'
    )
    assert not any(f.rule == "js_syntax" for f in findings)


def test_e4x_multiline_filter_preserves_error_line(linter: WorkspaceLinter) -> None:
    from mirthcraft.core.js_syntax import check_js_syntax

    findings = check_js_syntax(
        'var x = msg.OBX.(\n  OBX.2 == "NM"\n);\nfunction bad( { }\n',
        path="t.js",
    )
    assert findings
    line = findings[0].line
    assert line is not None and line >= 4


def test_paren_in_comment_does_not_warn(linter: WorkspaceLinter) -> None:
    findings = linter.lint_text("// 1) validate PID\nlogger.info('ok :)');\n")
    assert not any(f.rule in {"js_brace_balance", "js_paren_balance"} for f in findings)


def test_skips_convenience_js(tmp_path: Path, linter: WorkspaceLinter) -> None:
    channel = tmp_path / "channels" / "adt-inbound-abcd1234"
    scripts = channel / "scripts"
    step = scripts / "source_transformer"
    step.mkdir(parents=True)
    (step / "01_map.js").write_text("try { logger.info('ok'); } catch (e) {}\n", encoding="utf-8")
    (scripts / "source_transformer.js").write_text("System.exit(1);\n", encoding="utf-8")
    report = linter.lint_channel_dir(channel, workspace=tmp_path)
    assert report.ok
    assert report.files_scanned == 1


def test_workspace_lint_clean_and_dirty(tmp_path: Path, linter: WorkspaceLinter) -> None:
    channel = tmp_path / "channels" / "adt-inbound-abcd1234"
    scripts = channel / "scripts"
    scripts.mkdir(parents=True)
    (scripts / "deploy.js").write_text("logger.info('ok');\n", encoding="utf-8")
    report = linter.lint_workspace(tmp_path)
    assert report.ok
    assert report.files_scanned == 1

    dirty = scripts / "transformer" / "01_map.js"
    dirty.parent.mkdir(parents=True)
    dirty.write_text("System.exit(0);\n", encoding="utf-8")
    report2 = linter.lint_workspace(tmp_path)
    assert not report2.ok
    assert any(f.rule == "forbid_system_exit" for f in report2.findings)


def test_validate_workspace_helper(tmp_path: Path) -> None:
    (tmp_path / "channels").mkdir()
    payload = validate_workspace(tmp_path, standards_path=STANDARDS)
    assert payload["ok"] is False
    assert payload["files_scanned"] == 0
    assert any(f["rule"] == "no_scripts_scanned" for f in payload["findings"])


def test_lint_workspace_empty_is_not_ok(tmp_path: Path, linter: WorkspaceLinter) -> None:
    report = linter.lint_workspace(tmp_path)
    assert report.ok is False
    assert report.files_scanned == 0
    assert any(f.rule == "no_scripts_scanned" for f in report.findings)


def test_cli_validate_empty_exits_nonzero(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("MIRTHCRAFT_ENV", raising=False)
    monkeypatch.setenv("MIRTHCRAFT_TARGET", "dev")
    code = main(["validate", str(tmp_path)])
    assert code == 1
    captured = capsys.readouterr()
    assert "ok=False" in captured.out
    assert "no_scripts_scanned" in captured.out
    assert "empty workspace" in captured.err


def test_cli_validate_json(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("MIRTHCRAFT_ENV", raising=False)
    monkeypatch.setenv("MIRTHCRAFT_TARGET", "dev")
    channels = tmp_path / "channels" / "demo-channel-aabbccdd" / "scripts"
    channels.mkdir(parents=True)
    (channels / "deploy.js").write_text("logger.info('hi');\n", encoding="utf-8")
    code = main(["validate", str(tmp_path), "--json"])
    assert code == 0
    out = capsys.readouterr().out
    assert '"ok": true' in out


def test_dev_registers_validate_workspace(
    settings_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    import asyncio

    from mirthcraft.server import create_mcp_server

    monkeypatch.delenv("MIRTHCRAFT_ENV", raising=False)
    monkeypatch.setenv("MIRTHCRAFT_TARGET", "dev")
    settings = settings_factory(target="dev")
    names = {t.name for t in asyncio.run(create_mcp_server(settings).list_tools())}
    assert "validate_workspace" in names
    assert "diff_channel" in names


def test_mirth_standards_warnings_are_non_blocking(tmp_path: Path) -> None:
    from mirthcraft.core.linter import load_coding_standards

    standards = load_coding_standards(STANDARDS)
    assert len(standards.team_guidelines) >= 3

    ch = tmp_path / "channels" / "nhs-ods-aabbccdd"
    scripts = ch / "scripts"
    scripts.mkdir(parents=True)
    # Minimal valid base XML with 1 destination and empty description.
    (ch / ".mirth_base.xml").write_text(
        "<channel version='4.5.2'><id>aabbccdd</id><name>NHS ODS</name>"
        "<description/><destinationConnectors><connector><name>D1</name>"
        "</connector></destinationConnectors></channel>",
        encoding="utf-8",
    )
    (scripts / "deploy.js").write_text("logger.info('boot');\n", encoding="utf-8")

    report = WorkspaceLinter.from_yaml(STANDARDS).lint_workspace(tmp_path)
    assert report.ok is True
    rules = {f.rule: f.severity for f in report.findings}
    assert rules.get("require_channel_description") == "warning"
    assert rules.get("require_script_header_comment") == "warning"

    # Adding description + header comment clears both warnings.
    (ch / ".mirth_base.xml").write_text(
        "<channel version='4.5.2'><id>aabbccdd</id><name>NHS ODS</name>"
        "<description>Validates UK NHS ODS codes via ORD API.</description>"
        "<destinationConnectors><connector><name>D1</name>"
        "</connector></destinationConnectors></channel>",
        encoding="utf-8",
    )
    (scripts / "deploy.js").write_text(
        "// Initialize ODS lookup cache.\nlogger.info('boot');\n",
        encoding="utf-8",
    )
    clean_report = WorkspaceLinter.from_yaml(STANDARDS).lint_workspace(tmp_path)
    assert clean_report.ok is True
    clean_rules = {f.rule for f in clean_report.findings}
    assert "require_channel_description" not in clean_rules
    assert "require_script_header_comment" not in clean_rules


def test_workspace_mirth_standards_override(
    tmp_path: Path, settings_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("MIRTHCRAFT_STANDARDS_FILE", raising=False)
    ws = tmp_path / "workspace"
    ws.mkdir(parents=True, exist_ok=True)
    custom = ws / "mirth_standards.yaml"
    custom.write_text("version: 1\nteam_guidelines:\n  - Custom rule\n", encoding="utf-8")
    settings = settings_factory(target="dev")
    assert settings.coding_standards_path() == custom.resolve()

    env_file = tmp_path / "team.yaml"
    env_file.write_text("version: 1\n", encoding="utf-8")
    monkeypatch.setenv("MIRTHCRAFT_STANDARDS_FILE", str(env_file))
    assert settings.coding_standards_path() == env_file.resolve()
