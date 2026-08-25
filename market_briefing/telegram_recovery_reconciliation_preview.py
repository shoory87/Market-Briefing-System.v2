from __future__ import annotations

import hashlib
from datetime import timedelta
from typing import final

from pydantic import SecretStr, ValidationError

from .telegram_recovery_confirmation import (
    CONFIRMATION_TTL_SECONDS,
    RecoveryConfirmationToken,
)
from .telegram_recovery_identities import RecoveryContractError
from .telegram_recovery_reconciliation_models import (
    ReconciliationControls,
    ReconciliationIntent,
    ReconciliationIntentRepository,
    ReconciliationPreview,
    ReconciliationPreviewRequest,
    ReconciliationSources,
)
from .telegram_recovery_reconciliation_plan import (
    ReconciliationPlanError,
    rebuild_reconciliation_plan,
)
from .telegram_recovery_reducer_error import RecoveryTransitionError
from .telegram_recovery_store import (
    RecoveryStoreConflictError,
    RecoveryStoreNotFoundError,
    RecoveryStoreUnavailableError,
)


@final
class TelegramRecoveryReconciliationPreviewService:
    """Issue positive-only reconciliation previews for one proven attempt."""

    def __init__(
        self,
        sources: ReconciliationSources,
        intents: ReconciliationIntentRepository,
        controls: ReconciliationControls,
    ) -> None:
        self._sources = sources
        self._intents = intents
        self._controls = controls

    def preview(
        self,
        request: ReconciliationPreviewRequest,
    ) -> ReconciliationPreview | None:
        if not request.actor_subject.strip() or len(request.actor_subject) > 256:
            return None
        try:
            plan = rebuild_reconciliation_plan(
                self._sources,
                request.case_id,
                request.evidence_reference,
                request.now,
            )
            token = RecoveryConfirmationToken(
                raw=SecretStr(self._controls.token_factory())
            )
            intent = ReconciliationIntent(
                token_digest=hashlib.sha256(token.reveal().encode()).hexdigest(),
                actor_subject=request.actor_subject,
                binding=plan.binding,
                issued_at=request.now,
                approval_expires_at=min(
                    request.now + timedelta(seconds=CONFIRMATION_TTL_SECONDS),
                    plan.binding.case_deadline,
                ),
            )
            self._intents.create(intent)
        except (
            KeyError,
            OSError,
            ValidationError,
            RecoveryContractError,
            RecoveryStoreConflictError,
            RecoveryStoreNotFoundError,
            RecoveryStoreUnavailableError,
            RecoveryTransitionError,
            ReconciliationPlanError,
        ):
            return None
        return ReconciliationPreview(
            operation_kind="ATTEST_REMOTE_SENT",
            part=plan.binding.part,
            attempt_id=plan.binding.attempt_id,
            plan_digest=plan.binding.plan_digest,
            evidence_reference=plan.binding.evidence_reference,
            telegram_message_id=plan.response_evidence.evidence.telegram_message_id,
            token=token,
        )
