from __future__ import annotations

from dataclasses import dataclass

from fastapi import Request
from fastapi.responses import JSONResponse
from pydantic import SecretStr, ValidationError

from .dashboard_telegram_recovery_api import (
    EmptyRecoveryRequest,
    ReconciliationConfirmBody,
    ReconciliationPreviewBody,
    ReconciliationPreviewResponse,
    RecoveryConfirmBody,
    RecoveryPreviewResponse,
)
from .dashboard_telegram_recovery_http import (
    RecoveryHttpError,
    parse_recovery_json,
)
from .dashboard_telegram_recovery_route_support import (
    ActiveRecoveryRoutes,
    authorize_recovery_request,
    coordinator_response,
    error_response,
    json_response,
    parse_case_id,
    reconciliation_response,
    recovery_clock,
)
from .dashboard_telegram_recovery_services import (
    DashboardTelegramRecoveryRouteContext,
)
from .telegram_recovery_confirmation import RecoveryConfirmationToken
from .telegram_recovery_coordinator_models import RecoveryConfirmRequest
from .telegram_recovery_reconciliation_models import (
    ReconciliationConfirmRequest,
    ReconciliationPreviewRequest,
)
from .telegram_recovery_store import (
    RecoveryStoreConflictError,
    RecoveryStoreUnavailableError,
)


@dataclass(frozen=True, slots=True)
class RecoveryPostRoutes:
    context: DashboardTelegramRecoveryRouteContext
    active: ActiveRecoveryRoutes | None

    async def request_recovery(
        self,
        request: Request,
        case_id: str,
    ) -> JSONResponse:
        try:
            actor, routes = authorize_recovery_request(
                request,
                self.context,
                self.active,
                csrf=True,
            )
            exact_case = parse_case_id(case_id)
            _ = await parse_recovery_json(request, EmptyRecoveryRequest)
            preview = routes.previews.request_preview(
                exact_case,
                actor.subject,
                recovery_clock(self.context)(),
            )
            if preview is None:
                raise RecoveryHttpError(409, "recovery_not_available")
            return json_response(
                200,
                RecoveryPreviewResponse(
                    case_id=exact_case,
                    authorized_part_index=int(preview.authorized_part.part_index),
                    suffix_part_indexes=tuple(
                        int(item.part.part_index) for item in preview.suffix
                    ),
                    max_api_calls=preview.max_api_calls,
                    confirmation_token=preview.token.reveal(),
                ),
            )
        except RecoveryHttpError as exc:
            return error_response(exc)
        except (
            OSError,
            RecoveryStoreConflictError,
            RecoveryStoreUnavailableError,
        ):
            return error_response(RecoveryHttpError(503, "recovery_unavailable"))

    async def confirm_recovery(
        self,
        request: Request,
        case_id: str,
    ) -> JSONResponse:
        try:
            actor, routes = authorize_recovery_request(
                request,
                self.context,
                self.active,
                csrf=True,
            )
            exact_case = parse_case_id(case_id)
            body = await parse_recovery_json(request, RecoveryConfirmBody)
            result = routes.coordinator.confirm(
                RecoveryConfirmRequest(
                    case_id=exact_case,
                    actor_subject=actor.subject,
                    token=RecoveryConfirmationToken(
                        raw=SecretStr(body.confirmation_token)
                    ),
                )
            )
            return coordinator_response(
                result.status,
                result.telegram_call_performed,
                result.next_authority_available,
            )
        except RecoveryHttpError as exc:
            return error_response(exc)
        except (
            OSError,
            ValidationError,
            RecoveryStoreConflictError,
            RecoveryStoreUnavailableError,
        ):
            return error_response(RecoveryHttpError(503, "recovery_unavailable"))

    async def preview_reconciliation(
        self,
        request: Request,
        case_id: str,
    ) -> JSONResponse:
        try:
            actor, routes = authorize_recovery_request(
                request,
                self.context,
                self.active,
                csrf=True,
            )
            exact_case = parse_case_id(case_id)
            body = await parse_recovery_json(request, ReconciliationPreviewBody)
            preview = routes.reconciliation_previews.preview(
                ReconciliationPreviewRequest(
                    exact_case,
                    actor.subject,
                    body.evidence_reference,
                    recovery_clock(self.context)(),
                )
            )
            if preview is None:
                raise RecoveryHttpError(
                    409,
                    "reconciliation_not_available",
                )
            return json_response(
                200,
                ReconciliationPreviewResponse(
                    case_id=exact_case,
                    part_index=int(preview.part.part_index),
                    evidence_reference=preview.evidence_reference,
                    telegram_message_id=int(preview.telegram_message_id),
                    confirmation_token=preview.token.reveal(),
                ),
            )
        except RecoveryHttpError as exc:
            return error_response(exc)
        except (
            OSError,
            RecoveryStoreConflictError,
            RecoveryStoreUnavailableError,
        ):
            return error_response(RecoveryHttpError(503, "recovery_unavailable"))

    async def confirm_reconciliation(
        self,
        request: Request,
        case_id: str,
    ) -> JSONResponse:
        try:
            actor, routes = authorize_recovery_request(
                request,
                self.context,
                self.active,
                csrf=True,
            )
            exact_case = parse_case_id(case_id)
            body = await parse_recovery_json(
                request,
                ReconciliationConfirmBody,
            )
            result = routes.reconciliation.confirm(
                ReconciliationConfirmRequest(
                    case_id=exact_case,
                    actor_subject=actor.subject,
                    token=RecoveryConfirmationToken(
                        raw=SecretStr(body.confirmation_token)
                    ),
                    evidence_reference=body.evidence_reference,
                )
            )
            return reconciliation_response(result.status)
        except RecoveryHttpError as exc:
            return error_response(exc)
        except (
            OSError,
            ValidationError,
            RecoveryStoreConflictError,
            RecoveryStoreUnavailableError,
        ):
            return error_response(RecoveryHttpError(503, "recovery_unavailable"))
