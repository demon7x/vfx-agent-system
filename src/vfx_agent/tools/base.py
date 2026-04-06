"""Base classes for the tool plugin system."""

from __future__ import annotations

from abc import ABC, abstractmethod

from vfx_agent.core.types import ToolFunction, ToolResult


class BaseTool(ABC):
    """Abstract base class for all agent tools.

    Each tool declares its capabilities as OpenAI-compatible function
    definitions and implements an execute method to handle calls.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Unique identifier for this tool (e.g., 'rez', 'gitea')."""

    @property
    @abstractmethod
    def description(self) -> str:
        """Human-readable description of what this tool does."""

    @abstractmethod
    def get_schema(self) -> list[ToolFunction]:
        """Return OpenAI-style function schemas for this tool's actions."""

    @abstractmethod
    async def execute(self, action: str, params: dict) -> ToolResult:
        """Execute a specific action with given parameters.

        Args:
            action: The action name (e.g., 'create_package' for rez tool).
            params: Parameters for the action.

        Returns:
            ToolResult with success status, output, and optional artifacts.
        """
