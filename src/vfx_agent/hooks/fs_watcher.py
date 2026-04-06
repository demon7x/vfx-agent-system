"""Filesystem watcher using watchdog for event-driven hooks."""

from __future__ import annotations

import asyncio
import fnmatch
import logging
import threading
import time
from pathlib import Path
from typing import Any

from vfx_agent.config.schema import FsWatchDefinition
from vfx_agent.hooks.dispatcher import HookDispatcher

logger = logging.getLogger(__name__)


class FsWatcher:
    """Watch filesystem directories and dispatch events to hooks.

    Uses watchdog to monitor directories in a background thread,
    with debouncing to avoid rapid-fire triggers.
    """

    def __init__(
        self,
        watches: list[FsWatchDefinition],
        dispatcher: HookDispatcher,
        loop: asyncio.AbstractEventLoop,
    ):
        self._watches = watches
        self._dispatcher = dispatcher
        self._loop = loop
        self._observer: Any = None
        self._debounce_timers: dict[str, float] = {}

    def start(self) -> None:
        """Start watching all configured directories."""
        try:
            from watchdog.observers import Observer
            from watchdog.events import FileSystemEventHandler, FileSystemEvent
        except ImportError:
            logger.error("Watchdog not installed. Run: pip install watchdog")
            return

        watcher = self  # capture for closure

        class _Handler(FileSystemEventHandler):
            def __init__(self, watch_def: FsWatchDefinition):
                self.watch_def = watch_def

            def on_any_event(self, event: FileSystemEvent):
                if event.is_directory:
                    return

                # Map watchdog event type to our event names
                event_map = {
                    "created": "created",
                    "modified": "modified",
                    "deleted": "deleted",
                    "moved": "moved",
                }
                event_type = event_map.get(event.event_type, "")
                if event_type not in self.watch_def.events:
                    return

                # Check pattern match
                file_name = Path(event.src_path).name
                if not any(fnmatch.fnmatch(file_name, p) for p in self.watch_def.patterns):
                    return

                # Debounce
                key = f"{self.watch_def.name}:{event.src_path}"
                now = time.time()
                last = watcher._debounce_timers.get(key, 0)
                if now - last < self.watch_def.debounce_seconds:
                    return
                watcher._debounce_timers[key] = now

                # Dispatch to async loop
                watcher._loop.call_soon_threadsafe(
                    asyncio.ensure_future,
                    watcher._dispatcher.dispatch_fs_event(
                        watch_name=self.watch_def.name,
                        event_type=event_type,
                        file_path=event.src_path,
                    ),
                )

        self._observer = Observer()

        for watch in self._watches:
            path = Path(watch.path).expanduser()
            if not path.exists():
                logger.warning(f"Watch path does not exist: {path}")
                continue

            handler = _Handler(watch)
            self._observer.schedule(handler, str(path), recursive=True)
            logger.info(f"Watching: {path} ({watch.name})")

        self._observer.start()
        logger.info(f"Filesystem watcher started with {len(self._watches)} watches")

    def stop(self) -> None:
        """Stop the filesystem observer."""
        if self._observer:
            self._observer.stop()
            self._observer.join(timeout=5)
            logger.info("Filesystem watcher stopped")
