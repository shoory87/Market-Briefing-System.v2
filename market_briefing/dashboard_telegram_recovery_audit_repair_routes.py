from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar

from fastapi import Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from .dashboard_telegram_recovery_http import (
    RecoveryHttpError,
    parse_recovery_json,
    set_recovery_csrf_cookie,
)
from .dashboard_telegram_recovery_route_support import (
    ActiveRecoveryRoutes,
    authorize_recovery_request,
    error_response,
    json_response,
    parse_case_id,
)
from .dashboard_telegram_recovery_services import DashboardTelegramRecoveryRouteContext
from .telegram_recovery_audit_repair_candidate import audit_repair_candidate_reference
from .telegram_recovery_audit_repair_models import (
    AuditRepairCandidateStatus,
    AuditRepairConfirmRequest,
    AuditRepairResultStatus,
)
from .telegram_recovery_confirmation import RecoveryConfirmationToken
from .telegram_recovery_store import RecoveryStoreNotFoundError

_CONFIG = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
_DIGEST = r"^[0-9a-f]{64}$"
_TOKEN = r"^[A-Za-z0-9_-]{16,512}$"


class _RepairModel(BaseModel):
    model_config: ClassVar[ConfigDict] = _CONFIG


class AuditRepairPreviewBody(_RepairModel):
    candidate_reference: str = Field(pattern=_DIGEST)


class AuditRepairConfirmBody(AuditRepairPreviewBody):
    confirmation_token: str = Field(pattern=_TOKEN)


class AuditRepairCandidateResponse(_RepairModel):
    status: str
    case_id: str
    candidate_reference: str
    source_audit_event_id: str
    source_sha256: str
    source_generation: str
    failure_id: str
    failure_sha256: str
    failure_generation: str
    repair_audit_event_id: str
    receipt_id: str
    integrity: str


class AuditRepairPreviewResponse(_RepairModel):
    operation_kind: str
    candidate_reference: str
    repair_audit_event_id: str
    receipt_id: str
    confirmation_token: str
    telegram_call_performed: bool


class AuditRepairConfirmResponse(_RepairModel):
    status: str
    receipt_id: str | None
    telegram_call_performed: bool


_CANDIDATE_HTTP = {
    AuditRepairCandidateStatus.ABSENT: 404,
    AuditRepairCandidateStatus.STALE_CONFLICT: 409,
    AuditRepairCandidateStatus.INTEGRITY_UNREPAIRABLE: 422,
    AuditRepairCandidateStatus.UNAVAILABLE: 503,
}
_RESULT_HTTP = {
    AuditRepairResultStatus.REPAIRED: 200,
    AuditRepairResultStatus.RECEIPT_PENDING: 202,
    AuditRepairResultStatus.ALREADY_REPAIRED: 200,
    AuditRepairResultStatus.STALE: 409,
    AuditRepairResultStatus.REJECTED: 409,
    AuditRepairResultStatus.UNAVAILABLE: 503,
}


@dataclass(frozen=True, slots=True)
class AuditRepairRoutes:
    context: DashboardTelegramRecoveryRouteContext
    active: ActiveRecoveryRoutes | None

    def candidate(self, request: Request, case_id: str) -> JSONResponse:
        try:
            actor, routes = authorize_recovery_request(
                request, self.context, self.active, csrf=False
            )
            del actor
            authority = routes.audit_repair_candidates
            if authority is None:
                raise RecoveryHttpError(503, "recovery_unavailable")
            result = authority.read(parse_case_id(case_id))
            candidate = result.candidate
            if candidate is None:
                return error_response(
                    RecoveryHttpError(
                        _CANDIDATE_HTTP[result.status],
                        result.status.value.lower(),
                    )
                )
            binding = candidate.binding
            response = json_response(
                200,
                AuditRepairCandidateResponse(
                    status=result.status.value,
                    case_id=binding.case_id,
                    candidate_reference=audit_repair_candidate_reference(binding),
                    source_audit_event_id=binding.source_audit_event_id,
                    source_sha256=binding.source_sha256,
                    source_generation=binding.source_generation,
                    failure_id=binding.failure_id,
                    failure_sha256=binding.failure_sha256,
                    failure_generation=binding.failure_generation,
                    repair_audit_event_id=binding.repair_audit_event_id,
                    receipt_id=binding.receipt_id,
                    integrity="VERIFIED"
                    if candidate.already_repaired
                    else "UNAVAILABLE",
                ),
            )
            set_recovery_csrf_cookie(response, self.context)
            return response
        except RecoveryStoreNotFoundError:
            return error_response(RecoveryHttpError(404, "case_not_found"))
        except RecoveryHttpError as exc:
            return error_response(exc)
        except OSError:
            return error_response(RecoveryHttpError(503, "recovery_unavailable"))

    async def preview(self, request: Request, case_id: str) -> JSONResponse:
        try:
            actor, routes = authorize_recovery_request(
                request, self.context, self.active, csrf=True
            )
            service = routes.audit_repair
            if service is None:
                raise RecoveryHttpError(503, "recovery_unavailable")
            body = await parse_recovery_json(request, AuditRepairPreviewBody)
            preview = service.preview(
                parse_case_id(case_id), actor.subject, body.candidate_reference
            )
            if preview is None:
                raise RecoveryHttpError(409, "audit_repair_stale")
            binding = preview.binding
            return json_response(
                200,
                AuditRepairPreviewResponse(
                    operation_kind=binding.operation_kind,
                    candidate_reference=audit_repair_candidate_reference(binding),
                    repair_audit_event_id=binding.repair_audit_event_id,
                    receipt_id=binding.receipt_id,
                    confirmation_token=preview.confirmation_token.reveal(),
                    telegram_call_performed=False,
                ),
            )
        except RecoveryHttpError as exc:
            return error_response(exc)
        except OSError:
            return error_response(RecoveryHttpError(503, "recovery_unavailable"))

    async def confirm(self, request: Request, case_id: str) -> JSONResponse:
        try:
            actor, routes = authorize_recovery_request(
                request, self.context, self.active, csrf=True
            )
            service = routes.audit_repair
            if service is None:
                raise RecoveryHttpError(503, "recovery_unavailable")
            exact_case = parse_case_id(case_id)
            body = await parse_recovery_json(request, AuditRepairConfirmBody)
            result = service.confirm(
                AuditRepairConfirmRequest(
                    case_id=exact_case,
                    actor_subject=actor.subject,
                    candidate_reference=body.candidate_reference,
                    token=RecoveryConfirmationToken(
                        raw=SecretStr(body.confirmation_token)
                    ),
                )
            )
            return json_response(
                _RESULT_HTTP[result.status],
                AuditRepairConfirmResponse(
                    status=result.status.value,
                    receipt_id=result.receipt_id,
                    telegram_call_performed=False,
                ),
            )
        except RecoveryHttpError as exc:
            return error_response(exc)
        except OSError:
            return error_response(RecoveryHttpError(503, "recovery_unavailable"))
