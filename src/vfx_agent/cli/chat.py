"""Interactive REPL chat mode for the VFX agent."""

from __future__ import annotations

import asyncio

from rich.prompt import Prompt

from vfx_agent.cli.output import (
    confirm_action,
    console,
    print_agent,
    print_error,
)
from vfx_agent.config.schema import AppConfig
from vfx_agent.core.agent import AgentLoop
from vfx_agent.core.factory import build_agent


async def _cli_confirm(command: str, reason: str) -> bool:
    """Interactive confirmation callback for CLI mode."""
    return confirm_action(f"{reason}\nCommand: {command}\nAllow?")


def run_chat(config: AppConfig) -> None:
    """Run the interactive chat REPL."""
    agent = build_agent(config, confirm_callback=_cli_confirm)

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
            response = asyncio.run(agent.run(user_input))
            print_agent(response)
        except KeyboardInterrupt:
            console.print("\n[warning]Interrupted.[/warning]")
        except Exception as e:
            print_error(str(e))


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
    console.print("  - Scheduled jobs (cron) and event hooks")
    console.print()
