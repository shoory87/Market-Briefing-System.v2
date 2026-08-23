from __future__ import annotations

from datetime import datetime
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


SubscriberStatus = Literal["PENDING", "ACTIVE", "SUSPENDED", "REVOKED"]

_MODEL_CONFIG = ConfigDict(extra="forbid", frozen=True)
_SAFE_ID_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,255}")
_SHA256_PATTERN = re.compile(r"[0-9a-f]{64}")


def _validate_safe_id(value: str, field_name: str) -> str:
    if _SAFE_ID_PATTERN.fullmatch(value) is None:
        raise ValueError(f"invalid_{field_name}")
    return value


def _validate_sha256(value: str, field_name: str) -> str:
    if _SHA256_PATTERN.fullmatch(value) is None:
        raise ValueError(f"invalid_{field_name}")
    return value


def _validate_timezone_aware(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("timezone_aware_required")
    return value


class InviteExchangeForm(BaseModel):
    model_config = _MODEL_CONFIG

    token: str = Field(min_length=3, max_length=1024)
    consent_version: str = Field(min_length=1, max_length=120)
    csrf_token: str = Field(default="", max_length=128)


class SubscriberRecord(BaseModel):
    model_config = _MODEL_CONFIG

    subscriber_id: str = Field(min_length=1, max_length=256)
    display_label: str = Field(min_length=1, max_length=200)
    status: SubscriberStatus
    access_expires_at: datetime
    consent_version: str | None = Field(default=None, min_length=1, max_length=120)

    @field_validator("subscriber_id")
    @classmethod
    def validate_subscriber_id(cls, value: str) -> str:
        return _validate_safe_id(value, "subscriber_id")

    @field_validator("access_expires_at")
    @classmethod
    def validate_access_expires_at(cls, value: datetime) -> datetime:
        return _validate_timezone_aware(value)


class SubscriberInvite(BaseModel):
    model_config = _MODEL_CONFIG

    invite_id: str = Field(min_length=1, max_length=256)
    subscriber_id: str = Field(min_length=1, max_length=256)
    key_id: str = Field(min_length=1, max_length=256)
    purpose: Literal["initial_login", "re_login"]
    expires_at: datetime
    consumed_at: datetime | None = None
    revoked_at: datetime | None = None

    @field_validator("invite_id", "subscriber_id", "key_id")
    @classmethod
    def validate_ids(cls, value: str, info: object) -> str:
        return _validate_safe_id(value, info.field_name)

    @field_validator("expires_at", "consumed_at", "revoked_at")
    @classmethod
    def validate_datetimes(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return value
        return _validate_timezone_aware(value)


class SubscriberSession(BaseModel):
    model_config = _MODEL_CONFIG

    session_id: str = Field(min_length=1, max_length=256)
    subscriber_id: str = Field(min_length=1, max_length=256)
    key_id: str = Field(min_length=1, max_length=256)
    created_at: datetime
    expires_at: datetime
    revoked_at: datetime | None = None
    session_epoch: int = Field(ge=0)

    @field_validator("session_id", "subscriber_id", "key_id")
    @classmethod
    def validate_ids(cls, value: str, info: object) -> str:
        return _validate_safe_id(value, info.field_name)

    @field_validator("created_at", "expires_at", "revoked_at")
    @classmethod
    def validate_datetimes(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return value
        return _validate_timezone_aware(value)


class SubscriberWebApproval(BaseModel):
    model_config = _MODEL_CONFIG

    approval_id: str = Field(min_length=1, max_length=256)
    content_hash: str
    manifest_checksum: str
    package_checksum: str
    html_checksum: str
    pdf_checksum: str
    approved_by: str = Field(min_length=1, max_length=256)
    approved_at: datetime

    @field_validator("approval_id", "approved_by")
    @classmethod
    def validate_ids(cls, value: str, info: object) -> str:
        return _validate_safe_id(value, info.field_name)

    @field_validator(
        "content_hash",
        "manifest_checksum",
        "package_checksum",
        "html_checksum",
        "pdf_checksum",
    )
    @classmethod
    def validate_checksums(cls, value: str, info: object) -> str:
        return _validate_sha256(value, info.field_name)

    @field_validator("approved_at")
    @classmethod
    def validate_approved_at(cls, value: datetime) -> datetime:
        return _validate_timezone_aware(value)


class SubscriberRelease(BaseModel):
    model_config = _MODEL_CONFIG

    issue_id: str = Field(min_length=1, max_length=256)
    public_version_id: str = Field(min_length=1, max_length=256)
    content_hash: str
    approval_id: str = Field(min_length=1, max_length=256)
    state: Literal[
        "PENDING", "PUBLISHED", "WITHDRAWING", "WITHDRAWN", "SUPERSEDED", "FAILED"
    ]
    published_at: datetime | None = None
    withdrawn_at: datetime | None = None
    replacement_version_id: str | None = Field(default=None, min_length=1, max_length=256)

    @field_validator("issue_id", "public_version_id", "approval_id", "replacement_version_id")
    @classmethod
    def validate_ids(cls, value: str | None, info: object) -> str | None:
        if value is None:
            return value
        return _validate_safe_id(value, info.field_name)

    @field_validator("content_hash")
    @classmethod
    def validate_content_hash(cls, value: str) -> str:
        return _validate_sha256(value, "content_hash")

    @field_validator("published_at", "withdrawn_at")
    @classmethod
    def validate_datetimes(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return value
        return _validate_timezone_aware(value)
