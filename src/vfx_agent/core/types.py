"""Shared types used across the agent system."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class GuardVerdict(Enum):
    """Result of a command safety check."""
    ALLOW = "allow"
    CONFIRM = "confirm"
    DENY = "deny"


@dataclass
class GuardResult:
    """Detailed result from CommandGuard evaluation."""
    verdict: GuardVerdict
    reason: str = ""
    matched_pattern: str = ""


@dataclass
class ToolResult:
    """Result returned by a tool execution."""
    success: bool
    output: str
    error: str | None = None
    artifacts: dict[str, Any] = field(default_factory=dict)


@dataclass
class ToolFunction:
    """OpenAI-compatible function definition for tool calling."""
    name: str
    description: str
    parameters: dict[str, Any]


@dataclass
class ToolCall:
    """A tool call requested by the LLM."""
    id: str
    function_name: str
    arguments: dict[str, Any]


class MessageRole(Enum):
    """Role in a conversation message."""
    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"


@dataclass
class Message:
    """A single message in a conversation."""
    role: MessageRole
    content: str
    tool_call_id: str | None = None
    tool_calls: list[ToolCall] | None = None
    name: str | None = None
