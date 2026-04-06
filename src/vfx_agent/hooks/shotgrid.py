"""ShotGrid event poller for status change hooks."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from vfx_agent.config.schema import ShotGridHookDefinition
from vfx_agent.hooks.dispatcher import HookDispatcher

logger = logging.getLogger(__name__)


class ShotGridPoller:
    """Poll ShotGrid for entity status changes and dispatch hooks.

    Uses the ShotGrid REST API to periodically check for entities
    matching the hook criteria. Tracks last-seen state to detect changes.

    Note: Requires `shotgun_api3` to be installed and SHOTGRID_URL,
    SHOTGRID_SCRIPT_NAME, SHOTGRID_API_KEY environment variables.
    """

    def __init__(
        self,
        hooks: list[ShotGridHookDefinition],
        dispatcher: HookDispatcher,
    ):
        self._hooks = hooks
        self._dispatcher = dispatcher
        self._tasks: list[asyncio.Task] = []
        self._running = False
        # Track last-seen field values: {hook_name: {entity_id: value}}
        self._state: dict[str, dict[int, str]] = {}

    async def start(self) -> None:
        """Start polling for each configured ShotGrid hook."""
        self._running = True

        for hook in self._hooks:
            self._state[hook.name] = {}
            task = asyncio.create_task(self._poll_loop(hook))
            self._tasks.append(task)
            logger.info(
                f"ShotGrid poller started: {hook.name} "
                f"({hook.entity_type}.{hook.field}, every {hook.poll_interval_seconds}s)"
            )

    async def stop(self) -> None:
        """Stop all polling tasks."""
        self._running = False
        for task in self._tasks:
            task.cancel()
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks.clear()
        logger.info("ShotGrid pollers stopped")

    async def _poll_loop(self, hook: ShotGridHookDefinition) -> None:
        """Polling loop for a single hook definition."""
        while self._running:
            try:
                await self._check_changes(hook)
            except Exception as e:
                logger.error(f"ShotGrid poll error for {hook.name}: {e}")

            await asyncio.sleep(hook.poll_interval_seconds)

    async def _check_changes(self, hook: ShotGridHookDefinition) -> None:
        """Query ShotGrid and dispatch events for changed entities."""
        sg = self._get_sg_connection()
        if sg is None:
            return

        # Run the blocking ShotGrid query in a thread pool
        loop = asyncio.get_event_loop()
        entities = await loop.run_in_executor(
            None,
            lambda: sg.find(
                hook.entity_type,
                filters=[[hook.field, "in", hook.values]] if hook.values else [],
                fields=[hook.field, "code", "project.Project.name"],
            ),
        )

        state = self._state[hook.name]

        for entity in entities:
            entity_id = entity["id"]
            current_value = str(entity.get(hook.field, ""))
            previous_value = state.get(entity_id)

            if previous_value is not None and previous_value != current_value:
                # Value changed - dispatch event
                await self._dispatcher.dispatch_shotgrid_event(
                    hook_name=hook.name,
                    entity_type=hook.entity_type,
                    entity_id=entity_id,
                    entity_name=entity.get("code", str(entity_id)),
                    project_name=entity.get("project.Project.name", ""),
                    field=hook.field,
                    new_value=current_value,
                )

            # Update state
            state[entity_id] = current_value

    def _get_sg_connection(self) -> Any:
        """Get a ShotGrid API connection (lazy, cached)."""
        try:
            import os
            import shotgun_api3

            url = os.getenv("SHOTGRID_URL", "")
            script = os.getenv("SHOTGRID_SCRIPT_NAME", "")
            key = os.getenv("SHOTGRID_API_KEY", "")

            if not all([url, script, key]):
                logger.debug("ShotGrid credentials not configured")
                return None

            return shotgun_api3.Shotgun(url, script_name=script, api_key=key)
        except ImportError:
            logger.debug("shotgun_api3 not installed")
            return None
