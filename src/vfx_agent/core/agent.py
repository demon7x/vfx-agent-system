"""AgentLoop: the central orchestrator for the agent system."""

from __future__ import annotations

import logging
from typing import Any

from vfx_agent.config.schema import AppConfig
from vfx_agent.core.context import ConversationContext
from vfx_agent.core.registry import ToolRegistry
from vfx_agent.core.types import Message, MessageRole, ToolCall
from vfx_agent.llm.router import ModelRouter
from vfx_agent.llm.schema import LLMRequest, LLMResponse

logger = logging.getLogger(__name__)

# System prompt that defines the agent's behavior
SYSTEM_PROMPT = """You are a VFX pipeline assistant agent running on Rocky Linux 9.
You help with:
- Rez package management (build, release, search, environment setup)
- Gitea repository management (create repos, manage PRs, CI/CD)
- Code generation and modification for in-house tools
- Running and analyzing tests
- General system administration tasks

When you need to perform an action, use the available tools.
Always explain what you're doing and why before executing commands.
For destructive operations, warn the user first.

Be concise and technical. Your audience is VFX pipeline TDs and developers.
"""


class AgentLoop:
    """Main agent loop: observe -> plan -> act -> verify.

    Orchestrates the conversation between the user, LLM, and tools.
    The loop continues until the LLM produces a final text response
    without tool calls, or the maximum number of iterations is reached.
    """

    def __init__(
        self,
        router: ModelRouter,
        registry: ToolRegistry,
        config: AppConfig,
        system_prompt: str = SYSTEM_PROMPT,
        max_iterations: int = 20,
    ):
        self._router = router
        self._registry = registry
        self._config = config
        self._max_iterations = max_iterations
        self._context = ConversationContext(system_prompt=system_prompt)

    @property
    def context(self) -> ConversationContext:
        return self._context

    async def run(self, user_input: str) -> str:
        """Process a user message and return the agent's response.

        This runs the observe -> plan -> act -> verify loop:
        1. Add user message to context
        2. Send context + tool schemas to LLM
        3. If LLM returns tool calls, execute them and loop
        4. If LLM returns text only, return as final response

        Args:
            user_input: The user's message.

        Returns:
            The agent's final text response.
        """
        # OBSERVE: add user message to context
        self._context.add_user_message(user_input)

        for iteration in range(self._max_iterations):
            # Get all available tool schemas
            tool_schemas = self._registry.all_schemas()

            # Build LLM request from context
            request = LLMRequest(
                messages=self._context.messages,
                max_tokens=self._config.llm.self_hosted.max_tokens,
                temperature=self._config.llm.self_hosted.temperature,
            )

            # PLAN: send to LLM for next action
            response = await self._router.route(request, tools=tool_schemas)

            if not response.has_tool_calls:
                # LLM returned final text response
                self._context.add_assistant_message(response.content)
                return response.content

            # ACT: execute tool calls
            self._context.add_assistant_message(
                content=response.content,
                tool_calls=response.tool_calls,
            )

            for tool_call in response.tool_calls:
                result = await self._execute_tool_call(tool_call)

                # VERIFY: add result to context for next iteration
                self._context.add_tool_result(
                    tool_call_id=tool_call.id,
                    name=tool_call.function_name,
                    content=result,
                )

        # Max iterations reached
        fallback = "I've reached the maximum number of steps. Here's what I've done so far. Please review and let me know how to proceed."
        self._context.add_assistant_message(fallback)
        return fallback

    async def _execute_tool_call(self, tool_call: ToolCall) -> str:
        """Execute a single tool call and return the result as a string."""
        tool, action = self._registry.get_tool_and_action(tool_call.function_name)

        if tool is None:
            error_msg = f"Unknown tool: {tool_call.function_name}"
            logger.error(error_msg)
            return f"Error: {error_msg}"

        try:
            logger.info(
                f"Executing {tool_call.function_name} with params: {tool_call.arguments}"
            )
            result = await tool.execute(action, tool_call.arguments)

            if result.success:
                output = result.output
                if result.artifacts:
                    output += f"\n[Artifacts: {result.artifacts}]"
                return output
            else:
                return f"Error: {result.error}"

        except Exception as e:
            error_msg = f"Tool execution failed: {e}"
            logger.exception(error_msg)
            return f"Error: {error_msg}"

    def reset(self) -> None:
        """Reset the conversation context."""
        self._context.clear()
