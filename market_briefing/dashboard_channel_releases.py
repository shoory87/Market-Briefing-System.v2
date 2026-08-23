from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from typing import (
    TYPE_CHECKING,
    Final,
    Literal,
    Protocol,
    Self,
    assert_never,
    runtime_checkable,
)
from uuid import UUID, uuid5

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    field_validator,
    model_validator,
)

from .errors import MarketBriefingError
from .dashboard_channel_release_storage import (
    ChannelReleaseStoreConflictError,
    GcsChannelReleaseStore,
    StoredChannelReleaseObject,
)

if TYPE_CHECKING:
    from .dashboard_publications import (
        DashboardPublication,
        DashboardPublicationIdentity,
    )


_MODEL_CONFIG = ConfigDict(extra="forbid", frozen=True)
_RELEASE_BRIEFING_TYPES = {
    "weekly_strategy_report",
    "monthly_strategy_report",
}
ChannelName = Literal["html_pdf", "instagram", "youtube"]
ChannelReleaseTransition = Literal["REQUEST_REVIEW", "APPROVE", "RESET"]
_RELEASE_ID_NAMESPACE: Final = UUID("8ddf5ab3-c9a2-5da7-8d3e-fec7ca5c658a")


class ChannelReleaseState(StrEnum):
    NEEDS_REVIEW = "NEEDS_REVIEW"
    APPROVED = "APPROVED"
    REVIEW_RESET = "REVIEW_RESET"


class ChannelRelease(BaseModel):
    model_config = _MODEL_CONFIG

    schema_version: Literal["channel_release.v1"]
    release_id: UUID
    identity: DashboardPublicationIdentity
    package_checksum: str = Field(pattern=r"^[0-9a-f]{64}$")
    channels: tuple[ChannelName, ...] = Field(min_length=1)
    state: ChannelReleaseState
    requested_at_kst: AwareDatetime
    requested_by: str = Field(min_length=1, max_length=320)
    confirmed_at_kst: AwareDatetime | None
    confirmed_by: str | None = Field(default=None, min_length=1, max_length=320)
    review_note: str | None = Field(default=None, max_length=2000)
    predecessor_release_id: UUID | None
    supersedes_release_id: UUID | None

    @model_validator(mode="after")
    def reject_duplicate_channels(self) -> Self:
        if len(self.channels) != len(set(self.channels)):
            raise DashboardChannelReleaseError("duplicate_release_channels")
        return self

    @model_validator(mode="after")
    def validate_state_fields(self) -> Self:
        confirmed = self.confirmed_at_kst is not None and self.confirmed_by is not None
        empty_confirmation = self.confirmed_at_kst is None and self.confirmed_by is None
        match self.state:
            case ChannelReleaseState.NEEDS_REVIEW:
                valid = empty_confirmation and self.supersedes_release_id is None
            case ChannelReleaseState.APPROVED:
                valid = confirmed and self.predecessor_release_id is not None and self.supersedes_release_id is None
            case ChannelReleaseState.REVIEW_RESET:
                valid = (
                    confirmed
                    and self.predecessor_release_id is not None
                    and self.supersedes_release_id == self.predecessor_release_id
                )
            case unreachable:
                assert_never(unreachable)
        if not valid:
            raise DashboardChannelReleaseError("invalid_release_state_fields")
        return self

    @field_validator("requested_at_kst", "confirmed_at_kst")
    @classmethod
    def require_kst_offset(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.utcoffset() != timedelta(hours=9):
            raise DashboardChannelReleaseError("invalid_release_timestamp")
        return value


@dataclass(frozen=True, slots=True)
class ChannelReleaseLoadIssue:
    code: str


@dataclass(frozen=True, slots=True)
class ChannelReleaseSnapshot:
    current: ChannelRelease | None
    records: tuple[ChannelRelease, ...]
    issues: tuple[ChannelReleaseLoadIssue, ...]


class DashboardChannelReleaseError(MarketBriefingError):
    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


@runtime_checkable
class ChannelReleaseStore(Protocol):
    def list_objects(self, prefix: str) -> tuple[StoredChannelReleaseObject, ...]: ...

    def create_text(self, key: str, data: str) -> None: ...


class DashboardChannelReleaseRepository:
    def __init__(self, store: ChannelReleaseStore) -> None:
        self._store = store

    def eligibility(
        self,
        publication: DashboardPublication,
    ) -> DashboardPublication:
        safety = publication.safety
        if (
            publication.identity.briefing_type not in _RELEASE_BRIEFING_TYPES
            or publication.package_checksum is None
            or not publication.download_enabled
            or not safety.facts_locked
            or not safety.publish_eligible
            or safety.unresolved_blocks
            or any(asset.qa_status != "QA_PASS" for asset in publication.assets)
        ):
            raise DashboardChannelReleaseError("release_not_eligible")
        return publication

    def load_latest(
        self,
        publication: DashboardPublication,
    ) -> ChannelReleaseSnapshot:
        eligible = self.eligibility(publication)
        prefix = _release_prefix(eligible.identity)
        try:
            stored_objects = self._store.list_objects(prefix)
        except OSError:
            return ChannelReleaseSnapshot(
                current=None,
                records=(),
                issues=(ChannelReleaseLoadIssue("release_list_failed"),),
            )

        records: list[ChannelRelease] = []
        issues: list[ChannelReleaseLoadIssue] = []
        for stored_object in stored_objects:
            try:
                release = ChannelRelease.model_validate_json(stored_object.payload)
                if (
                    stored_object.object_key
                    != channel_release_object_key(eligible.identity, release.release_id)
                    or release.identity != eligible.identity
                    or release.package_checksum != eligible.package_checksum
                    or not set(release.channels).issubset(
                        eligible.available_release_channels
                    )
                ):
                    raise DashboardChannelReleaseError("release_identity_mismatch")
            except (DashboardChannelReleaseError, ValidationError):
                issues.append(ChannelReleaseLoadIssue("invalid_release_record"))
                continue
            records.append(release)

        from .dashboard_channel_release_lineage import resolve_channel_release_lineage

        lineage = resolve_channel_release_lineage(tuple(records))
        issues.extend(
            ChannelReleaseLoadIssue("invalid_release_record")
            for _ in lineage.rejected
        )
        immutable_records = tuple(reversed(lineage.records))
        return ChannelReleaseSnapshot(
            current=immutable_records[0] if immutable_records else None,
            records=immutable_records,
            issues=tuple(issues),
        )


def _release_prefix(identity: DashboardPublicationIdentity) -> str:
    return "/".join(
        (
            "channel_releases",
            identity.date_kst.isoformat(),
            identity.briefing_type,
            identity.namespace,
            identity.content_hash,
            "",
        )
    )


def channel_release_object_key(
    identity: DashboardPublicationIdentity,
    release_id: UUID,
) -> str:
    return f"{_release_prefix(identity)}{release_id}.json"


def deterministic_channel_release_id(
    identity: DashboardPublicationIdentity,
    predecessor_release_id: UUID | None,
    transition: ChannelReleaseTransition,
) -> UUID:
    predecessor = str(predecessor_release_id) if predecessor_release_id else "ROOT"
    name = "|".join(
        (
            identity.date_kst.isoformat(),
            identity.briefing_type,
            identity.namespace,
            identity.content_hash,
            predecessor,
            transition,
        )
    )
    return uuid5(_RELEASE_ID_NAMESPACE, name)


from .dashboard_publications import DashboardPublicationIdentity

ChannelRelease.model_rebuild(
    _types_namespace={"DashboardPublicationIdentity": DashboardPublicationIdentity}
)
