from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
import hmac
import os
from secrets import token_urlsafe
from typing import Protocol
from zoneinfo import ZoneInfo

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError

from .dashboard_action_catalog import IncidentAction, IncidentActionCatalog
from .dashboard_dry_run import (
    BRIEFING_TYPES,
    DashboardAuditError,
    DashboardDryRunCoordinator,
    DashboardLaunchError,
    DryRunRequest,
)
from .dashboard_iap import DashboardIapError, IapIdentityVerifier
from .dashboard_models import DashboardRun
from .dashboard_repository import DashboardSnapshot


class _DashboardReader(Protocol):
    def load_date(self, date_kst: date) -> DashboardSnapshot: ...


@dataclass(frozen=True, slots=True)
class DashboardActionServices:
    catalog: IncidentActionCatalog
    coordinator: DashboardDryRunCoordinator | None
    identity_verifier: IapIdentityVerifier | None = None


@dataclass(frozen=True, slots=True)
class DashboardActionRouteContext:
    templates: Jinja2Templates
    repository: _DashboardReader
    services: DashboardActionServices
    briefing_labels: Mapping[str, str]


@dataclass(frozen=True, slots=True)
class _ActionView:
    run: DashboardRun
    action: IncidentAction


def register_action_routes(
    app: FastAPI,
    context: DashboardActionRouteContext,
) -> None:
    csrf_token = token_urlsafe(32)

    @app.get("/actions", response_class=HTMLResponse)
    def action_center(
        request: Request,
        date_kst: date | None = None,
        requested: bool = False,
    ) -> HTMLResponse:
        selected_date = date_kst or datetime.now(ZoneInfo("Asia/Seoul")).date()
        response = _render_action_center(request, selected_date, requested)
        response.set_cookie(
            key="msn_dashboard_csrf",
            value=csrf_token,
            httponly=True,
            secure=os.environ.get("APP_ENV") == "cloud",
            samesite="strict",
        )
        return response

    @app.post("/actions/dry-run")
    async def request_dry_run(request: Request) -> RedirectResponse:
        if context.services.coordinator is None:
            raise HTTPException(status_code=503, detail="dashboard actions disabled")
        form = await request.form()
        supplied_token = str(form.get("csrf_token", ""))
        cookie_token = request.cookies.get("msn_dashboard_csrf", "")
        if not cookie_token or not hmac.compare_digest(supplied_token, cookie_token):
            raise HTTPException(status_code=403, detail="invalid request token")
        try:
            selected_date = date.fromisoformat(str(form.get("date_kst", "")))
            dry_run_request = DryRunRequest.model_validate(
                {
                    "briefing_type": form.get("briefing_type"),
                    "mode": form.get("mode"),
                }
            )
        except (ValueError, ValidationError) as exc:
            raise HTTPException(status_code=422, detail="invalid dry-run request") from exc
        actor_id = _actor_id(request, context.services.identity_verifier)
        try:
            context.services.coordinator.request(dry_run_request, actor_id)
        except (DashboardAuditError, DashboardLaunchError) as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        return RedirectResponse(
            url=f"/actions?date_kst={selected_date.isoformat()}&requested=true",
            status_code=303,
        )

    def _render_action_center(
        request: Request,
        selected_date: date,
        requested: bool,
    ) -> HTMLResponse:
        snapshot = context.repository.load_date(selected_date)
        runs = _latest_runs(snapshot.runs)
        return context.templates.TemplateResponse(
            request=request,
            name="actions.html",
            context={
                "selected_date": selected_date,
                "action_views": _action_views(runs, context.services.catalog),
                "actions_enabled": context.services.coordinator is not None,
                "briefing_types": BRIEFING_TYPES,
                "briefing_labels": context.briefing_labels,
                "csrf_token": csrf_token,
                "requested": requested,
                "active_nav": "actions",
            },
        )


def _action_views(
    runs: Sequence[DashboardRun],
    catalog: IncidentActionCatalog,
) -> tuple[_ActionView, ...]:
    views: list[_ActionView] = []
    for run in runs:
        for action in catalog.for_issue_codes(_operator_signal_codes(run)):
            if "all" in action.applies_to or run.briefing_type in action.applies_to:
                views.append(_ActionView(run, action))
    return tuple(views)


def _operator_signal_codes(run: DashboardRun) -> tuple[str, ...]:
    signals = list(run.issue_codes)
    if run.pipeline_status in {"failed", "repair_required"}:
        signals.append("scheduled_job_error")
    if run.quality_score is not None and run.quality_score < 85:
        signals.append("quality_below_threshold")
    if run.professional_score is not None and run.professional_score < 88:
        signals.append("professional_quality_below_threshold")
    if run.analyst_score is not None and run.analyst_score < 88:
        signals.append("analyst_review_below_threshold")
    return tuple(dict.fromkeys(signals))


def _latest_runs(runs: Sequence[DashboardRun]) -> tuple[DashboardRun, ...]:
    latest: dict[str, DashboardRun] = {}
    for run in runs:
        latest.setdefault(run.briefing_type, run)
    return tuple(latest.values())


def _actor_id(
    request: Request,
    verifier: IapIdentityVerifier | None,
) -> str:
    is_cloud = os.environ.get("APP_ENV") == "cloud"
    if not is_cloud:
        return "local-dashboard"
    token = request.headers.get("X-Goog-IAP-JWT-Assertion", "")
    audience = os.environ.get("DASHBOARD_IAP_AUDIENCE", "")
    if verifier is None or not token or not audience:
        raise HTTPException(status_code=403, detail="signed IAP identity required")
    try:
        identity = verifier.verify(token, audience)
    except DashboardIapError as exc:
        raise HTTPException(status_code=403, detail="invalid IAP identity") from exc
    actor_id = f"accounts.google.com:{identity.email}"
    header_identity = request.headers.get("X-Goog-Authenticated-User-Email")
    if header_identity is not None and not hmac.compare_digest(
        header_identity,
        actor_id,
    ):
        raise HTTPException(status_code=403, detail="IAP identity mismatch")
    return actor_id
