from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from datetime import date, datetime
import hashlib
import json
import re
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)


_MODEL_CONFIG = ConfigDict(extra="forbid", frozen=True)
_SHA256_PATTERN = re.compile(r"[0-9a-f]{64}")
_SAFE_SEGMENT_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,255}")
_BRIEFING_TYPES = {
    "morning_briefing",
    "morning_intraday_briefing",
    "afternoon_briefing",
    "afternoon_intraday_briefing",
    "closing_briefing",
    "weekend_news_briefing",
    "weekly_strategy_report",
    "monthly_strategy_report",
    "after_hours_briefing",
}


class _FrozenDict(dict[str, str]):
    def _immutable(self, *args: object, **kwargs: object) -> None:
        del args, kwargs
        raise TypeError("frozen_mapping")

    __setitem__ = _immutable
    __delitem__ = _immutable
    __ior__ = _immutable
    clear = _immutable
    pop = _immutable
    popitem = _immutable
    setdefault = _immutable
    update = _immutable


class PublicationSource(BaseModel):
    model_config = _MODEL_CONFIG

    label: str = Field(min_length=1, max_length=200)
    title: str = Field(min_length=1, max_length=500)
    url: str | None = Field(default=None, max_length=2048)
    source_tier: str = Field(default="S", min_length=1, max_length=40)
    verification_status: str = Field(
        default="confirmed",
        min_length=1,
        max_length=80,
    )


class PublicationSection(BaseModel):
    model_config = _MODEL_CONFIG

    section_id: str = Field(min_length=1, max_length=120)
    title: str = Field(min_length=1, max_length=300)
    lines: tuple[str, ...] = Field(min_length=1, max_length=30)
    analyst_comment: str | None = Field(default=None, max_length=4000)
    data_refs: tuple[str, ...] = Field(default=(), max_length=100)

    @field_validator("section_id")
    @classmethod
    def validate_section_id(cls, value: str) -> str:
        if _SAFE_SEGMENT_PATTERN.fullmatch(value) is None:
            raise ValueError("invalid_section_id")
        return value


class PublicationEditorial(BaseModel):
    model_config = _MODEL_CONFIG

    title: str = Field(min_length=1, max_length=500)
    summary: str = Field(min_length=1, max_length=4000)
    market_character: str = Field(min_length=1, max_length=4000)
    core_judgment: str = Field(min_length=1, max_length=8000)
    liquidity_quality: str | None = Field(default=None, max_length=4000)
    base_case: str | None = Field(default=None, max_length=4000)
    risk_case: str | None = Field(default=None, max_length=4000)
    checkpoints: tuple[str, ...] = Field(default=(), max_length=20)
    sections: tuple[PublicationSection, ...] = Field(min_length=1, max_length=30)
    sources: tuple[PublicationSource, ...] = Field(default=(), max_length=100)
    disclosure: str = Field(min_length=1, max_length=1000)


class PublicationSafety(BaseModel):
    model_config = _MODEL_CONFIG

    facts_locked: bool
    quality_score: int = Field(ge=0, le=100)
    professional_score: int = Field(ge=0, le=100)
    analyst_score: int = Field(ge=0, le=100)
    unresolved_blocks: tuple[str, ...] = Field(default=(), max_length=100)
    publish_eligible: bool

    @model_validator(mode="after")
    def validate_publish_eligibility(self) -> PublicationSafety:
        if self.publish_eligible and (
            not self.facts_locked or self.unresolved_blocks
        ):
            raise ValueError("invalid_publish_eligibility")
        return self


class PublicationIdentity(BaseModel):
    model_config = _MODEL_CONFIG

    schema_version: Literal["publication_package.v1"]
    date_kst: date
    briefing_type: str
    namespace: str
    package_version: str = Field(min_length=1, max_length=120)
    created_at: datetime
    source_artifact_hashes: dict[str, str] = Field(min_length=1, max_length=100)
    content_hash: str

    @field_validator("briefing_type")
    @classmethod
    def validate_briefing_type(cls, value: str) -> str:
        if value not in _BRIEFING_TYPES:
            raise ValueError("invalid_briefing_type")
        return value

    @field_validator("namespace")
    @classmethod
    def validate_namespace(cls, value: str) -> str:
        if _SAFE_SEGMENT_PATTERN.fullmatch(value) is None:
            raise ValueError("invalid_namespace")
        return value

    @field_validator("source_artifact_hashes")
    @classmethod
    def validate_source_hashes(cls, value: dict[str, str]) -> dict[str, str]:
        for filename, digest in value.items():
            if (
                _SAFE_SEGMENT_PATTERN.fullmatch(filename) is None
                or _SHA256_PATTERN.fullmatch(digest) is None
            ):
                raise ValueError("invalid_source_artifact_hash")
        return _FrozenDict(value)

    @field_validator("content_hash")
    @classmethod
    def validate_content_hash(cls, value: str) -> str:
        if _SHA256_PATTERN.fullmatch(value) is None:
            raise ValueError("invalid_content_hash")
        return value


class PublicationAsset(BaseModel):
    model_config = _MODEL_CONFIG

    channel: Literal["html", "pdf", "instagram", "youtube", "email", "web"]
    asset_id: str
    format: str = Field(min_length=1, max_length=40)
    object_key: str = Field(min_length=1, max_length=1024)
    mime_type: str = Field(min_length=1, max_length=120)
    checksum: str
    generation_status: Literal["GENERATED", "FAILED"]
    qa_status: Literal["QA_PASS", "NEEDS_REVIEW", "FAILED"]
    width: int | None = Field(default=None, ge=1, le=10000)
    height: int | None = Field(default=None, ge=1, le=10000)
    page_count: int | None = Field(default=None, ge=1, le=10000)

    @field_validator("asset_id")
    @classmethod
    def validate_asset_id(cls, value: str) -> str:
        if _SAFE_SEGMENT_PATTERN.fullmatch(value) is None:
            raise ValueError("invalid_asset_id")
        return value

    @field_validator("object_key")
    @classmethod
    def validate_object_key(cls, value: str) -> str:
        if not _is_safe_object_key(value):
            raise ValueError("invalid_asset_object_key")
        return value

    @field_validator("checksum")
    @classmethod
    def validate_checksum(cls, value: str) -> str:
        if _SHA256_PATTERN.fullmatch(value) is None:
            raise ValueError("invalid_asset_checksum")
        return value


class PublicationPackage(BaseModel):
    model_config = _MODEL_CONFIG

    identity: PublicationIdentity
    editorial: PublicationEditorial
    safety: PublicationSafety
    channel_assets: tuple[PublicationAsset, ...] = ()


class PublicationManifest(BaseModel):
    model_config = _MODEL_CONFIG

    schema_version: Literal["publication_manifest.v1"]
    identity: PublicationIdentity
    status: Literal[
        "GENERATED",
        "QA_PASS",
        "NEEDS_REVIEW",
        "APPROVED",
        "PUBLISHED",
        "FAILED",
    ]
    immutable_prefix: str = Field(min_length=1, max_length=1024)
    package_checksum: str
    assets: tuple[PublicationAsset, ...] = Field(min_length=1, max_length=100)

    @field_validator("immutable_prefix")
    @classmethod
    def validate_immutable_prefix(cls, value: str) -> str:
        if not _is_safe_object_key(value):
            raise ValueError("invalid_immutable_prefix")
        return value.rstrip("/")

    @field_validator("package_checksum")
    @classmethod
    def validate_package_checksum(cls, value: str) -> str:
        if _SHA256_PATTERN.fullmatch(value) is None:
            raise ValueError("invalid_package_checksum")
        return value

    @model_validator(mode="after")
    def validate_asset_prefixes(self) -> PublicationManifest:
        expected_suffix = "/".join(
            (
                self.identity.date_kst.isoformat(),
                self.identity.briefing_type,
                self.identity.namespace,
                self.identity.content_hash,
            )
        )
        if not (
            self.immutable_prefix == expected_suffix
            or self.immutable_prefix.endswith("/" + expected_suffix)
        ):
            raise ValueError("invalid_immutable_prefix")
        prefix = self.immutable_prefix + "/"
        if any(not asset.object_key.startswith(prefix) for asset in self.assets):
            raise ValueError("asset_outside_immutable_prefix")
        if len({asset.asset_id for asset in self.assets}) != len(self.assets):
            raise ValueError("duplicate_asset_id")
        return self


def canonical_content_hash(payload: Mapping[str, object] | BaseModel) -> str:
    if isinstance(payload, BaseModel):
        normalized: object = payload.model_dump(mode="json")
    else:
        normalized = deepcopy(dict(payload))
    if not isinstance(normalized, dict):
        raise TypeError("publication payload must be an object")
    normalized.pop("channel_assets", None)
    identity = normalized.get("identity")
    if isinstance(identity, dict):
        identity.pop("created_at", None)
        identity.pop("content_hash", None)
    canonical = json.dumps(
        normalized,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=_json_default,
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def _json_default(value: object) -> str:
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    raise TypeError(f"unsupported canonical JSON value: {type(value).__name__}")


def _is_safe_object_key(value: str) -> bool:
    segments = value.split("/")
    return bool(
        value
        and not value.startswith("/")
        and not value.endswith("/")
        and "\\" not in value
        and ".." not in segments
        and all(segment for segment in segments)
    )
