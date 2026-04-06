"""Interactive REPL chat mode for the VFX agent."""

from __future__ import annotations

import asyncio

from rich.prompt import Prompt

from vfx_agent.cli.output import (
    console,
    print_agent,
    print_error,
    print_info,
    print_tool_call,
    print_tool_result,
)
from vfx_agent.config.loader import load_config
from vfx_agent.config.schema import AppConfig
from vfx_agent.core.agent import AgentLoop
from vfx_agent.core.registry import ToolRegistry
from vfx_agent.llm.router import ModelRouter


def _build_agent(config: AppConfig) -> AgentLoop:
    """Build the agent with all components wired together."""
    from vfx_agent.config.schema import RoutingConfig
    from vfx_agent.llm.openai_compat import OpenAICompatProvider
    from vfx_agent.llm.claude_code import ClaudeCodeProvider
    from vfx_agent.safety.guard import CommandGuard
    from vfx_agent.safety.rules import RuleEngine, SafetyRuleSet
    from vfx_agent.safety.audit import AuditLogger
    from vfx_agent.tools.shell.tool import ShellTool
    from vfx_agent.tools.rez.tool import RezTool
    from vfx_agent.tools.gitea.tool import GiteaTool
    from vfx_agent.tools.codegen.tool import CodeGenTool
    from vfx_agent.tools.test.tool import TestTool
    from pathlib import Path

    # Build safety system
    config_dir = Path(__file__).parent.parent.parent.parent / "config"
    rules_path = config_dir / config.safety.rules_file

    async def cli_confirm(command: str, reason: str) -> bool:
        from vfx_agent.cli.output import confirm_action
        return confirm_action(f"{reason}\nCommand: {command}\nAllow?")

    if rules_path.exists():
        rules = SafetyRuleSet.from_yaml(rules_path)
    else:
        rules = SafetyRuleSet(deny=[], allow=[], confirm=[])

    engine = RuleEngine(rules, default_policy=config.safety.default_policy)
    audit = AuditLogger(config.safety.audit_log_path)
    guard = CommandGuard(engine, audit, confirm_callback=cli_confirm)

    # Build LLM providers
    providers: dict[str, any] = {}
    self_hosted = OpenAICompatProvider(config.llm.self_hosted)
    providers["self_hosted"] = self_hosted

    claude_code = ClaudeCodeProvider(config.llm.claude_code)
    providers["claude_code"] = claude_code

    router = ModelRouter(providers, config.routing)

    # Build tools
    shell = ShellTool(guard)
    registry = ToolRegistry()
    registry.register(shell)
    registry.register(RezTool(config.rez, shell=shell))
    registry.register(GiteaTool(config.gitea))
    registry.register(TestTool(shell=shell))

    codegen = CodeGenTool(provider=claude_code)
    registry.register(codegen)

    return AgentLoop(router=router, registry=registry, config=config)


def run_chat(config: AppConfig) -> None:
    """Run the interactive chat REPL."""
    agent = _build_agent(config)

    console.print()
    console.print("[agent]VFX Agent System v0.1.0[/agent]")
    console.print("[info]Type 'exit' or 'quit' to leave. Type 'reset' to clear context.[/info]")
    console.print("[info]Type 'help' for available commands.[/info]")
    console.print()

    while True:
        try:
            user_input = Prompt.ask("[green]you[/green]")
        except (EOFError, KeyboardInterrupt):
            console.print("\n[info]Goodbye![/info]")
            break

        user_input = user_input.strip()
        if not user_input:
            continue

        if user_input.lower() in ("exit", "quit"):
            console.print("[info]Goodbye![/info]")
            break

        if user_input.lower() == "reset":
            agent.reset()
            console.print("[info]Context cleared.[/info]")
            continue

        if user_input.lower() == "help":
            _print_help()
            continue

        try:
            response = asyncio.run(_run_agent(agent, user_input))
            print_agent(response)
        except KeyboardInterrupt:
            console.print("\n[warning]Interrupted.[/warning]")
        except Exception as e:
            print_error(str(e))


async def _run_agent(agent: AgentLoop, user_input: str) -> str:
    """Run the agent loop asynchronously."""
    return await agent.run(user_input)


def _print_help() -> None:
    """Print help information."""
    console.print()
    console.print("[agent]Available Commands:[/agent]")
    console.print("  [cyan]exit/quit[/cyan]  - Exit the agent")
    console.print("  [cyan]reset[/cyan]     - Clear conversation context")
    console.print("  [cyan]help[/cyan]      - Show this help")
    console.print()
    console.print("[agent]What I Can Do:[/agent]")
    console.print("  - Rez package management (build, release, create, search)")
    console.print("  - Gitea repository management (create repos, PRs, branches)")
    console.print("  - Generate and modify code")
    console.print("  - Run and analyze tests")
    console.print("  - Execute shell commands (with safety checks)")
    console.print()
