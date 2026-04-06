"""Abstract base class for LLM providers."""

from __future__ import annotations

from abc import ABC, abstractmethod

from vfx_agent.core.types import ToolFunction
from vfx_agent.llm.schema import LLMRequest, LLMResponse


class LLMProvider(ABC):
    """Abstract interface for LLM providers.

    All providers (self-hosted, Claude Code) implement this interface,
    allowing the router to swap between them transparently.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Provider identifier (e.g., 'self_hosted', 'claude_code')."""

    @abstractmethod
    async def complete(self, request: LLMRequest) -> LLMResponse:
        """Generate a completion for the given request."""

    @abstractmethod
    async def complete_with_tools(
        self,
        request: LLMRequest,
        tools: list[ToolFunction],
    ) -> LLMResponse:
        """Generate a completion with tool-calling capability."""

    async def health_check(self) -> bool:
        """Check if the provider is available. Returns True if healthy."""
        return True
