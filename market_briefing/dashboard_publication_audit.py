from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
import re
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .dashboard_iap import IapIdentityVerifier


_PUBLICATION_ASSET_IDS = {
    "html",
    "pdf",
    "caption",
    "hashtags",
    "alt-text",
    "instagram-package-zip",
    "instagram-package-json",
    "youtube-package-json",
    "long-script",
    "shorts-script",
    "video-prompt",
    "youtube-package-zip",
}
_INSTAGRAM_CARD_ASSET_ID = re.compile(
    r"(?:4x5|1x1|9x16)-card-0[1-5]"
)


class DashboardPublicationAuditEvent(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    request_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    created_at: datetime
    actor_id: str = Field(min_length=1, max_length=256)
    actor_email: str = Field(min_length=3, max_length=320)
    date_kst: date
    briefing_type: str = Field(pattern=r"^[a-z][a-z0-9_]{0,63}$")
    namespace: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,255}$")
    content_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    asset_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,119}$")
    asset_checksum: str = Field(pattern=r"^[a-f0-9]{64}$")
    action: Literal["inline", "attachment"]

    @field_validator("asset_id")
    @classmethod
    def validate_asset_id(cls, value: str) -> str:
        if (
            value not in _PUBLICATION_ASSET_IDS
            and _INSTAGRAM_CARD_ASSET_ID.fullmatch(value) is None
        ):
            raise ValueError("invalid_publication_asset_id")
        return value


class DashboardPublicationAuditStore(Protocol):
    def append(self, event: DashboardPublicationAuditEvent) -> None: ...


@dataclass(frozen=True, slots=True)
class DashboardPublicationAuditServices:
    identity_verifier: IapIdentityVerifier
    audit_store: DashboardPublicationAuditStore
