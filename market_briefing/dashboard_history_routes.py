from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime
from zoneinfo import ZoneInfo

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from .dashboard_dry_run import BRIEFING_TYPES
from .dashboard_history import DashboardHistoryService
from .dashboard_models import DashboardStatus


@dataclass(frozen=True, slots=True)
class DashboardHistoryRouteContext:
    templates: Jinja2Templates
    service: DashboardHistoryService
    briefing_labels: Mapping[str, str]
    status_labels: Mapping[DashboardStatus, str]
    delivery_labels: Mapping[str, str]
    pipeline_labels: Mapping[str, str]
    telegram_labels: Mapping[str, str]
    durable_labels: Mapping[str, str]


def register_history_routes(
    app: FastAPI,
    context: DashboardHistoryRouteContext,
) -> None:
    @app.get("/history", response_class=HTMLResponse)
    def history(
        request: Request,
        briefing_type: str = "closing_briefing",
        end_date: date | None = None,
    ) -> HTMLResponse:
        selected_date = end_date or datetime.now(ZoneInfo("Asia/Seoul")).date()
        try:
            runs = context.service.load(briefing_type, selected_date)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="invalid history filter") from exc
        return context.templates.TemplateResponse(
            request=request,
            name="history.html",
            context={
                "active_nav": "history",
                "briefing_type": briefing_type,
                "briefing_types": BRIEFING_TYPES,
                "briefing_labels": context.briefing_labels,
                "status_labels": context.status_labels,
                "delivery_labels": context.delivery_labels,
                "pipeline_labels": context.pipeline_labels,
                "telegram_labels": context.telegram_labels,
                "durable_labels": context.durable_labels,
                "end_date": selected_date,
                "runs": runs,
            },
        )
