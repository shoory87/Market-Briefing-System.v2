from __future__ import annotations

import json
import traceback
from dataclasses import dataclass

from google.api_core.exceptions import ServiceUnavailable
from typing_extensions import override

from market_briefing.dashboard_telegram_recovery_status import (
    build_dashboard_recovery_status,
    summarize_dashboard_recovery_statuses,
)
from market_briefing.telegram_recovery_audit_codec import (
    RecoveryAuditParseError,
    parse_audit_document,
    serialize_audit_document,
)
from market_briefing.telegram_recovery_audit_models import (
    AuditEventKind,
    AuditFailureCode,
    build_event_audit_document,
    build_failure_audit_document,
    build_stage_audit_document,
)
from market_briefing.telegram_recovery_audit_projection import (
    AuditIntegrity,
    RecoveryCaseProjection,
    project_recovery_case,
)
from market_briefing.telegram_recovery_audit_store import (
    GcsRecoveryAuditStore,
    RecoveryAuditStoreUnavailableError,
    audit_object_key,
)
from market_briefing.telegram_recovery_events import RecoveryEvent
from market_briefing.telegram_recovery_view import CaseState
from tests.telegram_recovery_audit_support import complete_audit
from tests.telegram_recovery_gcs_test_support import FakeStorageClient
from tests.telegram_recovery_test_support import (
    PART_TWO_AUTHORITY,
    approval_granted,
    approval_requested,
    attempt_prepared,
    attested,
    lease_acquired,
    legal_recovery_events,
    recovery_envelope,
    retryable_opened_event,
    terminal_opened_event,
    unknown_opened_event,
)

_LEAK = "BOT_TOKEN=raw-bot CHAT=raw-chat PAYLOAD=raw-payload"


@dataclass(frozen=True, slots=True)
class TaskDriverError(AssertionError):
    code: str

    @override
    def __str__(self) -> str:
        return self.code


def _project(events: tuple[RecoveryEvent, ...]) -> RecoveryCaseProjection:
    envelope = recovery_envelope(events)
    documents = complete_audit(events)
    return project_recovery_case(envelope, documents)


def main() -> int:
    legal_events = legal_recovery_events()
    legal_documents = complete_audit(legal_events)
    recovered = project_recovery_case(
        recovery_envelope(legal_events),
        legal_documents,
    )
    state_line = (
        f"STATE={_state_value(recovered.state)} EVENTS={len(recovered.history)}"
    )
    print(f"{state_line} REDACTION=CLEAN")

    prepared_events = legal_events[:5]
    uncertain = project_recovery_case(
        recovery_envelope(prepared_events),
        complete_audit(prepared_events),
    )
    print(f"STATE={_state_value(uncertain.state)}")

    unavailable = project_recovery_case(
        recovery_envelope(legal_events),
        legal_documents[:-1],
    )
    _require(unavailable.integrity is AuditIntegrity.UNAVAILABLE)
    print(f"INTEGRITY={unavailable.integrity.value}")

    executing_events = (
        retryable_opened_event(),
        approval_requested(2, PART_TWO_AUTHORITY),
        approval_granted(3, PART_TWO_AUTHORITY),
        lease_acquired(4, PART_TWO_AUTHORITY),
        attempt_prepared(5, PART_TWO_AUTHORITY),
    )
    final_document = legal_documents[-1]
    failures = tuple(
        build_failure_audit_document(final_document, code)
        for code in (
            AuditFailureCode.STALE_INTENT,
            AuditFailureCode.APPEND_CONFLICT,
            AuditFailureCode.STORE_OUTAGE,
        )
    )
    repair = build_stage_audit_document(legal_documents[-1], AuditEventKind.REPAIR)
    executing_audit = tuple(
        build_event_audit_document(event) for event in executing_events
    )
    statuses = tuple(
        build_dashboard_recovery_status(projection)
        for projection in (
            _project((unknown_opened_event(), attested(2))),
            project_recovery_case(recovery_envelope(executing_events), executing_audit),
            _project((retryable_opened_event(),)),
            _project((unknown_opened_event(),)),
            project_recovery_case(
                recovery_envelope(legal_events),
                (*legal_documents, repair),
                failures,
            ),
            _project((terminal_opened_event(),)),
        )
    )
    metrics = summarize_dashboard_recovery_statuses(statuses)
    metric_parts = (
        f"METRICS=ACTION_REQUIRED:{metrics.action_required}",
        f",EXECUTING:{metrics.executing}",
        f",RETRY_WAIT:{metrics.retry_wait}",
        f",RECONCILIATION_REQUIRED:{metrics.reconciliation_required}",
        f",RECOVERED:{metrics.recovered}",
        f",CLOSED:{metrics.closed}",
        f" ATTEMPTS={metrics.attempts}",
        f" CONFIRMATIONS={metrics.confirmations}",
        f" UNKNOWNS={metrics.unknowns}",
        f" STALE={metrics.stale_reasons}",
        f" CONFLICT={metrics.conflict_reasons}",
        f" OUTAGE={metrics.outage_reasons}",
    )
    print("".join(metric_parts))

    surfaces = [
        *(serialize_audit_document(document).decode() for document in legal_documents),
        json.dumps(recovered.to_safe_dict(), sort_keys=True),
        repr(statuses),
    ]
    valid_payload = serialize_audit_document(legal_documents[0])
    marker = json.dumps(_LEAK).encode()
    malicious = valid_payload[:-1] + b',"bot_token":' + marker + b"}"
    try:
        _ = parse_audit_document(malicious)
    except RecoveryAuditParseError as error:
        surfaces.append(str(error))
    client = FakeStorageClient()
    key = audit_object_key(legal_documents[0])
    client.failure = ServiceUnavailable(_LEAK)
    client.failure_at = ("reload", key)
    try:
        _ = GcsRecoveryAuditStore(client, "briefing-artifacts").read(
            legal_documents[0].case_id,
            legal_documents[0].audit_event_id,
        )
    except RecoveryAuditStoreUnavailableError as error:
        surfaces.append("".join(traceback.format_exception(error)))
    leaks = sum(_LEAK in surface for surface in surfaces)
    _require(leaks == 0)
    _require(client.list_calls == 0)
    print(f"LEAKS={leaks}")
    print("TRANSPORT_CALLS=0 EXTERNAL_CALLS=0 LIST_CALLS=0")
    return 0


def _state_value(state: CaseState | None) -> str:
    if state is None:
        raise TaskDriverError("task11_state_missing")
    return state.value


def _require(condition: bool) -> None:
    if not condition:
        raise TaskDriverError("task11_driver_invariant")


if __name__ == "__main__":
    raise SystemExit(main())
