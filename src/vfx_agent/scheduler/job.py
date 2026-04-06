"""Job executor: runs agent tasks for scheduled jobs and hooks."""

from __future__ import annotations

import logging
import time
from typing import Any

from vfx_agent.config.schema import AppConfig, JobDefinition
from vfx_agent.core.factory import build_agent
from vfx_agent.notifications.base import NotificationEvent, NotificationRouter
from vfx_agent.scheduler.history import JobHistory

logger = logging.getLogger(__name__)


class JobExecutor:
    """Execute agent tasks for scheduled jobs and event hooks.

    Each execution creates a fresh AgentLoop to prevent context bleed.
    """

    def __init__(
        self,
        config: AppConfig,
        notifier: NotificationRouter,
        history: JobHistory,
    ):
        self._config = config
        self._notifier = notifier
        self._history = history

    async def execute(
        self,
        name: str,
        task: str,
        notifications: list[str] | None = None,
        source_prefix: str = "scheduler",
    ) -> str:
        """Execute an agent task and handle notifications/history.

        Args:
            name: Job or hook name.
            task: The prompt/task for the agent.
            notifications: Which notification backends to use.
            source_prefix: "scheduler" or "hook".

        Returns:
            The agent's response text.
        """
        source = f"{source_prefix}:{name}"
        notify_backends = notifications or ["log"]

        # Notify start
        await self._notifier.notify(
            NotificationEvent(
                source=source,
                status="started",
                summary=f"Executing: {task[:100]}...",
            ),
            backends=notify_backends,
        )

        start_time = time.monotonic()
        try:
            agent = build_agent(self._config)
            response = await agent.run(task)
            duration = time.monotonic() - start_time

            # Record success
            self._history.record(
                job_name=name,
                status="success",
                output=response,
                duration_seconds=duration,
            )

            # Notify success
            await self._notifier.notify(
                NotificationEvent(
                    source=source,
                    status="success",
                    summary=f"Completed in {duration:.1f}s",
                    details=response,
                ),
                backends=notify_backends,
            )

            return response

        except Exception as e:
            duration = time.monotonic() - start_time
            error_msg = str(e)
            logger.exception(f"Job {name} failed: {error_msg}")

            # Record failure
            self._history.record(
                job_name=name,
                status="failure",
                duration_seconds=duration,
                error=error_msg,
            )

            # Notify failure
            await self._notifier.notify(
                NotificationEvent(
                    source=source,
                    status="failure",
                    summary=f"Failed after {duration:.1f}s: {error_msg}",
                    details=error_msg,
                ),
                backends=notify_backends,
            )

            return f"Error: {error_msg}"
