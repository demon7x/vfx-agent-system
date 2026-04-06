"""TestTool: run tests and analyze results."""

from __future__ import annotations

import re
from typing import Any

from vfx_agent.core.types import ToolFunction, ToolResult
from vfx_agent.tools.base import BaseTool
from vfx_agent.tools.shell.tool import ShellTool


class TestTool(BaseTool):
    """Run tests and parse results."""

    def __init__(self, shell: ShellTool):
        self._shell = shell

    @property
    def name(self) -> str:
        return "test"

    @property
    def description(self) -> str:
        return "Run tests and analyze results"

    def get_schema(self) -> list[ToolFunction]:
        return [
            ToolFunction(
                name="test.run_pytest",
                description="Run pytest on a directory or file",
                parameters={
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "Test path (file or directory)"},
                        "args": {"type": "string", "description": "Additional pytest arguments (e.g., '-v -x')"},
                        "working_dir": {"type": "string", "description": "Working directory"},
                    },
                    "required": ["path"],
                },
            ),
            ToolFunction(
                name="test.run_command",
                description="Run a custom test command",
                parameters={
                    "type": "object",
                    "properties": {
                        "command": {"type": "string", "description": "The test command to run"},
                        "working_dir": {"type": "string", "description": "Working directory"},
                    },
                    "required": ["command"],
                },
            ),
        ]

    async def execute(self, action: str, params: dict[str, Any]) -> ToolResult:
        handlers = {
            "run_pytest": self._run_pytest,
            "run_command": self._run_command,
        }

        handler = handlers.get(action)
        if not handler:
            return ToolResult(success=False, output="", error=f"Unknown action: {action}")

        return await handler(params)

    async def _run_pytest(self, params: dict[str, Any]) -> ToolResult:
        path = params["path"]
        extra_args = params.get("args", "-v")
        working_dir = params.get("working_dir")

        cmd = f"python -m pytest {path} {extra_args}"

        result = await self._shell.execute("run", {
            "command": cmd,
            "working_dir": working_dir,
            "timeout": 120,
        })

        # Parse pytest output for summary
        summary = self._parse_pytest_output(result.output)
        if summary:
            result.artifacts["test_summary"] = summary

        return result

    async def _run_command(self, params: dict[str, Any]) -> ToolResult:
        return await self._shell.execute("run", {
            "command": params["command"],
            "working_dir": params.get("working_dir"),
            "timeout": 120,
        })

    def _parse_pytest_output(self, output: str) -> dict[str, Any]:
        """Extract test summary from pytest output."""
        summary: dict[str, Any] = {}

        # Match the summary line like "5 passed, 2 failed in 0.34s"
        match = re.search(
            r"=+ (.*?) =+\s*$",
            output,
            re.MULTILINE,
        )
        if match:
            summary["result_line"] = match.group(1)

        # Count passed/failed
        passed = re.search(r"(\d+) passed", output)
        failed = re.search(r"(\d+) failed", output)
        errors = re.search(r"(\d+) error", output)

        if passed:
            summary["passed"] = int(passed.group(1))
        if failed:
            summary["failed"] = int(failed.group(1))
        if errors:
            summary["errors"] = int(errors.group(1))

        return summary
