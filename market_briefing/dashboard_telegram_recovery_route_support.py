from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Final

from fastapi import Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ValidationError

from .dashboard_iap import IapIdentity
from .dashboard_telegram_recovery_api import (
    ReconciliationConfirmResponse,
    RecoveryCasePath,
    RecoveryCaseResponse,
    RecoveryConfirmResponse,
)
from .dashboard_telegram_recovery_http import (
    RecoveryHttpError,
    authenticate_recovery_actor,
    require_json_accept,
    verify_recovery_csrf,
)
from .dashboard_telegram_recovery_services import (
    AuditRepairAuthority,
    AuditRepairCandidateAuthority,
    DashboardRecoveryStatusReader,
    DashboardTelegramRecoveryRouteContext,
    ReconciliationCandidateAuthority,
    ReconciliationConfirmAuthority,
    ReconciliationPreviewAuthority,
    RecoveryConfirmAuthority,
    RecoveryPreviewAuthority,
)
from .dashboard_telegram_recovery_status import DashboardRecoveryStatus
from .telegram_recovery_coordinator_models import RecoveryCoordinatorStatus
from .telegram_recovery_identities import CaseId
from .telegram_recovery_reconciliation_models import ReconciliationStatus

SAFE_HEADERS = {
    "Cache-Control": "no-store",
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
}
_COORDINATOR_HTTP_STATUS: Final = {
    RecoveryCoordinatorStatus.ADVANCED: 200,
    RecoveryCoordinatorStatus.RECOVERED: 200,
    RecoveryCoordinatorStatus.CLOSED: 200,
    RecoveryCoordinatorStatus.RETRY_WAIT: 429,
    RecoveryCoordinatorStatus.RECONCILIATION_REQUIRED: 409,
    RecoveryCoordinatorStatus.REJECTED: 409,
    RecoveryCoordinatorStatus.STALE: 410,
    RecoveryCoordinatorStatus.UNAVAILABLE: 503,
}
_RECONCILIATION_HTTP_STATUS: Final = {
    ReconciliationStatus.RECONCILED: 200,
    ReconciliationStatus.STALE: 410,
    ReconciliationStatus.REJECTED: 409,
    ReconciliationStatus.UNAVAILABLE: 503,
}


@dataclass(frozen=True, slots=True)
class ActiveRecoveryRoutes:
    reader: DashboardRecoveryStatusReader
    previews: RecoveryPreviewAuthority
    coordinator: RecoveryConfirmAuthority
    reconciliation_candidates: ReconciliationCandidateAuthority
    reconciliation_previews: ReconciliationPreviewAuthority
    reconciliation: ReconciliationConfirmAuthority
    audit_repair_candidates: AuditRepairCandidateAuthority | None
    audit_repair: AuditRepairAuthority | None


def activate_recovery_routes(
    context: DashboardTelegramRecoveryRouteContext,
) -> ActiveRecoveryRoutes | None:
    if not context.enabled:
        return None
    reader = context.status_reader
    previews = context.preview_authority
    coordinator = context.coordinator
    reconciliation_candidates = context.reconciliation_candidate
    reconciliation_previews = context.reconciliation_preview
    reconciliation = context.reconciliation
    if (
        reader is None
        or previews is None
        or coordinator is None
        or reconciliation_candidates is None
        or reconciliation_previews is None
        or reconciliation is None
    ):
        return None
    return ActiveRecoveryRoutes(
        reader,
        previews,
        coordinator,
        reconciliation_candidates,
        reconciliation_previews,
        reconciliation,
        context.audit_repair_candidates,
        context.audit_repair,
    )


def authorize_recovery_request(
    request: Request,
    context: DashboardTelegramRecoveryRouteContext,
    active: ActiveRecoveryRoutes | None,
    *,
    csrf: bool,
) -> tuple[IapIdentity, ActiveRecoveryRoutes]:
    if active is None:
        raise RecoveryHttpError(503, "recovery_unavailable")
    require_json_accept(request)
    actor = authenticate_recovery_actor(request, context)
    if csrf:
        verify_recovery_csrf(request, context)
    if request.url.query:
        raise RecoveryHttpError(400, "ambiguous_request")
    return actor, active


def recovery_clock(
    context: DashboardTelegramRecoveryRouteContext,
) -> Callable[[], datetime]:
    if context.clock is None:
        raise RecoveryHttpError(503, "recovery_unavailable")
    return context.clock


def parse_case_id(raw: str) -> CaseId:
    try:
        parsed = RecoveryCasePath(case_id=raw)
    except ValidationError as exc:
        raise RecoveryHttpError(422, "invalid_case_id") from exc
    return CaseId(parsed.case_id)


def case_response(status: DashboardRecoveryStatus) -> RecoveryCaseResponse:
    return RecoveryCaseResponse(
        case_id=status.case_id,
        integrity=status.integrity.value,
        state=None if status.state is None else status.state.value,
        next_action=None if status.next_action is None else status.next_action.value,
        attempt_certainty=status.attempt_certainty.value,
        attempt_count=status.attempt_count,
        confirmation_count=status.confirmation_count,
        unknown_count=status.unknown_count,
        api_call_performed=status.api_call_performed,
        message_ids=tuple(int(item) for item in status.message_ids),
        retry_at=status.retry_at,
        reason_codes=status.reason_codes,
    )


def coordinator_response(
    status: RecoveryCoordinatorStatus,
    telegram_call_performed: bool,
    next_authority_available: bool,
) -> JSONResponse:
    return json_response(
        _COORDINATOR_HTTP_STATUS[status],
        RecoveryConfirmResponse(
            status=status.value,
            telegram_call_performed=telegram_call_performed,
            next_authority_available=next_authority_available,
        ),
    )


def reconciliation_response(status: ReconciliationStatus) -> JSONResponse:
    return json_response(
        _RECONCILIATION_HTTP_STATUS[status],
        ReconciliationConfirmResponse(status=status.value),
    )


def json_response(status_code: int, model: BaseModel) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content=model.model_dump(mode="json"),
        headers=SAFE_HEADERS,
    )


def error_response(error: RecoveryHttpError) -> JSONResponse:
    headers = dict(SAFE_HEADERS)
    if error.status_code == 401:
        headers["WWW-Authenticate"] = "Bearer"
    return JSONResponse(
        status_code=error.status_code,
        content={"error": error.code},
        headers=headers,
    )
