from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta
import hmac
import re
from threading import RLock

from market_briefing.subscriber_models import (
    SubscriberInvite,
    SubscriberRecord,
    SubscriberSession,
    SubscriberStatus,
)
from market_briefing.subscriber_store import StoredSession


_HMAC_PATTERN = re.compile(r"[0-9a-f]{64}")
_MAX_SUBSCRIBER_SESSION_LIST = 100
_MAX_SESSION_LIFETIME = timedelta(days=30)


class LocalSubscriberStateStore:
    """Deterministic, lock-protected state store for local and unit-test use."""

    def __init__(self, *, clock: Callable[[], datetime]) -> None:
        self._clock = clock
        self._lock = RLock()
        self._subscribers: dict[str, SubscriberRecord] = {}
        self._invites: dict[str, tuple[SubscriberInvite, str]] = {}
        self._sessions: dict[str, StoredSession] = {}
        self._session_epochs: dict[str, int] = {}

    def create_subscriber(self, record: SubscriberRecord) -> SubscriberRecord:
        with self._lock:
            if record.subscriber_id in self._subscribers:
                raise ValueError("subscriber_already_exists")
            self._subscribers[record.subscriber_id] = record
            self._session_epochs[record.subscriber_id] = 0
            return record

    def get_subscriber(self, subscriber_id: str) -> SubscriberRecord | None:
        with self._lock:
            return self._subscribers.get(subscriber_id)

    def set_subscriber_status(self, subscriber_id: str, status: SubscriberStatus) -> None:
        with self._lock:
            record = self._require_subscriber(subscriber_id)
            self._subscribers[subscriber_id] = record.model_copy(update={"status": status})

    def create_invite(self, invite: SubscriberInvite, secret_hmac: str) -> None:
        self._require_secret_hmac(secret_hmac)
        with self._lock:
            self._require_subscriber(invite.subscriber_id)
            if invite.invite_id in self._invites:
                raise ValueError("invite_already_exists")
            self._invites[invite.invite_id] = (invite, secret_hmac)

    def consume_invite(
        self, invite_id: str, secret_hmac: str, now: datetime
    ) -> SubscriberInvite:
        self._require_timezone_aware(now)
        if not self._is_secret_hmac(secret_hmac):
            raise ValueError("invalid_invite")
        with self._lock:
            stored = self._invites.get(invite_id)
            if stored is None:
                raise ValueError("invalid_invite")
            invite, stored_hmac = stored
            subscriber = self._subscribers.get(invite.subscriber_id)
            if (
                not hmac.compare_digest(secret_hmac, stored_hmac)
                or invite.consumed_at is not None
                or invite.revoked_at is not None
                or invite.expires_at <= now
                or not self._is_active_at(subscriber, now)
            ):
                raise ValueError("invalid_invite")
            consumed = invite.model_copy(update={"consumed_at": now})
            self._invites[invite_id] = (consumed, stored_hmac)
            return consumed

    def create_session(self, session: SubscriberSession, secret_hmac: str) -> None:
        self._require_secret_hmac(secret_hmac)
        if session.expires_at > session.created_at + _MAX_SESSION_LIFETIME:
            raise ValueError("session_expiry_exceeds_maximum")
        with self._lock:
            self._require_subscriber(session.subscriber_id)
            if session.session_id in self._sessions:
                raise ValueError("session_already_exists")
            if session.session_epoch != self._session_epochs[session.subscriber_id]:
                raise ValueError("invalid_session_epoch")
            self._sessions[session.session_id] = StoredSession(session, secret_hmac)

    def consume_invite_and_create_session(
        self, *, invite_id: str, invite_secret_hmac: str, session_id: str, key_id: str,
        session_expires_at: datetime, session_secret_hmac: str, consent_version: str, now: datetime,
    ) -> SubscriberSession:
        """Atomically consume, record consent, and create a maximum-lifetime session."""
        self._require_timezone_aware(now)
        self._require_secret_hmac(invite_secret_hmac)
        self._require_secret_hmac(session_secret_hmac)
        if not consent_version or len(consent_version) > 120:
            raise ValueError("invalid_consent")
        if session_expires_at > now + _MAX_SESSION_LIFETIME:
            raise ValueError("session_expiry_exceeds_maximum")
        with self._lock:
            stored_invite = self._invites.get(invite_id)
            if stored_invite is None or session_id in self._sessions:
                raise ValueError("invalid_invite")
            invite, stored_hmac = stored_invite
            subscriber = self._subscribers.get(invite.subscriber_id)
            if (not hmac.compare_digest(invite_secret_hmac, stored_hmac) or invite.consumed_at is not None
                    or invite.revoked_at is not None or invite.expires_at <= now
                    or not self._is_active_at(subscriber, now)):
                raise ValueError("invalid_invite")
            session = SubscriberSession(session_id=session_id, subscriber_id=invite.subscriber_id, key_id=key_id,
                created_at=now, expires_at=session_expires_at, session_epoch=self._session_epochs[invite.subscriber_id])
            consumed = invite.model_copy(update={"consumed_at": now})
            consented = subscriber.model_copy(update={"consent_version": consent_version})
            self._invites[invite_id] = (consumed, stored_hmac)
            self._subscribers[invite.subscriber_id] = consented
            self._sessions[session_id] = StoredSession(session, session_secret_hmac)
            return session

    def get_session(self, session_id: str) -> StoredSession | None:
        now = self._clock()
        self._require_timezone_aware(now)
        with self._lock:
            stored = self._sessions.get(session_id)
            if stored is None:
                return None
            session = stored.record
            subscriber = self._subscribers.get(session.subscriber_id)
            if (
                session.revoked_at is not None
                or session.expires_at <= now
                or session.session_epoch != self._session_epochs.get(session.subscriber_id)
                or not self._is_active_at(subscriber, now)
            ):
                return None
            return stored

    def revoke_session(self, session_id: str, now: datetime) -> None:
        self._require_timezone_aware(now)
        with self._lock:
            stored = self._sessions.get(session_id)
            if stored is None:
                return
            if stored.record.revoked_at is None:
                self._sessions[session_id] = StoredSession(
                    stored.record.model_copy(update={"revoked_at": now}),
                    stored.secret_hmac,
                )

    def revoke_all_sessions(self, subscriber_id: str, now: datetime) -> None:
        self._require_timezone_aware(now)
        with self._lock:
            self._require_subscriber(subscriber_id)
            self._increment_epoch_locked(subscriber_id)
            for session_id, stored in tuple(self._sessions.items()):
                if (
                    stored.record.subscriber_id == subscriber_id
                    and stored.record.revoked_at is None
                ):
                    self._sessions[session_id] = StoredSession(
                        stored.record.model_copy(update={"revoked_at": now}),
                        stored.secret_hmac,
                    )

    def increment_session_epoch(self, subscriber_id: str) -> int:
        with self._lock:
            self._require_subscriber(subscriber_id)
            return self._increment_epoch_locked(subscriber_id)

    def list_subscriber_sessions(
        self, subscriber_id: str, *, limit: int
    ) -> tuple[SubscriberSession, ...]:
        if not 1 <= limit <= _MAX_SUBSCRIBER_SESSION_LIST:
            raise ValueError("invalid_session_limit")
        now = self._clock()
        self._require_timezone_aware(now)
        with self._lock:
            if not self._is_active_at(self._subscribers.get(subscriber_id), now):
                return ()
            sessions: list[SubscriberSession] = []
            for stored in self._sessions.values():
                session = stored.record
                if (
                    session.subscriber_id == subscriber_id
                    and session.revoked_at is None
                    and session.expires_at > now
                    and session.session_epoch == self._session_epochs[subscriber_id]
                ):
                    sessions.append(session)
                    if len(sessions) == limit:
                        break
            return tuple(sessions)

    def _require_subscriber(self, subscriber_id: str) -> SubscriberRecord:
        record = self._subscribers.get(subscriber_id)
        if record is None:
            raise ValueError("unknown_subscriber")
        return record

    def _increment_epoch_locked(self, subscriber_id: str) -> int:
        epoch = self._session_epochs[subscriber_id] + 1
        self._session_epochs[subscriber_id] = epoch
        return epoch

    @staticmethod
    def _is_active_at(record: SubscriberRecord | None, now: datetime) -> bool:
        return bool(
            record is not None
            and record.status == "ACTIVE"
            and record.access_expires_at > now
        )

    @staticmethod
    def _is_secret_hmac(secret_hmac: str) -> bool:
        return isinstance(secret_hmac, str) and _HMAC_PATTERN.fullmatch(secret_hmac) is not None

    @classmethod
    def _require_secret_hmac(cls, secret_hmac: str) -> None:
        if not cls._is_secret_hmac(secret_hmac):
            raise ValueError("invalid_secret_hmac")

    @staticmethod
    def _require_timezone_aware(value: datetime) -> None:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("timezone_aware_required")
