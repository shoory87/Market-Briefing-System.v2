from __future__ import annotations

from datetime import datetime
from pathlib import Path


from market_briefing.telegram_recovery_confirmation import (
    RecoveryConfirmationBinding,
    RecoveryConfirmationIssue,
    RecoveryConfirmationLookup,
    RecoveryConfirmationLookupRequest,
    RecoveryConfirmationOperation,
    RecoveryConfirmationStore,
    RecoveryConfirmationToken,
)
from tests.telegram_recovery_confirmation_sqlite_support import (
    LocalSqliteRecoveryConfirmationIntentRepository,
)
from market_briefing.telegram_recovery_identities import (
    CaseId,
    EventSequence,
    OriginId,
    TargetFingerprint,
)
from market_briefing.telegram_recovery_identity import (
    ApprovalPlanDigest,
    KnownSentDigest,
    RequestId,
)
from market_briefing.telegram_recovery_identity_inputs import PinnedObject
from market_briefing.telegram_recovery_reducer import replay_recovery
from market_briefing.telegram_recovery_store import (
    StorageGeneration,
)
from tests.telegram_recovery_test_support import (
    DEADLINE,
    PART_TWO_AUTHORITY,
    START,
    legal_recovery_events,
    recovery_envelope,
)


ACTOR = "iap-subject-123"
RAW_TOKEN = "raw-confirmation-token-material"


def confirmation_binding() -> RecoveryConfirmationBinding:
    return RecoveryConfirmationBinding(
        operation_kind=RecoveryConfirmationOperation.RECOVER_PART,
        case_id=CaseId("case-1"),
        origin_id=OriginId("origin-1"),
        logical_revision=EventSequence(1),
        case_generation=StorageGeneration("case-generation-7"),
        catalog_generation=StorageGeneration("catalog-generation-7"),
        pinned_objects=(
            PinnedObject(
                object_name="scheduled/run/final.json",
                generation="174921",
                byte_sha256="a" * 64,
            ),
        ),
        target_fingerprint=TargetFingerprint("f" * 64),
        part=PART_TWO_AUTHORITY.part,
        request_id=RequestId("b" * 64),
        known_sent_digest=KnownSentDigest("c" * 64),
        case_deadline=DEADLINE,
        plan_digest=ApprovalPlanDigest("d" * 64),
    )


def confirmation_store(database: Path) -> RecoveryConfirmationStore:
    return RecoveryConfirmationStore(
        LocalSqliteRecoveryConfirmationIntentRepository(database),
        token_factory=lambda: RAW_TOKEN,
    )


def issue_confirmation(
    store: RecoveryConfirmationStore,
    *,
    issued_at: datetime = START,
) -> RecoveryConfirmationToken:
    envelope = recovery_envelope(legal_recovery_events()[:1])
    return store.issue(
        RecoveryConfirmationIssue(
            binding=confirmation_binding(),
            actor_subject=ACTOR,
            view=replay_recovery(envelope),
            issued_at=issued_at,
        )
    )


def confirmation_request(
    *,
    actor: str = ACTOR,
    binding: RecoveryConfirmationBinding | None = None,
    now: datetime = START,
) -> RecoveryConfirmationLookupRequest:
    return RecoveryConfirmationLookupRequest(
        actor_subject=actor,
        current_binding=binding or confirmation_binding(),
        now=now,
    )


def lookup_confirmation(
    store: RecoveryConfirmationStore,
    token: RecoveryConfirmationToken,
    request: RecoveryConfirmationLookupRequest | None = None,
) -> RecoveryConfirmationLookup:
    return store.lookup(token, request or confirmation_request())
