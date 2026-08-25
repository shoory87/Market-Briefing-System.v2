from __future__ import annotations

import json
import traceback
import unittest
from dataclasses import replace

from google.api_core.exceptions import ServiceUnavailable
from pydantic import BaseModel

from market_briefing.telegram_recovery_audit_codec import (
    RecoveryAuditParseError,
    parse_audit_document,
    serialize_audit_document,
)
from market_briefing.telegram_recovery_audit_models import (
    AuditEventKind,
    AuditFailureCode,
    RecoveryAuditEventDocument,
    RecoveryAuditFailureDocument,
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
    RecoveryAuditStoreUnavailableError,
    audit_object_key,
)
from market_briefing.telegram_recovery_identities import LeaseId
from market_briefing.telegram_recovery_view import CaseState
from tests.telegram_recovery_audit_support import complete_audit
from tests.telegram_recovery_gcs_test_support import (
    FakeStorageClient,
    FakeStoredObject,
)
from tests.telegram_recovery_test_support import (
    PART_TWO_AUTHORITY,
    attempt_prepared,
    legal_recovery_events,
    recovery_envelope,
)

_SECRET_MARKERS = "BOT_TOKEN=secret-bot CHAT=secret-chat THREAD=secret-thread PAYLOAD=secret-copy HEADER=secret-header BODY=secret-body EXCEPTION=secret-exception IAP=secret-subject CONFIRMATION=secret-token"


class TelegramRecoveryAuditRedactionVerifierTests(unittest.TestCase):
    def test_public_documents_are_not_pydantic_validation_boundaries(self) -> None:
        # Given / When / Then
        self.assertFalse(issubclass(RecoveryAuditEventDocument, BaseModel))
        self.assertFalse(issubclass(RecoveryAuditFailureDocument, BaseModel))
        self.assertFalse(hasattr(RecoveryAuditEventDocument, "model_validate"))
        self.assertFalse(hasattr(RecoveryAuditFailureDocument, "model_validate_json"))

    def test_malicious_persisted_input_has_only_stable_redacted_error_surfaces(
        self,
    ) -> None:
        # Given
        payload = serialize_audit_document(
            complete_audit(legal_recovery_events())[:1][0]
        )
        marker = json.dumps(_SECRET_MARKERS).encode()
        malicious = payload[:-1] + b',"bot_token":' + marker + b"}"

        # When
        with self.assertRaises(RecoveryAuditParseError) as raised:
            _ = parse_audit_document(malicious)

        # Then
        error = raised.exception
        surfaces = (
            str(error),
            repr(error),
            json.dumps(error.args),
            "".join(traceback.format_exception(error)),
            repr(error.__cause__),
            repr(error.__context__),
        )
        self.assertTrue(all(_SECRET_MARKERS not in surface for surface in surfaces))
        self.assertIsNone(error.__cause__)
        self.assertIsNone(error.__context__)

    def test_gcs_corrupt_payload_never_exposes_provider_or_document_values(
        self,
    ) -> None:
        # Given
        document = complete_audit(legal_recovery_events())[:1][0]
        key = audit_object_key(document)
        client = FakeStorageClient()
        client.objects[key] = FakeStoredObject(_SECRET_MARKERS.encode(), "audit-7")
        store = GcsRecoveryAuditStore(client, "briefing-artifacts")

        # When
        with self.assertRaises(RecoveryAuditStoreUnavailableError) as raised:
            _ = store.read(document.case_id, document.audit_event_id)

        # Then
        error = raised.exception
        surfaces = (
            str(error),
            repr(error),
            repr(error.args),
            "".join(traceback.format_exception(error)),
            repr(error.__cause__),
            repr(error.__context__),
        )
        self.assertTrue(all(_SECRET_MARKERS not in surface for surface in surfaces))
        self.assertIsNone(error.__context__)

    def test_provider_outage_has_no_raw_exception_context(self) -> None:
        # Given
        document = complete_audit(legal_recovery_events())[:1][0]
        key = audit_object_key(document)
        client = FakeStorageClient()
        client.failure = ServiceUnavailable(_SECRET_MARKERS)
        client.failure_at = ("reload", key)

        # When
        with self.assertRaises(RecoveryAuditStoreUnavailableError) as raised:
            _ = GcsRecoveryAuditStore(client, "briefing-artifacts").read(
                document.case_id,
                document.audit_event_id,
            )

        # Then
        error = raised.exception
        self.assertNotIn(_SECRET_MARKERS, "".join(traceback.format_exception(error)))
        self.assertIsNone(error.__context__)

    def test_deterministic_ids_bind_event_call_and_failure_identity(self) -> None:
        # Given
        source = attempt_prepared(5, PART_TWO_AUTHORITY)

        # When
        first = build_event_audit_document(source)
        second = build_event_audit_document(source)
        call_first = build_call_started_audit_document(source)
        call_second = build_call_started_audit_document(source)
        failure_first = build_failure_audit_document(
            first, AuditFailureCode.APPEND_CONFLICT
        )
        failure_second = build_failure_audit_document(
            second, AuditFailureCode.APPEND_CONFLICT
        )

        # Then
        self.assertEqual(first.audit_event_id, second.audit_event_id)
        self.assertEqual(call_first.audit_event_id, call_second.audit_event_id)
        self.assertEqual(failure_first.failure_id, failure_second.failure_id)
        self.assertNotEqual(first.audit_event_id, call_first.audit_event_id)


class TelegramRecoveryAuditIntegrityVerifierTests(unittest.TestCase):
    def test_recovered_outcomes_require_exact_prepared_and_call_started_records(
        self,
    ) -> None:
        # Given
        events = legal_recovery_events()
        complete = complete_audit(events)
        missing_call = tuple(
            item
            for item in complete
            if not (
                item.audit_kind is AuditEventKind.CALL_STARTED
                and int(item.event_revision) == 5
            )
        )
        mismatched = tuple(
            replace(item, fence_id=LeaseId("lease-other"))
            if item.audit_kind is AuditEventKind.CALL_STARTED
            and int(item.event_revision) == 5
            else item
            for item in complete
        )

        for name, documents in (("missing", missing_call), ("mismatched", mismatched)):
            with self.subTest(case=name):
                # When
                projection = project_recovery_case(recovery_envelope(events), documents)

                # Then
                self.assertEqual(projection.integrity, AuditIntegrity.UNAVAILABLE)
                self.assertIsNone(projection.state)
                self.assertEqual(projection.message_ids, ())

    def test_target_check_started_without_exact_passed_record_poisons_projection(
        self,
    ) -> None:
        # Given
        events = legal_recovery_events()
        complete = list(complete_audit(events))
        approval_index = next(
            index
            for index, item in enumerate(complete)
            if item.audit_kind is AuditEventKind.APPROVAL
        )
        approval = complete[approval_index]
        started = build_stage_audit_document(
            approval, AuditEventKind.TARGET_CHECK_STARTED
        )
        passed = build_stage_audit_document(
            approval, AuditEventKind.TARGET_CHECK_PASSED
        )
        complete.insert(approval_index + 1, started)

        # When
        poisoned = project_recovery_case(recovery_envelope(events), tuple(complete))
        complete.insert(approval_index + 2, passed)
        verified = project_recovery_case(recovery_envelope(events), tuple(complete))

        # Then
        self.assertEqual(poisoned.integrity, AuditIntegrity.UNAVAILABLE)
        self.assertEqual(verified.integrity, AuditIntegrity.VERIFIED)
        self.assertEqual(verified.state, CaseState.RECOVERED)

    def test_failure_remnant_requires_explicit_repair_proof(self) -> None:
        # Given
        events = legal_recovery_events()
        complete = complete_audit(events)
        source = complete[-1]
        failure = build_failure_audit_document(source, AuditFailureCode.STORE_OUTAGE)
        repair = build_stage_audit_document(source, AuditEventKind.REPAIR)

        # When
        unavailable = project_recovery_case(
            recovery_envelope(events), complete, (failure,)
        )
        repaired = project_recovery_case(
            recovery_envelope(events),
            (*complete, repair),
            (failure,),
        )

        # Then
        self.assertEqual(unavailable.integrity, AuditIntegrity.UNAVAILABLE)
        self.assertEqual(unavailable.message_ids, ())
        self.assertEqual(repaired.integrity, AuditIntegrity.VERIFIED)
        self.assertEqual(repaired.state, CaseState.RECOVERED)

    def test_repair_without_matching_failure_is_integrity_unavailable(self) -> None:
        # Given
        events = legal_recovery_events()
        complete = complete_audit(events)
        remnant = build_stage_audit_document(complete[-1], AuditEventKind.REPAIR)

        # When
        projection = project_recovery_case(
            recovery_envelope(events), (*complete, remnant)
        )

        # Then
        self.assertEqual(projection.integrity, AuditIntegrity.UNAVAILABLE)
        self.assertEqual(projection.message_ids, ())
