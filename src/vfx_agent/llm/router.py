"""Model router: classify tasks and select the appropriate LLM provider."""

from __future__ import annotations

import re
from enum import Enum
from typing import Any

from vfx_agent.config.schema import RoutingConfig
from vfx_agent.core.types import ToolFunction
from vfx_agent.llm.base import LLMProvider
from vfx_agent.llm.schema import LLMRequest, LLMResponse


class TaskCategory(Enum):
    """Categories for routing tasks to appropriate LLM providers."""
    SIMPLE_QUERY = "simple_query"
    REZ_MANAGEMENT = "rez_management"
    GITEA_OPERATIONS = "gitea_operations"
    COMPLEX_CODE_GEN = "complex_code_generation"
    CODE_REFACTORING = "code_refactoring"
    TEST_GENERATION = "test_generation"
    CODE_REVIEW = "code_review"
    GENERAL = "general"


# Keyword patterns for heuristic task classification
_CATEGORY_PATTERNS: list[tuple[TaskCategory, re.Pattern[str]]] = [
    (TaskCategory.COMPLEX_CODE_GEN, re.compile(
        r"(generate|create|write|implement|build)\s+(a\s+)?(new\s+)?"
        r"(script|module|class|function|tool|plugin|package|program|application|api)",
        re.IGNORECASE,
    )),
    (TaskCategory.CODE_REFACTORING, re.compile(
        r"(refactor|restructure|reorganize|rewrite|improve|optimize|clean\s*up)\s+(the\s+)?(code|function|class|module)",
        re.IGNORECASE,
    )),
    (TaskCategory.TEST_GENERATION, re.compile(
        r"(write|create|generate|add)\s+(unit\s+)?tests?\s",
        re.IGNORECASE,
    )),
    (TaskCategory.CODE_REVIEW, re.compile(
        r"(review|analyze|check|inspect|audit)\s+(the\s+)?(code|changes|diff|pr|pull\s*request)",
        re.IGNORECASE,
    )),
    (TaskCategory.REZ_MANAGEMENT, re.compile(
        r"(rez|package\.py|rez[-_]?(build|release|env|search|depends|context|interpret))",
        re.IGNORECASE,
    )),
    (TaskCategory.GITEA_OPERATIONS, re.compile(
        r"(gitea|repo(sitory)?|pull\s*request|pr|webhook|ci/cd|pipeline)",
        re.IGNORECASE,
    )),
    (TaskCategory.SIMPLE_QUERY, re.compile(
        r"^(what|how|why|when|where|who|which|is|are|does|can|show|list|explain|describe)\s",
        re.IGNORECASE,
    )),
]


class ModelRouter:
    """Route tasks to the appropriate LLM provider.

    Uses keyword heuristics (no LLM call) to classify tasks, then
    selects either the self-hosted LLM or Claude Code based on
    configuration.
    """

    def __init__(
        self,
        providers: dict[str, LLMProvider],
        config: RoutingConfig,
    ):
        self._providers = providers
        self._config = config
        self._claude_tasks = set(config.claude_code_tasks)

    def classify_task(self, request: LLMRequest) -> TaskCategory:
        """Classify a task based on the last user message content."""
        # Get the last user message
        user_message = ""
        for msg in reversed(request.messages):
            if msg.role.value == "user":
                user_message = msg.content
                break

        if not user_message:
            return TaskCategory.GENERAL

        # Check patterns in priority order
        for category, pattern in _CATEGORY_PATTERNS:
            if pattern.search(user_message):
                return category

        return TaskCategory.GENERAL

    def select_provider(self, category: TaskCategory) -> LLMProvider:
        """Select the LLM provider for a given task category."""
        if category.value in self._claude_tasks:
            provider = self._providers.get("claude_code")
            if provider:
                return provider
        return self._providers[self._config.default_provider]

    async def route(
        self,
        request: LLMRequest,
        tools: list[ToolFunction] | None = None,
    ) -> LLMResponse:
        """Classify the task and route to the appropriate provider."""
        category = self.classify_task(request)
        provider = self.select_provider(category)

        if tools:
            return await provider.complete_with_tools(request, tools)
        return await provider.complete(request)
