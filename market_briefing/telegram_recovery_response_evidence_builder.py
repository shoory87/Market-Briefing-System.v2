from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from .telegram_recovery_coordinator_plan import RecoveryExecutionPlan
from .telegram_recovery_identities import AttemptId, PayloadDigest
from .telegram_recovery_response_evidence import (
    TransportResponseEvidence,
    TransportResponseEvidenceIdentity,
    pinned_objects_digest,
    recovery_options_digest,
)
from .telegram_recovery_store import StoredRecoveryCase
from .telegram_recovery_target_capture import RecoveryTargetCapture
from .telegram_recovery_transport import TelegramRecoveryTransportResult


@dataclass(frozen=True, slots=True)
class TransportResponseEvidenceInput:
    plan: RecoveryExecutionPlan
    attempt_id: AttemptId
    target: RecoveryTargetCapture
    prepared: StoredRecoveryCase
    result: TelegramRecoveryTransportResult
    created_at: datetime


def build_transport_response_evidence(
    value: TransportResponseEvidenceInput,
) -> TransportResponseEvidence:
    message_id = value.result.telegram_message_id
    if message_id is None:
        raise AssertionError("successful transport result must carry message_id")
    part_index = int(value.plan.authorized_part.part_index) - 1
    payload_digest = PayloadDigest(
        value.plan.view.facts.parts[part_index].payload_digest
    )
    options_json = (
        "["
        + ",".join(option.model_dump_json() for option in value.target.request_options)
        + "]"
    )
    pins_json = (
        "[" + ",".join(pin.model_dump_json() for pin in value.plan.evidence.pins) + "]"
    )
    return TransportResponseEvidence(
        identity=TransportResponseEvidenceIdentity(
            case_id=value.plan.binding.case_id,
            attempt_id=value.attempt_id,
            part=value.plan.authorized_part,
        ),
        telegram_message_id=message_id,
        target_fingerprint=value.plan.binding.target_fingerprint,
        payload_digest=payload_digest,
        options_digest=recovery_options_digest(
            value.target.request_method,
            options_json,
        ),
        origin_id=value.plan.binding.origin_id,
        pinned_objects_digest=pinned_objects_digest(pins_json),
        prepared_case_generation=value.prepared.generation,
        created_at=value.created_at,
    )
