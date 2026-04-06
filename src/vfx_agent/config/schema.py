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


# --- Scheduler Config ---

class JobDefinition(BaseModel):
    name: str
    cron: str  # APScheduler cron expression, e.g. "0 2 * * *"
    task: str  # Agent prompt to execute
    enabled: bool = True
    timeout_seconds: int = 600
    notifications: list[str] = Field(default_factory=lambda: ["log"])
    tools: list[str] = Field(default_factory=list)  # empty = all tools


class SchedulerConfig(BaseModel):
    jobs: list[JobDefinition] = Field(default_factory=list)
    history_path: str = "/var/log/vfx_agent/job_history.jsonl"
    max_concurrent_jobs: int = 4


# --- Hooks Config ---

class WebhookServerConfig(BaseModel):
    host: str = "0.0.0.0"
    port: int = 9800
    secret: str = ""  # HMAC secret for Gitea webhook validation


class WebhookHookDefinition(BaseModel):
    name: str
    repo: str = "*"  # repo filter pattern
    events: list[str] = Field(default_factory=lambda: ["push"])
    task: str  # agent prompt template with {event} placeholders
    notifications: list[str] = Field(default_factory=lambda: ["log"])


class FsWatchDefinition(BaseModel):
    name: str
    path: str
    patterns: list[str] = Field(default_factory=lambda: ["*"])
    events: list[str] = Field(default_factory=lambda: ["created", "modified"])
    debounce_seconds: float = 5.0
    task: str
    notifications: list[str] = Field(default_factory=lambda: ["log"])


class ShotGridHookDefinition(BaseModel):
    name: str
    entity_type: str  # "Shot", "Asset", "Task", etc.
    field: str  # "sg_status_list", etc.
    values: list[str] = Field(default_factory=list)
    poll_interval_seconds: int = 60
    task: str
    notifications: list[str] = Field(default_factory=lambda: ["log"])


class HooksConfig(BaseModel):
    webhook_server: WebhookServerConfig = Field(default_factory=WebhookServerConfig)
    webhooks: list[WebhookHookDefinition] = Field(default_factory=list)
    fs_watches: list[FsWatchDefinition] = Field(default_factory=list)
    shotgrid_hooks: list[ShotGridHookDefinition] = Field(default_factory=list)


# --- Notifications Config ---

class SlackConfig(BaseModel):
    webhook_url: str = ""
    default_channel: str = "#vfx-pipeline"
    username: str = "VFX Agent"


class NotificationsConfig(BaseModel):
    slack: SlackConfig = Field(default_factory=SlackConfig)
    log_path: str = "/var/log/vfx_agent/notifications.jsonl"
    enabled_backends: list[str] = Field(default_factory=lambda: ["log"])


# --- Daemon Config ---

class DaemonConfig(BaseModel):
    pid_file: str = "/tmp/vfx_agent_daemon.pid"
    log_file: str = "/var/log/vfx_agent/daemon.log"


class AppConfig(BaseModel):
    llm: LLMConfig = Field(default_factory=LLMConfig)
    routing: RoutingConfig = Field(default_factory=RoutingConfig)
    rez: RezConfig = Field(default_factory=RezConfig)
    gitea: GiteaConfig = Field(default_factory=GiteaConfig)
    safety: SafetyConfig = Field(default_factory=SafetyConfig)
    cli: CLIConfig = Field(default_factory=CLIConfig)
    scheduler: SchedulerConfig = Field(default_factory=SchedulerConfig)
    hooks: HooksConfig = Field(default_factory=HooksConfig)
    notifications: NotificationsConfig = Field(default_factory=NotificationsConfig)
    daemon: DaemonConfig = Field(default_factory=DaemonConfig)
