from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from .telegram_recovery_confirmation import (
    RecoveryConfirmationBinding,
    RecoveryConfirmationError,
    RecoveryConfirmationIssue,
    RecoveryConfirmationOperation,
    RecoveryConfirmationStore,
    RecoveryConfirmationToken,
)
from .telegram_recovery_eligibility import evaluate_recovery_eligibility
from .telegram_recovery_identities import (
    CaseId,
    RecoveryContractError,
    TargetFingerprint,
)
from .telegram_recovery_identity import (
    ApprovalPlanInput,
    KnownSentMessage,
    canonical_approval_plan,
    canonical_part,
    target_fingerprints_match,
)
from .telegram_recovery_origin import PartReference
from .telegram_recovery_preview_evidence import (
    RecoveryArtifact,
    RecoveryEvidencePointReader,
    evidence_is_still_current,
    read_verified_evidence,
)
from .telegram_recovery_reducer import replay_recovery
from .telegram_recovery_reducer_error import RecoveryTransitionError
from .telegram_recovery_store import (
    RecoveryStoreConflictError,
    RecoveryStoreNotFoundError,
    RecoveryStoreUnavailableError,
    StorageGeneration,
    TelegramRecoveryStore,
    recovery_event_object_key,
)
from .telegram_recovery_view import PartStatus


@dataclass(frozen=True, slots=True)
class RecoveryPreviewRequest:
    case_id: CaseId
    actor_subject: str
    current_target_fingerprint: TargetFingerprint
    now: datetime


@dataclass(frozen=True, slots=True)
class RecoverySuffixPart:
    part: PartReference
    payload_sha256: str


@dataclass(frozen=True, slots=True)
class RecoveryPreview:
    case_generation: StorageGeneration
    suffix: tuple[RecoverySuffixPart, ...]
    authorized_part: PartReference
    plan_digest: str
    max_api_calls: Literal[1]
    token: RecoveryConfirmationToken


class TelegramRecoveryPreviewService:
    def __init__(
        self,
        store: TelegramRecoveryStore,
        artifacts: RecoveryEvidencePointReader,
        confirmations: RecoveryConfirmationStore,
    ) -> None:
        self._store: TelegramRecoveryStore = store
        self._artifacts: RecoveryEvidencePointReader = artifacts
        self._confirmations: RecoveryConfirmationStore = confirmations

    def preview(self, request: RecoveryPreviewRequest) -> RecoveryPreview | None:
        try:
            catalog = self._store.read_catalog()
            catalog_ids = tuple(item.case_id for item in catalog.catalog.cases)
            if (
                catalog_ids != tuple(sorted(catalog_ids))
                or catalog_ids.count(request.case_id) != 1
            ):
                return None
            stored = self._store.read_case(request.case_id)
            envelope = stored.envelope
            if envelope.case_id != request.case_id:
                return None
            owner = self._store.read_owner(envelope.origin.idempotency_key_digest)
            if (
                owner.case_id != envelope.case_id
                or owner.origin_id != envelope.origin.origin_id
            ):
                return None
            for event in envelope.events:
                stored_event = self._store.read_event(envelope.case_id, event.sequence)
                if (
                    stored_event.object_key
                    != recovery_event_object_key(envelope.case_id, event.sequence)
                    or stored_event.event != event
                ):
                    return None
            evidence = read_verified_evidence(envelope, self._artifacts)
            if evidence is None:
                return None
            view = replay_recovery(envelope)
            eligibility = evaluate_recovery_eligibility(
                view, request.now
            ).eligible_value
            if eligibility is None:
                return None
            if not target_fingerprints_match(
                envelope.origin.target_fingerprint,
                request.current_target_fingerprint,
            ):
                return None
            selected = canonical_part(
                evidence.identity,
                eligibility.authorized_part.part_index,
            )
            known_sent = tuple(
                KnownSentMessage(
                    part_index=part.part.part_index,
                    telegram_message_id=part.telegram_message_id,
                )
                for part in view.parts
                if part.status is PartStatus.SENT
                and part.telegram_message_id is not None
            )
            plan = canonical_approval_plan(
                ApprovalPlanInput(
                    origin=evidence.identity,
                    part=selected,
                    known_sent=known_sent,
                )
            )
            binding = RecoveryConfirmationBinding(
                operation_kind=RecoveryConfirmationOperation.RECOVER_PART,
                case_id=envelope.case_id,
                origin_id=envelope.origin.origin_id,
                logical_revision=envelope.logical_revision,
                case_generation=stored.generation,
                catalog_generation=catalog.generation,
                pinned_objects=evidence.pins,
                target_fingerprint=envelope.origin.target_fingerprint,
                part=eligibility.authorized_part,
                request_id=plan.request_id,
                known_sent_digest=plan.known_sent_digest,
                max_api_calls=1,
                case_deadline=envelope.origin.case_deadline,
                plan_digest=plan.plan_digest,
            )
            if not evidence_is_still_current(
                envelope.case_id, evidence, self._artifacts
            ):
                return None
            if self._store.read_case(request.case_id) != stored:
                return None
            if self._store.read_owner(envelope.origin.idempotency_key_digest) != owner:
                return None
            if self._store.read_catalog() != catalog:
                return None
            token = self._confirmations.issue(
                RecoveryConfirmationIssue(
                    binding=binding,
                    actor_subject=request.actor_subject,
                    view=view,
                    issued_at=request.now,
                )
            )
        except (
            KeyError,
            OSError,
            RecoveryConfirmationError,
            RecoveryContractError,
            RecoveryStoreConflictError,
            RecoveryStoreNotFoundError,
            RecoveryStoreUnavailableError,
            RecoveryTransitionError,
        ):
            return None
        suffix = tuple(
            RecoverySuffixPart(
                part=reference,
                payload_sha256=envelope.parts[
                    int(reference.part_index) - 1
                ].payload_digest,
            )
            for reference in eligibility.suffix
        )
        return RecoveryPreview(
            case_generation=stored.generation,
            suffix=suffix,
            authorized_part=eligibility.authorized_part,
            plan_digest=plan.plan_digest,
            max_api_calls=1,
            token=token,
        )


__all__ = [
    "RecoveryArtifact",
    "RecoveryPreview",
    "RecoveryPreviewRequest",
    "RecoverySuffixPart",
    "TelegramRecoveryPreviewService",
]
