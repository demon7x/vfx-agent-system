"""Data models for LLM request/response."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from vfx_agent.core.types import Message, ToolCall, ToolFunction


@dataclass
class LLMRequest:
    """Request to send to an LLM provider."""
    messages: list[Message]
    max_tokens: int = 4096
    temperature: float = 0.1
    stop: list[str] | None = None


@dataclass
class LLMResponse:
    """Response from an LLM provider."""
    content: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    finish_reason: str = "stop"
    usage: dict[str, int] = field(default_factory=dict)
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def has_tool_calls(self) -> bool:
        return len(self.tool_calls) > 0
