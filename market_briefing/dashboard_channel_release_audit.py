from __future__ import annotations

from datetime import datetime
from typing import Literal, Protocol, Self, runtime_checkable
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .dashboard_channel_releases import (
    ChannelName,
    ChannelReleaseStore,
    ChannelReleaseStoreConflictError,
    ChannelReleaseTransition,
)
from .dashboard_publications import DashboardPublicationIdentity
from .errors import MarketBriefingError


class DashboardChannelReleaseAuditError(MarketBriefingError):
    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


class DashboardChannelReleaseAuditEvent(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    request_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    created_at: datetime
    actor_id: str = Field(min_length=1, max_length=256)
    actor_email: str = Field(min_length=3, max_length=320)
    release_id: UUID
    identity: DashboardPublicationIdentity
    channels: tuple[ChannelName, ...] = Field(min_length=1)
    transition: ChannelReleaseTransition
    package_checksum: str = Field(pattern=r"^[a-f0-9]{64}$")
    status: Literal["accepted", "failed"]

    @model_validator(mode="after")
    def reject_duplicate_channels(self) -> Self:
        if len(self.channels) != len(set(self.channels)):
            raise DashboardChannelReleaseAuditError("duplicate_release_channels")
        return self


class ChannelReleaseAuditFailureOutcome(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal["channel_release_audit_recovery.v1"]
    request_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    created_at: datetime
    release_id: UUID
    identity: DashboardPublicationIdentity
    channels: tuple[ChannelName, ...] = Field(min_length=1)
    transition: ChannelReleaseTransition
    package_checksum: str = Field(pattern=r"^[a-f0-9]{64}$")
    status: Literal["failed"]
    failure_code: Literal["accepted_audit_append_failed"]


@runtime_checkable
class DashboardChannelReleaseAuditStore(Protocol):
    def append(self, event: DashboardChannelReleaseAuditEvent) -> None: ...

    def append_failed(self, event: DashboardChannelReleaseAuditEvent) -> None: ...


def persist_failed_audit_outcome(
    store: ChannelReleaseStore,
    event: DashboardChannelReleaseAuditEvent,
) -> None:
    outcome = ChannelReleaseAuditFailureOutcome(
        schema_version="channel_release_audit_recovery.v1",
        request_id=event.request_id,
        created_at=event.created_at,
        release_id=event.release_id,
        identity=event.identity,
        channels=event.channels,
        transition=event.transition,
        package_checksum=event.package_checksum,
        status="failed",
        failure_code="accepted_audit_append_failed",
    )
    try:
        store.create_text(
            channel_release_audit_recovery_key(outcome),
            outcome.model_dump_json(),
        )
    except (ChannelReleaseStoreConflictError, OSError) as exc:
        raise DashboardChannelReleaseAuditError(
            "channel_release_audit_failure_record_failed"
        ) from exc


def channel_release_audit_recovery_key(
    outcome: ChannelReleaseAuditFailureOutcome,
) -> str:
    identity = outcome.identity
    return "/".join(
        (
            "channel_release_audit_recovery",
            identity.date_kst.isoformat(),
            identity.briefing_type,
            identity.namespace,
            identity.content_hash,
            f"{outcome.release_id}.json",
        )
    )
