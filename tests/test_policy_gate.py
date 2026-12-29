from __future__ import annotations

from mirthcraft.config import PolicyProfile, allowed_tools, is_tool_allowed


def test_prod_hides_write_tools() -> None:
    allowed = set(allowed_tools(PolicyProfile.PROD))
    for tool in (
        "push_channel",
        "push_code_template",
        "push_global_scripts",
        "deploy_channels",
        "control_channel",
        "run_test_scenario",
        "apply_certificate_rotation",
    ):
        assert tool not in allowed
        assert is_tool_allowed(tool, PolicyProfile.PROD) is False


def test_dev_allows_authoring() -> None:
    assert is_tool_allowed("push_channel", PolicyProfile.DEV) is True
    assert is_tool_allowed("get_server_info", PolicyProfile.DEV) is True
    assert is_tool_allowed("apply_certificate_rotation", PolicyProfile.DEV) is True


def test_test_allows_test_runner_not_push() -> None:
    assert is_tool_allowed("run_test_scenario", PolicyProfile.TEST) is True
    assert is_tool_allowed("push_channel", PolicyProfile.TEST) is False
    assert is_tool_allowed("apply_certificate_rotation", PolicyProfile.TEST) is False
    assert is_tool_allowed("pull_channels", PolicyProfile.TEST) is True


def test_discovery_available_everywhere() -> None:
    for policy in (PolicyProfile.DEV, PolicyProfile.TEST, PolicyProfile.PROD):
        assert is_tool_allowed("list_channels", policy) is True
        assert is_tool_allowed("export_backup", policy) is True
        assert is_tool_allowed("search_workspace", policy) is True
        assert is_tool_allowed("audit_certificates", policy) is True
        assert is_tool_allowed("audit_ssl_posture", policy) is True
        assert is_tool_allowed("plan_certificate_rotation", policy) is True
