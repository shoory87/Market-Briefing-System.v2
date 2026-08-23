"""Typed, bounded metadata carried with verified Core asset bytes."""
from __future__ import annotations

import base64
from dataclasses import dataclass
import hashlib
import hmac
import json
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


SUBSCRIBER_ASSET_METADATA_HEADER = "X-Subscriber-Asset-Metadata"
_MAX_ENCODED_METADATA_BYTES = 8_192
_MAX_DECODED_METADATA_BYTES = 6_144
_ENCODED_PATTERN = re.compile(r"[A-Za-z0-9_-]+")


class SubscriberAssetMetadata(BaseModel):
    """Release identity and verified asset facts; never reconstructed by Web."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    issue_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,255}$")
    public_version_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,255}$")
    release_state: Literal["PUBLISHED"]
    asset_id: Literal["html", "pdf"]
    mime_type: Literal["text/html; charset=utf-8", "application/pdf"]
    checksum: str = Field(pattern=r"^[a-f0-9]{64}$")
    content_length: int = Field(ge=1, le=50 * 1024 * 1024)
    filename: str = Field(min_length=6, max_length=261, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*\.(?:html|pdf)$")
    title: str = Field(min_length=1, max_length=300)
    disclosure: str = Field(min_length=1, max_length=2_000)

    @model_validator(mode="after")
    def bind_asset_fields(self) -> "SubscriberAssetMetadata":
        expected_mime = (
            "text/html; charset=utf-8" if self.asset_id == "html" else "application/pdf"
        )
        expected_filename = f"{self.public_version_id}.{self.asset_id}"
        if self.mime_type != expected_mime or self.filename != expected_filename:
            raise ValueError("invalid_subscriber_asset_binding")
        return self


@dataclass(frozen=True, slots=True)
class SubscriberAssetHandoff:
    public_version_id: str
    asset_id: Literal["html", "pdf"]
    payload: bytes


def valid_subscriber_asset_handoff(
    identity: SubscriberAssetMetadata | None,
    handoff: SubscriberAssetHandoff,
) -> bool:
    if identity is None:
        return False
    return bool(
        identity.public_version_id == handoff.public_version_id
        and identity.asset_id == handoff.asset_id
        and identity.content_length == len(handoff.payload)
        and hmac.compare_digest(
            identity.checksum,
            hashlib.sha256(handoff.payload).hexdigest(),
        )
    )


def encode_subscriber_asset_metadata(metadata: SubscriberAssetMetadata) -> str:
    raw = json.dumps(
        metadata.model_dump(mode="json"),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    if len(raw) > _MAX_DECODED_METADATA_BYTES:
        raise ValueError("subscriber_asset_metadata_too_large")
    encoded = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    if len(encoded) > _MAX_ENCODED_METADATA_BYTES:
        raise ValueError("subscriber_asset_metadata_too_large")
    return encoded


def decode_subscriber_asset_metadata(value: str) -> SubscriberAssetMetadata:
    if (
        not isinstance(value, str)
        or not 1 <= len(value) <= _MAX_ENCODED_METADATA_BYTES
        or _ENCODED_PATTERN.fullmatch(value) is None
    ):
        raise ValueError("invalid_subscriber_asset_metadata")
    try:
        raw = base64.b64decode(
            value + "=" * (-len(value) % 4), altchars=b"-_", validate=True
        )
        if len(raw) > _MAX_DECODED_METADATA_BYTES:
            raise ValueError("invalid_subscriber_asset_metadata")
        return SubscriberAssetMetadata.model_validate_json(raw)
    except Exception:
        pass
    raise ValueError("invalid_subscriber_asset_metadata")
