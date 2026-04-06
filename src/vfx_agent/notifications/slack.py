"""Slack notification backend via incoming webhook."""

from __future__ import annotations

import httpx

from vfx_agent.config.schema import SlackConfig
from vfx_agent.notifications.base import NotificationBackend, NotificationEvent


_STATUS_EMOJI = {
    "started": ":hourglass_flowing_sand:",
    "success": ":white_check_mark:",
    "failure": ":x:",
}


class SlackNotifier(NotificationBackend):
    """Send notifications to Slack via incoming webhook URL."""

    def __init__(self, config: SlackConfig):
        self._config = config
        self._client = httpx.AsyncClient(timeout=10.0)

    @property
    def name(self) -> str:
        return "slack"

    async def send(self, event: NotificationEvent) -> None:
        if not self._config.webhook_url:
            return

        emoji = _STATUS_EMOJI.get(event.status, ":bell:")
        blocks = [
            {
                "type": "header",
                "text": {
                    "type": "plain_text",
                    "text": f"{emoji} {event.source}",
                },
            },
            {
                "type": "section",
                "fields": [
                    {"type": "mrkdwn", "text": f"*Status:* {event.status}"},
                    {"type": "mrkdwn", "text": f"*Time:* {event.timestamp.strftime('%Y-%m-%d %H:%M:%S UTC')}"},
                ],
            },
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": event.summary,
                },
            },
        ]

        if event.details:
            # Truncate details for Slack (max 3000 chars per block)
            details = event.details[:2900]
            if len(event.details) > 2900:
                details += "\n... (truncated)"
            blocks.append({
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"```{details}```",
                },
            })

        payload = {
            "username": self._config.username,
            "channel": self._config.default_channel,
            "blocks": blocks,
            "text": f"{emoji} [{event.status}] {event.source}: {event.summary}",
        }

        await self._client.post(self._config.webhook_url, json=payload)

    async def close(self) -> None:
        await self._client.aclose()
