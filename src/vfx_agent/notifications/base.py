"""Notification system base classes."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


@dataclass
class NotificationEvent:
    """An event to be sent to notification backends."""
    source: str  # e.g., "scheduler:rez-nightly-build" or "hook:auto-build-on-push"
    status: str  # "started", "success", "failure"
    summary: str
    details: str = ""
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    extra: dict[str, Any] = field(default_factory=dict)


class NotificationBackend(ABC):
    """Abstract base for notification backends."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Backend identifier (e.g., 'slack', 'log')."""

    @abstractmethod
    async def send(self, event: NotificationEvent) -> None:
        """Send a notification event."""


class NotificationRouter:
    """Routes notification events to the appropriate backends."""

    def __init__(self) -> None:
        self._backends: dict[str, NotificationBackend] = {}

    def register(self, backend: NotificationBackend) -> None:
        self._backends[backend.name] = backend

    async def notify(
        self,
        event: NotificationEvent,
        backends: list[str] | None = None,
    ) -> None:
        """Send event to specified backends (or all if None)."""
        targets = backends or list(self._backends.keys())
        for name in targets:
            backend = self._backends.get(name)
            if backend:
                try:
                    await backend.send(event)
                except Exception:
                    # Notification failure should never crash the agent
                    pass
