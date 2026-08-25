from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from typing_extensions import override

from .telegram_recovery_events import PartUnknownEvent
from .telegram_recovery_identities import (
    CaseId,
    RecoveryContractError,
)
from .telegram_recovery_identity import (
    ApprovalPlanInput,
    KnownSentMessage,
    canonical_approval_plan,
    canonical_part,
)
from .telegram_recovery_preview_evidence import (
    VerifiedRecoveryEvidence,
    evidence_is_still_current,
    read_verified_evidence,
)
from .telegram_recovery_reconciliation_evidence import (
    ReconciliationEvidenceContext,
    require_reconciliation_evidence,
)
from .telegram_recovery_reconciliation_models import (
    ReconciliationBinding,
    ReconciliationProofKind,
    ReconciliationSources,
)
from .telegram_recovery_reducer import replay_recovery
from .telegram_recovery_response_evidence import (
    StoredTransportResponseEvidence,
    TransportResponseEvidenceReference,
)
from .telegram_recovery_store import (
    StoredRecoveryCase,
    recovery_event_object_key,
)
from .telegram_recovery_view import PartStatus, RecoveryView


@dataclass(frozen=True, slots=True)
class ReconciliationPlan:
    stored: StoredRecoveryCase
    binding: ReconciliationBinding
    view: RecoveryView
    evidence: VerifiedRecoveryEvidence
    response_evidence: StoredTransportResponseEvidence


@dataclass(frozen=True, slots=True)
class ReconciliationPlanError(ValueError):
    code: str

    @override
    def __str__(self) -> str:
        return self.code


def rebuild_reconciliation_plan(
    sources: ReconciliationSources,
    case_id: CaseId,
    evidence_reference: TransportResponseEvidenceReference,
    now: datetime,
) -> ReconciliationPlan:
    catalog = sources.store.read_catalog()
    catalog_ids = tuple(item.case_id for item in catalog.catalog.cases)
    if catalog_ids != tuple(sorted(catalog_ids)) or catalog_ids.count(case_id) != 1:
        raise ReconciliationPlanError("catalog_drift")
    stored = sources.store.read_case(case_id)
    envelope = stored.envelope
    if envelope.case_id != case_id:
        raise ReconciliationPlanError("case_identity_drift")
    owner = sources.store.read_owner(envelope.origin.idempotency_key_digest)
    if owner.case_id != case_id or owner.origin_id != envelope.origin.origin_id:
        raise ReconciliationPlanError("owner_drift")
    for event in envelope.events:
        stored_event = sources.store.read_event(case_id, event.sequence)
        if (
            stored_event.object_key
            != recovery_event_object_key(case_id, event.sequence)
            or stored_event.event != event
        ):
            raise ReconciliationPlanError("event_drift")
    try:
        evidence = read_verified_evidence(envelope, sources.artifacts)
    except RecoveryContractError as exc:
        raise ReconciliationPlanError("evidence_invalid") from exc
    if evidence is None:
        raise ReconciliationPlanError("evidence_invalid")
    view = replay_recovery(envelope)
    origin = view.facts.origin
    if now.utcoffset() != timedelta(0) or now < origin.original_send_started_at_utc:
        raise ReconciliationPlanError("clock_invalid")
    if now < view.last_occurred_at:
        raise ReconciliationPlanError("event_time_regression")
    if now >= origin.case_deadline:
        raise ReconciliationPlanError("case_deadline")
    kst = ZoneInfo("Asia/Seoul")
    if (
        now.astimezone(kst).date()
        != origin.original_send_started_at_utc.astimezone(kst).date()
    ):
        raise ReconciliationPlanError("kst_date_changed")
    sent_count = 0
    sent_ids: list[int] = []
    for part in view.parts:
        if part.status is not PartStatus.SENT:
            break
        if part.telegram_message_id is None:
            raise ReconciliationPlanError("message_id_missing")
        sent_count += 1
        sent_ids.append(part.telegram_message_id)
    if sent_count == 0 or sent_count == len(view.parts):
        raise ReconciliationPlanError("sent_prefix_invalid")
    if (
        len(sent_ids) != len(set(sent_ids))
        or frozenset(sent_ids) != view.telegram_message_ids
    ):
        raise ReconciliationPlanError("message_ids_invalid")
    current = view.parts[sent_count]
    if any(
        part.status is not PartStatus.PROVEN_UNATTEMPTED
        or part.attempt_id is not None
        or part.telegram_message_id is not None
        for part in view.parts[sent_count + 1 :]
    ):
        raise ReconciliationPlanError("later_part_not_unattempted")
    prepared = view.prepared_attempt
    if prepared is not None and prepared.part == current.part:
        call_id = hashlib.sha256(
            f"transport-call:{case_id}:{prepared.attempt_id}".encode()
        ).hexdigest()
        started = sources.audits.read_transport_call_started(call_id)
        if (
            started is None
            or started.call_id != call_id
            or started.case_id != case_id
            or started.origin_id != envelope.origin.origin_id
            or started.logical_revision != envelope.logical_revision
            or started.approval_id != prepared.approval_id
            or started.lease_id != prepared.lease_id
            or started.attempt_id != prepared.attempt_id
            or started.part != prepared.part
            or started.recorded_at != prepared.prepared_at
        ):
            raise ReconciliationPlanError("transport_call_started_mismatch")
        proof_kind = ReconciliationProofKind.PREPARED_CALL_STARTED
    else:
        if current.status is not PartStatus.UNKNOWN:
            raise ReconciliationPlanError("attempt_not_unresolved")
        matches = tuple(
            event
            for event in envelope.events
            if isinstance(event, PartUnknownEvent)
            and event.attempt_id == current.attempt_id
            and event.part == current.part
        )
        if len(matches) != 1:
            raise ReconciliationPlanError("durable_unknown_missing")
        proof_kind = ReconciliationProofKind.DURABLE_UNKNOWN
    selected = canonical_part(evidence.identity, current.part.part_index)
    known_sent = tuple(
        KnownSentMessage(
            part_index=part.part.part_index,
            telegram_message_id=part.telegram_message_id,
        )
        for part in view.parts
        if part.status is PartStatus.SENT and part.telegram_message_id is not None
    )
    approval = canonical_approval_plan(
        ApprovalPlanInput(
            origin=evidence.identity, part=selected, known_sent=known_sent
        )
    )
    attempt_id = current.attempt_id
    if proof_kind is ReconciliationProofKind.PREPARED_CALL_STARTED:
        prepared = view.prepared_attempt
        if prepared is None:
            raise ReconciliationPlanError("prepared_attempt_missing")
        attempt_id = prepared.attempt_id
        call_id = hashlib.sha256(
            f"transport-call:{case_id}:{prepared.attempt_id}".encode()
        ).hexdigest()
        started = sources.audits.read_transport_call_started(call_id)
        if (
            started is None
            or started.request_id != approval.request_id
            or started.plan_digest != approval.plan_digest
        ):
            raise ReconciliationPlanError("transport_call_plan_mismatch")
    if attempt_id is None:
        raise ReconciliationPlanError("attempt_missing")
    binding = ReconciliationBinding(
        case_id=case_id,
        origin_id=envelope.origin.origin_id,
        logical_revision=envelope.logical_revision,
        case_generation=stored.generation,
        catalog_generation=catalog.generation,
        pinned_objects=evidence.pins,
        target_fingerprint=envelope.origin.target_fingerprint,
        part=current.part,
        attempt_id=attempt_id,
        proof_kind=proof_kind,
        request_id=approval.request_id,
        known_sent_digest=approval.known_sent_digest,
        case_deadline=envelope.origin.case_deadline,
        plan_digest=approval.plan_digest,
        evidence_reference=evidence_reference,
    )
    response_evidence = require_reconciliation_evidence(
        sources,
        ReconciliationEvidenceContext(
            stored,
            evidence,
            current.part,
            attempt_id,
            evidence_reference,
            now,
        ),
    )
    if not evidence_is_still_current(case_id, evidence, sources.artifacts):
        raise ReconciliationPlanError("evidence_final_consistency_failed")
    if sources.store.read_case(case_id) != stored:
        raise ReconciliationPlanError("case_final_consistency_failed")
    if sources.store.read_owner(envelope.origin.idempotency_key_digest) != owner:
        raise ReconciliationPlanError("owner_final_consistency_failed")
    if sources.store.read_catalog() != catalog:
        raise ReconciliationPlanError("catalog_final_consistency_failed")
    return ReconciliationPlan(stored, binding, view, evidence, response_evidence)
