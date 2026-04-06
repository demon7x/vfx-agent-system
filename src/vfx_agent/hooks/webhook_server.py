"""Lightweight HTTP server for receiving Gitea webhooks."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
from typing import Any

from vfx_agent.config.schema import WebhookServerConfig
from vfx_agent.hooks.dispatcher import HookDispatcher

logger = logging.getLogger(__name__)


def create_webhook_app(config: WebhookServerConfig, dispatcher: HookDispatcher) -> Any:
    """Create a Starlette ASGI app for receiving webhooks.

    Returns:
        Starlette application instance.
    """
    try:
        from starlette.applications import Starlette
        from starlette.requests import Request
        from starlette.responses import JSONResponse
        from starlette.routing import Route
    except ImportError:
        logger.error("Starlette not installed. Run: pip install starlette uvicorn")
        return None

    async def health(request: Request) -> JSONResponse:
        return JSONResponse({"status": "ok"})

    async def gitea_webhook(request: Request) -> JSONResponse:
        # Validate HMAC signature if secret is configured
        if config.secret:
            signature = request.headers.get("X-Gitea-Signature", "")
            body = await request.body()
            expected = hmac.new(
                config.secret.encode(),
                body,
                hashlib.sha256,
            ).hexdigest()
            if not hmac.compare_digest(signature, expected):
                logger.warning("Webhook signature validation failed")
                return JSONResponse({"error": "Invalid signature"}, status_code=403)
            payload = json.loads(body)
        else:
            payload = await request.json()

        event_type = request.headers.get("X-Gitea-Event", "unknown")
        repo = payload.get("repository", {}).get("full_name", "unknown")
        logger.info(f"Webhook received: {event_type} from {repo}")

        # Dispatch asynchronously (don't block the response)
        await dispatcher.dispatch_webhook(event_type, payload)

        return JSONResponse({"status": "received", "event": event_type})

    app = Starlette(
        routes=[
            Route("/health", health, methods=["GET"]),
            Route("/webhooks/gitea", gitea_webhook, methods=["POST"]),
        ],
    )

    return app


async def run_webhook_server(
    config: WebhookServerConfig,
    dispatcher: HookDispatcher,
) -> None:
    """Run the webhook HTTP server."""
    try:
        import uvicorn
    except ImportError:
        logger.error("Uvicorn not installed. Run: pip install uvicorn")
        return

    app = create_webhook_app(config, dispatcher)
    if app is None:
        return

    uvi_config = uvicorn.Config(
        app,
        host=config.host,
        port=config.port,
        log_level="info",
        loop="none",  # Share the existing event loop
    )
    server = uvicorn.Server(uvi_config)
    logger.info(f"Webhook server starting on {config.host}:{config.port}")
    await server.serve()
