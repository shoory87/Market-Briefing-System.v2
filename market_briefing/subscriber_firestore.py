"""Firestore-backed subscriber state with explicit database selection.

The module deliberately does not create a client at import time.  Callers that
use application default credentials must do so through ``from_default_credentials``.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import re
from typing import Any, Self, TypeVar

from market_briefing.subscriber_models import (
    SubscriberInvite,
    SubscriberRecord,
    SubscriberSession,
    SubscriberStatus,
)
from market_briefing.subscriber_store import StoredSession
from market_briefing.subscriber_core_app import LifecycleCommandResult


T = TypeVar("T")
_HMAC_PATTERN = re.compile(r"[0-9a-f]{64}")
_MAX_SESSION_LIFETIME = timedelta(days=30)
_MAX_SUBSCRIBER_SESSION_LIST = 100
_MAX_TRANSACTION_ATTEMPTS = 3
_KST = timezone(timedelta(hours=9), "Asia/Seoul")


class FirestoreSubscriberStateStore:
    """Production-shaped Firestore adapter for the subscriber state contract.

    A client is injected to make tests deterministic.  The supplied client is
    expected to be scoped to ``database``; the factory below is the only place
    that constructs a Google client.
    """

    SUBSCRIBERS = "subscribers"
    INVITES = "invites"
    SESSIONS = "sessions"
    PUBLICATION_RELEASES = "publication_releases"
    ACTIVITY_VIEWS = "activity_views"
    LIFECYCLE_OUTCOMES = "lifecycle_outcomes"
    RATE_LIMITS = "subscriber_rate_limits"
    _COLLECTION_NAMES = (
        SUBSCRIBERS,
        INVITES,
        SESSIONS,
        PUBLICATION_RELEASES,
        ACTIVITY_VIEWS,
        LIFECYCLE_OUTCOMES,
        RATE_LIMITS,
    )

    def __init__(
        self,
        *,
        client: Any,
        database: str,
        clock: Callable[[], datetime],
    ) -> None:
        if not database or "/" in database:
            raise ValueError("invalid_firestore_database")
        if self._client_database(client) != database:
            raise ValueError("firestore_database_mismatch")
        self._client = client
        self.database = database
        self._clock = clock

    @classmethod
    def from_default_credentials(
        cls, *, project_id: str | None, database: str
    ) -> Self:
        # This import and client construction are intentionally lazy so unit
        # tests neither require the dependency at import time nor discover ADC.
        from google.cloud import firestore

        return cls(
            client=firestore.Client(project=project_id, database=database),
            database=database,
            clock=lambda: datetime.now(_KST),
        )

    def run_transaction(self, operation: Callable[[Any], T]) -> T:
        last_error: Exception | None = None
        for _ in range(_MAX_TRANSACTION_ATTEMPTS):
            transaction = self._client.transaction()
            try:
                if hasattr(transaction, "_begin") and hasattr(transaction, "_commit"):
                    from google.cloud.firestore_v1 import transaction as firestore_transaction

                    return firestore_transaction.transactional(operation)(transaction)
                result = operation(transaction)
                transaction.commit()
                return result
            except Exception as exc:
                if not self._is_retryable_transaction_error(exc):
                    raise
                last_error = exc
        raise RuntimeError("firestore_transaction_retry_exhausted") from last_error

    def create_subscriber(self, record: SubscriberRecord) -> SubscriberRecord:
        reference = self._document(self.SUBSCRIBERS, record.subscriber_id)

        def operation(transaction: Any) -> SubscriberRecord:
            if self._exists(transaction, reference):
                raise ValueError("subscriber_already_exists")
            payload = record.model_dump()
            payload["session_epoch"] = 0
            transaction.create(reference, payload)
            return record

        return self.run_transaction(operation)

    def get_subscriber(self, subscriber_id: str) -> SubscriberRecord | None:
        snapshot = self._document(self.SUBSCRIBERS, subscriber_id).get()
        return self._subscriber_from_snapshot(snapshot)

    def set_subscriber_status(self, subscriber_id: str, status: SubscriberStatus) -> None:
        reference = self._document(self.SUBSCRIBERS, subscriber_id)

        def operation(transaction: Any) -> None:
            if self._subscriber_from_snapshot(self._get(transaction, reference)) is None:
                raise ValueError("unknown_subscriber")
            transaction.update(reference, {"status": status})

        self.run_transaction(operation)

    def create_invite(self, invite: SubscriberInvite, secret_hmac: str) -> None:
        self._require_secret_hmac(secret_hmac)
        reference = self._document(self.INVITES, invite.invite_id)

        def operation(transaction: Any) -> None:
            if self._subscriber_from_snapshot(
                self._get(transaction, self._document(self.SUBSCRIBERS, invite.subscriber_id))
            ) is None:
                raise ValueError("unknown_subscriber")
            if self._exists(transaction, reference):
                raise ValueError("invite_already_exists")
            payload = invite.model_dump()
            payload["_private_secret_hmac"] = secret_hmac
            transaction.create(reference, payload)

        self.run_transaction(operation)

    def consume_invite(self, invite_id: str, secret_hmac: str, now: datetime) -> SubscriberInvite:
        self._require_timezone_aware(now)
        if not self._is_secret_hmac(secret_hmac):
            raise ValueError("invalid_invite")
        reference = self._document(self.INVITES, invite_id)

        def operation(transaction: Any) -> SubscriberInvite:
            snapshot = self._get(transaction, reference)
            invite, stored_hmac = self._invite_from_snapshot(snapshot)
            if invite is None or stored_hmac is None:
                raise ValueError("invalid_invite")
            subscriber = self._subscriber_from_snapshot(
                self._get(transaction, self._document(self.SUBSCRIBERS, invite.subscriber_id))
            )
            if (
                not hmac.compare_digest(secret_hmac, stored_hmac)
                or invite.consumed_at is not None
                or invite.revoked_at is not None
                or invite.expires_at <= now
                or not self._is_active_at(subscriber, now)
            ):
                raise ValueError("invalid_invite")
            consumed = invite.model_copy(update={"consumed_at": now})
            transaction.update(reference, {"consumed_at": now})
            return consumed

        return self.run_transaction(operation)

    def create_session(self, session: SubscriberSession, secret_hmac: str) -> None:
        self._require_secret_hmac(secret_hmac)
        if session.expires_at > session.created_at + _MAX_SESSION_LIFETIME:
            raise ValueError("session_expiry_exceeds_maximum")
        reference = self._document(self.SESSIONS, session.session_id)

        def operation(transaction: Any) -> None:
            subscriber_snapshot = self._get(
                transaction, self._document(self.SUBSCRIBERS, session.subscriber_id)
            )
            subscriber = self._subscriber_from_snapshot(subscriber_snapshot)
            epoch = self._session_epoch(subscriber_snapshot)
            if subscriber is None or epoch is None:
                raise ValueError("unknown_subscriber")
            if session.session_epoch != epoch:
                raise ValueError("invalid_session_epoch")
            if self._exists(transaction, reference):
                raise ValueError("session_already_exists")
            payload = session.model_dump()
            payload["_private_secret_hmac"] = secret_hmac
            transaction.create(reference, payload)

        self.run_transaction(operation)

    def consume_invite_and_create_session(
        self, *, invite_id: str, invite_secret_hmac: str, session_id: str, key_id: str,
        session_expires_at: datetime, session_secret_hmac: str, consent_version: str, now: datetime,
    ) -> SubscriberSession:
        self._require_timezone_aware(now)
        self._require_secret_hmac(invite_secret_hmac)
        self._require_secret_hmac(session_secret_hmac)
        if not consent_version or len(consent_version) > 120:
            raise ValueError("invalid_consent")
        if session_expires_at > now + _MAX_SESSION_LIFETIME:
            raise ValueError("session_expiry_exceeds_maximum")
        invite_ref = self._document(self.INVITES, invite_id)
        session_ref = self._document(self.SESSIONS, session_id)
        def operation(transaction: Any) -> SubscriberSession:
            invite, stored_hmac = self._invite_from_snapshot(self._get(transaction, invite_ref))
            if invite is None or stored_hmac is None:
                raise ValueError("invalid_invite")
            subscriber_ref = self._document(self.SUBSCRIBERS, invite.subscriber_id)
            subscriber_snapshot = self._get(transaction, subscriber_ref)
            subscriber = self._subscriber_from_snapshot(subscriber_snapshot)
            epoch = self._session_epoch(subscriber_snapshot)
            if (not hmac.compare_digest(invite_secret_hmac, stored_hmac) or invite.consumed_at is not None
                    or invite.revoked_at is not None or invite.expires_at <= now
                    or not self._is_active_at(subscriber, now) or epoch is None
                    or self._exists(transaction, session_ref)):
                raise ValueError("invalid_invite")
            session = SubscriberSession(session_id=session_id, subscriber_id=invite.subscriber_id, key_id=key_id,
                created_at=now, expires_at=session_expires_at, session_epoch=epoch)
            transaction.update(invite_ref, {"consumed_at": now})
            transaction.update(subscriber_ref, {"consent_version": consent_version})
            payload = session.model_dump(); payload["_private_secret_hmac"] = session_secret_hmac
            transaction.create(session_ref, payload)
            return session
        return self.run_transaction(operation)

    def get_session(self, session_id: str) -> StoredSession | None:
        now = self._clock()
        self._require_timezone_aware(now)
        session, secret_hmac = self._session_from_snapshot(
            self._document(self.SESSIONS, session_id).get()
        )
        if session is None or secret_hmac is None:
            return None
        subscriber_snapshot = self._document(self.SUBSCRIBERS, session.subscriber_id).get()
        subscriber = self._subscriber_from_snapshot(subscriber_snapshot)
        epoch = self._session_epoch(subscriber_snapshot)
        if (
            session.revoked_at is not None
            or session.expires_at <= now
            or epoch is None
            or session.session_epoch != epoch
            or not self._is_active_at(subscriber, now)
        ):
            return None
        return StoredSession(session, secret_hmac)

    def revoke_session(self, session_id: str, now: datetime) -> None:
        self._require_timezone_aware(now)
        reference = self._document(self.SESSIONS, session_id)

        def operation(transaction: Any) -> None:
            session, _ = self._session_from_snapshot(self._get(transaction, reference))
            if session is not None and session.revoked_at is None:
                transaction.update(reference, {"revoked_at": now})

        self.run_transaction(operation)

    def revoke_all_sessions(self, subscriber_id: str, now: datetime) -> None:
        self._require_timezone_aware(now)
        # A single subscriber-epoch update invalidates every session without an
        # unbounded transaction query or write fan-out.
        self._increment_session_epoch_transactionally(subscriber_id)

    def increment_session_epoch(self, subscriber_id: str) -> int:
        return self._increment_session_epoch_transactionally(subscriber_id)

    def list_subscriber_sessions(
        self, subscriber_id: str, *, limit: int
    ) -> tuple[SubscriberSession, ...]:
        if not 1 <= limit <= _MAX_SUBSCRIBER_SESSION_LIST:
            raise ValueError("invalid_session_limit")
        now = self._clock()
        self._require_timezone_aware(now)
        subscriber_snapshot = self._document(self.SUBSCRIBERS, subscriber_id).get()
        subscriber = self._subscriber_from_snapshot(subscriber_snapshot)
        epoch = self._session_epoch(subscriber_snapshot)
        if not self._is_active_at(subscriber, now) or epoch is None:
            return ()
        query = self._client.collection(self.SESSIONS).where("subscriber_id", "==", subscriber_id).limit(limit)
        sessions: list[SubscriberSession] = []
        for snapshot in query.stream():
            session, _ = self._session_from_snapshot(snapshot)
            if (
                session is not None
                and session.revoked_at is None
                and session.expires_at > now
                and session.session_epoch == epoch
            ):
                sessions.append(session)
        return tuple(sessions)

    def get_outcome(
        self, *, command: str, command_id: str, idempotency_key: str | None
    ) -> LifecycleCommandResult | None:
        reference = self._outcome_reference(command, command_id, idempotency_key)
        return self._outcome_from_snapshot(reference.get())

    def claim(self, result: LifecycleCommandResult) -> bool:
        if result.status != "IN_PROGRESS":
            raise ValueError("lifecycle_claim_must_be_in_progress")
        reference = self._outcome_reference(
            result.command, result.command_id, result.idempotency_key
        )
        def operation(transaction: Any) -> bool:
            if self._exists(transaction, reference):
                return False
            transaction.create(reference, asdict(result))
            return True
        return self.run_transaction(operation)

    def record_terminal(self, result: LifecycleCommandResult) -> LifecycleCommandResult:
        if result.status == "IN_PROGRESS":
            raise ValueError("lifecycle_terminal_required")
        reference = self._outcome_reference(
            result.command, result.command_id, result.idempotency_key
        )
        def operation(transaction: Any) -> LifecycleCommandResult:
            snapshot = self._get(transaction, reference)
            found = self._outcome_from_snapshot(snapshot)
            if found is not None and found.status != "IN_PROGRESS":
                return found
            if found is None:
                transaction.create(reference, asdict(result))
            else:
                transaction.update(reference, asdict(result))
            return result
        return self.run_transaction(operation)

    def get_pending(
        self, *, command: str, command_id: str, idempotency_key: str | None
    ) -> LifecycleCommandResult | None:
        found = self.get_outcome(
            command=command, command_id=command_id, idempotency_key=idempotency_key
        )
        return found if found is not None and found.status == "AUDIT_PENDING" else None

    def record_pending(self, result: LifecycleCommandResult) -> LifecycleCommandResult:
        if result.status != "AUDIT_PENDING":
            raise ValueError("audit_pending_result_required")
        return self.record_terminal(result)

    def _increment_session_epoch_transactionally(self, subscriber_id: str) -> int:
        reference = self._document(self.SUBSCRIBERS, subscriber_id)

        def operation(transaction: Any) -> int:
            snapshot = self._get(transaction, reference)
            if self._subscriber_from_snapshot(snapshot) is None:
                raise ValueError("unknown_subscriber")
            epoch = self._session_epoch(snapshot)
            if epoch is None:
                raise ValueError("invalid_subscriber_state")
            next_epoch = epoch + 1
            transaction.update(reference, {"session_epoch": next_epoch})
            return next_epoch

        return self.run_transaction(operation)

    def _document(self, collection: str, identifier: str) -> Any:
        self.document_path(collection, identifier)
        return self._client.collection(collection).document(identifier)

    def _outcome_reference(
        self, command: str, command_id: str, idempotency_key: str | None
    ) -> Any:
        # The logical invite identity is exactly (subscriber_id,
        # idempotency_key); the command prefix prevents collisions with other
        # lifecycle operations while keeping the Firestore document ID bounded.
        validated = LifecycleCommandResult(
            command=command,
            command_id=command_id,
            idempotency_key=idempotency_key,
            status="IN_PROGRESS",
        )
        digest = hashlib.sha256(
            "\0".join(
                (
                    validated.command,
                    validated.command_id,
                    validated.idempotency_key or "",
                )
            ).encode("utf-8")
        ).hexdigest()
        return self._document(self.LIFECYCLE_OUTCOMES, digest)

    @classmethod
    def collection_names(cls) -> tuple[str, ...]:
        """Dedicated collections, including reserved Task 4/5 paths."""
        return cls._COLLECTION_NAMES

    @classmethod
    def document_path(cls, collection: str, identifier: str) -> str:
        if collection not in cls._COLLECTION_NAMES or not identifier or "/" in identifier:
            raise ValueError("invalid_firestore_document_path")
        return f"{collection}/{identifier}"

    @staticmethod
    def _client_database(client: Any) -> str | None:
        # Fakes expose ``database``. The supported google-cloud-firestore client
        # stores its explicitly supplied database on ``_database``.
        for attribute in ("database", "_database"):
            value = getattr(client, attribute, None)
            if isinstance(value, str):
                return value
        return None

    @staticmethod
    def _is_retryable_transaction_error(exc: Exception) -> bool:
        try:
            from google.api_core.exceptions import (
                Aborted,
                DeadlineExceeded,
                ResourceExhausted,
                ServiceUnavailable,
            )
        except ImportError:
            return bool(getattr(exc, "retryable", False))
        return isinstance(
            exc, (Aborted, ServiceUnavailable, DeadlineExceeded, ResourceExhausted)
        ) or bool(getattr(exc, "retryable", False))

    @staticmethod
    def _get(transaction: Any, reference: Any) -> Any:
        result = transaction.get(reference)
        if hasattr(result, "exists"):
            return result
        try:
            iterator = iter(result)
        except TypeError:
            return result
        return next(iterator, None)

    @staticmethod
    def _exists(transaction: Any, reference: Any) -> bool:
        return bool(getattr(FirestoreSubscriberStateStore._get(transaction, reference), "exists", False))

    @staticmethod
    def _payload(snapshot: Any) -> dict[str, Any] | None:
        if not getattr(snapshot, "exists", False):
            return None
        value = snapshot.to_dict()
        return value if isinstance(value, dict) else None

    @classmethod
    def _subscriber_from_snapshot(cls, snapshot: Any) -> SubscriberRecord | None:
        payload = cls._payload(snapshot)
        if payload is None:
            return None
        payload.pop("session_epoch", None)
        try:
            return SubscriberRecord.model_validate(payload)
        except Exception:
            return None

    @classmethod
    def _invite_from_snapshot(cls, snapshot: Any) -> tuple[SubscriberInvite | None, str | None]:
        payload = cls._payload(snapshot)
        if payload is None:
            return None, None
        stored_hmac = payload.pop("_private_secret_hmac", None)
        try:
            invite = SubscriberInvite.model_validate(payload)
        except Exception:
            return None, None
        return invite, stored_hmac if cls._is_secret_hmac(stored_hmac) else None

    @classmethod
    def _session_from_snapshot(cls, snapshot: Any) -> tuple[SubscriberSession | None, str | None]:
        payload = cls._payload(snapshot)
        if payload is None:
            return None, None
        stored_hmac = payload.pop("_private_secret_hmac", None)
        try:
            session = SubscriberSession.model_validate(payload)
        except Exception:
            return None, None
        return session, stored_hmac if cls._is_secret_hmac(stored_hmac) else None

    @classmethod
    def _outcome_from_snapshot(cls, snapshot: Any) -> LifecycleCommandResult | None:
        payload = cls._payload(snapshot)
        if payload is None:
            return None
        try:
            return LifecycleCommandResult(**payload)
        except (TypeError, ValueError):
            return None

    @classmethod
    def _session_epoch(cls, snapshot: Any) -> int | None:
        payload = cls._payload(snapshot)
        epoch = payload.get("session_epoch") if payload is not None else None
        return epoch if isinstance(epoch, int) and epoch >= 0 else None

    @staticmethod
    def _is_active_at(record: SubscriberRecord | None, now: datetime) -> bool:
        return bool(record and record.status == "ACTIVE" and record.access_expires_at > now)

    @staticmethod
    def _is_secret_hmac(value: object) -> bool:
        return isinstance(value, str) and _HMAC_PATTERN.fullmatch(value) is not None

    @classmethod
    def _require_secret_hmac(cls, value: str) -> None:
        if not cls._is_secret_hmac(value):
            raise ValueError("invalid_secret_hmac")

    @staticmethod
    def _require_timezone_aware(value: datetime) -> None:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("timezone_aware_required")
