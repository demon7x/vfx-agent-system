"""Typer CLI application for the VFX agent."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console

from vfx_agent.config.loader import load_config

app = typer.Typer(
    name="vfx-agent",
    help="LLM-powered AI agent for VFX pipeline maintenance and tool development",
    no_args_is_help=True,
)
console = Console()


@app.command()
def chat(
    config: Optional[str] = typer.Option(
        None, "--config", "-c",
        help="Path to a custom config YAML file",
    ),
) -> None:
    """Start interactive chat mode."""
    cfg = load_config(config_path=config)
    from vfx_agent.cli.chat import run_chat
    run_chat(cfg)


@app.command()
def ask(
    question: str = typer.Argument(..., help="Question or command for the agent"),
    config: Optional[str] = typer.Option(
        None, "--config", "-c",
        help="Path to a custom config YAML file",
    ),
) -> None:
    """Ask the agent a single question."""
    cfg = load_config(config_path=config)

    from vfx_agent.cli.chat import _build_agent
    from vfx_agent.cli.output import print_agent, print_error

    agent = _build_agent(cfg)

    try:
        response = asyncio.run(agent.run(question))
        print_agent(response)
    except Exception as e:
        print_error(str(e))
        raise typer.Exit(1)


@app.command("config")
def show_config(
    config: Optional[str] = typer.Option(
        None, "--config", "-c",
        help="Path to a custom config YAML file",
    ),
) -> None:
    """Show current configuration."""
    cfg = load_config(config_path=config)
    from vfx_agent.cli.output import print_config_table
    print_config_table(cfg.model_dump(), title="VFX Agent Configuration")


@app.command()
def version() -> None:
    """Show version information."""
    console.print("vfx-agent v0.1.0")


def main() -> None:
    app()


if __name__ == "__main__":
    main()
