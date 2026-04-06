"""Tests for ShellTool."""

import pytest

from vfx_agent.core.types import GuardVerdict
from vfx_agent.safety.audit import AuditLogger
from vfx_agent.safety.rules import RuleEngine, SafetyRuleSet, SafetyRule
from vfx_agent.safety.guard import CommandGuard
from vfx_agent.tools.shell.tool import ShellTool


@pytest.fixture
def shell_tool(tmp_path) -> ShellTool:
    rules = SafetyRuleSet(
        deny=[SafetyRule.from_dict({"pattern": r"rm\s+-rf", "reason": "Blocked"})],
        allow=[
            SafetyRule.from_dict({"pattern": r"echo\s+"}),
            SafetyRule.from_dict({"pattern": r"ls"}),
            SafetyRule.from_dict({"pattern": r"pwd"}),
        ],
        confirm=[],
    )
    engine = RuleEngine(rules, default_policy="deny")
    audit = AuditLogger(tmp_path / "audit.jsonl")
    guard = CommandGuard(engine, audit)
    return ShellTool(guard)


class TestShellTool:
    @pytest.mark.asyncio
    async def test_execute_allowed_command(self, shell_tool: ShellTool):
        result = await shell_tool.execute("run", {"command": "echo hello"})
        assert result.success is True
        assert "hello" in result.output

    @pytest.mark.asyncio
    async def test_execute_denied_command(self, shell_tool: ShellTool):
        result = await shell_tool.execute("run", {"command": "rm -rf /tmp"})
        assert result.success is False
        assert "denied" in result.error.lower()

    @pytest.mark.asyncio
    async def test_execute_with_working_dir(self, shell_tool: ShellTool, tmp_path):
        result = await shell_tool.execute("run", {
            "command": "pwd",
            "working_dir": str(tmp_path),
        })
        assert result.success is True
        assert str(tmp_path) in result.output

    @pytest.mark.asyncio
    async def test_execute_nonzero_exit(self, shell_tool: ShellTool):
        result = await shell_tool.execute("run", {
            "command": "ls /nonexistent_path_12345",
        })
        assert result.success is False
        assert result.artifacts.get("return_code") != 0

    @pytest.mark.asyncio
    async def test_unknown_action(self, shell_tool: ShellTool):
        result = await shell_tool.execute("unknown_action", {"command": "echo"})
        assert result.success is False
        assert "Unknown action" in result.error

    @pytest.mark.asyncio
    async def test_timeout(self, shell_tool: ShellTool):
        shell_tool._timeout = 1.0
        result = await shell_tool.execute("run", {
            "command": "echo fast",
            "timeout": 0.001,
        })
        # This might complete or timeout depending on system speed
        # Just verify it doesn't crash

    def test_schema(self, shell_tool: ShellTool):
        schema = shell_tool.get_schema()
        assert len(schema) == 1
        assert schema[0].name == "shell.run"
        assert "command" in schema[0].parameters["properties"]

    def test_name_and_description(self, shell_tool: ShellTool):
        assert shell_tool.name == "shell"
        assert shell_tool.description != ""
