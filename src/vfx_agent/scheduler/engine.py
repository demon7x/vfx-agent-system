"""Scheduler engine wrapping APScheduler for cron job execution."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from vfx_agent.config.schema import AppConfig, JobDefinition, SchedulerConfig
from vfx_agent.notifications.base import NotificationRouter
from vfx_agent.scheduler.history import JobHistory
from vfx_agent.scheduler.job import JobExecutor

logger = logging.getLogger(__name__)


class SchedulerEngine:
    """Manages scheduled cron jobs using APScheduler.

    Each job invokes the AgentLoop with a predefined prompt.
    Concurrency is limited by a semaphore.
    """

    def __init__(
        self,
        config: AppConfig,
        notifier: NotificationRouter,
        history: JobHistory,
    ):
        self._config = config
        self._scheduler_config = config.scheduler
        self._executor = JobExecutor(config, notifier, history)
        self._semaphore = asyncio.Semaphore(self._scheduler_config.max_concurrent_jobs)
        self._scheduler: Any = None  # APScheduler instance

    async def start(self) -> None:
        """Start the scheduler with all enabled jobs."""
        try:
            from apscheduler.schedulers.asyncio import AsyncIOScheduler
            from apscheduler.triggers.cron import CronTrigger
        except ImportError:
            logger.error("APScheduler not installed. Run: pip install apscheduler")
            return

        self._scheduler = AsyncIOScheduler()

        for job_def in self._scheduler_config.jobs:
            if not job_def.enabled:
                logger.info(f"Skipping disabled job: {job_def.name}")
                continue

            # Parse cron expression
            try:
                parts = job_def.cron.split()
                trigger = CronTrigger(
                    minute=parts[0] if len(parts) > 0 else "*",
                    hour=parts[1] if len(parts) > 1 else "*",
                    day=parts[2] if len(parts) > 2 else "*",
                    month=parts[3] if len(parts) > 3 else "*",
                    day_of_week=parts[4] if len(parts) > 4 else "*",
                )
            except (IndexError, ValueError) as e:
                logger.error(f"Invalid cron expression for job {job_def.name}: {e}")
                continue

            self._scheduler.add_job(
                self._run_job,
                trigger=trigger,
                args=[job_def],
                id=job_def.name,
                name=job_def.name,
                max_instances=1,
            )
            logger.info(f"Scheduled job: {job_def.name} ({job_def.cron})")

        self._scheduler.start()
        logger.info(f"Scheduler started with {len(self._scheduler.get_jobs())} jobs")

    async def stop(self) -> None:
        """Stop the scheduler gracefully."""
        if self._scheduler:
            self._scheduler.shutdown(wait=True)
            logger.info("Scheduler stopped")

    async def _run_job(self, job_def: JobDefinition) -> None:
        """Execute a single job with concurrency control."""
        async with self._semaphore:
            logger.info(f"Running job: {job_def.name}")
            await asyncio.wait_for(
                self._executor.execute(
                    name=job_def.name,
                    task=job_def.task,
                    notifications=job_def.notifications,
                    source_prefix="scheduler",
                ),
                timeout=job_def.timeout_seconds,
            )

    def get_jobs(self) -> list[dict[str, Any]]:
        """Return status of all scheduled jobs."""
        if not self._scheduler:
            return []
        jobs = []
        for job in self._scheduler.get_jobs():
            jobs.append({
                "name": job.name,
                "next_run": str(job.next_run_time) if job.next_run_time else "paused",
                "trigger": str(job.trigger),
            })
        return jobs
