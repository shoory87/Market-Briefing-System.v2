from __future__ import annotations

# noqa: SIZE_OK - This module keeps release audit durability and concurrency coverage together.

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
import json
from threading import Barrier, Lock
from typing import assert_never
import unittest
from uuid import UUID

from google.api_core.exceptions import GoogleAPIError

from market_briefing.dashboard_channel_release_audit import DashboardChannelReleaseAuditEvent
from market_briefing.dashboard_channel_release_audit import DashboardChannelReleaseAuditError
from market_briefing.dashboard_gcs_audit import GcsDashboardAuditStore
from market_briefing.dashboard_channel_release_confirmation import (
    ChannelReleaseConfirmationStore,
    ChannelReleaseTransitionDependencies,
    ChannelReleaseTransitionService,
)
from market_briefing.dashboard_channel_releases import (
    ChannelRelease,
    ChannelReleaseState,
    ChannelReleaseTransition,
    DashboardChannelReleaseError,
    DashboardChannelReleaseRepository,
    GcsChannelReleaseStore, StoredChannelReleaseObject,
    channel_release_object_key, deterministic_channel_release_id,
)
from market_briefing.dashboard_publications import DashboardPublicationIdentity
from tests.test_dashboard_channel_release_confirmation import (
    ACTOR, NOW,
    FakeAuditStore,
    FakePublicationReader,
    FakeReleaseStore,
    TransitionHarness,
    _intent,
)
from tests.test_dashboard_channel_releases import _record, _weekly_publication


class FakeBlob:
    def __init__(self) -> None:
        self.name = ""
        self.uploads: list[tuple[str, str, int]] = []

    def download_as_text(self) -> str:
        return "{}"

    def upload_from_string(
        self,
        data: str,
        *,
        content_type: str,
        if_generation_match: int,
    ) -> None:
        self.uploads.append((data, content_type, if_generation_match))


class UnavailableAuditBlob(FakeBlob):
    def __init__(self) -> None:
        super().__init__()
        self.attempt_count = 0

    def upload_from_string(
        self,
        data: str,
        *,
        content_type: str,
        if_generation_match: int,
    ) -> None:
        del data, content_type, if_generation_match
        self.attempt_count += 1
        raise GoogleAPIError("audit bucket unavailable")


class FakeBucket:
    def __init__(self, blob: FakeBlob) -> None:
        self._blob = blob
        self.keys: list[str] = []

    def blob(self, key: str) -> FakeBlob:
        self.keys.append(key)
        return self._blob

    def list_blobs(self, *, prefix: str) -> tuple[FakeBlob, ...]:
        del prefix
        return (self._blob,)


class FakeClient:
    def __init__(self, bucket: FakeBucket) -> None:
        self._bucket = bucket

    def bucket(self, bucket_name: str) -> FakeBucket:
        del bucket_name
        return self._bucket


class ConcurrentReleaseStore(FakeReleaseStore):
    def __init__(self, log: list[str]) -> None:
        super().__init__(log)
        self._reads = Barrier(2)
        self._creates = Lock()

    def list_objects(self, prefix: str) -> tuple[StoredChannelReleaseObject, ...]:
        self._log.append("list")
        stored_objects = tuple(
            StoredChannelReleaseObject(key, payload) for key, payload in self.objects.items()
            if key.startswith(prefix)
        )
        self._reads.wait()
        return stored_objects

    def create_text(self, key: str, data: str) -> None:
        with self._creates:
            super().create_text(key, data)


class DashboardChannelReleaseAuditTests(unittest.TestCase):
    def test_equal_timestamp_chain_survives_parseable_fork(self) -> None:
        log: list[str] = []
        store = FakeReleaseStore(log)
        audit = FakeAuditStore(log)
        tokens = iter(("token-1", "token-2", "token-3", "token-4"))
        service = ChannelReleaseTransitionService(
            ChannelReleaseTransitionDependencies(
                publication_reader=FakePublicationReader(log),
                release_store=store,
                confirmation_store=ChannelReleaseConfirmationStore(
                    token_factory=lambda: next(tokens)
                ),
                audit_store=audit,
            )
        )

        def transition(
            kind: ChannelReleaseTransition,
            predecessor: UUID | None,
            request_id: str,
        ) -> ChannelRelease:
            token = service.issue(_intent(kind, predecessor, request_id), now=NOW)
            match kind:
                case "REQUEST_REVIEW":
                    return service.request_review(token, expected_identity=_weekly_publication().identity, actor=ACTOR, now=NOW)
                case "APPROVE":
                    return service.approve(token, expected_identity=_weekly_publication().identity, actor=ACTOR, now=NOW)
                case "RESET":
                    return service.reset(token, expected_identity=_weekly_publication().identity, actor=ACTOR, now=NOW)
                case unreachable:
                    assert_never(unreachable)

        needs = transition("REQUEST_REVIEW", None, "same-time-1")
        approved = transition("APPROVE", needs.release_id, "same-time-2")
        reset = transition("RESET", approved.release_id, "same-time-3")
        next_review = transition("REQUEST_REVIEW", reset.release_id, "same-time-4")
        fork_id = UUID("00000000-0000-0000-0000-000000000001")
        store.objects[channel_release_object_key(_weekly_publication().identity, fork_id)] = json.dumps(
            _record(
                _weekly_publication(),
                release_id=str(fork_id),
                state="APPROVED",
                requested_at_kst=NOW.isoformat(),
                predecessor_release_id=str(needs.release_id),
            )
        )

        snapshot = DashboardChannelReleaseRepository(store).load_latest(
            _weekly_publication()
        )

        self.assertLess(next_review.release_id, reset.release_id)
        self.assertEqual(snapshot.current.release_id, next_review.release_id)
        self.assertIs(snapshot.current.state, ChannelReleaseState.NEEDS_REVIEW)
        self.assertEqual(len(snapshot.records), 4)
        self.assertEqual(tuple(issue.code for issue in snapshot.issues), ("invalid_release_record",))
        self.assertEqual(len(audit.events), 4)

    def test_release_list_failure_blocks_request_before_create(self) -> None:
        harness = TransitionHarness("list-fail-token")
        harness.release_store.fail_list = True
        token = harness.service.issue(_intent("REQUEST_REVIEW"), now=NOW)

        with self.assertRaisesRegex(
            DashboardChannelReleaseError,
            "release_state_read_failed",
        ):
            harness.service.request_review(token, expected_identity=_weekly_publication().identity, actor=ACTOR, now=NOW)

        self.assertEqual(harness.log, ["load", "list"])
        self.assertEqual(harness.release_store.objects, {})
        self.assertEqual(harness.audit_store.events, [])

    def test_changed_package_checksum_fails_after_fresh_reload(self) -> None:
        harness = TransitionHarness("stale-package-token")
        publication = _weekly_publication()
        token = harness.service.issue(_intent("REQUEST_REVIEW"), now=NOW)
        harness.publication_reader.replace(
            publication.model_copy(update={"package_checksum": "f" * 64})
        )

        with self.assertRaisesRegex(
            DashboardChannelReleaseError,
            "stale_release_package",
        ):
            harness.service.request_review(token, expected_identity=_weekly_publication().identity, actor=ACTOR, now=NOW)

        self.assertEqual(harness.log, ["load"])
        self.assertEqual(harness.release_store.objects, {})

    def test_competing_approvals_create_one_release_and_one_audit(self) -> None:
        log: list[str] = []
        store = ConcurrentReleaseStore(log)
        audit = FakeAuditStore(log)
        publication = _weekly_publication()
        requested_id = deterministic_channel_release_id(
            publication.identity,
            None,
            "REQUEST_REVIEW",
        )
        store.objects[channel_release_object_key(publication.identity, requested_id)] = json.dumps(
            _record(publication, release_id=str(requested_id))
        )

        def service(token: str) -> tuple[ChannelReleaseTransitionService, str]:
            transition_service = ChannelReleaseTransitionService(
                ChannelReleaseTransitionDependencies(
                    publication_reader=FakePublicationReader(log),
                    release_store=store,
                    confirmation_store=ChannelReleaseConfirmationStore(
                        token_factory=lambda: token
                    ),
                    audit_store=audit,
                )
            )
            confirmation = transition_service.issue(
                _intent("APPROVE", requested_id, f"request-{token}"), now=NOW
            )
            return transition_service, confirmation

        first = service("token-a")
        second = service("token-b")

        def approve(item: tuple[ChannelReleaseTransitionService, str]) -> str:
            transition_service, token = item
            try:
                return transition_service.approve(token, expected_identity=_weekly_publication().identity, actor=ACTOR, now=NOW).state
            except DashboardChannelReleaseError as exc:
                return exc.code

        with ThreadPoolExecutor(max_workers=2) as executor:
            outcomes = tuple(executor.map(approve, (first, second)))

        self.assertCountEqual(outcomes, ("APPROVED", "stale_release_conflict"))
        self.assertEqual(len(store.objects), 2)
        self.assertEqual(len(audit.events), 1)

    def test_release_store_create_uses_generation_match_zero(self) -> None:
        blob = FakeBlob()
        bucket = FakeBucket(blob)
        key = (
            "channel_releases/2026-08-22/weekly_strategy_report/"
            f"market-briefing-weekly-strategy-report-abc12/{'c' * 64}/"
            "00000000-0000-0000-0000-000000000001.json"
        )

        GcsChannelReleaseStore(
            FakeClient(bucket),
            "dashboard-audit-bucket",
        ).create_text(key, "{}")

        self.assertEqual(bucket.keys, [key])
        self.assertEqual(blob.uploads, [("{}", "application/json", 0)])

    def test_release_event_uses_create_only_redacted_key(self) -> None:
        blob = FakeBlob()
        bucket = FakeBucket(blob)
        event = DashboardChannelReleaseAuditEvent(
            request_id="release-request-1",
            created_at=datetime(2026, 8, 22, 1, 0, tzinfo=UTC),
            actor_id="iap-subject-123",
            actor_email="operator@example.com",
            release_id=UUID("00000000-0000-0000-0000-000000000001"),
            identity=DashboardPublicationIdentity(
                date_kst=datetime(2026, 8, 22, tzinfo=UTC).date(),
                briefing_type="weekly_strategy_report",
                namespace="market-briefing-weekly-strategy-report-abc12",
                content_hash="c" * 64,
            ),
            channels=("html_pdf",),
            transition="REQUEST_REVIEW",
            package_checksum="1" * 64,
            status="accepted",
        )

        GcsDashboardAuditStore(
            FakeClient(bucket),
            "dashboard-audit-bucket",
        ).append(event)

        self.assertEqual(
            bucket.keys,
            [
                "dashboard_audit/2026-08-22/release-request-1/"
                "channel-release-REQUEST_REVIEW.json"
            ],
        )
        payload, content_type, generation = blob.uploads[0]
        self.assertEqual(content_type, "application/json")
        self.assertEqual(generation, 0)
        self.assertEqual(json.loads(payload)["status"], "accepted")
        self.assertNotIn("token", payload.lower())
        self.assertNotIn("operator@example.com", bucket.keys[0])

    def test_failed_release_event_uses_distinct_create_only_redacted_key(self) -> None:
        blob = FakeBlob()
        bucket = FakeBucket(blob)
        event = DashboardChannelReleaseAuditEvent(
            request_id="release-request-1",
            created_at=datetime(2026, 8, 22, 1, 0, tzinfo=UTC),
            actor_id="iap-subject-123",
            actor_email="operator@example.com",
            release_id=UUID("00000000-0000-0000-0000-000000000001"),
            identity=DashboardPublicationIdentity(
                date_kst=datetime(2026, 8, 22, tzinfo=UTC).date(),
                briefing_type="weekly_strategy_report",
                namespace="market-briefing-weekly-strategy-report-abc12",
                content_hash="c" * 64,
            ),
            channels=("html_pdf",),
            transition="REQUEST_REVIEW",
            package_checksum="1" * 64,
            status="failed",
        )

        GcsDashboardAuditStore(
            FakeClient(bucket),
            "dashboard-audit-bucket",
        ).append_failed(event)

        self.assertEqual(
            bucket.keys,
            [
                "dashboard_audit/2026-08-22/release-request-1/"
                "channel-release-REQUEST_REVIEW-failed.json"
            ],
        )
        payload, content_type, generation = blob.uploads[0]
        self.assertEqual(content_type, "application/json")
        self.assertEqual(generation, 0)
        self.assertEqual(json.loads(payload)["status"], "failed")
        self.assertNotIn("token", payload.lower())
        self.assertNotIn("operator@example.com", bucket.keys[0])

    def test_unavailable_gcs_audit_store_recovers_through_release_store(self) -> None:
        publication = _weekly_publication()
        release_blob = FakeBlob()
        release_bucket = FakeBucket(release_blob)
        unavailable_audit_blob = UnavailableAuditBlob()
        unavailable_audit_store = GcsDashboardAuditStore(
            FakeClient(FakeBucket(unavailable_audit_blob)),
            "dashboard-audit-bucket",
        )
        service = ChannelReleaseTransitionService(
            ChannelReleaseTransitionDependencies(
                publication_reader=FakePublicationReader([]),
                release_store=GcsChannelReleaseStore(
                    FakeClient(release_bucket),
                    "dashboard-audit-bucket",
                ),
                confirmation_store=ChannelReleaseConfirmationStore(
                    token_factory=lambda: "gcs-audit-failure-token"
                ),
                audit_store=unavailable_audit_store,
            )
        )
        token = service.issue(
            _intent("REQUEST_REVIEW", request_id="gcs-audit-failure"),
            now=NOW,
        )

        with self.assertRaisesRegex(
            DashboardChannelReleaseAuditError,
            "channel_release_audit_failed",
        ):
            service.request_review(
                token,
                expected_identity=publication.identity,
                actor=ACTOR,
                now=NOW,
            )

        self.assertEqual(unavailable_audit_blob.attempt_count, 1)
        self.assertEqual(len(release_bucket.keys), 2)
        release_key, recovery_key = release_bucket.keys
        release_id = UUID(release_key.rsplit("/", 1)[1].removesuffix(".json"))
        self.assertEqual(
            recovery_key,
            (
                "channel_release_audit_recovery/"
                f"{publication.identity.date_kst.isoformat()}/"
                f"{publication.identity.briefing_type}/"
                f"{publication.identity.namespace}/"
                f"{publication.identity.content_hash}/{release_id}.json"
            ),
        )
        self.assertEqual(len(release_blob.uploads), 2)
        recovery_payload, content_type, generation = release_blob.uploads[1]
        recovery = json.loads(recovery_payload)
        self.assertEqual(content_type, "application/json")
        self.assertEqual(generation, 0)
        self.assertEqual(recovery["schema_version"], "channel_release_audit_recovery.v1")
        self.assertEqual(recovery["status"], "failed")
        self.assertEqual(recovery["failure_code"], "accepted_audit_append_failed")
        self.assertEqual(recovery["release_id"], str(release_id))
        self.assertNotIn("actor_id", recovery)
        self.assertNotIn("actor_email", recovery)
        self.assertNotIn("token", recovery_payload.casefold())

        failed_event = DashboardChannelReleaseAuditEvent(
            request_id="gcs-audit-failure",
            created_at=NOW,
            actor_id=ACTOR.subject,
            actor_email=ACTOR.email,
            release_id=release_id,
            identity=publication.identity,
            channels=("html_pdf",),
            transition="REQUEST_REVIEW",
            package_checksum=publication.package_checksum,
            status="failed",
        )
        with self.assertRaises(OSError):
            unavailable_audit_store.append_failed(failed_event)
        self.assertEqual(unavailable_audit_blob.attempt_count, 2)


if __name__ == "__main__":
    unittest.main()
