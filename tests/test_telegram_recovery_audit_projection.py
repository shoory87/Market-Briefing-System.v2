from __future__ import annotations

import json
import traceback
import unittest
from dataclasses import replace

from google.api_core.exceptions import ServiceUnavailable

from market_briefing.telegram_recovery_audit_codec import (
    RecoveryAuditParseError,
    parse_audit_document,
    serialize_audit_document,
)
from market_briefing.telegram_recovery_audit_models import (
    AuditEventKind,
    AuditFailureCode,
    RecoveryAuditEventDocument,
    build_call_started_audit_document,
    build_event_audit_document,
    build_failure_audit_document,
    build_stage_audit_document,
)
from market_briefing.telegram_recovery_audit_projection import (
    AuditIntegrity,
    project_recovery_case,
)
from market_briefing.telegram_recovery_audit_store import (
    GcsRecoveryAuditStore,
    RecoveryAuditPersistenceStatus,
    RecoveryAuditStoreConflictError,
    RecoveryAuditStoreUnavailableError,
    audit_object_key,
    failure_object_key,
    persist_recovery_audit,
)
from market_briefing.telegram_recovery_audit_summary import AttemptCertainty
from market_briefing.telegram_recovery_identities import (
    ActorRefDigest,
    AttemptId,
    CaseId,
    EventSequence,
    LeaseId,
)
from market_briefing.telegram_recovery_view import CaseState
from tests.telegram_recovery_audit_support import complete_audit
from tests.telegram_recovery_gcs_test_support import FakeStorageClient
from tests.telegram_recovery_test_support import (
    LEASE_EXPIRES,
    PART_TWO_AUTHORITY,
    attempt_prepared,
    attested,
    case_closed,
    legal_recovery_events,
    part_retryable,
    recovery_envelope,
)

_LEAK_MARKER = "BOT_TOKEN=raw-secret CHAT=raw-chat PAYLOAD=raw-copy"


def _documents(count: int | None = None) -> tuple[RecoveryAuditEventDocument, ...]:
    events = legal_recovery_events()
    selected = events if count is None else events[:count]
    return complete_audit(selected)


class TelegramRecoveryAuditProjectionTests(unittest.TestCase):
    def test_recovered_case_projects_ordered_redacted_history_when_audit_is_exact(
        self,
    ) -> None:
        # Given
        envelope = recovery_envelope(legal_recovery_events())
        documents = _documents()

        # When
        projection = project_recovery_case(envelope, documents)
        serialized = json.dumps(projection.to_safe_dict(), sort_keys=True)

        # Then
        self.assertEqual(projection.integrity, AuditIntegrity.VERIFIED)
        self.assertEqual(projection.state, CaseState.RECOVERED)
        self.assertEqual(projection.attempt_certainty, AttemptCertainty.SENT)
        self.assertEqual(len(projection.history), len(documents))
        self.assertEqual(projection.attempt_count, 2)
        self.assertEqual(projection.confirmation_count, 2)
        self.assertEqual(projection.message_ids, (101, 202, 203))
        self.assertNotIn(_LEAK_MARKER, serialized)

    def test_started_call_without_outcome_is_reconciliation_required_when_bound_exactly(
        self,
    ) -> None:
        # Given
        events = legal_recovery_events()[:5]
        envelope = recovery_envelope(events)
        documents = _documents(5)

        # When
        projection = project_recovery_case(envelope, documents)

        # Then
        self.assertEqual(projection.integrity, AuditIntegrity.VERIFIED)
        self.assertEqual(projection.state, CaseState.RECONCILIATION_REQUIRED)
        self.assertEqual(projection.attempt_certainty, AttemptCertainty.UNKNOWN)
        self.assertTrue(projection.api_call_performed)

    def test_projection_fails_closed_when_audit_set_is_not_an_exact_ordered_mirror(
        self,
    ) -> None:
        # Given
        envelope = recovery_envelope(legal_recovery_events())
        exact = _documents()
        corruptions = {
            "missing": exact[:-1],
            "extra": (*exact, exact[-1]),
            "duplicate": (*exact[:2], exact[1], *exact[2:]),
            "out_of_order": (exact[1], exact[0], *exact[2:]),
            "case": (replace(exact[0], case_id=CaseId("case-other")), *exact[1:]),
            "revision": (
                replace(exact[0], event_revision=EventSequence(2)),
                *exact[1:],
            ),
            "actor": (
                *exact[:1],
                replace(exact[1], actor_ref_digest=ActorRefDigest("b" * 64)),
                *exact[2:],
            ),
            "attempt": (
                *exact[:4],
                replace(exact[4], attempt_id=AttemptId("attempt-other")),
                *exact[5:],
            ),
            "fence": (
                *exact[:4],
                replace(exact[4], fence_id=LeaseId("lease-other")),
                *exact[5:],
            ),
        }

        for name, documents in corruptions.items():
            with self.subTest(corruption=name):
                # When
                projection = project_recovery_case(envelope, documents)

                # Then
                self.assertEqual(projection.integrity, AuditIntegrity.UNAVAILABLE)
                self.assertIsNone(projection.state)
                self.assertEqual(projection.message_ids, ())

    def test_all_redacted_stage_kinds_are_create_only_projection_records(self) -> None:
        # Given
        events = (
            *legal_recovery_events()[:5],
            part_retryable(6, PART_TWO_AUTHORITY, LEASE_EXPIRES),
        )
        documents: list[RecoveryAuditEventDocument] = []
        for event in events:
            canonical = build_event_audit_document(event)
            documents.append(canonical)
            additions = {
                2: (
                    AuditEventKind.PREVIEW,
                    AuditEventKind.INTENT,
                    AuditEventKind.STALE,
                ),
                3: (
                    AuditEventKind.ACTOR_DECISION,
                    AuditEventKind.TARGET_CHECK_STARTED,
                    AuditEventKind.TARGET_CHECK_PASSED,
                ),
                4: (AuditEventKind.FENCE,),
                6: (
                    AuditEventKind.RETRY_GATE,
                    AuditEventKind.FAILURE,
                    AuditEventKind.REPAIR,
                ),
            }.get(int(event.sequence), ())
            documents.extend(
                build_stage_audit_document(canonical, kind) for kind in additions
            )
            if int(event.sequence) == 5:
                documents.append(
                    build_call_started_audit_document(
                        attempt_prepared(5, PART_TWO_AUTHORITY)
                    )
                )

        # When
        projection = project_recovery_case(
            envelope=recovery_envelope(events), audit_events=tuple(documents)
        )
        represented = {item.audit_kind for item in documents}
        represented.add(build_event_audit_document(attested(2)).audit_kind)
        represented.add(build_event_audit_document(case_closed(2)).audit_kind)

        # Then
        self.assertEqual(projection.integrity, AuditIntegrity.VERIFIED)
        self.assertEqual(represented, set(AuditEventKind))

    def test_gcs_store_uses_only_exact_create_and_point_read_paths(self) -> None:
        # Given
        document = _documents(1)[0]
        failure = build_failure_audit_document(document, AuditFailureCode.STORE_OUTAGE)
        client = FakeStorageClient()
        client.queue(audit_object_key(document), "audit-generation-1")
        client.queue(failure_object_key(failure), "failure-generation-1")
        store = GcsRecoveryAuditStore(client, "briefing-artifacts")

        # When
        store.create(document)
        restarted = GcsRecoveryAuditStore(client, "briefing-artifacts")
        observed = restarted.read(document.case_id, document.audit_event_id)
        store.create_failure(failure)

        # Then
        self.assertEqual(observed, document)
        self.assertIn(("upload", audit_object_key(document), 0), client.calls)
        self.assertIn(
            ("download", audit_object_key(document), "audit-generation-1"), client.calls
        )
        self.assertIn(("upload", failure_object_key(failure), 0), client.calls)
        self.assertEqual(client.list_calls, 0)
        self.assertFalse(hasattr(store, "delete"))
        self.assertFalse(hasattr(store, "list"))

    def test_sent_audit_outage_creates_one_redacted_recovery_record_without_resend(
        self,
    ) -> None:
        # Given
        document = _documents(6)[-1]
        failure = build_failure_audit_document(document, AuditFailureCode.STORE_OUTAGE)
        client = FakeStorageClient()
        client.queue(audit_object_key(document), "audit-generation-1")
        client.queue(failure_object_key(failure), "failure-generation-1")
        client.failure = ServiceUnavailable(_LEAK_MARKER)
        client.failure_at = ("upload", audit_object_key(document))
        store = GcsRecoveryAuditStore(client, "briefing-artifacts")

        # When
        failed = persist_recovery_audit(store, document)
        repaired = persist_recovery_audit(store, document)
        replayed = persist_recovery_audit(store, document)

        # Then
        self.assertEqual(failed, RecoveryAuditPersistenceStatus.FAILURE_RECORDED)
        self.assertEqual(repaired, RecoveryAuditPersistenceStatus.RECORDED)
        self.assertEqual(replayed, RecoveryAuditPersistenceStatus.ALREADY_RECORDED)
        self.assertIn(failure_object_key(failure), client.objects)
        self.assertEqual(client.list_calls, 0)

    def test_gcs_conflict_and_outage_errors_redact_provider_details(self) -> None:
        # Given
        document = _documents(1)[0]
        client = FakeStorageClient()
        key = audit_object_key(document)
        client.queue(key, "audit-generation-1")
        store = GcsRecoveryAuditStore(client, "briefing-artifacts")
        store.create(document)

        # When / Then
        with self.assertRaises(RecoveryAuditStoreConflictError):
            store.create(document)
        client.failure = ServiceUnavailable(_LEAK_MARKER)
        client.failure_at = ("reload", key)
        try:
            _ = store.read(document.case_id, document.audit_event_id)
        except RecoveryAuditStoreUnavailableError as error:
            rendered = "".join(traceback.format_exception(error))
            self.assertNotIn(_LEAK_MARKER, rendered)
            self.assertNotIn(_LEAK_MARKER, repr(error))
            self.assertIsNone(error.__cause__)
        else:
            self.fail("expected safe outage")
        self.assertEqual(client.list_calls, 0)

    def test_boundary_validation_does_not_echo_raw_secret_markers(self) -> None:
        # Given
        payload = serialize_audit_document(_documents(1)[0])
        marker = json.dumps(_LEAK_MARKER).encode()
        malicious = payload[:-1] + b',"bot_token":' + marker + b"}"

        # When / Then
        with self.assertRaises(RecoveryAuditParseError) as raised:
            _ = parse_audit_document(malicious)
        self.assertNotIn(_LEAK_MARKER, str(raised.exception))
        self.assertIsNone(raised.exception.__context__)


if __name__ == "__main__":
    _ = unittest.main()
