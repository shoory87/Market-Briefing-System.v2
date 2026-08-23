"""Public, host-aware Subscriber Web application factory."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pathlib import Path

from .subscriber_rate_limit import (
    APPROVED_RATE_LIMITS,
    InMemorySubscriberRateLimiter,
    RateLimitDecision,
    SubscriberRateLimiter,
)
from .subscriber_readiness import ReadinessResponse, ReadinessSnapshot, healthy_readiness, not_ready_readiness


@dataclass(frozen=True)
class SubscriberWebServices:
    core: Any
    public_host: str = "briefings.example.com"
    app_host: str = "app.briefings.example.com"
    https_enabled: bool = True
    templates: Any | None = None
    rate_limiter: SubscriberRateLimiter = field(default_factory=InMemorySubscriberRateLimiter)
    clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc)
    readiness: Callable[[], ReadinessSnapshot] = healthy_readiness


def create_subscriber_web_app(services: SubscriberWebServices) -> FastAPI:
    app = FastAPI(title="Subscriber Web", docs_url=None, redoc_url=None, openapi_url=None)
    package_dir = Path(__file__).resolve().parent
    app.state.subscriber_templates = services.templates or Jinja2Templates(directory=package_dir / "subscriber_templates")
    app.mount("/static", StaticFiles(directory=package_dir / "subscriber_static"), name="subscriber-static")

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, _exc: RequestValidationError) -> Response:
        return app.state.subscriber_templates.TemplateResponse(request, "error.html", {}, status_code=400)

    @app.middleware("http")
    async def host_and_headers(request: Request, call_next):
        host = request.headers.get("host", "").split(":", 1)[0].lower()
        if host not in {services.public_host, services.app_host}:
            response = Response("invalid_request", status_code=400, media_type="text/plain")
        else:
            allowed_public = request.url.path in {"/", "/briefings", "/robots.txt", "/sitemap.xml", "/healthz", "/readyz"} or request.url.path.startswith(("/briefings/weekly/", "/briefings/monthly/", "/static/"))
            allowed_app = request.url.path in {"/auth/invite", "/auth/exchange", "/app", "/logout", "/sessions", "/activity"} or request.url.path.startswith(("/reports/", "/sessions/", "/static/"))
            if (host == services.public_host and not allowed_public) or (host == services.app_host and not allowed_app):
                response = Response("not_found", status_code=404, media_type="text/plain")
            else:
                limit_name = None
                if host == services.public_host and (
                    request.url.path == "/" or request.url.path.startswith("/briefings")
                ):
                    limit_name = "public"
                elif (
                    host == services.app_host
                    and request.method == "POST"
                    and request.url.path == "/auth/exchange"
                ):
                    limit_name = "invite_exchange"
                if limit_name is not None:
                    subject = request.client.host if request.client is not None else "unknown-client"
                    try:
                        decision = services.rate_limiter.check(
                            rule=APPROVED_RATE_LIMITS[limit_name],
                            subject_key=subject,
                            now=services.clock(),
                        )
                        if not isinstance(decision, RateLimitDecision):
                            raise ValueError("invalid_rate_limit_decision")
                    except Exception:
                        response = Response("unavailable", status_code=503, media_type="text/plain")
                    else:
                        if decision.allowed:
                            response = await call_next(request)
                        else:
                            response = Response(
                                "rate_limited",
                                status_code=429,
                                media_type="text/plain",
                                headers={"Retry-After": str(decision.retry_after)},
                            )
                else:
                    response = await call_next(request)
        csp = "default-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'; style-src 'self'; img-src 'self'"
        if request.url.path == "/auth/invite":
            csp += "; script-src 'self'; connect-src 'self'"
        response.headers.setdefault("Content-Security-Policy", csp)
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Permissions-Policy", "accelerometer=(), camera=(), geolocation=(), microphone=(), payment=()")
        if services.https_enabled:
            response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        if host == services.app_host or request.url.path.startswith("/reports/"):
            response.headers["Cache-Control"] = "private, no-store"
            response.headers["X-Robots-Tag"] = "noindex, nofollow, noarchive"
        elif request.url.path.startswith("/briefings") or request.url.path == "/":
            response.headers.setdefault("Cache-Control", "public, max-age=0, must-revalidate")
        return response

    from .subscriber_web_routes import install_subscriber_web_routes
    install_subscriber_web_routes(app, services)

    @app.get("/healthz")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/readyz")
    def ready() -> JSONResponse:
        try:
            snapshot = services.readiness()
        except (OSError, RuntimeError, ValueError):
            snapshot = not_ready_readiness("core")
        response = ReadinessResponse.from_snapshot(snapshot)
        return JSONResponse(
            status_code=200 if response.status == "ok" else 503,
            content=response.model_dump(mode="json"),
        )

    return app
