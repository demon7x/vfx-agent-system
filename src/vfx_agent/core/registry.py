"""Tool registry for discovering and managing agent tools."""

from __future__ import annotations

from vfx_agent.core.types import ToolFunction
from vfx_agent.tools.base import BaseTool


class ToolRegistry:
    """Registry for agent tools.

    Provides tool registration, lookup, and schema aggregation
    for the LLM tool-calling interface.
    """

    def __init__(self) -> None:
        self._tools: dict[str, BaseTool] = {}

    def register(self, tool: BaseTool) -> None:
        """Register a tool instance."""
        self._tools[tool.name] = tool

    def get(self, name: str) -> BaseTool | None:
        """Look up a tool by name."""
        return self._tools.get(name)

    def get_tool_and_action(self, function_name: str) -> tuple[BaseTool | None, str]:
        """Parse a function name like 'rez.build' into (tool, action).

        Returns:
            Tuple of (tool_instance, action_name). Tool is None if not found.
        """
        if "." in function_name:
            tool_name, action = function_name.split(".", 1)
        else:
            tool_name = function_name
            action = function_name

        tool = self._tools.get(tool_name)
        return tool, action

    def all_tools(self) -> list[BaseTool]:
        """Return all registered tools."""
        return list(self._tools.values())

    def all_schemas(self) -> list[ToolFunction]:
        """Aggregate all tool function schemas for LLM context."""
        schemas: list[ToolFunction] = []
        for tool in self._tools.values():
            schemas.extend(tool.get_schema())
        return schemas
