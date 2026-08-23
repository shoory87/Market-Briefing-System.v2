"""Firestore-backed distributed rate-limit state for Subscriber Core."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
import hashlib
import math
from typing import Protocol, Self, TypedDict, TypeVar

from market_briefing.subscriber_firestore import FirestoreSubscriberStateStore
from market_briefing.subscriber_rate_limit import (
    RateLimitDecision,
    RateLimitRule,
    SubscriberRateLimiter,
)


class _RateLimitDocument(TypedDict):
    events: list[datetime]


class _RateLimitSnapshot(Protocol):
    exists: bool

    def to_dict(self) -> _RateLimitDocument | None: ...


class _RateLimitDocumentReference(Protocol):
    path: str


class _RateLimitCollection(Protocol):
    def document(self, identifier: str) -> _RateLimitDocumentReference: ...


class _RateLimitTransaction(Protocol):
    def get(self, reference: _RateLimitDocumentReference) -> _RateLimitSnapshot: ...

    def create(self, reference: _RateLimitDocumentReference, data: _RateLimitDocument) -> None: ...

    def update(self, reference: _RateLimitDocumentReference, data: _RateLimitDocument) -> None: ...


class _RateLimitClient(Protocol):
    def collection(self, name: str) -> _RateLimitCollection: ...


@dataclass(frozen=True, slots=True)
class FirestoreRateLimitInputError(ValueError):
    """Raised when an input cannot enter the distributed limiter."""

    reason: str

    def __str__(self) -> str:
        return self.reason


@dataclass(frozen=True, slots=True)
class FirestoreRateLimitStateError(RuntimeError):
    """Raised when stored limiter state is malformed and must fail closed."""

    reason: str

    def __str__(self) -> str:
        return self.reason


T = TypeVar("T")


class FirestoreSubscriberRateLimiter(SubscriberRateLimiter):
    """Atomically enforce approved windows using a dedicated Firestore collection."""

    COLLECTION = "subscriber_rate_limits"

    def __init__(self, *, client: _RateLimitClient, database: str) -> None:
        self._client = client
        self._state_store = FirestoreSubscriberStateStore(
            client=client,
            database=database,
            clock=lambda: datetime.now().astimezone(),
        )

    @classmethod
    def from_default_credentials(
        cls, *, project_id: str | None, database: str
    ) -> Self:
        """Construct a database-scoped adapter without performing a rate-limit check."""
        from google.cloud import firestore

        return cls(
            client=firestore.Client(project=project_id, database=database),
            database=database,
        )

    def check(
        self, *, rule: RateLimitRule, subject_key: str, now: datetime
    ) -> RateLimitDecision:
        """Atomically record one request or return a bounded retry delay."""
        self._validate_input(subject_key=subject_key, now=now)
        FirestoreSubscriberStateStore.document_path(
            self.COLLECTION, self._document_id(rule, subject_key)
        )
        reference = self._client.collection(self.COLLECTION).document(
            self._document_id(rule, subject_key)
        )

        def operation(transaction: _RateLimitTransaction) -> RateLimitDecision:
            snapshot = FirestoreSubscriberStateStore._get(transaction, reference)
            events = self._events_from_snapshot(snapshot)
            cutoff = now.timestamp() - rule.window_seconds
            active = [event for event in events if event.timestamp() > cutoff]
            if len(active) >= rule.max_requests:
                retry_after = max(
                    1,
                    min(
                        rule.window_seconds,
                        math.ceil(active[0].timestamp() + rule.window_seconds - now.timestamp()),
                    ),
                )
                if snapshot.exists:
                    transaction.update(reference, {"events": active})
                return RateLimitDecision(allowed=False, retry_after=retry_after)
            active.append(now)
            payload = {"events": active}
            if snapshot.exists:
                transaction.update(reference, payload)
            else:
                transaction.create(reference, payload)
            return RateLimitDecision(allowed=True)

        return self._state_store.run_transaction(operation)

    @classmethod
    def _document_id(cls, rule: RateLimitRule, subject_key: str) -> str:
        digest = hashlib.sha256(
            f"{rule.name}:".encode("ascii") + subject_key.encode("utf-8")
        ).hexdigest()
        return f"{rule.name}-{digest}"

    @staticmethod
    def _validate_input(*, subject_key: str, now: datetime) -> None:
        if now.tzinfo is None or now.utcoffset() is None:
            raise FirestoreRateLimitInputError("rate_limit_time_timezone_required")
        if not isinstance(subject_key, str) or not 1 <= len(subject_key) <= 1_024:
            raise FirestoreRateLimitInputError("invalid_rate_limit_subject")

    @staticmethod
    def _events_from_snapshot(snapshot: _RateLimitSnapshot | None) -> list[datetime]:
        if snapshot is None or not snapshot.exists:
            return []
        payload = snapshot.to_dict()
        events = payload.get("events") if payload is not None else None
        if not isinstance(events, list) or any(
            not isinstance(event, datetime)
            or event.tzinfo is None
            or event.utcoffset() is None
            for event in events
        ):
            raise FirestoreRateLimitStateError("invalid_rate_limit_state")
        return list(events)
