"""ShellTool: guarded shell command execution."""

from __future__ import annotations

import asyncio
from typing import Any

from vfx_agent.core.types import GuardVerdict, ToolFunction, ToolResult
from vfx_agent.safety.guard import CommandGuard
from vfx_agent.tools.base import BaseTool


class ShellTool(BaseTool):
    """Execute shell commands with safety guard enforcement.

    Every command passes through the CommandGuard before execution.
    Denied commands are never executed. Commands requiring confirmation
    are routed through the guard's confirmation callback.
    """

    def __init__(self, guard: CommandGuard, timeout: float = 60.0):
        self._guard = guard
        self._timeout = timeout

    @property
    def name(self) -> str:
        return "shell"

    @property
    def description(self) -> str:
        return "Execute shell commands with safety checks"

    def get_schema(self) -> list[ToolFunction]:
        return [
            ToolFunction(
                name="shell.run",
                description="Execute a shell command and return its output",
                parameters={
                    "type": "object",
                    "properties": {
                        "command": {
                            "type": "string",
                            "description": "The shell command to execute",
                        },
                        "working_dir": {
                            "type": "string",
                            "description": "Working directory for the command (optional)",
                        },
                        "timeout": {
                            "type": "number",
                            "description": "Timeout in seconds (optional, default 60)",
                        },
                    },
                    "required": ["command"],
                },
            ),
        ]

    async def execute(self, action: str, params: dict[str, Any]) -> ToolResult:
        if action != "run":
            return ToolResult(
                success=False,
                output="",
                error=f"Unknown action: {action}",
            )

        command = params["command"]
        working_dir = params.get("working_dir")
        timeout = params.get("timeout", self._timeout)

        # Check command against safety rules
        guard_result = await self._guard.check(command)

        if guard_result.verdict == GuardVerdict.DENY:
            return ToolResult(
                success=False,
                output="",
                error=f"Command denied: {guard_result.reason}",
            )

        # Execute the command
        try:
            proc = await asyncio.create_subprocess_shell(
                command,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=working_dir,
            )
            stdout, stderr = await asyncio.wait_for(
                proc.communicate(),
                timeout=timeout,
            )

            stdout_str = stdout.decode("utf-8", errors="replace")
            stderr_str = stderr.decode("utf-8", errors="replace")

            if proc.returncode == 0:
                return ToolResult(
                    success=True,
                    output=stdout_str,
                    error=stderr_str if stderr_str else None,
                    artifacts={"return_code": 0},
                )
            else:
                return ToolResult(
                    success=False,
                    output=stdout_str,
                    error=f"Exit code {proc.returncode}: {stderr_str}",
                    artifacts={"return_code": proc.returncode},
                )

        except asyncio.TimeoutError:
            return ToolResult(
                success=False,
                output="",
                error=f"Command timed out after {timeout}s",
            )
        except Exception as e:
            return ToolResult(
                success=False,
                output="",
                error=f"Execution error: {e}",
            )
