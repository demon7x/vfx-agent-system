"""OpenAI-compatible LLM provider for self-hosted models (vLLM, Ollama)."""

from __future__ import annotations

import json
from typing import Any

import httpx

from vfx_agent.config.schema import SelfHostedLLMConfig
from vfx_agent.core.types import MessageRole, ToolCall, ToolFunction
from vfx_agent.llm.base import LLMProvider
from vfx_agent.llm.schema import LLMRequest, LLMResponse


class OpenAICompatProvider(LLMProvider):
    """LLM provider that speaks the OpenAI chat completions API.

    Works with vLLM, Ollama, and any other OpenAI-compatible endpoint.
    """

    def __init__(self, config: SelfHostedLLMConfig):
        self._config = config
        self._base_url = config.base_url.rstrip("/")
        self._client = httpx.AsyncClient(
            base_url=self._base_url,
            headers=self._build_headers(),
            timeout=httpx.Timeout(120.0, connect=10.0),
        )

    def _build_headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self._config.api_key:
            headers["Authorization"] = f"Bearer {self._config.api_key}"
        return headers

    @property
    def name(self) -> str:
        return "self_hosted"

    def _format_messages(self, messages: list) -> list[dict[str, Any]]:
        """Convert internal Message objects to OpenAI API format."""
        formatted = []
        for msg in messages:
            entry: dict[str, Any] = {
                "role": msg.role.value,
                "content": msg.content,
            }
            if msg.name:
                entry["name"] = msg.name
            if msg.tool_call_id:
                entry["tool_call_id"] = msg.tool_call_id
            if msg.tool_calls:
                entry["tool_calls"] = [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.function_name,
                            "arguments": json.dumps(tc.arguments),
                        },
                    }
                    for tc in msg.tool_calls
                ]
            formatted.append(entry)
        return formatted

    def _format_tools(self, tools: list[ToolFunction]) -> list[dict[str, Any]]:
        """Convert ToolFunction objects to OpenAI tools format."""
        return [
            {
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": tool.parameters,
                },
            }
            for tool in tools
        ]

    def _parse_response(self, data: dict[str, Any]) -> LLMResponse:
        """Parse OpenAI API response into LLMResponse."""
        choice = data["choices"][0]
        message = choice["message"]

        tool_calls = []
        if "tool_calls" in message and message["tool_calls"]:
            for tc in message["tool_calls"]:
                args = tc["function"].get("arguments", "{}")
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except json.JSONDecodeError:
                        args = {"raw": args}
                tool_calls.append(ToolCall(
                    id=tc["id"],
                    function_name=tc["function"]["name"],
                    arguments=args,
                ))

        return LLMResponse(
            content=message.get("content", "") or "",
            tool_calls=tool_calls,
            finish_reason=choice.get("finish_reason", "stop"),
            usage=data.get("usage", {}),
            raw=data,
        )

    async def complete(self, request: LLMRequest) -> LLMResponse:
        payload: dict[str, Any] = {
            "model": self._config.model,
            "messages": self._format_messages(request.messages),
            "max_tokens": request.max_tokens,
            "temperature": request.temperature,
        }
        if request.stop:
            payload["stop"] = request.stop

        response = await self._client.post("/chat/completions", json=payload)
        response.raise_for_status()
        return self._parse_response(response.json())

    async def complete_with_tools(
        self,
        request: LLMRequest,
        tools: list[ToolFunction],
    ) -> LLMResponse:
        payload: dict[str, Any] = {
            "model": self._config.model,
            "messages": self._format_messages(request.messages),
            "max_tokens": request.max_tokens,
            "temperature": request.temperature,
            "tools": self._format_tools(tools),
        }
        if request.stop:
            payload["stop"] = request.stop

        response = await self._client.post("/chat/completions", json=payload)
        response.raise_for_status()
        return self._parse_response(response.json())

    async def health_check(self) -> bool:
        try:
            response = await self._client.get("/models")
            return response.status_code == 200
        except Exception:
            return False

    async def close(self) -> None:
        await self._client.aclose()
