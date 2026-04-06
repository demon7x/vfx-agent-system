"""Claude Code subprocess provider for complex code generation tasks."""

from __future__ import annotations

import asyncio
import json
from typing import Any

from vfx_agent.config.schema import ClaudeCodeConfig
from vfx_agent.core.types import MessageRole, ToolFunction
from vfx_agent.llm.base import LLMProvider
from vfx_agent.llm.schema import LLMRequest, LLMResponse


class ClaudeCodeProvider(LLMProvider):
    """LLM provider that invokes Claude Code CLI as a subprocess.

    Claude Code is used as a "code generation oracle" - it receives a
    well-structured prompt and returns generated code. It does not
    participate in the tool-calling loop directly.
    """

    def __init__(self, config: ClaudeCodeConfig):
        self._config = config
        self._binary = config.binary_path
        self._max_turns = config.max_turns
        self._timeout = config.timeout_seconds

    @property
    def name(self) -> str:
        return "claude_code"

    def _format_prompt(self, request: LLMRequest) -> str:
        """Convert message history into a single prompt string for Claude Code."""
        parts = []
        for msg in request.messages:
            if msg.role == MessageRole.SYSTEM:
                parts.append(f"[System]\n{msg.content}\n")
            elif msg.role == MessageRole.USER:
                parts.append(f"[User]\n{msg.content}\n")
            elif msg.role == MessageRole.ASSISTANT:
                parts.append(f"[Assistant]\n{msg.content}\n")
            elif msg.role == MessageRole.TOOL:
                parts.append(f"[Tool Result ({msg.name})]\n{msg.content}\n")
        return "\n".join(parts)

    def _parse_response(self, stdout: str) -> LLMResponse:
        """Parse Claude Code output into LLMResponse."""
        # Claude Code with --output-format json returns structured output
        try:
            data = json.loads(stdout)
            # Handle the JSON response format
            if isinstance(data, dict):
                content = data.get("result", data.get("content", stdout))
                if isinstance(content, list):
                    # Extract text blocks from content array
                    text_parts = []
                    for block in content:
                        if isinstance(block, dict) and block.get("type") == "text":
                            text_parts.append(block["text"])
                    content = "\n".join(text_parts) if text_parts else str(content)
                return LLMResponse(content=str(content), raw=data)
            return LLMResponse(content=str(data))
        except json.JSONDecodeError:
            # Plain text response
            return LLMResponse(content=stdout.strip())

    async def complete(self, request: LLMRequest) -> LLMResponse:
        prompt = self._format_prompt(request)

        proc = await asyncio.create_subprocess_exec(
            self._binary,
            "--print",
            "--output-format", "json",
            "--max-turns", str(self._max_turns),
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )

        try:
            stdout, stderr = await asyncio.wait_for(
                proc.communicate(input=prompt.encode("utf-8")),
                timeout=self._timeout,
            )
        except asyncio.TimeoutError:
            proc.kill()
            return LLMResponse(
                content="",
                finish_reason="timeout",
            )

        stdout_str = stdout.decode("utf-8", errors="replace")
        stderr_str = stderr.decode("utf-8", errors="replace")

        if proc.returncode != 0:
            return LLMResponse(
                content=f"Claude Code error: {stderr_str}",
                finish_reason="error",
            )

        return self._parse_response(stdout_str)

    async def complete_with_tools(
        self,
        request: LLMRequest,
        tools: list[ToolFunction],
    ) -> LLMResponse:
        """Claude Code doesn't use tool-calling directly.

        Instead, tool schemas are included as context in the prompt
        so Claude Code knows what capabilities are available.
        """
        # Append tool descriptions to the prompt context
        tool_desc = "\n".join(
            f"- {t.name}: {t.description}" for t in tools
        )
        enhanced_messages = list(request.messages)

        # Add tool context as a system message
        from vfx_agent.core.types import Message
        tool_msg = Message(
            role=MessageRole.SYSTEM,
            content=f"Available tools:\n{tool_desc}",
        )
        enhanced_messages.insert(1, tool_msg)

        enhanced_request = LLMRequest(
            messages=enhanced_messages,
            max_tokens=request.max_tokens,
            temperature=request.temperature,
        )
        return await self.complete(enhanced_request)

    async def health_check(self) -> bool:
        try:
            proc = await asyncio.create_subprocess_exec(
                self._binary, "--version",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            await asyncio.wait_for(proc.communicate(), timeout=5.0)
            return proc.returncode == 0
        except Exception:
            return False
