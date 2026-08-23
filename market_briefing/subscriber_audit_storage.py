from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import re
from typing import Callable, Protocol, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .subscriber_audit import SubscriberAuditEvent, SubscriberAuditSink


_BUCKET_PATTERN = re.compile(r"[a-z0-9][a-z0-9._-]{1,61}[a-z0-9]")
_PREFIX_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,239}")
_MAX_EVENT_JSON_BYTES = 16_384
_ACTIVITY_RETENTION_DAYS = 90
_MAX_ACTIVITY_ITEMS = 100
_SUBSCRIBER_ID_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,119}")


class SubscriberActivityReadError(ValueError):
    """Activity projection input cannot be compared as a trusted instant."""


class _Blob(Protocol):
    def upload_from_string(self, data: str, *, content_type: str, if_generation_match: int) -> None: ...


class _Bucket(Protocol):
    def blob(self, key: str) -> _Blob: ...


class _StorageClient(Protocol):
    def bucket(self, bucket_name: str) -> _Bucket: ...


class SubscriberActivitySummary(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    subscriber_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,119}$")
    action: str = Field(pattern=r"^[a-z][a-z0-9_]{0,63}$")
    publication_id: str | None = Field(default=None, max_length=512)
    event_count: int = Field(ge=1, le=1_000_000)
    last_seen: datetime

    @field_validator("last_seen")
    @classmethod
    def timezone_aware_last_seen(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("activity_last_seen_timezone_required")
        return value


class SubscriberActivityReader(Protocol):
    """Typed subscriber-scoped projection boundary injected into Core."""

    def activity_for_subscriber(
        self, *, subscriber_id: str, now: datetime, limit: int
    ) -> tuple[SubscriberActivitySummary, ...]: ...


class SubscriberActivityReadModel:
    """A disposable subscriber-safe projection; never a source audit store."""

    def __init__(self, *, now: Callable[[], datetime] | None = None) -> None:
        self._now = now or (lambda: datetime.now(timezone.utc))
        self._events: dict[str, _ActivityEvent] = {}

    def project(self, event: SubscriberAuditEvent) -> None:
        if event.subscriber_id is None:
            return
        reference = self._now()
        if reference.tzinfo is None or reference.utcoffset() is None:
            raise SubscriberActivityReadError("activity_now_timezone_required")
        self._prune(reference)
        if not self._earliest(reference) <= event.occurred_at <= reference:
            return
        self._events.setdefault(
            event.event_id,
            _ActivityEvent(
                subscriber_id=event.subscriber_id,
                action=event.action,
                publication_id=_publication_id(event),
                occurred_at=event.occurred_at,
            ),
        )

    def list_recent(self, *, now: datetime | None = None) -> tuple[SubscriberActivitySummary, ...]:
        reference = now or self._now()
        if reference.tzinfo is None or reference.utcoffset() is None:
            raise SubscriberActivityReadError("activity_now_timezone_required")
        self._prune(reference)
        grouped: dict[tuple[str, str, str | None], list[_ActivityEvent]] = {}
        for event in self._events.values():
            grouped.setdefault((event.subscriber_id, event.action, event.publication_id), []).append(event)
        return tuple(
            sorted(
                (
                    SubscriberActivitySummary(
                        subscriber_id=key[0], action=key[1], publication_id=key[2],
                        event_count=len(events), last_seen=max(event.occurred_at for event in events),
                    )
                    for key, events in grouped.items()
                ),
                key=lambda summary: (summary.last_seen, summary.subscriber_id, summary.action),
                reverse=True,
            )
        )

    def activity_for_subscriber(
        self, *, subscriber_id: str, now: datetime, limit: int
    ) -> tuple[SubscriberActivitySummary, ...]:
        if _SUBSCRIBER_ID_PATTERN.fullmatch(subscriber_id) is None:
            raise ValueError("invalid_activity_subscriber_id")
        if now.tzinfo is None or now.utcoffset() is None:
            raise ValueError("activity_now_timezone_required")
        if not 1 <= limit <= _MAX_ACTIVITY_ITEMS:
            raise ValueError("invalid_activity_limit")
        return tuple(
            summary
            for summary in self.list_recent(now=now)
            if summary.subscriber_id == subscriber_id
        )[:limit]

    def _prune(self, reference: datetime) -> None:
        earliest = self._earliest(reference)
        self._events = {
            event_id: event for event_id, event in self._events.items()
            if earliest <= event.occurred_at <= reference
        }

    @staticmethod
    def _earliest(reference: datetime) -> datetime:
        return reference - timedelta(days=_ACTIVITY_RETENTION_DAYS)


class _ActivityEvent(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    subscriber_id: str
    action: str
    publication_id: str | None
    occurred_at: datetime


class InMemorySubscriberAuditStore(SubscriberAuditSink):
    """Deterministic test-only create-only audit sink."""

    def __init__(self, *, activity_view: SubscriberActivityReadModel | None = None) -> None:
        self._events: dict[str, SubscriberAuditEvent] = {}
        self.activity_view = activity_view or SubscriberActivityReadModel()

    @property
    def events(self) -> tuple[SubscriberAuditEvent, ...]:
        return tuple(self._events.values())

    def append_create_only(self, event: SubscriberAuditEvent) -> None:
        if event.event_id in self._events:
            raise OSError("audit_duplicate")
        snapshot = SubscriberAuditEvent.model_validate_json(canonical_event_json(event))
        self._events[event.event_id] = snapshot
        self.activity_view.project(snapshot)

    def activity_for_subscriber(
        self, *, subscriber_id: str, now: datetime, limit: int
    ) -> tuple[SubscriberActivitySummary, ...]:
        return self.activity_view.activity_for_subscriber(
            subscriber_id=subscriber_id, now=now, limit=limit
        )


class GcsSubscriberAuditStore(SubscriberAuditSink):
    def __init__(
        self,
        client: _StorageClient,
        bucket_name: str,
        *,
        prefix: str = "subscriber_audit",
        activity_view: SubscriberActivityReadModel | None = None,
    ) -> None:
        if _BUCKET_PATTERN.fullmatch(bucket_name) is None:
            raise ValueError("invalid_audit_bucket_name")
        normalized_prefix = prefix.strip("/")
        if _PREFIX_PATTERN.fullmatch(normalized_prefix) is None or ".." in normalized_prefix.split("/"):
            raise ValueError("invalid_audit_prefix")
        self._bucket = client.bucket(bucket_name)
        self._prefix = normalized_prefix
        self.activity_view = activity_view

    @classmethod
    def from_default_credentials(
        cls, bucket_name: str, *, project_id: str | None = None, prefix: str = "subscriber_audit"
    ) -> Self:
        from google.cloud import storage

        client = storage.Client(project=project_id) if project_id else storage.Client()
        return cls(client, bucket_name, prefix=prefix)

    def append_create_only(self, event: SubscriberAuditEvent) -> None:
        try:
            self._bucket.blob(subscriber_audit_object_key(event, prefix=self._prefix)).upload_from_string(
                canonical_event_json(event),
                content_type="application/json",
                if_generation_match=0,
            )
        except Exception as exc:
            if getattr(exc, "code", None) == 412:
                raise OSError("audit_duplicate") from exc
            raise OSError("subscriber_audit_write_failed") from exc
        if self.activity_view is not None:
            self.activity_view.project(event)

    def activity_for_subscriber(
        self, *, subscriber_id: str, now: datetime, limit: int
    ) -> tuple[SubscriberActivitySummary, ...]:
        if self.activity_view is None:
            raise OSError("subscriber_activity_read_model_unavailable")
        return self.activity_view.activity_for_subscriber(
            subscriber_id=subscriber_id, now=now, limit=limit
        )


def subscriber_audit_object_key(event: SubscriberAuditEvent, *, prefix: str = "subscriber_audit") -> str:
    occurred = event.occurred_at
    return f"{prefix.rstrip('/')}/{occurred:%Y}/{occurred:%m}/{occurred:%d}/{event.event_id}.json"


def canonical_event_json(event: SubscriberAuditEvent) -> str:
    payload = json.dumps(event.model_dump(mode="json"), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    if len(payload.encode("utf-8")) > _MAX_EVENT_JSON_BYTES:
        raise ValueError("subscriber_audit_event_too_large")
    return payload


def _publication_id(event: SubscriberAuditEvent) -> str | None:
    if event.publication_identity is None:
        return None
    identity = event.publication_identity
    # Activity is a subscriber-facing summary.  It identifies the issue but
    # deliberately omits the immutable content hash used by the source audit.
    return ":".join((identity.date_kst.isoformat(), identity.briefing_type, identity.namespace))
