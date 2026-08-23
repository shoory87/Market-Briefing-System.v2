from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
import hashlib
import hmac
from secrets import token_urlsafe
from threading import Lock
from typing import Final, Protocol, Self, assert_never
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from .dashboard_channel_release_audit import DashboardChannelReleaseAuditError, DashboardChannelReleaseAuditEvent, DashboardChannelReleaseAuditStore, persist_failed_audit_outcome
from .dashboard_channel_releases import (
    ChannelName, ChannelRelease, ChannelReleaseState, ChannelReleaseStore,
    ChannelReleaseStoreConflictError, ChannelReleaseTransition,
    DashboardChannelReleaseError, DashboardChannelReleaseRepository,
    channel_release_object_key, deterministic_channel_release_id,
)
from .dashboard_iap import IapIdentity
from .dashboard_publications import DashboardPublication, DashboardPublicationIdentity
from .errors import MarketBriefingError


CONFIRMATION_TTL: Final = timedelta(seconds=120)


class ChannelReleaseConfirmationError(MarketBriefingError):
    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


class ChannelReleaseIntent(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    request_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    actor_id: str = Field(min_length=1, max_length=256)
    transition: ChannelReleaseTransition
    identity: DashboardPublicationIdentity
    expected_release_id: UUID | None
    package_checksum: str = Field(pattern=r"^[a-f0-9]{64}$")
    channels: tuple[ChannelName, ...] = Field(min_length=1)
    review_note: str | None = Field(default=None, max_length=2000)
    expires_at: AwareDatetime

    @model_validator(mode="after")
    def reject_duplicate_channels(self) -> Self:
        if len(self.channels) != len(set(self.channels)):
            raise ChannelReleaseConfirmationError("duplicate_release_channels")
        return self


class ChannelReleaseConfirmationStore:
    def __init__(self, *, token_factory: Callable[[], str] | None = None) -> None:
        self._token_factory = token_factory or (lambda: token_urlsafe(32))
        self._records: dict[str, ChannelReleaseIntent] = {}
        self._lock = Lock()

    def issue(self, intent: ChannelReleaseIntent, *, now: datetime) -> str:
        if intent.expires_at <= now:
            raise ChannelReleaseConfirmationError("confirmation_expiry_invalid")
        if intent.expires_at > now + CONFIRMATION_TTL:
            raise ChannelReleaseConfirmationError("confirmation_ttl_exceeded")
        token = self._token_factory()
        if not token:
            raise ChannelReleaseConfirmationError("confirmation_token_invalid")
        digest = _digest(token)
        with self._lock:
            self._purge_expired(now)
            if digest in self._records:
                raise ChannelReleaseConfirmationError("confirmation_token_collision")
            self._records[digest] = intent
        return token

    def consume(self, token: str, *, actor_id: str, now: datetime) -> ChannelReleaseIntent:
        digest = _digest(token)
        with self._lock:
            intent = self._records.get(digest)
            if intent is None:
                raise ChannelReleaseConfirmationError("confirmation_not_found")
            if intent.expires_at <= now:
                del self._records[digest]
                raise ChannelReleaseConfirmationError("confirmation_expired")
            if not hmac.compare_digest(intent.actor_id, actor_id):
                raise ChannelReleaseConfirmationError("confirmation_actor_mismatch")
            del self._records[digest]
            return intent

    def __repr__(self) -> str:
        with self._lock:
            return f"ChannelReleaseConfirmationStore(active_count={len(self._records)})"

    def _purge_expired(self, now: datetime) -> None:
        expired = [
            digest
            for digest, intent in self._records.items()
            if intent.expires_at <= now
        ]
        for digest in expired:
            del self._records[digest]


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class DashboardPublicationReader(Protocol):
    def load_detail(self, identity: DashboardPublicationIdentity) -> DashboardPublication: ...


@dataclass(frozen=True, slots=True)
class ChannelReleaseTransitionDependencies:
    publication_reader: DashboardPublicationReader
    release_store: ChannelReleaseStore
    confirmation_store: ChannelReleaseConfirmationStore
    audit_store: DashboardChannelReleaseAuditStore


@dataclass(frozen=True, slots=True)
class _ChannelReleaseExecution:
    actor: IapIdentity
    now: datetime
    transition: ChannelReleaseTransition


class ChannelReleaseTransitionService:
    def __init__(self, dependencies: ChannelReleaseTransitionDependencies) -> None:
        self._dependencies = dependencies
        self._repository = DashboardChannelReleaseRepository(dependencies.release_store)

    def issue(self, intent: ChannelReleaseIntent, *, now: datetime) -> str:
        return self._dependencies.confirmation_store.issue(intent, now=now)

    def request_review(
        self, token: str, *, expected_identity: DashboardPublicationIdentity,
        actor: IapIdentity, now: datetime,
    ) -> ChannelRelease:
        return self._transition(
            token, expected_identity,
            _ChannelReleaseExecution(actor, now, "REQUEST_REVIEW")
        )

    def approve(
        self, token: str, *, expected_identity: DashboardPublicationIdentity,
        actor: IapIdentity, now: datetime,
    ) -> ChannelRelease:
        return self._transition(
            token, expected_identity, _ChannelReleaseExecution(actor, now, "APPROVE")
        )

    def reset(
        self, token: str, *, expected_identity: DashboardPublicationIdentity,
        actor: IapIdentity, now: datetime,
    ) -> ChannelRelease:
        return self._transition(
            token, expected_identity, _ChannelReleaseExecution(actor, now, "RESET")
        )

    def _transition(
        self,
        token: str,
        expected_identity: DashboardPublicationIdentity,
        execution: _ChannelReleaseExecution,
    ) -> ChannelRelease:
        intent, publication = self._consume_and_reload(token, expected_identity, execution)
        snapshot = self._repository.load_latest(publication)
        if any(issue.code == "release_list_failed" for issue in snapshot.issues):
            raise DashboardChannelReleaseError("release_state_read_failed")
        current = snapshot.current
        actual_id = current.release_id if current is not None else None
        if actual_id != intent.expected_release_id:
            raise DashboardChannelReleaseError("stale_release_state")
        match execution.transition:
            case "REQUEST_REVIEW":
                if current is not None and current.state is not ChannelReleaseState.REVIEW_RESET:
                    raise DashboardChannelReleaseError("invalid_release_transition")
                state = ChannelReleaseState.NEEDS_REVIEW
                channels = intent.channels
                supersedes = None
            case "APPROVE":
                if current is None or current.state is not ChannelReleaseState.NEEDS_REVIEW:
                    raise DashboardChannelReleaseError("invalid_release_transition")
                if current.channels != intent.channels:
                    raise DashboardChannelReleaseError("invalid_release_transition")
                state = ChannelReleaseState.APPROVED
                channels = current.channels
                supersedes = None
            case "RESET":
                if current is None or current.state is not ChannelReleaseState.APPROVED:
                    raise DashboardChannelReleaseError("invalid_release_transition")
                if current.channels != intent.channels:
                    raise DashboardChannelReleaseError("invalid_release_transition")
                state = ChannelReleaseState.REVIEW_RESET
                channels = current.channels
                supersedes = current.release_id
            case unreachable:
                assert_never(unreachable)
        confirmed = state is not ChannelReleaseState.NEEDS_REVIEW
        release = ChannelRelease(
            schema_version="channel_release.v1",
            release_id=deterministic_channel_release_id(
                publication.identity,
                actual_id,
                execution.transition,
            ),
            identity=publication.identity,
            package_checksum=intent.package_checksum,
            channels=channels,
            state=state,
            requested_at_kst=execution.now,
            requested_by=execution.actor.email,
            confirmed_at_kst=execution.now if confirmed else None,
            confirmed_by=execution.actor.email if confirmed else None,
            review_note=intent.review_note,
            predecessor_release_id=actual_id,
            supersedes_release_id=supersedes,
        )
        self._create_and_audit(release, intent, execution)
        return release

    def _consume_and_reload(
        self, token: str,
        expected_identity: DashboardPublicationIdentity,
        execution: _ChannelReleaseExecution,
    ) -> tuple[ChannelReleaseIntent, DashboardPublication]:
        intent = self._dependencies.confirmation_store.consume(
            token,
            actor_id=execution.actor.subject,
            now=execution.now,
        )
        if intent.transition != execution.transition:
            raise ChannelReleaseConfirmationError("confirmation_transition_mismatch")
        if intent.identity != expected_identity:
            raise ChannelReleaseConfirmationError("confirmation_identity_mismatch")
        publication = self._dependencies.publication_reader.load_detail(expected_identity)
        self._repository.eligibility(publication)
        if (
            publication.package_checksum != intent.package_checksum
            or not set(intent.channels).issubset(
                publication.available_release_channels
            )
        ):
            raise DashboardChannelReleaseError("stale_release_package")
        return intent, publication

    def _create_and_audit(
        self,
        release: ChannelRelease,
        intent: ChannelReleaseIntent,
        execution: _ChannelReleaseExecution,
    ) -> None:
        key = channel_release_object_key(release.identity, release.release_id)
        try:
            self._dependencies.release_store.create_text(
                key,
                release.model_dump_json(),
            )
        except ChannelReleaseStoreConflictError as exc:
            raise DashboardChannelReleaseError("stale_release_conflict") from exc
        except OSError as exc:
            raise DashboardChannelReleaseError("release_create_failed") from exc
        event = DashboardChannelReleaseAuditEvent(
            request_id=intent.request_id,
            created_at=execution.now,
            actor_id=execution.actor.subject,
            actor_email=execution.actor.email,
            release_id=release.release_id,
            identity=release.identity,
            channels=release.channels,
            transition=intent.transition,
            package_checksum=release.package_checksum,
            status="accepted",
        )
        try:
            self._dependencies.audit_store.append(event)
        except OSError as exc:
            persist_failed_audit_outcome(self._dependencies.release_store, event)
            raise DashboardChannelReleaseAuditError(
                "channel_release_audit_failed"
            ) from exc
