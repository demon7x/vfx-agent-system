"""Tests for LLM model router."""

import pytest

from vfx_agent.config.schema import RoutingConfig
from vfx_agent.core.types import Message, MessageRole, ToolFunction
from vfx_agent.llm.base import LLMProvider
from vfx_agent.llm.router import ModelRouter, TaskCategory
from vfx_agent.llm.schema import LLMRequest, LLMResponse


class MockProvider(LLMProvider):
    """Mock LLM provider for testing."""

    def __init__(self, provider_name: str):
        self._name = provider_name

    @property
    def name(self) -> str:
        return self._name

    async def complete(self, request: LLMRequest) -> LLMResponse:
        return LLMResponse(content=f"response from {self._name}")

    async def complete_with_tools(
        self, request: LLMRequest, tools: list[ToolFunction]
    ) -> LLMResponse:
        return LLMResponse(content=f"tool response from {self._name}")


@pytest.fixture
def router() -> ModelRouter:
    providers = {
        "self_hosted": MockProvider("self_hosted"),
        "claude_code": MockProvider("claude_code"),
    }
    config = RoutingConfig(
        claude_code_tasks=[
            "complex_code_generation",
            "code_refactoring",
            "test_generation",
            "code_review",
        ],
        default_provider="self_hosted",
    )
    return ModelRouter(providers, config)


def _make_request(user_msg: str) -> LLMRequest:
    return LLMRequest(messages=[
        Message(role=MessageRole.USER, content=user_msg),
    ])


class TestTaskClassification:
    def test_code_generation(self, router: ModelRouter):
        req = _make_request("generate a new module for parsing config files")
        assert router.classify_task(req) == TaskCategory.COMPLEX_CODE_GEN

    def test_write_script(self, router: ModelRouter):
        req = _make_request("write a script to process render logs")
        assert router.classify_task(req) == TaskCategory.COMPLEX_CODE_GEN

    def test_create_tool(self, router: ModelRouter):
        req = _make_request("create a new tool for batch rendering")
        assert router.classify_task(req) == TaskCategory.COMPLEX_CODE_GEN

    def test_refactoring(self, router: ModelRouter):
        req = _make_request("refactor the code in utils.py")
        assert router.classify_task(req) == TaskCategory.CODE_REFACTORING

    def test_test_generation(self, router: ModelRouter):
        req = _make_request("write tests for the guard module")
        assert router.classify_task(req) == TaskCategory.TEST_GENERATION

    def test_code_review(self, router: ModelRouter):
        req = _make_request("review the code changes in the PR")
        assert router.classify_task(req) == TaskCategory.CODE_REVIEW

    def test_rez_management(self, router: ModelRouter):
        req = _make_request("rez build the openexr package")
        assert router.classify_task(req) == TaskCategory.REZ_MANAGEMENT

    def test_gitea_operations(self, router: ModelRouter):
        req = _make_request("create a new repository on gitea")
        assert router.classify_task(req) == TaskCategory.GITEA_OPERATIONS

    def test_simple_query(self, router: ModelRouter):
        req = _make_request("what packages are installed?")
        assert router.classify_task(req) == TaskCategory.SIMPLE_QUERY

    def test_general_fallback(self, router: ModelRouter):
        req = _make_request("hello there")
        assert router.classify_task(req) == TaskCategory.GENERAL

    def test_empty_messages(self, router: ModelRouter):
        req = LLMRequest(messages=[])
        assert router.classify_task(req) == TaskCategory.GENERAL


class TestProviderSelection:
    def test_code_gen_routes_to_claude(self, router: ModelRouter):
        provider = router.select_provider(TaskCategory.COMPLEX_CODE_GEN)
        assert provider.name == "claude_code"

    def test_refactor_routes_to_claude(self, router: ModelRouter):
        provider = router.select_provider(TaskCategory.CODE_REFACTORING)
        assert provider.name == "claude_code"

    def test_rez_routes_to_self_hosted(self, router: ModelRouter):
        provider = router.select_provider(TaskCategory.REZ_MANAGEMENT)
        assert provider.name == "self_hosted"

    def test_simple_query_routes_to_self_hosted(self, router: ModelRouter):
        provider = router.select_provider(TaskCategory.SIMPLE_QUERY)
        assert provider.name == "self_hosted"

    def test_general_routes_to_default(self, router: ModelRouter):
        provider = router.select_provider(TaskCategory.GENERAL)
        assert provider.name == "self_hosted"


class TestRouting:
    @pytest.mark.asyncio
    async def test_route_simple_query(self, router: ModelRouter):
        req = _make_request("what is the current rez environment?")
        response = await router.route(req)
        assert "self_hosted" in response.content

    @pytest.mark.asyncio
    async def test_route_code_gen(self, router: ModelRouter):
        req = _make_request("generate a new script for batch processing")
        response = await router.route(req)
        assert "claude_code" in response.content

    @pytest.mark.asyncio
    async def test_route_with_tools(self, router: ModelRouter):
        req = _make_request("what packages are available?")
        tools = [ToolFunction(
            name="rez.search",
            description="Search rez packages",
            parameters={"type": "object", "properties": {}},
        )]
        response = await router.route(req, tools=tools)
        assert "tool response" in response.content
