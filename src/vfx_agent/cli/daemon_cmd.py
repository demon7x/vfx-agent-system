"""CLI commands for daemon, jobs, and hooks management."""

from __future__ import annotations

import asyncio
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from vfx_agent.config.loader import load_config

console = Console()

# --- Daemon commands ---

daemon_app = typer.Typer(name="daemon", help="Manage the VFX agent daemon")


@daemon_app.command()
def start(
    config: Optional[str] = typer.Option(None, "--config", "-c"),
    foreground: bool = typer.Option(True, "--foreground/--background", "-f/-b",
                                    help="Run in foreground (default) or background"),
) -> None:
    """Start the daemon (scheduler + webhook server + watchers)."""
    cfg = load_config(config_path=config)

    from vfx_agent.daemon.pidfile import PIDFile

    pidfile = PIDFile(cfg.daemon.pid_file)
    if pidfile.is_running():
        console.print(f"[warning]Daemon already running (PID: {pidfile.read()})[/warning]")
        raise typer.Exit(1)

    import logging
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler(cfg.daemon.log_file),
        ],
    )

    from vfx_agent.daemon.manager import DaemonManager

    manager = DaemonManager(cfg)

    console.print("[agent]Starting VFX Agent Daemon...[/agent]")

    async def _run() -> None:
        try:
            await manager.start()
        finally:
            await manager.stop()

    try:
        asyncio.run(_run())
    except KeyboardInterrupt:
        console.print("\n[info]Daemon stopped.[/info]")


@daemon_app.command()
def stop(
    config: Optional[str] = typer.Option(None, "--config", "-c"),
) -> None:
    """Stop the running daemon."""
    cfg = load_config(config_path=config)
    from vfx_agent.daemon.pidfile import PIDFile

    pidfile = PIDFile(cfg.daemon.pid_file)

    if not pidfile.is_running():
        console.print("[info]Daemon is not running.[/info]")
        return

    pid = pidfile.read()
    if pidfile.stop_process():
        console.print(f"[info]Sent stop signal to daemon (PID: {pid})[/info]")
    else:
        console.print("[error]Failed to stop daemon.[/error]")


@daemon_app.command()
def status(
    config: Optional[str] = typer.Option(None, "--config", "-c"),
) -> None:
    """Show daemon status."""
    cfg = load_config(config_path=config)
    from vfx_agent.daemon.pidfile import PIDFile

    pidfile = PIDFile(cfg.daemon.pid_file)
    pid = pidfile.read()
    running = pidfile.is_running()

    if running:
        console.print(f"[agent]Daemon is running (PID: {pid})[/agent]")
    else:
        console.print("[info]Daemon is not running.[/info]")

    # Show configured jobs
    if cfg.scheduler.jobs:
        table = Table(title="Scheduled Jobs")
        table.add_column("Name", style="cyan")
        table.add_column("Cron", style="white")
        table.add_column("Enabled", style="green")
        table.add_column("Notifications")

        for job in cfg.scheduler.jobs:
            table.add_row(
                job.name,
                job.cron,
                "Yes" if job.enabled else "No",
                ", ".join(job.notifications),
            )
        console.print(table)

    # Show configured hooks
    total_hooks = (
        len(cfg.hooks.webhooks)
        + len(cfg.hooks.fs_watches)
        + len(cfg.hooks.shotgrid_hooks)
    )
    if total_hooks > 0:
        table = Table(title="Registered Hooks")
        table.add_column("Name", style="cyan")
        table.add_column("Type", style="magenta")
        table.add_column("Trigger")
        table.add_column("Notifications")

        for hook in cfg.hooks.webhooks:
            table.add_row(
                hook.name, "Webhook",
                f"{hook.repo} [{', '.join(hook.events)}]",
                ", ".join(hook.notifications),
            )
        for watch in cfg.hooks.fs_watches:
            table.add_row(
                watch.name, "Filesystem",
                f"{watch.path} [{', '.join(watch.patterns)}]",
                ", ".join(watch.notifications),
            )
        for hook in cfg.hooks.shotgrid_hooks:
            table.add_row(
                hook.name, "ShotGrid",
                f"{hook.entity_type}.{hook.field} -> {hook.values}",
                ", ".join(hook.notifications),
            )
        console.print(table)


# --- Jobs commands ---

jobs_app = typer.Typer(name="jobs", help="Manage scheduled jobs")


@jobs_app.command("list")
def jobs_list(
    config: Optional[str] = typer.Option(None, "--config", "-c"),
) -> None:
    """List scheduled jobs and their recent history."""
    cfg = load_config(config_path=config)
    from vfx_agent.scheduler.history import JobHistory

    history = JobHistory(cfg.scheduler.history_path)

    if not cfg.scheduler.jobs:
        console.print("[info]No jobs configured.[/info]")
        return

    table = Table(title="Scheduled Jobs")
    table.add_column("Name", style="cyan")
    table.add_column("Cron")
    table.add_column("Enabled", style="green")
    table.add_column("Last Run")
    table.add_column("Last Status")

    for job in cfg.scheduler.jobs:
        entries = history.query(job_name=job.name, last_n=1)
        if entries:
            last = entries[-1]
            last_run = last.get("ts", "N/A")[:19]
            last_status = last.get("status", "N/A")
        else:
            last_run = "Never"
            last_status = "-"

        table.add_row(
            job.name,
            job.cron,
            "Yes" if job.enabled else "No",
            last_run,
            last_status,
        )

    console.print(table)


@jobs_app.command("history")
def jobs_history(
    name: Optional[str] = typer.Argument(None, help="Job name (all if omitted)"),
    last: int = typer.Option(10, "--last", "-n", help="Number of entries"),
    config: Optional[str] = typer.Option(None, "--config", "-c"),
) -> None:
    """Show job execution history."""
    cfg = load_config(config_path=config)
    from vfx_agent.scheduler.history import JobHistory

    history = JobHistory(cfg.scheduler.history_path)
    entries = history.query(job_name=name, last_n=last)

    if not entries:
        console.print("[info]No history entries found.[/info]")
        return

    table = Table(title=f"Job History (last {last})")
    table.add_column("Time", style="dim")
    table.add_column("Job", style="cyan")
    table.add_column("Status")
    table.add_column("Duration")
    table.add_column("Error", style="red")

    for entry in entries:
        status_style = "green" if entry["status"] == "success" else "red"
        table.add_row(
            entry.get("ts", "")[:19],
            entry.get("job", ""),
            f"[{status_style}]{entry.get('status', '')}[/{status_style}]",
            f"{entry.get('duration_s', 0):.1f}s",
            entry.get("error", "")[:60],
        )

    console.print(table)


# --- Hooks commands ---

hooks_app = typer.Typer(name="hooks", help="Manage event hooks")


@hooks_app.command("list")
def hooks_list(
    config: Optional[str] = typer.Option(None, "--config", "-c"),
) -> None:
    """List all registered hooks."""
    cfg = load_config(config_path=config)

    total = (
        len(cfg.hooks.webhooks)
        + len(cfg.hooks.fs_watches)
        + len(cfg.hooks.shotgrid_hooks)
    )

    if total == 0:
        console.print("[info]No hooks configured.[/info]")
        return

    table = Table(title="Registered Hooks")
    table.add_column("Name", style="cyan")
    table.add_column("Type", style="magenta")
    table.add_column("Trigger")
    table.add_column("Task Preview")

    for hook in cfg.hooks.webhooks:
        table.add_row(
            hook.name, "Webhook",
            f"{hook.repo} [{', '.join(hook.events)}]",
            hook.task[:50] + "...",
        )
    for watch in cfg.hooks.fs_watches:
        table.add_row(
            watch.name, "Filesystem",
            f"{watch.path}",
            watch.task[:50] + "...",
        )
    for hook in cfg.hooks.shotgrid_hooks:
        table.add_row(
            hook.name, "ShotGrid",
            f"{hook.entity_type}.{hook.field}",
            hook.task[:50] + "...",
        )

    console.print(table)
