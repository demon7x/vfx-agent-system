"""Integration tests for the agent loop with mock LLM."""

import pytest

from vfx_agent.config.schema import AppConfig
from vfx_agent.core.agent import AgentLoop
from vfx_agent.core.registry import ToolRegistry
from vfx_agent.core.types import Message, MessageRole, ToolCall, ToolFunction, ToolResult
from vfx_agent.llm.base import LLMProvider
from vfx_agent.llm.router import ModelRouter
from vfx_agent.llm.schema import LLMRequest, LLMResponse
from vfx_agent.config.schema import RoutingConfig
from vfx_agent.tools.base import BaseTool


class MockTool(BaseTool):
    """A simple mock tool for testing."""

    @property
    def name(self) -> str:
        return "mock"

    @property
    def description(self) -> str:
        return "A mock tool for testing"

    def get_schema(self) -> list[ToolFunction]:
        return [ToolFunction(
            name="mock.greet",
            description="Return a greeting",
            parameters={
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                },
                "required": ["name"],
            },
        )]

    async def execute(self, action: str, params: dict) -> ToolResult:
        if action == "greet":
            return ToolResult(
                success=True,
                output=f"Hello, {params.get('name', 'World')}!",
            )
        return ToolResult(success=False, output="", error=f"Unknown: {action}")


class MockLLMProvider(LLMProvider):
    """Mock LLM that returns predefined responses."""

    def __init__(self, responses: list[LLMResponse]):
        self._responses = list(responses)
        self._call_count = 0

    @property
    def name(self) -> str:
        return "mock_llm"

    async def complete(self, request: LLMRequest) -> LLMResponse:
        return self._next_response()

    async def complete_with_tools(
        self, request: LLMRequest, tools: list[ToolFunction]
    ) -> LLMResponse:
        return self._next_response()

    def _next_response(self) -> LLMResponse:
        if self._call_count < len(self._responses):
            resp = self._responses[self._call_count]
            self._call_count += 1
            return resp
        return LLMResponse(content="No more responses configured.")


def _build_agent(responses: list[LLMResponse]) -> AgentLoop:
    """Build an agent with a mock LLM and mock tools."""
    provider = MockLLMProvider(responses)
    router = ModelRouter(
        providers={"self_hosted": provider},
        config=RoutingConfig(default_provider="self_hosted", claude_code_tasks=[]),
    )
    registry = ToolRegistry()
    registry.register(MockTool())
    config = AppConfig()
    return AgentLoop(
        router=router,
        registry=registry,
        config=config,
        system_prompt="You are a test agent.",
        max_iterations=5,
    )


class TestAgentLoop:
    @pytest.mark.asyncio
    async def test_simple_text_response(self):
        """Agent returns a text response when LLM has no tool calls."""
        agent = _build_agent([
            LLMResponse(content="Hello! How can I help you?"),
        ])
        result = await agent.run("hi")
        assert "Hello" in result

    @pytest.mark.asyncio
    async def test_tool_call_then_response(self):
        """Agent executes a tool call then returns the final response."""
        agent = _build_agent([
            # First call: LLM requests a tool call
            LLMResponse(
                content="Let me greet you.",
                tool_calls=[ToolCall(
                    id="call_1",
                    function_name="mock.greet",
                    arguments={"name": "TD"},
                )],
            ),
            # Second call: LLM produces final response after seeing tool result
            LLMResponse(content="I greeted TD for you!"),
        ])
        result = await agent.run("greet TD")
        assert "greeted" in result.lower() or "TD" in result

    @pytest.mark.asyncio
    async def test_unknown_tool_handled(self):
        """Agent handles calls to unknown tools gracefully."""
        agent = _build_agent([
            LLMResponse(
                content="",
                tool_calls=[ToolCall(
                    id="call_1",
                    function_name="nonexistent.action",
                    arguments={},
                )],
            ),
            LLMResponse(content="That tool doesn't exist, sorry."),
        ])
        result = await agent.run("do something")
        assert result != ""

    @pytest.mark.asyncio
    async def test_max_iterations(self):
        """Agent stops after max iterations."""
        # All responses have tool calls, so loop never ends naturally
        responses = [
            LLMResponse(
                content="",
                tool_calls=[ToolCall(
                    id=f"call_{i}",
                    function_name="mock.greet",
                    arguments={"name": f"User{i}"},
                )],
            )
            for i in range(10)
        ]
        agent = _build_agent(responses)
        result = await agent.run("keep going")
        assert "maximum" in result.lower()

    @pytest.mark.asyncio
    async def test_context_preserved(self):
        """Messages accumulate in context across calls."""
        agent = _build_agent([
            LLMResponse(content="First response"),
            LLMResponse(content="Second response"),
        ])
        await agent.run("first message")
        await agent.run("second message")

        messages = agent.context.messages
        user_msgs = [m for m in messages if m.role == MessageRole.USER]
        assert len(user_msgs) == 2

    @pytest.mark.asyncio
    async def test_reset_clears_context(self):
        """Reset clears non-system messages."""
        agent = _build_agent([
            LLMResponse(content="Response"),
        ])
        await agent.run("message")
        agent.reset()

        messages = agent.context.messages
        user_msgs = [m for m in messages if m.role == MessageRole.USER]
        assert len(user_msgs) == 0
