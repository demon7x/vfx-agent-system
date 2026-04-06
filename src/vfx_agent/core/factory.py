"""Agent factory: wires together all components into a working AgentLoop."""

from __future__ import annotations

from pathlib import Path
from typing import Awaitable, Callable

from vfx_agent.config.schema import AppConfig
from vfx_agent.core.agent import AgentLoop
from vfx_agent.core.registry import ToolRegistry
from vfx_agent.llm.claude_code import ClaudeCodeProvider
from vfx_agent.llm.openai_compat import OpenAICompatProvider
from vfx_agent.llm.router import ModelRouter
from vfx_agent.safety.audit import AuditLogger
from vfx_agent.safety.guard import CommandGuard, ConfirmCallback
from vfx_agent.safety.rules import RuleEngine, SafetyRuleSet
from vfx_agent.tools.codegen.tool import CodeGenTool
from vfx_agent.tools.gitea.tool import GiteaTool
from vfx_agent.tools.rez.tool import RezTool
from vfx_agent.tools.shell.tool import ShellTool
from vfx_agent.tools.test.tool import TestTool

_CONFIG_DIR = Path(__file__).parent.parent.parent.parent / "config"


async def _deny_all(command: str, reason: str) -> bool:
    """Default callback for non-interactive mode: deny all confirmations."""
    return False


def build_agent(
    config: AppConfig,
    confirm_callback: ConfirmCallback | None = None,
) -> AgentLoop:
    """Build a fully wired AgentLoop from configuration.

    Args:
        config: Application configuration.
        confirm_callback: Async callback for command confirmation prompts.
            If None, all confirm-required commands are denied (safe for daemon).

    Returns:
        Ready-to-use AgentLoop instance.
    """
    callback = confirm_callback or _deny_all

    # Safety system
    rules_path = _CONFIG_DIR / config.safety.rules_file
    if rules_path.exists():
        rules = SafetyRuleSet.from_yaml(rules_path)
    else:
        rules = SafetyRuleSet(deny=[], allow=[], confirm=[])

    engine = RuleEngine(rules, default_policy=config.safety.default_policy)
    audit = AuditLogger(config.safety.audit_log_path)
    guard = CommandGuard(engine, audit, confirm_callback=callback)

    # LLM providers
    self_hosted = OpenAICompatProvider(config.llm.self_hosted)
    claude_code = ClaudeCodeProvider(config.llm.claude_code)
    providers = {"self_hosted": self_hosted, "claude_code": claude_code}
    router = ModelRouter(providers, config.routing)

    # Tools
    shell = ShellTool(guard)
    registry = ToolRegistry()
    registry.register(shell)
    registry.register(RezTool(config.rez, shell=shell))
    registry.register(GiteaTool(config.gitea))
    registry.register(TestTool(shell=shell))
    registry.register(CodeGenTool(provider=claude_code))

    return AgentLoop(router=router, registry=registry, config=config)
