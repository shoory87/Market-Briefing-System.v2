from __future__ import annotations

from market_briefing.telegram_recovery_audit_models import (
    RecoveryAuditEventDocument,
    build_call_started_stage,
    build_event_audit_document,
)
from market_briefing.telegram_recovery_audit_rules import is_prepared_kind
from market_briefing.telegram_recovery_events import RecoveryEvent


def complete_audit(
    events: tuple[RecoveryEvent, ...],
) -> tuple[RecoveryAuditEventDocument, ...]:
    documents: list[RecoveryAuditEventDocument] = []
    for event in events:
        canonical = build_event_audit_document(event)
        documents.append(canonical)
        if is_prepared_kind(canonical.audit_kind):
            documents.append(build_call_started_stage(canonical))
    return tuple(documents)
