from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
import hashlib
import os
from pathlib import Path
from typing import Annotated, Protocol
from zoneinfo import ZoneInfo

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from .dashboard_action_routes import (
    DashboardActionRouteContext,
    DashboardActionServices,
    register_action_routes,
)
from .dashboard_app_views import latest_runs, status_counts
from .dashboard_content import (
    DashboardBriefingContent,
)
from .dashboard_history import DashboardHistoryService
from .dashboard_history_routes import (
    DashboardHistoryRouteContext,
    register_history_routes,
)
from .dashboard_labels import (
    BRIEFING_LABELS,
    DELIVERY_LABELS,
    DURABLE_LABELS,
    PIPELINE_LABELS,
    STATUS_LABELS,
    TELEGRAM_LABELS,
    display_label,
)
from .dashboard_models import DashboardRun
from .dashboard_operation_routes import (
    DashboardOperationRouteContext,
    DashboardOperationRouteServices,
    register_operation_routes,
)
from .dashboard_repository import DashboardSnapshot
from .dashboard_publication_routes import (
    DashboardPublicationReader,
    DashboardPublicationRouteContext,
    register_publication_routes,
)
from .dashboard_publication_audit import DashboardPublicationAuditServices
from .dashboard_channel_release_confirmation import ChannelReleaseTransitionService
from .dashboard_channel_release_routes import (
    DashboardChannelReleaseRouteContext,
    register_channel_release_routes,
)
from .dashboard_channel_releases import DashboardChannelReleaseRepository
from .dashboard_instagram_routes import register_instagram_routes
from .dashboard_youtube_routes import register_youtube_routes
from .dashboard_subscriber_routes import (
    DashboardSubscriberRouteContext,
    register_dashboard_subscriber_routes,
)


_PACKAGE_DIR = Path(__file__).resolve().parent
_DASHBOARD_ASSET_VERSION = hashlib.sha256(
    b"".join(
        (_PACKAGE_DIR / "dashboard_static" / filename).read_bytes()
        for filename in ("dashboard.css", "favicon.svg")
    )
).hexdigest()[:12]
_CONTENT_SECURITY_POLICY = (
    "default-src 'self'; "
    "base-uri 'none'; "
    "frame-ancestors 'none'; "
    "frame-src 'none'; "
    "form-action 'self'; "
    "img-src 'self' data:; "
    "object-src 'none'; "
    "style-src 'self'; "
    "script-src 'self'; "
    "connect-src 'self'"
)
_DASHBOARD_SECURITY_HEADERS = {
    "Content-Security-Policy": _CONTENT_SECURITY_POLICY,
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Permissions-Policy": "camera=(), geolocation=(), microphone=(), payment=(), usb=()",
    "Referrer-Policy": "no-referrer",
    "Strict-Transport-Security": "max-age=31536000",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "X-Robots-Tag": "noindex, nofollow",
}
_PUBLICATION_REPORT_CSP = (
    "default-src 'none'; "
    "base-uri 'none'; "
    "frame-ancestors 'none'; "
    "form-action 'none'; "
    "img-src data:; "
    "object-src 'none'; "
    "style-src 'unsafe-inline'"
)


@dataclass(frozen=True, slots=True)
class _RunDetailPath:
    date_kst: date
    briefing_type: str
    namespace: str


class DashboardReader(Protocol):
    def load_date(self, date_kst: date) -> DashboardSnapshot: ...


class DashboardContentReader(Protocol):
    def load(self, run: DashboardRun) -> DashboardBriefingContent: ...


def create_dashboard_app(
    repository: DashboardReader,
    action_services: DashboardActionServices | None = None,
    content_reader: DashboardContentReader | None = None,
    operation_services: DashboardOperationRouteServices | None = None,
    publication_reader: DashboardPublicationReader | None = None,
    publication_audit_services: DashboardPublicationAuditServices | None = None,
    subscriber_routes: DashboardSubscriberRouteContext | None = None,
    channel_release_repository: DashboardChannelReleaseRepository | None = None,
    channel_release_service: ChannelReleaseTransitionService | None = None,
) -> FastAPI:
    app = FastAPI(title="MarketSignalNote Operations", docs_url=None, redoc_url=None)
    templates = Jinja2Templates(directory=[
        _PACKAGE_DIR / "dashboard_templates",
        _PACKAGE_DIR / "subscriber_templates",
    ])
    app.state.dashboard_templates = templates
    templates.env.globals["dashboard_asset_version"] = _DASHBOARD_ASSET_VERSION
    templates.env.globals["operations_available"] = (
        operation_services is not None
    )
    templates.env.globals["publications_available"] = (
        publication_reader is not None
    )
    templates.env.globals["youtube_available"] = lambda identity: (
        _youtube_is_available(
            publication_reader,
            publication_audit_services,
            identity,
        )
    )

    @app.middleware("http")
    async def secure_dashboard_response(request: Request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = (
            "public, max-age=3600"
            if request.url.path.startswith("/static/")
            else "no-store"
        )
        for name, value in _DASHBOARD_SECURITY_HEADERS.items():
            response.headers[name] = value
        if (
            request.url.path.startswith("/publications/")
            and request.url.path.endswith("/report")
        ):
            response.headers["Content-Security-Policy"] = _PUBLICATION_REPORT_CSP
        return response

    app.mount(
        "/static",
        StaticFiles(directory=_PACKAGE_DIR / "dashboard_static"),
        name="static",
    )

    @app.exception_handler(OSError)
    async def storage_error(request: Request, error: OSError) -> HTMLResponse:
        del error
        return templates.TemplateResponse(
            request=request,
            name="error.html",
            context={"active_nav": "overview"},
            status_code=503,
        )

    if action_services is not None:
        register_action_routes(
            app,
            DashboardActionRouteContext(
                templates=templates,
                repository=repository,
                services=action_services,
                briefing_labels=BRIEFING_LABELS,
            ),
        )
    if operation_services is not None:
        register_operation_routes(
            app,
            DashboardOperationRouteContext(
                templates=templates,
                services=operation_services,
                briefing_labels=BRIEFING_LABELS,
            ),
        )
    if publication_reader is not None:
        active_release_repository = None
        if (
            channel_release_repository is not None
            and channel_release_service is not None
            and publication_audit_services is not None
        ):
            active_release_repository = channel_release_repository
        register_publication_routes(
            app,
            DashboardPublicationRouteContext(
                templates=templates,
                reader=publication_reader,
                briefing_labels=BRIEFING_LABELS,
                audit_services=publication_audit_services,
                release_repository=active_release_repository,
            ),
        )
        if (
            active_release_repository is not None
            and channel_release_service is not None
            and publication_audit_services is not None
        ):
            register_channel_release_routes(
                app,
                DashboardChannelReleaseRouteContext(
                    templates=templates,
                    reader=publication_reader,
                    repository=active_release_repository,
                    service=channel_release_service,
                    audit_services=publication_audit_services,
                    briefing_labels=BRIEFING_LABELS,
                ),
            )
        if all(
            callable(getattr(publication_reader, name, None))
            for name in ("load_instagram", "read_instagram_asset")
        ):
            register_instagram_routes(
                app,
                templates=templates,
                reader=publication_reader,
                audit_services=publication_audit_services,
            )
        if publication_audit_services is not None and all(
            callable(getattr(publication_reader, name, None))
            for name in ("load_youtube", "read_youtube_asset_from_bundle")
        ):
            register_youtube_routes(
                app,
                templates=templates,
                reader=publication_reader,
                audit_services=publication_audit_services,
            )
    register_history_routes(
        app,
        DashboardHistoryRouteContext(
            templates=templates,
            service=DashboardHistoryService(repository),
            briefing_labels=BRIEFING_LABELS,
            status_labels=STATUS_LABELS,
            delivery_labels=DELIVERY_LABELS,
            pipeline_labels=PIPELINE_LABELS,
            telegram_labels=TELEGRAM_LABELS,
            durable_labels=DURABLE_LABELS,
        ),
    )
    if subscriber_routes is not None:
        register_dashboard_subscriber_routes(app, subscriber_routes)

    @app.get("/healthz")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/", response_class=HTMLResponse)
    def overview(request: Request, date_kst: date | None = None) -> HTMLResponse:
        selected_date = date_kst or datetime.now(ZoneInfo("Asia/Seoul")).date()
        snapshot = repository.load_date(selected_date)
        runs = latest_runs(snapshot.runs)
        return templates.TemplateResponse(
            request=request,
            name="overview.html",
            context={
                "selected_date": selected_date,
                "runs": runs,
                "load_issues": snapshot.issues,
                "briefing_labels": BRIEFING_LABELS,
                "status_labels": STATUS_LABELS,
                "delivery_labels": DELIVERY_LABELS,
                "pipeline_labels": PIPELINE_LABELS,
                "telegram_labels": TELEGRAM_LABELS,
                "durable_labels": DURABLE_LABELS,
                "status_counts": status_counts(runs),
                "active_nav": "overview",
            },
        )

    @app.get(
        "/runs/{date_kst}/{briefing_type}/{namespace}",
        response_class=HTMLResponse,
    )
    def run_detail(
        request: Request,
        path: Annotated[_RunDetailPath, Depends(_run_detail_path)],
    ) -> HTMLResponse:
        snapshot = repository.load_date(path.date_kst)
        run = next(
            (
                item
                for item in snapshot.runs
                if item.briefing_type == path.briefing_type
                and item.namespace == path.namespace
            ),
            None,
        )
        if run is None:
            raise HTTPException(status_code=404, detail="run not found")
        content = _load_content(content_reader, run)
        return templates.TemplateResponse(
            request=request,
            name="run_detail.html",
            context={
                "run": run,
                "briefing_label": BRIEFING_LABELS.get(
                    path.briefing_type,
                    path.briefing_type,
                ),
                "status_label": STATUS_LABELS[run.status],
                "pipeline_label": display_label(
                    run.pipeline_status,
                    PIPELINE_LABELS,
                ),
                "delivery_label": display_label(
                    run.delivery_decision,
                    DELIVERY_LABELS,
                ),
                "telegram_label": display_label(
                    run.telegram_dispatch_status,
                    TELEGRAM_LABELS,
                ),
                "durable_label": display_label(
                    run.durable_status,
                    DURABLE_LABELS,
                ),
                "active_nav": "overview",
                "content": content,
            },
        )

    return app


def create_default_dashboard_app() -> FastAPI:
    from .dashboard_app_factory import build_default_dashboard_app

    return build_default_dashboard_app(create_dashboard_app)


def _run_detail_path(
    date_kst: date,
    briefing_type: str,
    namespace: str,
) -> _RunDetailPath:
    return _RunDetailPath(date_kst, briefing_type, namespace)


def _load_content(
    reader: DashboardContentReader | None,
    run: DashboardRun,
) -> DashboardBriefingContent | None:
    if reader is None:
        return None
    try:
        return reader.load(run)
    except (OSError, ValueError):
        return None


def _youtube_is_available(
    reader: DashboardPublicationReader | None,
    audit_services: DashboardPublicationAuditServices | None,
    identity: object,
) -> bool:
    if reader is None or audit_services is None:
        return False
    loader = getattr(reader, "load_youtube", None)
    atomic_reader = getattr(reader, "read_youtube_asset_from_bundle", None)
    if not callable(loader) or not callable(atomic_reader):
        return False
    try:
        loader(identity)
    except Exception:
        return False
    return True
