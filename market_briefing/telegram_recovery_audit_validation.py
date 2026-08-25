from __future__ import annotations

from .telegram_recovery_audit_models import (
    AuditEventKind,
    AuditFailureCode,
    RecoveryAuditEventDocument,
    RecoveryAuditFailureDocument,
    audit_document_identity,
    build_call_started_stage,
    build_event_audit_document,
    build_failure_audit_document,
    build_stage_audit_document,
)
from .telegram_recovery_audit_rules import (
    attempt_binding_matches,
    audit_header_matches,
    is_call_started_kind,
    is_canonical_kind,
    is_outcome_kind,
    is_prepared_kind,
    supplemental_allowed,
)
from .telegram_recovery_envelope import TelegramRecoveryEnvelope
from .telegram_recovery_identities import AttemptId, EventId


def verify_recovery_audit(
    envelope: TelegramRecoveryEnvelope,
    documents: tuple[RecoveryAuditEventDocument, ...],
    failures: tuple[RecoveryAuditFailureDocument, ...],
) -> AuditFailureCode | None:
    if len(documents) < len(envelope.events):
        return AuditFailureCode.RECORD_MISSING
    previous_revision = 0
    canonical_ids: set[EventId] = set()
    audit_ids: set[str] = set()
    canonical_by_source: dict[EventId, RecoveryAuditEventDocument] = {}
    stage_keys: set[tuple[EventId, AuditEventKind]] = set()
    prepared_by_attempt: dict[AttemptId, RecoveryAuditEventDocument] = {}
    calls_by_attempt: dict[AttemptId, RecoveryAuditEventDocument] = {}
    outcomes: list[RecoveryAuditEventDocument] = []
    target_starts: set[EventId] = set()
    target_passes: set[EventId] = set()
    failure_stages: set[EventId] = set()
    repairs: set[EventId] = set()
    stage_sets = {
        AuditEventKind.TARGET_CHECK_STARTED: target_starts,
        AuditEventKind.TARGET_CHECK_PASSED: target_passes,
        AuditEventKind.FAILURE: failure_stages,
        AuditEventKind.REPAIR: repairs,
    }
    for document in documents:
        revision = int(document.event_revision)
        if revision < previous_revision or not 1 <= revision <= len(envelope.events):
            return AuditFailureCode.RECORD_CORRUPT
        previous_revision = revision
        source = envelope.events[revision - 1]
        if not audit_header_matches(envelope, source, document):
            return AuditFailureCode.RECORD_CORRUPT
        if document.audit_event_id in audit_ids:
            return AuditFailureCode.RECORD_CORRUPT
        audit_ids.add(document.audit_event_id)
        kind = document.audit_kind
        if is_call_started_kind(kind):
            canonical = canonical_by_source.get(source.event_id)
            if (
                canonical is None
                or not is_prepared_kind(canonical.audit_kind)
                or document != build_call_started_stage(canonical)
            ):
                return AuditFailureCode.RECORD_CORRUPT
            attempt_id = document.attempt_id
            if attempt_id is None or attempt_id in calls_by_attempt:
                return AuditFailureCode.RECORD_CORRUPT
            calls_by_attempt[attempt_id] = document
        elif is_canonical_kind(kind):
            expected = build_event_audit_document(source)
            if document != expected or source.event_id in canonical_ids:
                return AuditFailureCode.RECORD_CORRUPT
            canonical_ids.add(source.event_id)
            canonical_by_source[source.event_id] = document
            if is_prepared_kind(kind):
                attempt_id = document.attempt_id
                if attempt_id is None or attempt_id in prepared_by_attempt:
                    return AuditFailureCode.RECORD_CORRUPT
                prepared_by_attempt[attempt_id] = document
            elif is_outcome_kind(kind):
                outcomes.append(document)
        else:
            stage_key = (source.event_id, kind)
            canonical = canonical_by_source.get(source.event_id)
            if (
                canonical is None
                or stage_key in stage_keys
                or not supplemental_allowed(canonical, kind)
                or document != build_stage_audit_document(canonical, kind)
            ):
                return AuditFailureCode.RECORD_CORRUPT
            stage_keys.add(stage_key)
            stage_set = stage_sets.get(kind)
            if stage_set is not None:
                stage_set.add(source.event_id)
        if audit_document_identity(document) != document.audit_event_id:
            return AuditFailureCode.RECORD_CORRUPT
    if len(canonical_ids) != len(envelope.events):
        return AuditFailureCode.RECORD_MISSING
    if target_starts != target_passes:
        return AuditFailureCode.RECORD_CORRUPT
    for outcome in outcomes:
        attempt_id = outcome.attempt_id
        if attempt_id is None:
            return AuditFailureCode.RECORD_CORRUPT
        prepared = prepared_by_attempt.get(attempt_id)
        call_started = calls_by_attempt.get(attempt_id)
        if (
            prepared is None
            or call_started is None
            or not attempt_binding_matches(prepared, outcome)
            or not attempt_binding_matches(prepared, call_started)
        ):
            return AuditFailureCode.RECORD_CORRUPT
    failure_ids: set[str] = set()
    failure_sources = set(failure_stages)
    for failure in failures:
        source = canonical_by_source.get(failure.source_event_id)
        if source is None or failure.failure_id in failure_ids:
            return AuditFailureCode.RECORD_CORRUPT
        expected_failure = build_failure_audit_document(source, failure.failure_code)
        if failure != expected_failure:
            return AuditFailureCode.RECORD_CORRUPT
        failure_ids.add(failure.failure_id)
        failure_sources.add(failure.source_event_id)
        if failure.source_event_id not in repairs:
            return failure.failure_code
    if repairs != failure_sources:
        return AuditFailureCode.RECORD_CORRUPT
    return None
