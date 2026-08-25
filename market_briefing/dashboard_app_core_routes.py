from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Annotated, Protocol
from zoneinfo import ZoneInfo

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from .dashboard_app_views import latest_runs, status_counts
from .dashboard_content import DashboardBriefingContent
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
from .dashboard_repository import DashboardSnapshot


@dataclass(frozen=True, slots=True)
class _RunDetailPath:
    date_kst: date
    briefing_type: str
    namespace: str


class DashboardReader(Protocol):
    def load_date(self, date_kst: date) -> DashboardSnapshot: ...


class DashboardContentReader(Protocol):
    def load(self, run: DashboardRun) -> DashboardBriefingContent: ...


@dataclass(frozen=True, slots=True)
class DashboardCoreRouteContext:
    templates: Jinja2Templates
    repository: DashboardReader
    content_reader: DashboardContentReader | None


def register_dashboard_core_routes(
    app: FastAPI,
    context: DashboardCoreRouteContext,
) -> None:
    def health() -> dict[str, str]:
        return {"status": "ok"}

    def overview(request: Request, date_kst: date | None = None) -> HTMLResponse:
        selected_date = date_kst or datetime.now(ZoneInfo("Asia/Seoul")).date()
        snapshot = context.repository.load_date(selected_date)
        runs = latest_runs(snapshot.runs)
        return context.templates.TemplateResponse(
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

    def run_detail(
        request: Request,
        path: Annotated[_RunDetailPath, Depends(_run_detail_path)],
    ) -> HTMLResponse:
        snapshot = context.repository.load_date(path.date_kst)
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
        content = _load_content(context.content_reader, run)
        return context.templates.TemplateResponse(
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

    app.add_api_route("/healthz", health, methods=["GET"])
    app.add_api_route("/", overview, methods=["GET"], response_class=HTMLResponse)
    app.add_api_route(
        "/runs/{date_kst}/{briefing_type}/{namespace}",
        run_detail,
        methods=["GET"],
        response_class=HTMLResponse,
    )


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
