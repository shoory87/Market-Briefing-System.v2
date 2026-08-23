from __future__ import annotations

# noqa: SIZE_OK - This module keeps the confirmation and transition regression matrix together.

from datetime import datetime, timedelta, timezone
import json
import unittest
from uuid import UUID

from market_briefing.dashboard_channel_release_confirmation import (
    ChannelReleaseConfirmationError,
    ChannelReleaseConfirmationStore,
    ChannelReleaseIntent,
    ChannelReleaseTransition,
    ChannelReleaseTransitionDependencies,
    ChannelReleaseTransitionService,
)
from market_briefing.dashboard_channel_release_audit import (
    DashboardChannelReleaseAuditEvent,
    DashboardChannelReleaseAuditError,
)
from market_briefing.dashboard_channel_releases import (
    ChannelReleaseState,
    ChannelReleaseStoreConflictError, StoredChannelReleaseObject,
    DashboardChannelReleaseError,
    channel_release_object_key, deterministic_channel_release_id,
)
from market_briefing.dashboard_iap import IapIdentity
from market_briefing.dashboard_publications import DashboardPublication, DashboardPublicationIdentity
from tests.test_dashboard_channel_releases import _record, _weekly_publication


NOW = datetime(2026, 8, 22, 12, 0, tzinfo=timezone(timedelta(hours=9)))
ACTOR = IapIdentity(subject="iap-subject-123", email="operator@example.com")


def _intent(
    transition: ChannelReleaseTransition,
    expected_release_id: UUID | None = None,
    request_id: str = "request-1",
) -> ChannelReleaseIntent:
    publication = _weekly_publication()
    return ChannelReleaseIntent(
        request_id=request_id,
        actor_id=ACTOR.subject,
        transition=transition,
        identity=publication.identity,
        expected_release_id=expected_release_id,
        package_checksum=publication.package_checksum,
        channels=("html_pdf",),
        expires_at=NOW + timedelta(seconds=120),
    )


class FakePublicationReader:
    def __init__(self, log: list[str]) -> None:
        self._publication = _weekly_publication()
        self._log = log

    def replace(self, publication: DashboardPublication) -> None:
        self._publication = publication

    def load_detail(self, identity: DashboardPublicationIdentity) -> DashboardPublication:
        self._log.append("load")
        if identity != self._publication.identity:
            raise AssertionError("unexpected identity")
        return self._publication


class FakeReleaseStore:
    def __init__(self, log: list[str]) -> None:
        self._log = log
        self.objects: dict[str, str] = {}
        self.fail_create = False
        self.fail_list = False

    def list_objects(self, prefix: str) -> tuple[StoredChannelReleaseObject, ...]:
        self._log.append("list")
        if self.fail_list:
            raise OSError("release list failed")
        return tuple(
            StoredChannelReleaseObject(key, payload) for key, payload in self.objects.items()
            if key.startswith(prefix)
        )

    def create_text(self, key: str, data: str) -> None:
        self._log.append("create")
        if self.fail_create:
            raise OSError("release write failed")
        if key in self.objects:
            raise ChannelReleaseStoreConflictError("release_create_conflict")
        self.objects[key] = data


class FakeAuditStore:
    def __init__(self, log: list[str]) -> None:
        self._log = log
        self.events: list[DashboardChannelReleaseAuditEvent] = []
        self.fail = False

    def append(self, event: DashboardChannelReleaseAuditEvent) -> None:
        self._log.append("audit")
        if self.fail:
            raise OSError("audit write failed")
        self.events.append(event)

    def append_failed(self, event: DashboardChannelReleaseAuditEvent) -> None:
        self._log.append("audit_failed")
        self.events.append(event)


class TransitionHarness:
    def __init__(self, token: str) -> None:
        self.log: list[str] = []
        self.release_store = FakeReleaseStore(self.log)
        self.audit_store = FakeAuditStore(self.log)
        self.publication_reader = FakePublicationReader(self.log)
        self.service = ChannelReleaseTransitionService(
            ChannelReleaseTransitionDependencies(
                publication_reader=self.publication_reader,
                release_store=self.release_store,
                confirmation_store=ChannelReleaseConfirmationStore(
                    token_factory=lambda: token
                ),
                audit_store=self.audit_store,
            )
        )

    def seed(self, state: str) -> UUID:
        publication = _weekly_publication()
        if state == "APPROVED":
            predecessor = deterministic_channel_release_id(
                publication.identity,
                None,
                "REQUEST_REVIEW",
            )
            predecessor_key = channel_release_object_key(
                publication.identity,
                predecessor,
            )
            self.release_store.objects[predecessor_key] = json.dumps(
                _record(publication, release_id=str(predecessor))
            )
        else:
            predecessor = None
        release_id = deterministic_channel_release_id(
            publication.identity,
            predecessor,
            "APPROVE" if state == "APPROVED" else "REQUEST_REVIEW",
        )
        key = channel_release_object_key(publication.identity, release_id)
        self.release_store.objects[key] = json.dumps(
            _record(
                publication,
                release_id=str(release_id),
                state=state,
                predecessor_release_id=(
                    str(predecessor) if predecessor is not None else None
                ),
            )
        )
        return release_id


class ChannelReleaseConfirmationStoreTests(unittest.TestCase):
    def test_token_is_one_time_and_actor_bound(self) -> None:
        store = ChannelReleaseConfirmationStore(token_factory=lambda: "raw-token")
        intent = _intent("REQUEST_REVIEW")

        token = store.issue(intent, now=NOW)
        consumed = store.consume(token, actor_id=ACTOR.subject, now=NOW)

        self.assertEqual(consumed, intent)
        with self.assertRaisesRegex(
            ChannelReleaseConfirmationError,
            "confirmation_not_found",
        ):
            store.consume(token, actor_id=ACTOR.subject, now=NOW)

    def test_other_actor_cannot_consume_token(self) -> None:
        store = ChannelReleaseConfirmationStore(token_factory=lambda: "raw-token")
        token = store.issue(_intent("APPROVE", request_id="request-2"), now=NOW)

        with self.assertRaisesRegex(
            ChannelReleaseConfirmationError,
            "confirmation_actor_mismatch",
        ):
            store.consume(token, actor_id="different-subject", now=NOW)

    def test_expired_token_is_rejected(self) -> None:
        store = ChannelReleaseConfirmationStore(token_factory=lambda: "raw-token")
        token = store.issue(_intent("RESET", request_id="request-3"), now=NOW)

        with self.assertRaisesRegex(
            ChannelReleaseConfirmationError,
            "confirmation_expired",
        ):
            store.consume(
                token,
                actor_id=ACTOR.subject,
                now=NOW + timedelta(seconds=121),
            )

    def test_repr_never_exposes_raw_token(self) -> None:
        store = ChannelReleaseConfirmationStore(token_factory=lambda: "raw-token")
        store.issue(_intent("REQUEST_REVIEW", request_id="request-4"), now=NOW)

        self.assertNotIn("raw-token", repr(store))


class ChannelReleaseTransitionServiceTests(unittest.TestCase):
    def test_request_review_creates_record_before_audit(self) -> None:
        harness = TransitionHarness("request-token")
        token = harness.service.issue(
            _intent("REQUEST_REVIEW", request_id="transition-request-1"), now=NOW
        )

        release = harness.service.request_review(token, expected_identity=_weekly_publication().identity, actor=ACTOR, now=NOW)

        self.assertIs(release.state, ChannelReleaseState.NEEDS_REVIEW)
        self.assertEqual(release.release_id.version, 5)
        self.assertIsNone(release.predecessor_release_id)
        self.assertEqual(harness.log, ["load", "list", "create", "audit"])
        self.assertEqual(len(harness.release_store.objects), 1)
        self.assertEqual(len(harness.audit_store.events), 1)
        payload = next(iter(harness.release_store.objects.values()))
        self.assertNotIn("request-token", payload)
        self.assertEqual(json.loads(payload)["state"], "NEEDS_REVIEW")

    def test_approve_consumes_one_actor_bound_token_and_creates_one_record(
        self,
    ) -> None:
        harness = TransitionHarness("approve-token")
        requested_id = harness.seed("NEEDS_REVIEW")
        token = harness.service.issue(
            _intent("APPROVE", requested_id, "transition-approve-1"), now=NOW
        )

        release = harness.service.approve(token, expected_identity=_weekly_publication().identity, actor=ACTOR, now=NOW)

        self.assertIs(release.state, ChannelReleaseState.APPROVED)
        self.assertEqual(release.predecessor_release_id, requested_id)
        self.assertEqual(len(harness.release_store.objects), 2)
        self.assertEqual(harness.log, ["load", "list", "create", "audit"])
        with self.assertRaisesRegex(
            ChannelReleaseConfirmationError,
            "confirmation_not_found",
        ):
            harness.service.approve(token, expected_identity=_weekly_publication().identity, actor=ACTOR, now=NOW)

    def test_reset_keeps_prior_approval_and_links_to_it(self) -> None:
        harness = TransitionHarness("reset-token")
        approved_id = harness.seed("APPROVED")
        approved_payload = next(iter(harness.release_store.objects.values()))
        token = harness.service.issue(
            _intent("RESET", approved_id, "transition-reset-1"), now=NOW
        )

        reset = harness.service.reset(token, expected_identity=_weekly_publication().identity, actor=ACTOR, now=NOW)

        self.assertIs(reset.state, ChannelReleaseState.REVIEW_RESET)
        self.assertEqual(reset.predecessor_release_id, approved_id)
        self.assertEqual(reset.supersedes_release_id, approved_id)
        self.assertIn(approved_payload, harness.release_store.objects.values())
        self.assertEqual(harness.log, ["load", "list", "create", "audit"])

    def test_stale_expected_release_is_consumed_without_a_write(self) -> None:
        harness = TransitionHarness("stale-token")
        harness.seed("NEEDS_REVIEW")
        token = harness.service.issue(
            _intent("APPROVE", UUID(int=99), "transition-stale-1"), now=NOW
        )

        with self.assertRaisesRegex(
            DashboardChannelReleaseError,
            "stale_release_state",
        ):
            harness.service.approve(token, expected_identity=_weekly_publication().identity, actor=ACTOR, now=NOW)

        self.assertEqual(harness.log, ["load", "list"])
        self.assertEqual(len(harness.release_store.objects), 1)

    def test_create_failure_writes_no_audit(self) -> None:
        harness = TransitionHarness("create-fail-token")
        harness.release_store.fail_create = True
        token = harness.service.issue(_intent("REQUEST_REVIEW"), now=NOW)

        with self.assertRaisesRegex(
            DashboardChannelReleaseError,
            "release_create_failed",
        ):
            harness.service.request_review(token, expected_identity=_weekly_publication().identity, actor=ACTOR, now=NOW)

        self.assertEqual(harness.log, ["load", "list", "create"])
        self.assertEqual(harness.audit_store.events, [])

    def test_audit_failure_records_one_redacted_failed_outcome_without_release_retry(
        self,
    ) -> None:
        harness = TransitionHarness("audit-fail-token")
        harness.audit_store.fail = True
        token = harness.service.issue(_intent("REQUEST_REVIEW"), now=NOW)

        with self.assertRaisesRegex(
            DashboardChannelReleaseAuditError,
            "channel_release_audit_failed",
        ):
            harness.service.request_review(token, expected_identity=_weekly_publication().identity, actor=ACTOR, now=NOW)

        self.assertEqual(
            harness.log,
            ["load", "list", "create", "audit", "create"],
        )
        self.assertEqual(len(harness.release_store.objects), 2)
        self.assertEqual(harness.audit_store.events, [])
        release_keys = tuple(
            key
            for key in harness.release_store.objects
            if key.startswith("channel_releases/")
        )
        recovery_keys = tuple(
            key
            for key in harness.release_store.objects
            if key.startswith("channel_release_audit_recovery/")
        )
        self.assertEqual(len(release_keys), 1)
        self.assertEqual(len(recovery_keys), 1)
        failed_payload = harness.release_store.objects[recovery_keys[0]]
        failed = json.loads(failed_payload)
        self.assertEqual(failed["status"], "failed")
        self.assertEqual(failed["failure_code"], "accepted_audit_append_failed")
        self.assertNotIn(
            "audit write failed",
            failed_payload.casefold(),
        )
        self.assertNotIn("audit-fail-token", failed_payload)
        self.assertNotIn("actor_id", failed)
        self.assertNotIn("actor_email", failed)


if __name__ == "__main__":
    unittest.main()
