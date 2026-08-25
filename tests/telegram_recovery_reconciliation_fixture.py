from __future__ import annotations

from dataclasses import replace
from typing import Literal, TypedDict, final

from market_briefing.telegram_recovery_identities import TelegramMessageId
from market_briefing.telegram_recovery_reconciliation_models import (
    ReconciliationConfirmRequest,
    ReconciliationPreview,
    ReconciliationPreviewRequest,
    ReconciliationResult,
    ReconciliationStatus,
)
from tests.telegram_recovery_dashboard_fixture_support import FixtureRecoveryBackend


class ReconciliationControlSnapshot(TypedDict):
    evidence_reads: int
    preview_requests: int
    confirm_requests: int
    preview_drift_remaining: int
    confirm_drift_remaining: int


@final
class FixtureReconciliationControls:
    """Deterministic UI-only drift controls around the verified route contracts."""

    def __init__(self, backend: FixtureRecoveryBackend) -> None:
        self._backend = backend
        self.preview_requests = 0
        self.confirm_requests = 0
        self.preview_drift = False
        self.confirm_drift = False

    def reset(self) -> None:
        self.preview_requests = 0
        self.confirm_requests = 0
        self.preview_drift = False
        self.confirm_drift = False

    def arm_drift(self, stage: Literal["preview", "confirm"]) -> None:
        self.preview_drift = self.preview_drift or stage == "preview"
        self.confirm_drift = self.confirm_drift or stage == "confirm"

    def preview(
        self,
        request: ReconciliationPreviewRequest,
    ) -> ReconciliationPreview | None:
        self.preview_requests += 1
        preview = self._backend.preview(request)
        if preview is None or not self.preview_drift:
            return preview
        self.preview_drift = False
        return replace(preview, telegram_message_id=TelegramMessageId(203))

    def confirm(
        self,
        request: ReconciliationConfirmRequest,
    ) -> ReconciliationResult:
        self.confirm_requests += 1
        if self.confirm_drift:
            self.confirm_drift = False
            return ReconciliationResult(ReconciliationStatus.STALE, None, None)
        return self._backend.confirm_reconciliation(request)

    def snapshot(self, evidence_reads: int) -> ReconciliationControlSnapshot:
        return {
            "evidence_reads": evidence_reads,
            "preview_requests": self.preview_requests,
            "confirm_requests": self.confirm_requests,
            "preview_drift_remaining": int(self.preview_drift),
            "confirm_drift_remaining": int(self.confirm_drift),
        }
