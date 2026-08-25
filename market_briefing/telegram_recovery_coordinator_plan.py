from __future__ import annotations

from typing_extensions import override
import hashlib
import hmac
from dataclasses import dataclass
from datetime import datetime

from pydantic import TypeAdapter, ValidationError

from .json_types import JsonObject
from .telegram_recovery_confirmation import (
    RecoveryConfirmationBinding,
    RecoveryConfirmationOperation,
)
from .telegram_recovery_coordinator_store import RecoveryCoordinatorStore
from .telegram_recovery_eligibility import (
    evaluate_recovery_eligibility,
)
from .telegram_recovery_identities import CaseId, PayloadDigest, RecoveryContractError
from .telegram_recovery_identity import (
    ApprovalPlanInput,
    KnownSentMessage,
    canonical_approval_plan,
    canonical_part,
)
from .telegram_recovery_origin import PartReference
from .telegram_recovery_preview_evidence import (
    RecoveryEvidencePointReader,
    VerifiedRecoveryEvidence,
    evidence_is_still_current,
    read_verified_evidence,
)
from .telegram_recovery_reducer import replay_recovery
from .telegram_recovery_store import (
    StoredRecoveryCase,
    StoredRecoveryCatalog,
    recovery_event_object_key,
)
from .telegram_recovery_target_capture import RecoveryPayload
from .telegram_recovery_view import PartStatus, RecoveryView

_JSON_OBJECT = TypeAdapter(JsonObject)
_STRING_LIST = TypeAdapter(list[str])


@dataclass(frozen=True, slots=True)
class RecoveryPlanSources:
    store: RecoveryCoordinatorStore
    artifacts: RecoveryEvidencePointReader


@dataclass(frozen=True, slots=True)
class RecoveryExecutionPlan:
    stored_case: StoredRecoveryCase
    stored_catalog: StoredRecoveryCatalog
    binding: RecoveryConfirmationBinding
    evidence: VerifiedRecoveryEvidence
    view: RecoveryView
    authorized_part: PartReference


@dataclass(frozen=True, slots=True)
class RecoveryCoordinatorPlanError(ValueError):
    code: str

    @override
    def __str__(self) -> str:
        return self.code


def rebuild_recovery_execution_plan(
    sources: RecoveryPlanSources,
    case_id: CaseId,
    now: datetime,
) -> RecoveryExecutionPlan:
    store = sources.store
    catalog = store.read_catalog()
    catalog_ids = tuple(item.case_id for item in catalog.catalog.cases)
    if catalog_ids != tuple(sorted(catalog_ids)) or catalog_ids.count(case_id) != 1:
        raise RecoveryCoordinatorPlanError("catalog_drift")
    stored = store.read_case(case_id)
    envelope = stored.envelope
    if envelope.case_id != case_id:
        raise RecoveryCoordinatorPlanError("case_identity_drift")
    owner = store.read_owner(envelope.origin.idempotency_key_digest)
    if owner.case_id != case_id or owner.origin_id != envelope.origin.origin_id:
        raise RecoveryCoordinatorPlanError("owner_drift")
    for event in envelope.events:
        stored_event = store.read_event(case_id, event.sequence)
        if (
            stored_event.object_key
            != recovery_event_object_key(case_id, event.sequence)
            or stored_event.event != event
        ):
            raise RecoveryCoordinatorPlanError("event_drift")
    try:
        evidence = read_verified_evidence(envelope, sources.artifacts)
    except RecoveryContractError as exc:
        raise RecoveryCoordinatorPlanError("evidence_invalid") from exc
    if evidence is None:
        raise RecoveryCoordinatorPlanError("evidence_invalid")
    view = replay_recovery(envelope)
    eligibility_result = evaluate_recovery_eligibility(view, now)
    eligibility = eligibility_result.eligible_value
    if eligibility is None:
        reason = eligibility_result.rejection_reason
        if reason is None:
            raise RecoveryCoordinatorPlanError("eligibility_invalid")
        raise RecoveryCoordinatorPlanError(reason)
    part = canonical_part(evidence.identity, eligibility.authorized_part.part_index)
    known_sent = tuple(
        KnownSentMessage(
            part_index=value.part.part_index,
            telegram_message_id=value.telegram_message_id,
        )
        for value in view.parts
        if value.status is PartStatus.SENT and value.telegram_message_id is not None
    )
    approval = canonical_approval_plan(
        ApprovalPlanInput(origin=evidence.identity, part=part, known_sent=known_sent)
    )
    binding = RecoveryConfirmationBinding(
        operation_kind=RecoveryConfirmationOperation.RECOVER_PART,
        case_id=case_id,
        origin_id=envelope.origin.origin_id,
        logical_revision=envelope.logical_revision,
        case_generation=stored.generation,
        catalog_generation=catalog.generation,
        pinned_objects=evidence.pins,
        target_fingerprint=envelope.origin.target_fingerprint,
        part=eligibility.authorized_part,
        request_id=approval.request_id,
        known_sent_digest=approval.known_sent_digest,
        max_api_calls=1,
        case_deadline=envelope.origin.case_deadline,
        plan_digest=approval.plan_digest,
    )
    if not evidence_is_still_current(case_id, evidence, sources.artifacts):
        raise RecoveryCoordinatorPlanError("evidence_final_consistency_failed")
    if store.read_case(case_id) != stored:
        raise RecoveryCoordinatorPlanError("case_final_consistency_failed")
    if store.read_owner(envelope.origin.idempotency_key_digest) != owner:
        raise RecoveryCoordinatorPlanError("owner_final_consistency_failed")
    if store.read_catalog() != catalog:
        raise RecoveryCoordinatorPlanError("catalog_final_consistency_failed")
    return RecoveryExecutionPlan(
        stored,
        catalog,
        binding,
        evidence,
        view,
        eligibility.authorized_part,
    )


def load_exact_recovery_payload(
    plan: RecoveryExecutionPlan,
    artifacts: RecoveryEvidencePointReader,
) -> RecoveryPayload:
    pins = tuple(
        pin
        for pin in plan.evidence.pins
        if pin.object_name.endswith("/final_briefing.json")
    )
    if len(pins) != 1:
        raise RecoveryCoordinatorPlanError("final_payload_pin_missing")
    pin = pins[0]
    observed = artifacts.read_exact(pin.object_name)
    if (
        observed.object_name != pin.object_name
        or observed.generation != pin.generation
        or not hmac.compare_digest(
            hashlib.sha256(observed.payload).hexdigest(), pin.byte_sha256
        )
    ):
        raise RecoveryCoordinatorPlanError("final_payload_drift")
    try:
        document = _JSON_OBJECT.validate_json(observed.payload)
        parts = _STRING_LIST.validate_python(document.get("parts"))
        text = parts[int(plan.authorized_part.part_index) - 1].strip()
    except (IndexError, ValidationError) as exc:
        raise RecoveryCoordinatorPlanError("final_payload_invalid") from exc
    digest = PayloadDigest(hashlib.sha256(text.encode()).hexdigest())
    expected = plan.view.facts.parts[
        int(plan.authorized_part.part_index) - 1
    ].payload_digest
    if not text or not hmac.compare_digest(digest, expected):
        raise RecoveryCoordinatorPlanError("selected_payload_digest_mismatch")
    return RecoveryPayload(digest, text)
