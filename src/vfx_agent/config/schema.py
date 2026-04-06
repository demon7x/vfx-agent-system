"""Pydantic models for application configuration."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field


class SelfHostedLLMConfig(BaseModel):
    base_url: str = "http://localhost:8000/v1"
    model: str = "codellama-70b"
    api_key: str = ""
    max_tokens: int = 4096
    temperature: float = 0.1


class ClaudeCodeConfig(BaseModel):
    binary_path: str = "claude"
    max_turns: int = 10
    timeout_seconds: int = 300


class LLMConfig(BaseModel):
    self_hosted: SelfHostedLLMConfig = Field(default_factory=SelfHostedLLMConfig)
    claude_code: ClaudeCodeConfig = Field(default_factory=ClaudeCodeConfig)


class RoutingConfig(BaseModel):
    claude_code_tasks: list[str] = Field(default_factory=lambda: [
        "complex_code_generation",
        "code_refactoring",
        "test_generation",
        "code_review",
    ])
    default_provider: str = "self_hosted"


class RezConfig(BaseModel):
    packages_path: str = "~/packages"
    release_path: str = "/studio/rez/packages"
    config_file: str = "~/.rezconfig.py"


class GiteaConfig(BaseModel):
    base_url: str = "https://gitea.studio.local"
    api_token_env: str = "GITEA_API_TOKEN"
    default_org: str = "studio"


class SafetyConfig(BaseModel):
    rules_file: str = "safety_rules.yaml"
    default_policy: str = "confirm"  # allow | confirm | deny
    audit_log_path: str = "/var/log/vfx_agent/audit.jsonl"


class CLIConfig(BaseModel):
    history_file: str = "~/.vfx_agent_history"
    max_history: int = 1000


class AppConfig(BaseModel):
    llm: LLMConfig = Field(default_factory=LLMConfig)
    routing: RoutingConfig = Field(default_factory=RoutingConfig)
    rez: RezConfig = Field(default_factory=RezConfig)
    gitea: GiteaConfig = Field(default_factory=GiteaConfig)
    safety: SafetyConfig = Field(default_factory=SafetyConfig)
    cli: CLIConfig = Field(default_factory=CLIConfig)
