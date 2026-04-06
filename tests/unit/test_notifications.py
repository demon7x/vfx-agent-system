"""Tests for notification system."""

import json
from pathlib import Path

import pytest

from vfx_agent.notifications.base import NotificationBackend, NotificationEvent, NotificationRouter
from vfx_agent.notifications.log import LogNotifier


class TestNotificationEvent:
    def test_defaults(self):
        event = NotificationEvent(source="test", status="success", summary="done")
        assert event.source == "test"
        assert event.status == "success"
        assert event.timestamp is not None
        assert event.extra == {}


class TestLogNotifier:
    @pytest.mark.asyncio
    async def test_send_writes_jsonl(self, tmp_path: Path):
        log_file = tmp_path / "notify.jsonl"
        notifier = LogNotifier(log_file)

        event = NotificationEvent(
            source="scheduler:test-job",
            status="success",
            summary="Completed",
            details="All good",
        )
        await notifier.send(event)

        lines = log_file.read_text().strip().split("\n")
        assert len(lines) == 1
        entry = json.loads(lines[0])
        assert entry["source"] == "scheduler:test-job"
        assert entry["status"] == "success"

    @pytest.mark.asyncio
    async def test_send_appends(self, tmp_path: Path):
        log_file = tmp_path / "notify.jsonl"
        notifier = LogNotifier(log_file)

        for i in range(3):
            await notifier.send(NotificationEvent(
                source=f"job-{i}", status="success", summary=f"Done {i}",
            ))

        lines = log_file.read_text().strip().split("\n")
        assert len(lines) == 3


class TestNotificationRouter:
    @pytest.mark.asyncio
    async def test_route_to_specific_backends(self, tmp_path: Path):
        router = NotificationRouter()
        log1 = LogNotifier(tmp_path / "log1.jsonl")
        log1_name = "log"
        router.register(log1)

        event = NotificationEvent(source="test", status="success", summary="ok")
        await router.notify(event, backends=["log"])

        assert (tmp_path / "log1.jsonl").exists()

    @pytest.mark.asyncio
    async def test_route_to_all(self, tmp_path: Path):
        router = NotificationRouter()
        router.register(LogNotifier(tmp_path / "a.jsonl"))

        event = NotificationEvent(source="test", status="success", summary="ok")
        await router.notify(event)  # no backends specified = all

        assert (tmp_path / "a.jsonl").exists()

    @pytest.mark.asyncio
    async def test_missing_backend_ignored(self):
        router = NotificationRouter()
        event = NotificationEvent(source="test", status="success", summary="ok")
        # Should not raise
        await router.notify(event, backends=["nonexistent"])
