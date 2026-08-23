from __future__ import annotations

from datetime import datetime
from typing import NamedTuple, Protocol

from market_briefing.subscriber_models import (
    SubscriberInvite,
    SubscriberRecord,
    SubscriberSession,
    SubscriberStatus,
)


class StoredSession(NamedTuple):
    record: SubscriberSession
    secret_hmac: str


class SubscriberStateStore(Protocol):
    def create_subscriber(self, record: SubscriberRecord) -> SubscriberRecord: ...

    def get_subscriber(self, subscriber_id: str) -> SubscriberRecord | None: ...

    def set_subscriber_status(self, subscriber_id: str, status: SubscriberStatus) -> None: ...

    def create_invite(self, invite: SubscriberInvite, secret_hmac: str) -> None: ...

    def consume_invite(
        self, invite_id: str, secret_hmac: str, now: datetime
    ) -> SubscriberInvite: ...

    def create_session(self, session: SubscriberSession, secret_hmac: str) -> None: ...

    def consume_invite_and_create_session(
        self, *, invite_id: str, invite_secret_hmac: str, session_id: str, key_id: str,
        session_expires_at: datetime, session_secret_hmac: str, consent_version: str, now: datetime,
    ) -> SubscriberSession: ...

    def get_session(self, session_id: str) -> StoredSession | None: ...

    def revoke_session(self, session_id: str, now: datetime) -> None: ...

    def revoke_all_sessions(self, subscriber_id: str, now: datetime) -> None: ...

    def increment_session_epoch(self, subscriber_id: str) -> int: ...

    def list_subscriber_sessions(
        self, subscriber_id: str, *, limit: int
    ) -> tuple[SubscriberSession, ...]: ...
