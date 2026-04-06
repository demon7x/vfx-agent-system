"""Task planner for decomposing complex requests into steps."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from vfx_agent.core.types import Message, MessageRole
from vfx_agent.llm.base import LLMProvider
from vfx_agent.llm.schema import LLMRequest, LLMResponse


class StepStatus(Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class PlanStep:
    """A single step in a task plan."""
    description: str
    tool_name: str | None = None
    action: str | None = None
    params: dict[str, Any] = field(default_factory=dict)
    status: StepStatus = StepStatus.PENDING
    result: str = ""


@dataclass
class TaskPlan:
    """A plan consisting of ordered steps to accomplish a goal."""
    goal: str
    steps: list[PlanStep] = field(default_factory=list)

    @property
    def is_complete(self) -> bool:
        return all(
            s.status in (StepStatus.COMPLETED, StepStatus.FAILED)
            for s in self.steps
        )

    @property
    def current_step(self) -> PlanStep | None:
        for step in self.steps:
            if step.status in (StepStatus.PENDING, StepStatus.IN_PROGRESS):
                return step
        return None


PLANNING_PROMPT = """You are a task planner for a VFX pipeline agent.
Given a user request, break it down into concrete steps.

For each step, specify:
- description: what this step does
- tool_name: which tool to use (rez, gitea, shell, codegen, test) or null for reasoning steps
- action: the specific action to call on the tool
- params: parameters for the action

Respond with a JSON array of steps. Example:
[
  {"description": "Search for existing package", "tool_name": "rez", "action": "search", "params": {"query": "openexr"}},
  {"description": "Create package.py", "tool_name": "rez", "action": "create_package", "params": {"name": "openexr", "version": "3.2"}}
]

User request: {goal}
"""


class TaskPlanner:
    """Decomposes complex requests into executable plans using LLM."""

    def __init__(self, provider: LLMProvider):
        self._provider = provider

    async def create_plan(self, goal: str) -> TaskPlan:
        """Create a plan for the given goal using the LLM."""
        import json

        request = LLMRequest(
            messages=[
                Message(
                    role=MessageRole.SYSTEM,
                    content="You are a task planning assistant. Respond only with valid JSON.",
                ),
                Message(
                    role=MessageRole.USER,
                    content=PLANNING_PROMPT.format(goal=goal),
                ),
            ],
            temperature=0.1,
        )

        response = await self._provider.complete(request)

        # Parse the LLM response into plan steps
        steps = self._parse_steps(response.content)
        return TaskPlan(goal=goal, steps=steps)

    def _parse_steps(self, content: str) -> list[PlanStep]:
        """Parse LLM response into PlanStep objects."""
        import json

        # Try to extract JSON from the response
        content = content.strip()

        # Handle markdown code blocks
        if "```" in content:
            parts = content.split("```")
            for part in parts:
                part = part.strip()
                if part.startswith("json"):
                    part = part[4:].strip()
                try:
                    data = json.loads(part)
                    if isinstance(data, list):
                        content = part
                        break
                except (json.JSONDecodeError, ValueError):
                    continue

        try:
            data = json.loads(content)
        except json.JSONDecodeError:
            # If JSON parsing fails, create a single step
            return [PlanStep(description=content)]

        if not isinstance(data, list):
            data = [data]

        steps = []
        for item in data:
            if isinstance(item, dict):
                steps.append(PlanStep(
                    description=item.get("description", ""),
                    tool_name=item.get("tool_name"),
                    action=item.get("action"),
                    params=item.get("params", {}),
                ))
            elif isinstance(item, str):
                steps.append(PlanStep(description=item))

        return steps
