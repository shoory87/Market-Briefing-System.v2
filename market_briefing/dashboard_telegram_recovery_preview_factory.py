from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import final

from .telegram_recovery_coordinator_store import RecoveryCoordinatorStore
from .telegram_recovery_identities import CaseId
from .telegram_recovery_preview import (
    RecoveryPreview,
    RecoveryPreviewRequest,
    TelegramRecoveryPreviewService,
)
from .telegram_recovery_store import (
    RecoveryStoreConflictError,
    RecoveryStoreNotFoundError,
    RecoveryStoreUnavailableError,
)
from .telegram_recovery_target_capture import (
    RecoveryTargetCaptureError,
    RecoveryTargetResolver,
    capture_recovery_target,
    captured_target_fingerprint,
)


@final
@dataclass(frozen=True, slots=True)
class RequestTimeRecoveryPreviewAuthority:
    store: RecoveryCoordinatorStore
    resolver: RecoveryTargetResolver
    previews: TelegramRecoveryPreviewService

    def request_preview(
        self,
        case_id: CaseId,
        actor_subject: str,
        now: datetime,
    ) -> RecoveryPreview | None:
        try:
            envelope = self.store.read_case(case_id).envelope
            target = capture_recovery_target(self.resolver)
            fingerprint = captured_target_fingerprint(
                target,
                tuple(part.payload_digest for part in envelope.parts),
            )
        except (
            OSError,
            RecoveryTargetCaptureError,
            RecoveryStoreConflictError,
            RecoveryStoreNotFoundError,
            RecoveryStoreUnavailableError,
        ):
            return None
        return self.previews.preview(
            RecoveryPreviewRequest(case_id, actor_subject, fingerprint, now)
        )
