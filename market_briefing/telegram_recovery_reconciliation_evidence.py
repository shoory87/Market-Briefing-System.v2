from __future__ import annotations

import hmac
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from typing_extensions import override

from .telegram_recovery_identities import AttemptId
from .telegram_recovery_origin import PartReference
from .telegram_recovery_preview_evidence import VerifiedRecoveryEvidence
from .telegram_recovery_reconciliation_models import ReconciliationSources
from .telegram_recovery_response_evidence import (
    StoredTransportResponseEvidence,
    TransportResponseEvidenceReference,
    evidence_matches_reference,
    pinned_objects_digest,
    recovery_options_digest,
)
from .telegram_recovery_store import StoredRecoveryCase
from .telegram_recovery_target_capture import (
    capture_recovery_target,
    captured_target_fingerprint,
)


@dataclass(frozen=True, slots=True)
class ReconciliationEvidenceError(OSError):
    code: str

    @override
    def __str__(self) -> str:
        return self.code


@dataclass(frozen=True, slots=True)
class ReconciliationEvidenceContext:
    stored: StoredRecoveryCase
    origin_evidence: VerifiedRecoveryEvidence
    part: PartReference
    attempt_id: AttemptId
    reference: TransportResponseEvidenceReference
    now: datetime


def require_reconciliation_evidence(
    sources: ReconciliationSources,
    context: ReconciliationEvidenceContext,
) -> StoredTransportResponseEvidence:
    expected_identity = context.reference.identity
    if (
        expected_identity.case_id != context.stored.envelope.case_id
        or expected_identity.attempt_id != context.attempt_id
        or expected_identity.part != context.part
    ):
        raise ReconciliationEvidenceError("reconciliation_evidence_foreign")
    stored_evidence = sources.response_evidence.read(expected_identity)
    if stored_evidence is None:
        raise ReconciliationEvidenceError("reconciliation_evidence_absent")
    if not evidence_matches_reference(stored_evidence, context.reference):
        raise ReconciliationEvidenceError("reconciliation_evidence_reference_stale")
    evidence = stored_evidence.evidence
    envelope = context.stored.envelope
    selected = envelope.parts[int(context.part.part_index) - 1]
    target = capture_recovery_target(sources.targets)
    target_fingerprint = captured_target_fingerprint(
        target,
        tuple(part.payload_digest for part in envelope.parts),
    )
    options_json = (
        "["
        + ",".join(option.model_dump_json() for option in target.request_options)
        + "]"
    )
    pins_json = (
        "["
        + ",".join(pin.model_dump_json() for pin in context.origin_evidence.pins)
        + "]"
    )
    if (
        evidence.identity != expected_identity
        or evidence.telegram_message_id <= 0
        or evidence.origin_id != envelope.origin.origin_id
        or not hmac.compare_digest(evidence.target_fingerprint, target_fingerprint)
        or not hmac.compare_digest(
            evidence.target_fingerprint,
            envelope.origin.target_fingerprint,
        )
        or not hmac.compare_digest(
            evidence.prepared_case_generation,
            context.stored.generation,
        )
        or not hmac.compare_digest(evidence.payload_digest, selected.payload_digest)
        or not hmac.compare_digest(
            evidence.options_digest,
            recovery_options_digest(target.request_method, options_json),
        )
        or not hmac.compare_digest(
            evidence.pinned_objects_digest,
            pinned_objects_digest(pins_json),
        )
    ):
        raise ReconciliationEvidenceError("reconciliation_evidence_integrity")
    kst = ZoneInfo("Asia/Seoul")
    origin = envelope.origin
    if (
        evidence.created_at < origin.original_send_started_at_utc
        or evidence.created_at > context.now
        or evidence.created_at >= origin.case_deadline
        or evidence.created_at.astimezone(kst).date()
        != origin.original_send_started_at_utc.astimezone(kst).date()
    ):
        raise ReconciliationEvidenceError("reconciliation_evidence_expired")
    return stored_evidence
