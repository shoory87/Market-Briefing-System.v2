from __future__ import annotations

from datetime import UTC, datetime
from threading import Lock
from typing import final

from fastapi import FastAPI
from httpx import Response
from pydantic import SecretStr

from market_briefing.dashboard_iap import DashboardIapError, IapIdentity
from market_briefing.dashboard_telegram_recovery_routes import (
    DashboardTelegramRecoveryRouteContext,
    register_dashboard_telegram_recovery_routes,
)
from market_briefing.dashboard_telegram_recovery_status import (
    DashboardRecoveryState,
    DashboardRecoveryStatus,
)
from market_briefing.telegram_recovery_audit_projection import AuditIntegrity
from market_briefing.telegram_recovery_audit_summary import (
    AttemptCertainty,
    RecoveryNextAction,
)
from market_briefing.telegram_recovery_confirmation import RecoveryConfirmationToken
from market_briefing.telegram_recovery_coordinator_models import (
    RecoveryConfirmRequest,
    RecoveryCoordinatorResult,
    RecoveryCoordinatorStatus,
)
from market_briefing.telegram_recovery_identities import (
    AttemptId,
    CaseId,
    PartId,
    PartIndex,
    TelegramMessageId,
)
from market_briefing.telegram_recovery_identity import ApprovalPlanDigest
from market_briefing.telegram_recovery_origin import PartReference
from market_briefing.telegram_recovery_preview import (
    RecoveryPreview,
    RecoverySuffixPart,
)
from market_briefing.telegram_recovery_reconciliation_models import (
    ReconciliationConfirmRequest,
    ReconciliationPreview,
    ReconciliationPreviewRequest,
    ReconciliationResult,
    ReconciliationStatus,
)
from market_briefing.telegram_recovery_store import StorageGeneration
from tests.dashboard_telegram_recovery_candidate_support import (
    FakeReconciliationCandidate,
)
from tests.dashboard_telegram_recovery_http_types import (
    RecoveryHttpTestClient,
    recovery_test_client,
)

CASE_ID = CaseId("case-exact-1")
NOW = datetime(2026, 8, 23, 12, 0, tzinfo=UTC)
VALID_TOKEN = "valid-recovery-token-123"
STALE_TOKEN = "stale-recovery-token-123"
RECONCILE_TOKEN = "valid-reconcile-token-123"
PART = PartReference(part_id=PartId("part-2"), part_index=PartIndex(2))
PREFIX = "/operations/telegram-recovery"
IAP_HEADERS = {
    "Accept": "application/json",
    "X-Goog-IAP-JWT-Assertion": "signed-test-assertion",
}
CSRF = "route-csrf-token-1234567890"


@final
class RouteHarness:
    def __init__(self) -> None:
        self.verifier = FakeIdentityVerifier()
        self.reader = FakeStatusReader()
        self.preview = FakePreviewAuthority()
        self.coordinator = FakeCoordinator()
        self.reconciliation_candidate = FakeReconciliationCandidate()
        self.reconciliation_preview = FakeReconciliationPreview()
        self.reconciliation = FakeReconciliation()
        self.app = FastAPI()
        register_dashboard_telegram_recovery_routes(
            self.app,
            DashboardTelegramRecoveryRouteContext(
                enabled=True,
                iap_audience="test-audience",
                identity_verifier=self.verifier,
                status_reader=self.reader,
                preview_authority=self.preview,
                coordinator=self.coordinator,
                reconciliation_candidate=self.reconciliation_candidate,
                reconciliation_preview=self.reconciliation_preview,
                reconciliation=self.reconciliation,
                clock=lambda: NOW,
                csrf_token=CSRF,
                secure_cookies=False,
            ),
        )
        self.client: RecoveryHttpTestClient = recovery_test_client(self.app)

    def authorize(self) -> dict[str, str]:
        response = self.client.get(PREFIX, headers=IAP_HEADERS)
        if response.status_code != 200:
            raise AssertionError(response.text)
        return {
            **IAP_HEADERS,
            "Content-Type": "application/json",
            "X-CSRF-Token": CSRF,
        }

    def evidence_reference_json(self) -> str:
        return self.reconciliation_candidate.stored.reference.model_dump_json()

    def post(
        self,
        path: str,
        body: str,
        *,
        headers: dict[str, str] | None = None,
    ) -> Response:
        return self.client.post(
            path,
            content=body,
            headers=headers or self.authorize(),
        )


@final
class FakeIdentityVerifier:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []
        self.error: DashboardIapError | None = None

    def verify(self, token: str, audience: str) -> IapIdentity:
        self.calls.append((token, audience))
        if self.error is not None:
            raise self.error
        return IapIdentity(subject="operator-subject", email="operator@example.com")


@final
class FakeStatusReader:
    def __init__(self) -> None:
        self.list_calls = 0
        self.read_calls: list[CaseId] = []
        self.error: OSError | None = None
        self.status = DashboardRecoveryStatus(
            case_id=CASE_ID,
            integrity=AuditIntegrity.VERIFIED,
            state=DashboardRecoveryState.ACTION_REQUIRED,
            next_action=RecoveryNextAction.REQUEST_APPROVAL,
            attempt_certainty=AttemptCertainty.PROVEN_UNATTEMPTED,
            history=(),
            attempt_count=0,
            confirmation_count=0,
            unknown_count=0,
            api_call_performed=False,
            message_ids=(TelegramMessageId(101),),
            retry_at=None,
            actor_ref_digest=None,
            actor_pseudonym=None,
            attempt_latencies_ms=(),
            reason_codes=(),
        )

    def list_statuses(self) -> tuple[DashboardRecoveryStatus, ...]:
        self.list_calls += 1
        if self.error is not None:
            raise self.error
        return (self.status,)

    def read_status(self, case_id: CaseId) -> DashboardRecoveryStatus | None:
        self.read_calls.append(case_id)
        if self.error is not None:
            raise self.error
        return self.status if case_id == CASE_ID else None


@final
class FakePreviewAuthority:
    def __init__(self) -> None:
        self.calls: list[tuple[CaseId, str, datetime]] = []
        self.available = True

    def request_preview(
        self, case_id: CaseId, actor_subject: str, now: datetime
    ) -> RecoveryPreview | None:
        self.calls.append((case_id, actor_subject, now))
        if not self.available:
            return None
        return RecoveryPreview(
            case_generation=StorageGeneration("case-generation-1"),
            suffix=(RecoverySuffixPart(part=PART, payload_sha256="a" * 64),),
            authorized_part=PART,
            plan_digest="b" * 64,
            max_api_calls=1,
            token=RecoveryConfirmationToken(raw=SecretStr(VALID_TOKEN)),
        )


@final
class FakeCoordinator:
    def __init__(self) -> None:
        self.requests: list[RecoveryConfirmRequest] = []
        self.telegram_calls = 0
        self._consumed = False
        self._lock = Lock()

    def confirm(self, request: RecoveryConfirmRequest) -> RecoveryCoordinatorResult:
        self.requests.append(request)
        with self._lock:
            if request.token.reveal() != VALID_TOKEN or self._consumed:
                return RecoveryCoordinatorResult(
                    RecoveryCoordinatorStatus.STALE, False, False, "safe_stale"
                )
            self._consumed = True
            self.telegram_calls += 1
        return RecoveryCoordinatorResult(
            RecoveryCoordinatorStatus.RECOVERED, True, False, "safe_recovered"
        )


@final
class FakeReconciliationPreview:
    def __init__(self) -> None:
        self.requests: list[ReconciliationPreviewRequest] = []

    def preview(self, request: ReconciliationPreviewRequest) -> ReconciliationPreview:
        self.requests.append(request)
        return ReconciliationPreview(
            operation_kind="ATTEST_REMOTE_SENT",
            part=PART,
            attempt_id=AttemptId("attempt-1"),
            plan_digest=ApprovalPlanDigest("c" * 64),
            evidence_reference=request.evidence_reference,
            telegram_message_id=TelegramMessageId(202),
            token=RecoveryConfirmationToken(raw=SecretStr(RECONCILE_TOKEN)),
        )


@final
class FakeReconciliation:
    def __init__(self) -> None:
        self.requests: list[ReconciliationConfirmRequest] = []

    def confirm(self, request: ReconciliationConfirmRequest) -> ReconciliationResult:
        self.requests.append(request)
        if request.token.reveal() != RECONCILE_TOKEN:
            return ReconciliationResult(ReconciliationStatus.STALE, None, None)
        return ReconciliationResult(
            ReconciliationStatus.RECONCILED,
            DashboardRecoveryState.RECOVERED.value,
            None,
        )
