"""Conversation context management."""

from __future__ import annotations

import uuid
from typing import Any

from vfx_agent.core.types import Message, MessageRole, ToolCall


class ConversationContext:
    """Manages conversation history and context for the agent loop.

    Tracks message history, provides methods to add messages, and
    manages context window budget by summarizing old messages when needed.
    """

    def __init__(self, system_prompt: str = "", max_messages: int = 100):
        self._id = str(uuid.uuid4())[:8]
        self._messages: list[Message] = []
        self._max_messages = max_messages

        if system_prompt:
            self._messages.append(Message(
                role=MessageRole.SYSTEM,
                content=system_prompt,
            ))

    @property
    def id(self) -> str:
        return self._id

    @property
    def messages(self) -> list[Message]:
        return list(self._messages)

    def add_user_message(self, content: str) -> None:
        self._messages.append(Message(role=MessageRole.USER, content=content))
        self._trim_if_needed()

    def add_assistant_message(
        self,
        content: str,
        tool_calls: list[ToolCall] | None = None,
    ) -> None:
        self._messages.append(Message(
            role=MessageRole.ASSISTANT,
            content=content,
            tool_calls=tool_calls,
        ))
        self._trim_if_needed()

    def add_tool_result(self, tool_call_id: str, name: str, content: str) -> None:
        self._messages.append(Message(
            role=MessageRole.TOOL,
            content=content,
            tool_call_id=tool_call_id,
            name=name,
        ))
        self._trim_if_needed()

    def _trim_if_needed(self) -> None:
        """Remove oldest non-system messages if context exceeds budget."""
        if len(self._messages) <= self._max_messages:
            return

        # Keep system messages and trim from the front
        system_msgs = [m for m in self._messages if m.role == MessageRole.SYSTEM]
        non_system = [m for m in self._messages if m.role != MessageRole.SYSTEM]

        # Keep the most recent messages
        keep_count = self._max_messages - len(system_msgs)
        self._messages = system_msgs + non_system[-keep_count:]

    def clear(self) -> None:
        """Clear all non-system messages."""
        self._messages = [
            m for m in self._messages if m.role == MessageRole.SYSTEM
        ]

    def get_last_user_message(self) -> str | None:
        for msg in reversed(self._messages):
            if msg.role == MessageRole.USER:
                return msg.content
        return None
