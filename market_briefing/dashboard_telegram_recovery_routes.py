from __future__ import annotations

from typing import ClassVar

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, ValidationError
from starlette.middleware.base import RequestResponseEndpoint

from .dashboard_telegram_recovery_audit_repair_routes import AuditRepairRoutes
from .dashboard_telegram_recovery_get_routes import RecoveryGetRoutes
from .dashboard_telegram_recovery_post_routes import RecoveryPostRoutes
from .dashboard_telegram_recovery_route_support import (
    SAFE_HEADERS,
    activate_recovery_routes,
)
from .dashboard_telegram_recovery_services import (
    DashboardTelegramRecoveryRouteContext,
)

_PREFIX = "/operations/telegram-recovery"
_RAW_PREFIX = b"/operations/telegram-recovery"


class _RecoveryRawPath(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        extra="ignore",
        frozen=True,
        strict=True,
    )

    raw_path: bytes


def register_dashboard_telegram_recovery_routes(
    app: FastAPI,
    context: DashboardTelegramRecoveryRouteContext,
) -> None:
    """Register the isolated authenticated Telegram recovery API surface."""
    active = activate_recovery_routes(context)
    get_routes = RecoveryGetRoutes(context, active)
    post_routes = RecoveryPostRoutes(context, active)
    audit_repair_routes = AuditRepairRoutes(context, active)

    async def recovery_security_headers(
        request: Request,
        call_next: RequestResponseEndpoint,
    ) -> Response:
        path = request.url.path
        decoded_namespace = path == _PREFIX or path.startswith(_PREFIX + "/")
        try:
            raw_path: bytes | None = _RecoveryRawPath.model_validate(
                request.scope
            ).raw_path
        except ValidationError:
            raw_path = None
        raw_namespace = raw_path is not None and (
            raw_path == _RAW_PREFIX
            or raw_path.startswith((_RAW_PREFIX + b"/", _RAW_PREFIX + b"%"))
        )
        is_recovery_path = decoded_namespace or raw_namespace
        if is_recovery_path and (raw_path is None or b"%" in raw_path):
            return JSONResponse(
                status_code=400,
                content={"error": "invalid_path"},
                headers=SAFE_HEADERS,
            )
        if is_recovery_path and (path.endswith("/") or "//" in path[len(_PREFIX) :]):
            return JSONResponse(
                status_code=404,
                content={"error": "not_found"},
                headers=SAFE_HEADERS,
            )
        response = await call_next(request)
        if is_recovery_path:
            response.headers.update(SAFE_HEADERS)
        return response

    _ = app.middleware("http")(recovery_security_headers)
    _ = app.get(_PREFIX)(get_routes.list_cases)
    _ = app.get(_PREFIX + "/status")(get_routes.aggregate_status)
    _ = app.get(_PREFIX + "/{case_id}/reconciliation/evidence")(
        get_routes.reconciliation_evidence
    )
    _ = app.get(_PREFIX + "/{case_id}/audit-repair")(audit_repair_routes.candidate)
    _ = app.get(_PREFIX + "/{case_id}")(get_routes.case_detail)
    _ = app.post(_PREFIX + "/{case_id}/audit-repair/preview")(
        audit_repair_routes.preview
    )
    _ = app.post(_PREFIX + "/{case_id}/audit-repair/confirm")(
        audit_repair_routes.confirm
    )
    _ = app.post(_PREFIX + "/{case_id}/request")(post_routes.request_recovery)
    _ = app.post(_PREFIX + "/{case_id}/confirm")(post_routes.confirm_recovery)
    _ = app.post(_PREFIX + "/{case_id}/reconciliation/preview")(
        post_routes.preview_reconciliation
    )
    _ = app.post(_PREFIX + "/{case_id}/reconciliation/confirm")(
        post_routes.confirm_reconciliation
    )


__all__ = [
    "DashboardTelegramRecoveryRouteContext",
    "register_dashboard_telegram_recovery_routes",
]
