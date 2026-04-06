"""CodeGenTool: code generation and modification using LLM."""

from __future__ import annotations

from typing import Any

from vfx_agent.core.types import Message, MessageRole, ToolFunction, ToolResult
from vfx_agent.llm.base import LLMProvider
from vfx_agent.llm.schema import LLMRequest
from vfx_agent.tools.base import BaseTool


class CodeGenTool(BaseTool):
    """Generate, modify, and scaffold code using an LLM provider.

    This tool delegates to an LLM (typically Claude Code) for complex
    code generation tasks.
    """

    def __init__(self, provider: LLMProvider | None = None):
        self._provider = provider

    def set_provider(self, provider: LLMProvider) -> None:
        """Set the LLM provider (deferred initialization)."""
        self._provider = provider

    @property
    def name(self) -> str:
        return "codegen"

    @property
    def description(self) -> str:
        return "Generate, modify, or scaffold code using AI"

    def get_schema(self) -> list[ToolFunction]:
        return [
            ToolFunction(
                name="codegen.generate",
                description="Generate code based on a natural language description",
                parameters={
                    "type": "object",
                    "properties": {
                        "description": {
                            "type": "string",
                            "description": "What code to generate",
                        },
                        "language": {
                            "type": "string",
                            "description": "Programming language (default: python)",
                        },
                        "context": {
                            "type": "string",
                            "description": "Additional context (existing code, requirements)",
                        },
                    },
                    "required": ["description"],
                },
            ),
            ToolFunction(
                name="codegen.modify",
                description="Modify existing code based on instructions",
                parameters={
                    "type": "object",
                    "properties": {
                        "code": {
                            "type": "string",
                            "description": "The existing code to modify",
                        },
                        "instructions": {
                            "type": "string",
                            "description": "What modifications to make",
                        },
                        "language": {
                            "type": "string",
                            "description": "Programming language",
                        },
                    },
                    "required": ["code", "instructions"],
                },
            ),
            ToolFunction(
                name="codegen.scaffold",
                description="Create a project scaffold with directory structure and files",
                parameters={
                    "type": "object",
                    "properties": {
                        "project_type": {
                            "type": "string",
                            "description": "Type of project (e.g., rez_package, python_tool, maya_plugin)",
                        },
                        "name": {
                            "type": "string",
                            "description": "Project/package name",
                        },
                        "options": {
                            "type": "object",
                            "description": "Additional options for scaffolding",
                        },
                    },
                    "required": ["project_type", "name"],
                },
            ),
        ]

    async def execute(self, action: str, params: dict[str, Any]) -> ToolResult:
        if self._provider is None:
            return ToolResult(
                success=False,
                output="",
                error="Code generation provider not configured",
            )

        handlers = {
            "generate": self._generate,
            "modify": self._modify,
            "scaffold": self._scaffold,
        }

        handler = handlers.get(action)
        if not handler:
            return ToolResult(success=False, output="", error=f"Unknown action: {action}")

        return await handler(params)

    async def _generate(self, params: dict[str, Any]) -> ToolResult:
        language = params.get("language", "python")
        context = params.get("context", "")

        prompt = f"""Generate {language} code for the following requirement:

{params['description']}

{f'Context: {context}' if context else ''}

Requirements:
- Write clean, production-quality code
- Include necessary imports
- Follow {language} best practices
- Add minimal, useful comments only where logic is non-obvious

Return only the code, no explanations."""

        return await self._ask_llm(prompt)

    async def _modify(self, params: dict[str, Any]) -> ToolResult:
        language = params.get("language", "python")

        prompt = f"""Modify the following {language} code according to the instructions.

Original code:
```{language}
{params['code']}
```

Instructions: {params['instructions']}

Return the complete modified code. Do not omit unchanged parts."""

        return await self._ask_llm(prompt)

    async def _scaffold(self, params: dict[str, Any]) -> ToolResult:
        options = params.get("options", {})

        prompt = f"""Create a project scaffold for a {params['project_type']} named "{params['name']}".

Additional options: {options}

For each file, output the relative path and content in this format:
--- FILE: path/to/file ---
file content here
--- END FILE ---

Include all necessary files (package.py, __init__.py, README, etc.)."""

        return await self._ask_llm(prompt)

    async def _ask_llm(self, prompt: str) -> ToolResult:
        request = LLMRequest(
            messages=[
                Message(role=MessageRole.SYSTEM, content="You are a code generation assistant for VFX pipeline tools. Write clean, production-quality code."),
                Message(role=MessageRole.USER, content=prompt),
            ],
        )

        try:
            response = await self._provider.complete(request)
            return ToolResult(
                success=True,
                output=response.content,
            )
        except Exception as e:
            return ToolResult(
                success=False,
                output="",
                error=f"Code generation failed: {e}",
            )
