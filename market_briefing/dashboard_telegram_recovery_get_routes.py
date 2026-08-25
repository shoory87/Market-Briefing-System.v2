from __future__ import annotations

from dataclasses import dataclass

from fastapi import Request
from fastapi.responses import JSONResponse

from .dashboard_telegram_recovery_api import (
    ReconciliationEvidenceResponse,
    RecoveryCaseListResponse,
    RecoveryMetricsResponse,
)
from .dashboard_telegram_recovery_http import (
    RecoveryHttpError,
    set_recovery_csrf_cookie,
)
from .dashboard_telegram_recovery_route_support import (
    ActiveRecoveryRoutes,
    authorize_recovery_request,
    case_response,
    error_response,
    json_response,
    parse_case_id,
    recovery_clock,
)
from .dashboard_telegram_recovery_services import (
    DashboardTelegramRecoveryRouteContext,
)
from .dashboard_telegram_recovery_status import (
    summarize_dashboard_recovery_statuses,
)
from .telegram_recovery_reconciliation_candidate import candidate_http_status
from .telegram_recovery_store import (
    RecoveryStoreNotFoundError,
    RecoveryStoreUnavailableError,
)


@dataclass(frozen=True, slots=True)
class RecoveryGetRoutes:
    context: DashboardTelegramRecoveryRouteContext
    active: ActiveRecoveryRoutes | None

    def reconciliation_evidence(self, request: Request, case_id: str) -> JSONResponse:
        try:
            _, routes = authorize_recovery_request(
                request,
                self.context,
                self.active,
                csrf=False,
            )
            result = routes.reconciliation_candidates.read(
                parse_case_id(case_id),
                recovery_clock(self.context)(),
            )
            candidate = result.candidate
            response = json_response(
                candidate_http_status(result.status),
                ReconciliationEvidenceResponse(
                    status=result.status.value,
                    evidence_reference=(
                        None if candidate is None else candidate.reference
                    ),
                    telegram_message_id=(
                        None
                        if candidate is None
                        else int(candidate.evidence.telegram_message_id)
                    ),
                    created_at=(
                        None
                        if candidate is None
                        else candidate.evidence.created_at.isoformat()
                    ),
                ),
            )
            set_recovery_csrf_cookie(response, self.context)
            return response
        except RecoveryHttpError as exc:
            return error_response(exc)
        except (OSError, RecoveryStoreUnavailableError):
            return error_response(RecoveryHttpError(503, "recovery_unavailable"))

    def list_cases(self, request: Request) -> JSONResponse:
        try:
            _, routes = authorize_recovery_request(
                request,
                self.context,
                self.active,
                csrf=False,
            )
            statuses = routes.reader.list_statuses()
            case_ids = tuple(str(item.case_id) for item in statuses)
            if case_ids != tuple(sorted(case_ids)) or len(case_ids) != len(
                set(case_ids)
            ):
                raise RecoveryHttpError(503, "recovery_unavailable")
            response = json_response(
                200,
                RecoveryCaseListResponse(
                    cases=tuple(case_response(item) for item in statuses)
                ),
            )
            set_recovery_csrf_cookie(response, self.context)
            return response
        except RecoveryHttpError as exc:
            return error_response(exc)
        except (OSError, RecoveryStoreUnavailableError):
            return error_response(RecoveryHttpError(503, "recovery_unavailable"))

    def aggregate_status(self, request: Request) -> JSONResponse:
        try:
            _, routes = authorize_recovery_request(
                request,
                self.context,
                self.active,
                csrf=False,
            )
            metrics = summarize_dashboard_recovery_statuses(
                routes.reader.list_statuses()
            )
            response = json_response(
                200,
                RecoveryMetricsResponse(
                    action_required=metrics.action_required,
                    executing=metrics.executing,
                    retry_wait=metrics.retry_wait,
                    reconciliation_required=metrics.reconciliation_required,
                    recovered=metrics.recovered,
                    closed=metrics.closed,
                    integrity_unavailable=metrics.integrity_unavailable,
                    attempts=metrics.attempts,
                    confirmations=metrics.confirmations,
                    unknowns=metrics.unknowns,
                    api_call_cases=metrics.api_call_cases,
                ),
            )
            set_recovery_csrf_cookie(response, self.context)
            return response
        except RecoveryHttpError as exc:
            return error_response(exc)
        except (OSError, RecoveryStoreUnavailableError):
            return error_response(RecoveryHttpError(503, "recovery_unavailable"))

    def case_detail(self, request: Request, case_id: str) -> JSONResponse:
        try:
            _, routes = authorize_recovery_request(
                request,
                self.context,
                self.active,
                csrf=False,
            )
            status = routes.reader.read_status(parse_case_id(case_id))
            if status is None:
                raise RecoveryHttpError(404, "case_not_found")
            response = json_response(200, case_response(status))
            set_recovery_csrf_cookie(response, self.context)
            return response
        except RecoveryHttpError as exc:
            return error_response(exc)
        except RecoveryStoreNotFoundError:
            return error_response(RecoveryHttpError(404, "case_not_found"))
        except (OSError, RecoveryStoreUnavailableError):
            return error_response(RecoveryHttpError(503, "recovery_unavailable"))
