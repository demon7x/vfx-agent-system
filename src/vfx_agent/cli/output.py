"""Rich console output formatting helpers."""

from __future__ import annotations

from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.syntax import Syntax
from rich.table import Table
from rich.theme import Theme

# Custom theme for VFX agent
_THEME = Theme({
    "agent": "bold cyan",
    "user": "bold green",
    "error": "bold red",
    "warning": "bold yellow",
    "info": "dim",
    "tool": "bold magenta",
})

console = Console(theme=_THEME)


def print_agent(message: str) -> None:
    """Print an agent response with markdown rendering."""
    console.print()
    console.print(Markdown(message))
    console.print()


def print_user(message: str) -> None:
    """Print a user message."""
    console.print(f"[user]> {message}[/user]")


def print_error(message: str) -> None:
    """Print an error message."""
    console.print(f"[error]Error: {message}[/error]")


def print_warning(message: str) -> None:
    """Print a warning message."""
    console.print(f"[warning]Warning: {message}[/warning]")


def print_info(message: str) -> None:
    """Print an info message."""
    console.print(f"[info]{message}[/info]")


def print_tool_call(tool_name: str, action: str, params: dict) -> None:
    """Print a tool call notification."""
    param_str = ", ".join(f"{k}={v!r}" for k, v in params.items())
    console.print(f"[tool]>> {tool_name}.{action}({param_str})[/tool]")


def print_tool_result(success: bool, output: str, error: str | None = None) -> None:
    """Print a tool execution result."""
    if success:
        if output.strip():
            console.print(Panel(output.strip(), title="Result", border_style="green"))
    else:
        console.print(Panel(
            error or "Unknown error",
            title="Error",
            border_style="red",
        ))


def print_code(code: str, language: str = "python") -> None:
    """Print syntax-highlighted code."""
    syntax = Syntax(code, language, theme="monokai", line_numbers=True)
    console.print(syntax)


def print_config_table(config: dict, title: str = "Configuration") -> None:
    """Print configuration as a formatted table."""
    table = Table(title=title)
    table.add_column("Key", style="cyan")
    table.add_column("Value", style="white")

    def _flatten(d: dict, prefix: str = "") -> list[tuple[str, str]]:
        items = []
        for k, v in d.items():
            key = f"{prefix}.{k}" if prefix else k
            if isinstance(v, dict):
                items.extend(_flatten(v, key))
            else:
                items.append((key, str(v)))
        return items

    for key, value in _flatten(config):
        table.add_row(key, value)

    console.print(table)


def confirm_action(message: str) -> bool:
    """Ask user for confirmation."""
    from rich.prompt import Confirm
    return Confirm.ask(f"[warning]{message}[/warning]")
