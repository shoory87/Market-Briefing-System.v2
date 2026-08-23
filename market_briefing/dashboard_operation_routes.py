from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import hmac
import os
from secrets import token_urlsafe
from typing import Protocol
from zoneinfo import ZoneInfo

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError

from .dashboard_confirmation import ConfirmationError
from .dashboard_iap import DashboardIapError, IapIdentityVerifier
from .dashboard_operation_errors import (
    DashboardOperationAuditError,
    DashboardOperationConflict,
    DashboardOperationExecutionError,
)
from .dashboard_operation_executor import DashboardOperationCoordinator
from .dashboard_operation_labels import (
    LLM_LABELS,
    OPERATION_LABELS,
    SCHEDULER_LABELS,
    TELEGRAM_LABELS,
)
from .dashboard_operation_models import (
    CORE_LIVE_BRIEFINGS,
    DashboardOperationError,
    DashboardOperationRequest,
)
from .dashboard_runtime_inventory import DashboardRuntimeSnapshot


class _RuntimeInventory(Protocol):
    def load(self) -> DashboardRuntimeSnapshot: ...


@dataclass(frozen=True, slots=True)
class DashboardOperationRouteServices:
    inventory: _RuntimeInventory
    coordinator: DashboardOperationCoordinator | None
    identity_verifier: IapIdentityVerifier | None = None


@dataclass(frozen=True, slots=True)
class DashboardOperationRouteContext:
    templates: Jinja2Templates
    services: DashboardOperationRouteServices
    briefing_labels: dict[str, str]


def register_operation_routes(
    app: FastAPI,
    context: DashboardOperationRouteContext,
) -> None:
    csrf_token = token_urlsafe(32)

    @app.get("/operations", response_class=HTMLResponse)
    def operation_center(
        request: Request,
        accepted: bool = False,
    ) -> HTMLResponse:
        response = _render_operation_center(
            request,
            context,
            csrf_token=csrf_token,
            accepted=accepted,
        )
        _set_csrf_cookie(response, csrf_token)
        return response

    @app.post("/operations/preview", response_class=HTMLResponse)
    async def preview_operation(request: Request) -> HTMLResponse:
        coordinator = _coordinator(context.services)
        form = await request.form()
        _validate_csrf(request, str(form.get("csrf_token", "")))
        operation_request = _operation_request(form)
        actor_id = _actor_id(request, context.services.identity_verifier)
        try:
            result = coordinator.request(
                operation_request,
                actor_id=actor_id,
            )
        except DashboardOperationError as exc:
            raise HTTPException(
                status_code=422,
                detail="operation request is not allowed",
            ) from exc
        except DashboardOperationExecutionError as exc:
            raise HTTPException(
                status_code=409,
                detail="operation prerequisites are not ready",
            ) from exc
        except DashboardOperationAuditError as exc:
            raise HTTPException(
                status_code=503,
                detail="operation audit is unavailable",
            ) from exc
        if not result.requires_confirmation:
            return RedirectResponse(
                url="/operations?accepted=true",
                status_code=303,
            )
        return context.templates.TemplateResponse(
            request=request,
            name="operation_confirm.html",
            context={
                "result": result,
                "csrf_token": csrf_token,
                "briefing_labels": context.briefing_labels,
                "operation_labels": OPERATION_LABELS,
                "llm_labels": LLM_LABELS,
                "telegram_labels": TELEGRAM_LABELS,
                "scheduler_labels": SCHEDULER_LABELS,
                "active_nav": "operations",
            },
        )

    @app.post("/operations/confirm")
    async def confirm_operation(request: Request) -> RedirectResponse:
        coordinator = _coordinator(context.services)
        form = await request.form()
        _validate_csrf(request, str(form.get("csrf_token", "")))
        actor_id = _actor_id(request, context.services.identity_verifier)
        token = str(form.get("confirmation_token", ""))
        if not token:
            raise HTTPException(
                status_code=422,
                detail="confirmation token is required",
            )
        try:
            coordinator.confirm(token, actor_id=actor_id)
        except (ConfirmationError, DashboardOperationConflict) as exc:
            raise HTTPException(
                status_code=409,
                detail="operation confirmation is no longer valid",
            ) from exc
        except DashboardOperationExecutionError as exc:
            raise HTTPException(
                status_code=409,
                detail="operation prerequisites are not ready",
            ) from exc
        except DashboardOperationAuditError as exc:
            raise HTTPException(
                status_code=503,
                detail="operation audit is unavailable",
            ) from exc
        return RedirectResponse(
            url="/operations?accepted=true",
            status_code=303,
        )


def _render_operation_center(
    request: Request,
    context: DashboardOperationRouteContext,
    *,
    csrf_token: str,
    accepted: bool,
) -> HTMLResponse:
    snapshot = context.services.inventory.load()
    return context.templates.TemplateResponse(
        request=request,
        name="operations.html",
        context={
            "snapshot": snapshot,
            "csrf_token": csrf_token,
            "accepted": accepted,
            "operations_enabled": context.services.coordinator is not None,
            "briefing_labels": context.briefing_labels,
            "core_live_briefings": CORE_LIVE_BRIEFINGS,
            "llm_labels": LLM_LABELS,
            "telegram_labels": TELEGRAM_LABELS,
            "scheduler_labels": SCHEDULER_LABELS,
            "active_nav": "operations",
        },
    )


def _operation_request(form) -> DashboardOperationRequest:
    briefing_type = str(form.get("briefing_type", "")).strip() or None
    try:
        return DashboardOperationRequest.model_validate(
            {
                "kind": form.get("operation_kind"),
                "briefing_type": briefing_type,
            }
        )
    except ValidationError as exc:
        raise HTTPException(
            status_code=422,
            detail="invalid operation request",
        ) from exc


def _coordinator(
    services: DashboardOperationRouteServices,
) -> DashboardOperationCoordinator:
    if services.coordinator is None:
        raise HTTPException(
            status_code=503,
            detail="dashboard operations are disabled",
        )
    return services.coordinator


def _validate_csrf(request: Request, supplied_token: str) -> None:
    cookie_token = request.cookies.get("msn_operations_csrf", "")
    if (
        not cookie_token
        or not supplied_token
        or not hmac.compare_digest(supplied_token, cookie_token)
    ):
        raise HTTPException(status_code=403, detail="invalid request token")


def _set_csrf_cookie(response: HTMLResponse, token: str) -> None:
    response.set_cookie(
        key="msn_operations_csrf",
        value=token,
        httponly=True,
        secure=os.environ.get("APP_ENV") == "cloud",
        samesite="strict",
    )


def _actor_id(
    request: Request,
    verifier: IapIdentityVerifier | None,
) -> str:
    if os.environ.get("APP_ENV") != "cloud":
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
