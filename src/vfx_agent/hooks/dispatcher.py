"""Hook dispatcher: routes events to agent tasks."""

from __future__ import annotations

import asyncio
import fnmatch
import logging
from typing import Any

from vfx_agent.config.schema import AppConfig
from vfx_agent.notifications.base import NotificationRouter
from vfx_agent.scheduler.history import JobHistory
from vfx_agent.scheduler.job import JobExecutor

logger = logging.getLogger(__name__)


class HookDispatcher:
    """Central dispatcher that routes incoming events to agent tasks.

    Receives events from webhook server, filesystem watcher, or ShotGrid
    poller, matches them against registered hook definitions, and executes
    the corresponding agent tasks.
    """

    def __init__(
        self,
        config: AppConfig,
        notifier: NotificationRouter,
        history: JobHistory,
    ):
        self._config = config
        self._executor = JobExecutor(config, notifier, history)

    async def dispatch_webhook(
        self,
        event_type: str,
        payload: dict[str, Any],
    ) -> None:
        """Dispatch a Gitea webhook event."""
        repo_name = payload.get("repository", {}).get("full_name", "")

        for hook in self._config.hooks.webhooks:
            # Check event type match
            if event_type not in hook.events:
                continue

            # Check repo pattern match
            if hook.repo != "*" and not fnmatch.fnmatch(repo_name, hook.repo):
                continue

            # Format task prompt with event data
            template_vars = self._extract_webhook_vars(event_type, payload)
            task = hook.task.format_map(_SafeDict(template_vars))

            logger.info(f"Hook triggered: {hook.name} (event={event_type}, repo={repo_name})")
            asyncio.create_task(
                self._executor.execute(
                    name=hook.name,
                    task=task,
                    notifications=hook.notifications,
                    source_prefix="hook",
                )
            )

    async def dispatch_fs_event(
        self,
        watch_name: str,
        event_type: str,
        file_path: str,
    ) -> None:
        """Dispatch a filesystem watcher event."""
        for watch in self._config.hooks.fs_watches:
            if watch.name != watch_name:
                continue

            template_vars = {
                "file_path": file_path,
                "event_type": event_type,
                "watch_name": watch_name,
            }
            task = watch.task.format_map(_SafeDict(template_vars))

            logger.info(f"FS hook triggered: {watch.name} ({event_type}: {file_path})")
            asyncio.create_task(
                self._executor.execute(
                    name=watch.name,
                    task=task,
                    notifications=watch.notifications,
                    source_prefix="hook",
                )
            )

    async def dispatch_shotgrid_event(
        self,
        hook_name: str,
        entity_type: str,
        entity_id: int,
        entity_name: str,
        project_name: str,
        field: str,
        new_value: str,
    ) -> None:
        """Dispatch a ShotGrid status change event."""
        for hook in self._config.hooks.shotgrid_hooks:
            if hook.name != hook_name:
                continue

            template_vars = {
                "entity_type": entity_type,
                "entity_id": entity_id,
                "entity_name": entity_name,
                "project_name": project_name,
                "field": field,
                "new_value": new_value,
            }
            task = hook.task.format_map(_SafeDict(template_vars))

            logger.info(f"ShotGrid hook triggered: {hook.name} ({entity_type} {entity_name})")
            asyncio.create_task(
                self._executor.execute(
                    name=hook.name,
                    task=task,
                    notifications=hook.notifications,
                    source_prefix="hook",
                )
            )

    def _extract_webhook_vars(self, event_type: str, payload: dict) -> dict[str, str]:
        """Extract template variables from Gitea webhook payload."""
        repo = payload.get("repository", {})
        sender = payload.get("sender", {})

        vars = {
            "event_type": event_type,
            "repo": repo.get("full_name", ""),
            "repo_name": repo.get("name", ""),
            "repo_url": repo.get("html_url", ""),
            "pusher": sender.get("login", ""),
            "user": sender.get("login", ""),
        }

        # Push-specific
        if event_type == "push":
            vars["branch"] = payload.get("ref", "").replace("refs/heads/", "")
            commits = payload.get("commits", [])
            vars["commit_count"] = str(len(commits))
            if commits:
                vars["last_commit_msg"] = commits[-1].get("message", "")

        # Pull request-specific
        if event_type == "pull_request":
            pr = payload.get("pull_request", {})
            vars["title"] = pr.get("title", "")
            vars["url"] = pr.get("html_url", "")
            vars["pr_number"] = str(pr.get("number", ""))
            vars["head_branch"] = pr.get("head", {}).get("ref", "")
            vars["base_branch"] = pr.get("base", {}).get("ref", "")

        return vars


class _SafeDict(dict):
    """Dict subclass that returns the key as placeholder for missing keys."""

    def __missing__(self, key: str) -> str:
        return f"{{{key}}}"
