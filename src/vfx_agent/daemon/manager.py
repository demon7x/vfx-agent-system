"""Daemon manager: orchestrates scheduler, webhook server, and watchers."""

from __future__ import annotations

import asyncio
import logging
import signal
from typing import Any

from vfx_agent.config.schema import AppConfig
from vfx_agent.daemon.pidfile import PIDFile
from vfx_agent.hooks.dispatcher import HookDispatcher
from vfx_agent.hooks.fs_watcher import FsWatcher
from vfx_agent.hooks.shotgrid import ShotGridPoller
from vfx_agent.notifications.base import NotificationRouter
from vfx_agent.notifications.log import LogNotifier
from vfx_agent.notifications.slack import SlackNotifier
from vfx_agent.scheduler.engine import SchedulerEngine
from vfx_agent.scheduler.history import JobHistory

logger = logging.getLogger(__name__)


class DaemonManager:
    """Manages the lifecycle of all daemon subsystems.

    Subsystems:
    - SchedulerEngine: cron-based job scheduling
    - Webhook server: Gitea webhook HTTP receiver
    - FsWatcher: filesystem change monitoring
    - ShotGridPoller: ShotGrid status change polling
    """

    def __init__(self, config: AppConfig):
        self._config = config
        self._pidfile = PIDFile(config.daemon.pid_file)
        self._shutdown_event = asyncio.Event()

        # Build notification system
        self._notifier = NotificationRouter()
        self._notifier.register(LogNotifier(config.notifications.log_path))
        if config.notifications.slack.webhook_url:
            self._notifier.register(SlackNotifier(config.notifications.slack))

        # Build shared history
        self._history = JobHistory(config.scheduler.history_path)

        # Build dispatcher for hooks
        self._dispatcher = HookDispatcher(config, self._notifier, self._history)

        # Subsystem references
        self._scheduler: SchedulerEngine | None = None
        self._fs_watcher: FsWatcher | None = None
        self._sg_poller: ShotGridPoller | None = None
        self._webhook_task: asyncio.Task | None = None

    async def start(self) -> None:
        """Start all configured subsystems."""
        self._pidfile.write()

        loop = asyncio.get_event_loop()

        # Register signal handlers
        for sig in (signal.SIGTERM, signal.SIGINT):
            loop.add_signal_handler(sig, self._signal_handler)

        logger.info("VFX Agent Daemon starting...")

        # Start scheduler if jobs are configured
        if self._config.scheduler.jobs:
            self._scheduler = SchedulerEngine(
                self._config, self._notifier, self._history,
            )
            await self._scheduler.start()

        # Start webhook server if webhooks are configured
        if self._config.hooks.webhooks:
            from vfx_agent.hooks.webhook_server import run_webhook_server
            self._webhook_task = asyncio.create_task(
                run_webhook_server(
                    self._config.hooks.webhook_server,
                    self._dispatcher,
                )
            )

        # Start filesystem watcher if fs_watches are configured
        if self._config.hooks.fs_watches:
            self._fs_watcher = FsWatcher(
                self._config.hooks.fs_watches,
                self._dispatcher,
                loop,
            )
            self._fs_watcher.start()

        # Start ShotGrid poller if shotgrid_hooks are configured
        if self._config.hooks.shotgrid_hooks:
            self._sg_poller = ShotGridPoller(
                self._config.hooks.shotgrid_hooks,
                self._dispatcher,
            )
            await self._sg_poller.start()

        logger.info("VFX Agent Daemon is running. Press Ctrl+C to stop.")

        # Wait for shutdown signal
        await self._shutdown_event.wait()

    async def stop(self) -> None:
        """Gracefully stop all subsystems."""
        logger.info("Shutting down daemon...")

        if self._sg_poller:
            await self._sg_poller.stop()

        if self._fs_watcher:
            self._fs_watcher.stop()

        if self._webhook_task and not self._webhook_task.done():
            self._webhook_task.cancel()
            try:
                await self._webhook_task
            except asyncio.CancelledError:
                pass

        if self._scheduler:
            await self._scheduler.stop()

        self._pidfile.remove()
        logger.info("Daemon stopped.")

    def _signal_handler(self) -> None:
        """Handle SIGTERM/SIGINT by triggering graceful shutdown."""
        logger.info("Shutdown signal received")
        self._shutdown_event.set()

    def get_status(self) -> dict[str, Any]:
        """Return current status of all subsystems."""
        status: dict[str, Any] = {
            "running": self._pidfile.is_running(),
            "pid": self._pidfile.read(),
        }

        if self._scheduler:
            status["scheduled_jobs"] = self._scheduler.get_jobs()
        else:
            status["scheduled_jobs"] = []

        status["webhooks_active"] = self._webhook_task is not None and not self._webhook_task.done()
        status["fs_watcher_active"] = self._fs_watcher is not None
        status["shotgrid_poller_active"] = self._sg_poller is not None

        return status
