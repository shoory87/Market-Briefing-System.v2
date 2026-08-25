from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from pydantic import SecretStr

from .durable_idempotency_models import (
    DurableIdempotencyStore,
    VersionedIdempotencyRecord,
)
from .durable_idempotency_receipt import IdempotencyWriteReceipt
from .durable_output_models import DurableObjectEvidenceReader, DurableOutputResult
from .telegram_recovery_envelope import TelegramRecoveryEnvelope
from .telegram_recovery_events import (
    CaseClosedEvent,
    CaseOpenedEvent,
    OriginPartOutcome,
    OriginPartRetryableFailure,
    OriginPartSent,
    OriginPartUnattempted,
)
from .telegram_recovery_identities import (
    AttemptId,
    CaseId,
    EventId,
    EventSequence,
    ExecutionId,
    PartIndex,
    TelegramMessageId,
)
from .telegram_recovery_identity import canonical_origin, canonical_part
from .telegram_recovery_identity_inputs import (
    ExecutionContext,
    OriginIdentityInput,
    OriginIdentityMetadata,
    PinnedObject,
    RequestOption,
    WireTarget,
)
from .telegram_recovery_origin import PartReference, RecoveryOrigin, RecoveryPartFact
from .telegram_recovery_origin_validation import origin_evidence_is_exact
from .telegram_sender_models import OriginalPartCertainty, OriginalSendContext


@dataclass(frozen=True, slots=True)
class PostPersistenceOriginInput:
    original: OriginalSendContext
    durable: DurableOutputResult
    idempotency: VersionedIdempotencyRecord
    idempotency_write: IdempotencyWriteReceipt | None
    execution_id: str
    k_service: str | None
    run_dir: Path
    now_utc: datetime
    durable_reader: DurableObjectEvidenceReader | None = None
    idempotency_reader: DurableIdempotencyStore | None = None


def build_origin_envelope(
    value: PostPersistenceOriginInput,
) -> TelegramRecoveryEnvelope | None:
    write = value.idempotency_write
    if (
        write is None
        or value.now_utc.tzinfo is None
        or value.now_utc.utcoffset() is None
        or value.now_utc < value.original.started_at_utc
        or not origin_evidence_is_exact(
            value.original,
            value.durable,
            value.idempotency,
            write,
        )
    ):
        return None
    namespace = value.durable.manifest.get("namespace")
    if not isinstance(namespace, str):
        return None
    pins = tuple(
        PinnedObject(
            object_name=evidence.object_name,
            generation=evidence.generation,
            byte_sha256=evidence.byte_sha256,
        )
        for evidence in value.durable.pinned_objects
    ) + (
        PinnedObject(
            object_name=value.idempotency.object_name,
            generation=value.idempotency.generation,
            byte_sha256=value.idempotency.byte_sha256,
        ),
    )
    identity = canonical_origin(
        OriginIdentityInput(
            OriginIdentityMetadata(
                execution=ExecutionContext(
                    execution_id=value.execution_id,
                    k_service=value.k_service,
                    production_namespace=namespace,
                    run_dir=str(value.run_dir),
                ),
                pinned_objects=pins,
                original_idempotency_key=SecretStr(value.original.idempotency_key),
                target=WireTarget(
                    bot_token=value.original.bot_token,
                    chat_id=value.original.chat_id,
                    message_thread_id=value.original.message_thread_id,
                    request_method="POST",
                    request_options=(
                        RequestOption(name="disable_web_page_preview", value=True),
                    ),
                ),
            ),
            value.original.payloads,
        )
    )
    deadline = _case_deadline(value.original.started_at_utc)
    origin = RecoveryOrigin(
        origin_id=identity.origin_id,
        execution_id=ExecutionId(value.execution_id),
        idempotency_key_digest=identity.idempotency_key_digest,
        target_fingerprint=identity.target_fingerprint,
        original_send_started_at_utc=value.original.started_at_utc,
        case_deadline=deadline,
    )
    parts = tuple(
        RecoveryPartFact(
            part_id=part.part_id,
            part_index=part.part_index,
            payload_digest=part.payload_digest,
        )
        for part in (
            canonical_part(identity, PartIndex(index))
            for index in range(1, len(value.original.payloads) + 1)
        )
    )
    outcomes = _origin_outcomes(value.original, parts, value.now_utc)
    if outcomes is None:
        return None
    case_id = CaseId(f"case-{identity.origin_id}")
    opened = CaseOpenedEvent(
        event_type="CASE_OPENED",
        event_id=EventId(f"opened-{identity.origin_id[:32]}"),
        case_id=case_id,
        origin_id=origin.origin_id,
        sequence=EventSequence(1),
        occurred_at=value.now_utc,
        outcomes=outcomes,
    )
    events: tuple[CaseOpenedEvent, ...] | tuple[CaseOpenedEvent, CaseClosedEvent]
    if value.now_utc >= deadline:
        closed = CaseClosedEvent(
            event_type="CASE_CLOSED",
            event_id=EventId(f"closed-{identity.origin_id[:32]}"),
            case_id=case_id,
            origin_id=origin.origin_id,
            sequence=EventSequence(2),
            occurred_at=value.now_utc,
            close_code="origin_persisted_after_deadline",
        )
        events = (opened, closed)
    else:
        events = (opened,)
    return TelegramRecoveryEnvelope(
        schema_version="telegram_partial_recovery.v1",
        case_id=case_id,
        origin=origin,
        parts=parts,
        events=events,
        logical_revision=EventSequence(len(events)),
    )


def _origin_outcomes(
    original: OriginalSendContext,
    parts: tuple[RecoveryPartFact, ...],
    occurred_at: datetime,
) -> tuple[OriginPartOutcome, ...] | None:
    outcomes: list[OriginPartOutcome] = []
    for fact, evidence in zip(parts, original.outcomes, strict=True):
        reference = PartReference(part_id=fact.part_id, part_index=fact.part_index)
        attempt_id = AttemptId(f"origin-attempt-{evidence.part_index}")
        action = {
            OriginalPartCertainty.SENT: "sent",
            OriginalPartCertainty.RETRYABLE_DEFINITE_FAILURE: "retryable",
            OriginalPartCertainty.PROVEN_UNATTEMPTED: "unattempted",
            OriginalPartCertainty.TERMINAL_DEFINITE_FAILURE: None,
            OriginalPartCertainty.UNKNOWN: None,
        }[evidence.certainty]
        if action is None:
            return None
        if action == "sent":
            message_id = evidence.telegram_message_id
            if message_id is None:
                return None
            outcomes.append(
                OriginPartSent(
                    outcome_type="SENT",
                    part=reference,
                    attempt_id=attempt_id,
                    telegram_message_id=TelegramMessageId(message_id),
                )
            )
            continue
        if action == "retryable":
            delay = evidence.retry_after_seconds
            if delay is None:
                return None
            outcomes.append(
                OriginPartRetryableFailure(
                    outcome_type="RETRYABLE_DEFINITE_FAILURE",
                    part=reference,
                    attempt_id=attempt_id,
                    not_before=occurred_at + timedelta(seconds=delay),
                )
            )
            continue
        outcomes.append(
            OriginPartUnattempted(
                outcome_type="PROVEN_UNATTEMPTED",
                part=reference,
            )
        )
    return tuple(outcomes)


def _case_deadline(started_at: datetime) -> datetime:
    kst = ZoneInfo("Asia/Seoul")
    local_start = started_at.astimezone(kst)
    next_date = local_start.date() + timedelta(days=1)
    next_midnight = datetime.combine(next_date, time.min, tzinfo=kst).astimezone(UTC)
    return min(started_at + timedelta(minutes=30), next_midnight)
