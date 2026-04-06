"""JSONL file notification backend."""

from __future__ import annotations

import json
from pathlib import Path

from vfx_agent.notifications.base import NotificationBackend, NotificationEvent


class LogNotifier(NotificationBackend):
    """Write notification events to a JSONL log file."""

    def __init__(self, log_path: str | Path):
        self._log_path = Path(log_path).expanduser()
        self._log_path.parent.mkdir(parents=True, exist_ok=True)

    @property
    def name(self) -> str:
        return "log"

    async def send(self, event: NotificationEvent) -> None:
        entry = {
            "ts": event.timestamp.isoformat(),
            "source": event.source,
            "status": event.status,
            "summary": event.summary,
            "details": event.details,
            **event.extra,
        }
        with open(self._log_path, "a") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
