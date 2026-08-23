from __future__ import annotations

from datetime import datetime, timedelta, timezone
from threading import Barrier, RLock, Thread
import unittest

from google.api_core.exceptions import Aborted

from market_briefing.subscriber_core_app import LifecycleCommandResult
from market_briefing.subscriber_firestore import FirestoreSubscriberStateStore
from market_briefing.subscriber_local_store import LocalSubscriberStateStore
from market_briefing.subscriber_models import (
    SubscriberInvite,
    SubscriberRecord,
    SubscriberSession,
)


NOW = datetime(2026, 8, 1, 9, 0, tzinfo=timezone.utc)
HMAC = "a" * 64


class SubscriberLocalStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.now = NOW
        self.store = LocalSubscriberStateStore(clock=lambda: self.now)
        self.store.create_subscriber(_subscriber())

    def test_creates_subscriber_and_rejects_duplicate_identifier(self) -> None:
        self.assertEqual(
            self.store.get_subscriber("subscriber-001"),
            _subscriber(),
        )

        with self.assertRaisesRegex(ValueError, "subscriber_already_exists"):
            self.store.create_subscriber(_subscriber())

    def test_consumes_invite_once_and_rejects_wrong_secret(self) -> None:
        invite = _invite()
        self.store.create_invite(invite, HMAC)

        with self.assertRaisesRegex(ValueError, "invalid_invite"):
            self.store.consume_invite(invite.invite_id, "b" * 64, self.now)

        consumed = self.store.consume_invite(invite.invite_id, HMAC, self.now)
        self.assertEqual(consumed.consumed_at, self.now)

        with self.assertRaisesRegex(ValueError, "invalid_invite"):
            self.store.consume_invite(invite.invite_id, HMAC, self.now)

    def test_atomic_consume_persists_consent_and_session_or_rolls_back(self) -> None:
        invite = _invite(); self.store.create_invite(invite, HMAC)
        result = self.store.consume_invite_and_create_session(invite_id=invite.invite_id, invite_secret_hmac=HMAC,
            session_id="session-atomic", key_id="key-main", session_expires_at=self.now + timedelta(days=30),
            session_secret_hmac="b" * 64, consent_version="consent-v1", now=self.now)
        self.assertEqual(result.subscriber_id, "subscriber-001")
        self.assertEqual(self.store.get_subscriber("subscriber-001").consent_version, "consent-v1")
        self.assertIsNotNone(self.store.get_session("session-atomic"))
        with self.assertRaisesRegex(ValueError, "invalid_invite"):
            self.store.consume_invite_and_create_session(invite_id=invite.invite_id, invite_secret_hmac=HMAC,
                session_id="other", key_id="key-main", session_expires_at=self.now + timedelta(days=30),
                session_secret_hmac="c" * 64, consent_version="other", now=self.now)
        self.assertEqual(self.store.get_subscriber("subscriber-001").consent_version, "consent-v1")

    def test_rejects_expired_invite(self) -> None:
        invite = _invite(expires_at=self.now)
        self.store.create_invite(invite, HMAC)

        with self.assertRaisesRegex(ValueError, "invalid_invite"):
            self.store.consume_invite(invite.invite_id, HMAC, self.now)

    def test_concurrent_invite_consumption_has_exactly_one_success(self) -> None:
        invite = _invite()
        self.store.create_invite(invite, HMAC)
        barrier = Barrier(2)
        results: list[str] = []

        def consume() -> None:
            barrier.wait()
            try:
                self.store.consume_invite(invite.invite_id, HMAC, self.now)
            except ValueError:
                results.append("rejected")
            else:
                results.append("consumed")

        workers = [Thread(target=consume), Thread(target=consume)]
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join()

        self.assertCountEqual(results, ["consumed", "rejected"])

    def test_session_lookup_requires_active_unexpired_subscriber_and_session(self) -> None:
        session = _session()
        self.store.create_session(session, HMAC)
        stored = self.store.get_session(session.session_id)
        self.assertIsNotNone(stored)
        assert stored is not None
        self.assertEqual(stored.record, session)
        self.assertEqual(stored.secret_hmac, HMAC)

        self.store.set_subscriber_status("subscriber-001", "SUSPENDED")
        self.assertIsNone(self.store.get_session(session.session_id))

        self.store.set_subscriber_status("subscriber-001", "ACTIVE")
        self.now = NOW + timedelta(days=32)
        self.assertIsNone(self.store.get_session(session.session_id))

    def test_session_expiry_is_limited_to_a_30_day_absolute_lifetime(self) -> None:
        exact_boundary = _session("session-30-days")
        self.store.create_session(exact_boundary, HMAC)

        too_long = _session(
            "session-too-long",
            expires_at=NOW + timedelta(days=30, microseconds=1),
        )
        with self.assertRaisesRegex(ValueError, "session_expiry_exceeds_maximum"):
            self.store.create_session(too_long, HMAC)

    def test_rejects_revoked_invite_and_inactive_or_expired_invite_consumer(self) -> None:
        revoked = _invite("invite-revoked", revoked_at=self.now)
        self.store.create_invite(revoked, HMAC)
        with self.assertRaisesRegex(ValueError, "invalid_invite"):
            self.store.consume_invite(revoked.invite_id, HMAC, self.now)

        self.store.set_subscriber_status("subscriber-001", "SUSPENDED")
        suspended = _invite("invite-suspended")
        self.store.create_invite(suspended, HMAC)
        with self.assertRaisesRegex(ValueError, "invalid_invite"):
            self.store.consume_invite(suspended.invite_id, HMAC, self.now)

        self.store.set_subscriber_status("subscriber-001", "ACTIVE")
        self.store = LocalSubscriberStateStore(clock=lambda: self.now)
        self.store.create_subscriber(_subscriber(access_expires_at=self.now))
        expired_access = _invite("invite-expired-access")
        self.store.create_invite(expired_access, HMAC)
        with self.assertRaisesRegex(ValueError, "invalid_invite"):
            self.store.consume_invite(expired_access.invite_id, HMAC, self.now)

    def test_revoke_one_and_all_sessions_and_epoch_invalidate_lookup(self) -> None:
        first = _session("session-001")
        second = _session("session-002")
        self.store.create_session(first, HMAC)
        self.store.create_session(second, HMAC)

        self.store.revoke_session(first.session_id, self.now)
        self.assertIsNone(self.store.get_session(first.session_id))
        self.assertIsNotNone(self.store.get_session(second.session_id))

        self.assertEqual(self.store.increment_session_epoch("subscriber-001"), 1)
        self.assertIsNone(self.store.get_session(second.session_id))

        current_epoch_session = _session("session-003", session_epoch=1)
        self.store.create_session(current_epoch_session, HMAC)
        self.store.revoke_all_sessions("subscriber-001", self.now)
        self.assertIsNone(self.store.get_session(current_epoch_session.session_id))
        self.assertEqual(self.store.increment_session_epoch("subscriber-001"), 3)

    def test_lists_only_the_subscribers_current_sessions_with_a_bound(self) -> None:
        first = _session("session-001")
        second = _session("session-002")
        self.store.create_session(first, HMAC)
        self.store.create_session(second, HMAC)
        self.store.create_subscriber(_subscriber("subscriber-002"))
        self.store.create_session(_session("session-003", subscriber_id="subscriber-002"), HMAC)

        self.assertEqual(
            self.store.list_subscriber_sessions("subscriber-001", limit=1),
            (first,),
        )
        self.assertEqual(
            self.store.list_subscriber_sessions("subscriber-001", limit=5),
            (first, second),
        )
        self.store.revoke_session(first.session_id, self.now)
        self.assertEqual(
            self.store.list_subscriber_sessions("subscriber-001", limit=5),
            (second,),
        )
        self.store.increment_session_epoch("subscriber-001")
        self.assertEqual(
            self.store.list_subscriber_sessions("subscriber-001", limit=5),
            (),
        )
        with self.assertRaisesRegex(ValueError, "invalid_session_limit"):
            self.store.list_subscriber_sessions("subscriber-001", limit=0)


def _subscriber(
    subscriber_id: str = "subscriber-001", *, access_expires_at: datetime = NOW + timedelta(days=90)
) -> SubscriberRecord:
    return SubscriberRecord(
        subscriber_id=subscriber_id,
        display_label="Research reader",
        status="ACTIVE",
        access_expires_at=access_expires_at,
        consent_version="subscriber-web.v1",
    )


def _invite(
    invite_id: str = "invite-001",
    *,
    expires_at: datetime = NOW + timedelta(hours=24),
    revoked_at: datetime | None = None,
) -> SubscriberInvite:
    return SubscriberInvite(
        invite_id=invite_id,
        subscriber_id="subscriber-001",
        key_id="token-key-2026-08",
        purpose="initial_login",
        expires_at=expires_at,
        revoked_at=revoked_at,
    )


def _session(
    session_id: str = "session-001",
    *,
    subscriber_id: str = "subscriber-001",
    session_epoch: int = 0,
    expires_at: datetime = NOW + timedelta(days=30),
) -> SubscriberSession:
    return SubscriberSession(
        session_id=session_id,
        subscriber_id=subscriber_id,
        key_id="token-key-2026-08",
        created_at=NOW,
        expires_at=expires_at,
        session_epoch=session_epoch,
    )


class FirestoreSubscriberStateStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.now = NOW
        self.client = _FakeFirestoreClient()
        self.store = FirestoreSubscriberStateStore(
            client=self.client,
            database="subscriber-state",
            clock=lambda: self.now,
        )
        self.store.create_subscriber(_subscriber())

    def test_uses_deterministic_collection_document_paths_and_keeps_hmac_private(self) -> None:
        invite = _invite()
        session = _session()
        self.store.create_invite(invite, HMAC)
        self.store.create_session(session, HMAC)

        self.assertEqual(self.client.document_paths, [
            "subscribers/subscriber-001",
            "invites/invite-001",
            "subscribers/subscriber-001",
            "sessions/session-001",
            "subscribers/subscriber-001",
        ])
        stored_invite = self.client.data["invites/invite-001"]
        stored_session = self.client.data["sessions/session-001"]
        self.assertEqual(stored_invite["_private_secret_hmac"], HMAC)
        self.assertEqual(stored_session["_private_secret_hmac"], HMAC)
        for document in self.client.data.values():
            self.assertFalse(any("token" in field for field in document))

    def test_atomic_consume_session_firestore_replay_and_commit_rollback(self) -> None:
        invite = _invite(); self.store.create_invite(invite, HMAC)
        self.store.consume_invite_and_create_session(invite_id=invite.invite_id, invite_secret_hmac=HMAC,
            session_id="session-atomic", key_id="key-main", session_expires_at=self.now + timedelta(days=30),
            session_secret_hmac="b" * 64, consent_version="consent-v1", now=self.now)
        self.assertEqual(self.client.data["subscribers/subscriber-001"]["consent_version"], "consent-v1")
        self.assertIn("sessions/session-atomic", self.client.data)
        with self.assertRaisesRegex(ValueError, "invalid_invite"):
            self.store.consume_invite_and_create_session(invite_id=invite.invite_id, invite_secret_hmac=HMAC,
                session_id="session-replay", key_id="key-main", session_expires_at=self.now + timedelta(days=30),
                session_secret_hmac="c" * 64, consent_version="other", now=self.now)
        second = _invite("invite-rollback"); self.store.create_invite(second, HMAC)
        self.client.commit_errors.append(ValueError("forced_commit_failure"))
        with self.assertRaisesRegex(ValueError, "forced_commit_failure"):
            self.store.consume_invite_and_create_session(invite_id=second.invite_id, invite_secret_hmac=HMAC,
                session_id="session-rollback", key_id="key-main", session_expires_at=self.now + timedelta(days=30),
                session_secret_hmac="d" * 64, consent_version="other", now=self.now)
        self.assertNotIn("sessions/session-rollback", self.client.data)
        self.assertIsNone(self.client.data["invites/invite-rollback"].get("consumed_at"))

    def test_declares_all_dedicated_collection_names_and_reserved_paths(self) -> None:
        self.assertEqual(
            FirestoreSubscriberStateStore.collection_names(),
            (
                "subscribers",
                "invites",
                "sessions",
                "publication_releases",
                "activity_views",
                "lifecycle_outcomes",
                "subscriber_rate_limits",
            ),
        )
        self.assertEqual(
            self.store.document_path("publication_releases", "release-001"),
            "publication_releases/release-001",
        )
        self.assertEqual(
            self.store.document_path("activity_views", "subscriber-001"),
            "activity_views/subscriber-001",
        )

    def test_invite_terminal_outcome_is_durable_and_contains_no_raw_secret(self) -> None:
        claimed = LifecycleCommandResult(
            command="invite_created",
            command_id="subscriber-001",
            idempotency_key="invite-durable-1",
            status="IN_PROGRESS",
        )
        self.assertTrue(self.store.claim(claimed))
        self.assertFalse(self.store.claim(claimed))
        terminal = self.store.record_terminal(
            LifecycleCommandResult(
                command="invite_created",
                command_id="subscriber-001",
                idempotency_key="invite-durable-1",
                status="SUCCEEDED",
            )
        )

        restarted = FirestoreSubscriberStateStore(
            client=self.client,
            database="subscriber-state",
            clock=lambda: self.now,
        )
        self.assertEqual(
            restarted.get_outcome(
                command="invite_created",
                command_id="subscriber-001",
                idempotency_key="invite-durable-1",
            ),
            terminal,
        )
        self.assertNotIn("raw-secret", repr(self.client.data))
        outcome_documents = {
            path: payload
            for path, payload in self.client.data.items()
            if path.startswith("lifecycle_outcomes/")
        }
        self.assertEqual(len(outcome_documents), 1)
        self.assertEqual(next(iter(outcome_documents.values()))["status"], "SUCCEEDED")

    def test_invite_consume_retries_transaction_and_allows_exactly_one_consumer(self) -> None:
        invite = _invite()
        self.store.create_invite(invite, HMAC)
        self.client.commit_attempts = 0
        self.client.fail_next_commits = 1

        consumed = self.store.consume_invite(invite.invite_id, HMAC, self.now)
        self.assertEqual(consumed.consumed_at, self.now)
        self.assertEqual(self.client.commit_attempts, 2)
        with self.assertRaisesRegex(ValueError, "invalid_invite"):
            self.store.consume_invite(invite.invite_id, HMAC, self.now)

    def test_retries_supported_firestore_aborted_error(self) -> None:
        self.client.commit_attempts = 0
        self.client.commit_errors = [Aborted("transient transaction conflict")]
        self.assertEqual(self.store.increment_session_epoch("subscriber-001"), 1)
        self.assertEqual(self.client.commit_attempts, 2)

    def test_rejects_client_without_matching_explicit_database_identity(self) -> None:
        with self.assertRaisesRegex(ValueError, "firestore_database_mismatch"):
            FirestoreSubscriberStateStore(
                client=_FakeFirestoreClient(database="another-database"),
                database="subscriber-state",
                clock=lambda: self.now,
            )

        with self.assertRaisesRegex(ValueError, "firestore_database_mismatch"):
            FirestoreSubscriberStateStore(
                client=object(), database="subscriber-state", clock=lambda: self.now
            )

    def test_concurrent_invite_consumption_allows_exactly_one_firestore_commit(self) -> None:
        invite = _invite()
        self.store.create_invite(invite, HMAC)
        barrier = Barrier(2)
        results: list[str] = []

        def consume() -> None:
            barrier.wait()
            try:
                self.store.consume_invite(invite.invite_id, HMAC, self.now)
            except ValueError:
                results.append("rejected")
            else:
                results.append("consumed")

        workers = [Thread(target=consume), Thread(target=consume)]
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join()
        self.assertCountEqual(results, ["consumed", "rejected"])

    def test_fails_closed_for_invalid_state_and_enforces_session_epoch_lifetime_and_limit(self) -> None:
        with self.assertRaisesRegex(ValueError, "session_expiry_exceeds_maximum"):
            self.store.create_session(
                _session("session-too-long", expires_at=NOW + timedelta(days=30, microseconds=1)),
                HMAC,
            )
        first = _session("session-001")
        second = _session("session-002")
        self.store.create_session(first, HMAC)
        self.store.create_session(second, HMAC)
        self.assertEqual(self.store.list_subscriber_sessions("subscriber-001", limit=1), (first,))
        self.assertEqual(self.store.increment_session_epoch("subscriber-001"), 1)
        self.assertIsNone(self.store.get_session(first.session_id))

        current = _session("session-current", session_epoch=1)
        self.store.create_session(current, HMAC)
        self.store.revoke_all_sessions("subscriber-001", self.now)
        self.assertIsNone(self.store.get_session(current.session_id))
        self.assertIsNone(self.client.data["sessions/session-current"]["revoked_at"])
        self.client.data["sessions/session-002"]["expires_at"] = "invalid"
        self.assertIsNone(self.store.get_session("session-002"))
        with self.assertRaisesRegex(ValueError, "invalid_session_limit"):
            self.store.list_subscriber_sessions("subscriber-001", limit=101)

    def test_fails_closed_for_wrong_or_invalid_invite_consumer_state_and_naive_time(self) -> None:
        wrong_hmac = _invite("invite-wrong-hmac")
        self.store.create_invite(wrong_hmac, HMAC)
        with self.assertRaisesRegex(ValueError, "invalid_invite"):
            self.store.consume_invite(wrong_hmac.invite_id, "b" * 64, self.now)

        for invite in (
            _invite("invite-revoked", revoked_at=self.now),
            _invite("invite-expired", expires_at=self.now),
        ):
            self.store.create_invite(invite, HMAC)
            with self.assertRaisesRegex(ValueError, "invalid_invite"):
                self.store.consume_invite(invite.invite_id, HMAC, self.now)

        self.store.set_subscriber_status("subscriber-001", "SUSPENDED")
        suspended = _invite("invite-suspended")
        self.store.create_invite(suspended, HMAC)
        with self.assertRaisesRegex(ValueError, "invalid_invite"):
            self.store.consume_invite(suspended.invite_id, HMAC, self.now)
        with self.assertRaisesRegex(ValueError, "timezone_aware_required"):
            self.store.consume_invite(suspended.invite_id, HMAC, self.now.replace(tzinfo=None))

    def test_rejects_invite_when_subscriber_access_has_elapsed(self) -> None:
        expired_client = _FakeFirestoreClient()
        expired_store = FirestoreSubscriberStateStore(
            client=expired_client,
            database="subscriber-state",
            clock=lambda: self.now,
        )
        expired_store.create_subscriber(_subscriber(access_expires_at=self.now))
        invite = _invite("invite-expired-access")
        expired_store.create_invite(invite, HMAC)

        with self.assertRaisesRegex(ValueError, "invalid_invite"):
            expired_store.consume_invite(invite.invite_id, HMAC, self.now)

    def test_revoke_all_is_a_single_epoch_update_at_high_session_cardinality(self) -> None:
        for number in range(150):
            self.client.data[f"sessions/session-stale-{number}"] = _session(
                f"session-stale-{number}"
            ).model_dump() | {"_private_secret_hmac": HMAC}
        self.client.document_paths.clear()
        self.store.revoke_all_sessions("subscriber-001", self.now)
        self.assertEqual(self.client.data["subscribers/subscriber-001"]["session_epoch"], 1)
        self.assertEqual(self.client.document_paths, ["subscribers/subscriber-001"])


class _RetryableTransactionError(Exception):
    retryable = True


class _FakeDocument:
    def __init__(self, client: "_FakeFirestoreClient", path: str) -> None:
        self.client = client
        self.path = path

    def get(self, transaction: object | None = None) -> "_FakeSnapshot":
        data = (transaction.data if transaction is not None else self.client.data).get(self.path)
        return _FakeSnapshot(self, data)


class _FakeSnapshot:
    def __init__(self, reference: _FakeDocument, data: dict[str, object] | None) -> None:
        self.reference = reference
        self.exists = data is not None
        self._data = data

    def to_dict(self) -> dict[str, object] | None:
        return None if self._data is None else dict(self._data)


class _FakeCollection:
    def __init__(self, client: "_FakeFirestoreClient", name: str) -> None:
        self.client = client
        self.name = name

    def document(self, identifier: str) -> _FakeDocument:
        path = f"{self.name}/{identifier}"
        self.client.document_paths.append(path)
        return _FakeDocument(self.client, path)

    def where(self, field_path: str, op_string: str, value: object) -> "_FakeQuery":
        return _FakeQuery(self.client, self.name, field_path, value)


class _FakeQuery:
    def __init__(self, client: "_FakeFirestoreClient", name: str, field: str, value: object) -> None:
        self.client, self.name, self.field, self.value = client, name, field, value
        self._limit: int | None = None

    def limit(self, value: int) -> "_FakeQuery":
        self._limit = value
        return self

    def stream(self) -> list[_FakeSnapshot]:
        prefix = f"{self.name}/"
        matches = [
            _FakeSnapshot(_FakeDocument(self.client, path), data)
            for path, data in self.client.data.items()
            if path.startswith(prefix) and data.get(self.field) == self.value
        ]
        return matches[: self._limit]


class _FakeTransaction:
    def __init__(self, client: "_FakeFirestoreClient") -> None:
        self.client = client
        self.data = {path: dict(value) for path, value in client.data.items()}
        self.revision = client.revision

    def get(self, reference: _FakeDocument | _FakeQuery) -> object:
        if isinstance(reference, _FakeQuery):
            return reference.stream()
        return reference.get(self)

    def create(self, reference: _FakeDocument, data: dict[str, object]) -> None:
        if reference.path in self.data:
            raise ValueError("already_exists")
        self.data[reference.path] = dict(data)

    def set(self, reference: _FakeDocument, data: dict[str, object]) -> None:
        self.data[reference.path] = dict(data)

    def update(self, reference: _FakeDocument, data: dict[str, object]) -> None:
        if reference.path not in self.data:
            raise ValueError("not_found")
        self.data[reference.path].update(data)

    def commit(self) -> None:
        with self.client.lock:
            self.client.commit_attempts += 1
            if self.client.fail_next_commits:
                self.client.fail_next_commits -= 1
                raise _RetryableTransactionError()
            if self.client.commit_errors:
                raise self.client.commit_errors.pop(0)
            if self.revision != self.client.revision:
                raise _RetryableTransactionError()
            self.client.data = self.data
            self.client.revision += 1


class _FakeFirestoreClient:
    def __init__(self, *, database: str = "subscriber-state") -> None:
        self.database = database
        self.data: dict[str, dict[str, object]] = {}
        self.document_paths: list[str] = []
        self.commit_attempts = 0
        self.fail_next_commits = 0
        self.commit_errors: list[Exception] = []
        self.revision = 0
        self.lock = RLock()

    def collection(self, name: str) -> _FakeCollection:
        return _FakeCollection(self, name)

    def transaction(self) -> _FakeTransaction:
        return _FakeTransaction(self)


if __name__ == "__main__":
    unittest.main()
