from __future__ import annotations

import os
from typing import Final

from fastapi import FastAPI, Request, Response

from .admin_alert_events import emit_admin_alert_operational_event
from .admin_alert_relay import AdminAlertRelay, AdminAlertSettings
from .durable_idempotency import GcsIdempotencyStore
from .errors import MarketBriefingError


MAX_PUSH_BODY_BYTES: Final = 65_536


class AdminAlertConfigError(MarketBriefingError):
    """Raised when the private admin-alert runtime is not configured."""


def create_admin_alert_app(relay: AdminAlertRelay) -> FastAPI:
    app = FastAPI(
        title="MarketSignalNote Admin Alert Relay",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )

    @app.middleware("http")
    async def secure_response(request: Request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Robots-Tag"] = "noindex, nofollow"
        return response

    @app.get("/healthz")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/pubsub/monitoring")
    async def monitoring_push(request: Request) -> Response:
        content_length = request.headers.get("content-length", "")
        if content_length.isdigit() and int(content_length) > MAX_PUSH_BODY_BYTES:
            return Response(status_code=204)
        body = await request.body()
        if len(body) > MAX_PUSH_BODY_BYTES:
            return Response(status_code=204)
        result = relay.handle(body)
        emit_admin_alert_operational_event(result)
        if result.status == "failed":
            return Response(status_code=503)
        return Response(status_code=204)

    return app


def create_default_admin_alert_app() -> FastAPI:
    bot_token = _required_env("TELEGRAM_BOT_TOKEN")
    admin_chat_id = _required_env("TELEGRAM_ADMIN_CHAT_ID")
    bucket = _required_env("ADMIN_ALERT_IDEMPOTENCY_GCS_BUCKET")
    prefix = os.environ.get(
        "ADMIN_ALERT_IDEMPOTENCY_GCS_PREFIX",
        "telegram_idempotency/admin_alert",
    ).strip()
    timeout_text = os.environ.get("ADMIN_ALERT_TIMEOUT_SECONDS", "10")
    try:
        timeout_seconds = int(timeout_text)
    except ValueError as exc:
        raise AdminAlertConfigError(
            "ADMIN_ALERT_TIMEOUT_SECONDS must be an integer."
        ) from exc
    if timeout_seconds <= 0:
        raise AdminAlertConfigError(
            "ADMIN_ALERT_TIMEOUT_SECONDS must be greater than zero."
        )
    relay = AdminAlertRelay(
        settings=AdminAlertSettings(
            bot_token=bot_token,
            admin_chat_id=admin_chat_id,
            timeout_seconds=timeout_seconds,
        ),
        idempotency_store=GcsIdempotencyStore(
            bucket=bucket,
            prefix=prefix,
        ),
    )
    return create_admin_alert_app(relay)


def _required_env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise AdminAlertConfigError(
            f"Required runtime setting is missing: {name}."
        )
    return value
