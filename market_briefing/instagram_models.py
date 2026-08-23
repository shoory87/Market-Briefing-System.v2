from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import re
from typing import Literal, Mapping

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .errors import MarketBriefingError
from .publication_models import PublicationIdentity, PublicationPackage


InstagramLayout = Literal["4x5", "1x1", "9x16"]
InstagramCardRole = Literal[
    "cover",
    "judgment",
    "liquidity",
    "context",
    "checkpoints",
]
_MODEL_CONFIG = ConfigDict(extra="forbid", frozen=True)
_SAFE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,255}")
_SHA256 = re.compile(r"[a-f0-9]{64}")
_LAYOUT_DIMENSIONS: dict[str, tuple[int, int]] = {
    "4x5": (1080, 1350),
    "1x1": (1080, 1080),
    "9x16": (1080, 1920),
}
_ELIGIBLE_BRIEFING_TYPES = {
    "weekly_strategy_report",
    "monthly_strategy_report",
}


class InstagramContractError(MarketBriefingError):
    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


class InstagramCard(BaseModel):
    model_config = _MODEL_CONFIG

    card_id: str = Field(min_length=1, max_length=120)
    sequence: int = Field(ge=1, le=5)
    role: InstagramCardRole
    eyebrow: str = Field(min_length=1, max_length=80)
    title: str = Field(min_length=1, max_length=180)
    body: str = Field(min_length=1, max_length=1200)
    bullets: tuple[str, ...] = Field(default=(), max_length=5)
    source_labels: tuple[str, ...] = Field(default=(), max_length=8)
    alt_text: str = Field(min_length=1, max_length=1000)

    @field_validator("card_id")
    @classmethod
    def validate_card_id(cls, value: str) -> str:
        if _SAFE_ID.fullmatch(value) is None:
            raise ValueError("invalid_card_id")
        return value


class InstagramEditorial(BaseModel):
    model_config = _MODEL_CONFIG

    cards: tuple[InstagramCard, ...] = Field(min_length=3, max_length=5)
    caption: str = Field(min_length=1, max_length=2200)
    hashtags: tuple[str, ...] = Field(min_length=1, max_length=15)
    disclosure: str = Field(min_length=1, max_length=1000)

    @model_validator(mode="after")
    def validate_cards(self) -> InstagramEditorial:
        sequences = tuple(card.sequence for card in self.cards)
        if len(set(sequences)) != len(sequences):
            raise ValueError("duplicate_card_sequence")
        if sequences != tuple(range(1, len(self.cards) + 1)):
            raise ValueError("invalid_card_sequence")
        ids = tuple(card.card_id for card in self.cards)
        if len(set(ids)) != len(ids):
            raise ValueError("duplicate_card_id")
        return self


class InstagramPackage(BaseModel):
    model_config = _MODEL_CONFIG

    schema_version: Literal["instagram_package.v1"]
    base_identity: PublicationIdentity
    renderer_version: str = Field(min_length=1, max_length=120)
    layouts: tuple[InstagramLayout, ...]
    editorial: InstagramEditorial
    package_hash: str

    @field_validator("layouts")
    @classmethod
    def validate_layouts(
        cls,
        value: tuple[InstagramLayout, ...],
    ) -> tuple[InstagramLayout, ...]:
        if value != ("4x5", "1x1", "9x16"):
            raise ValueError("invalid_instagram_layouts")
        return value

    @field_validator("package_hash")
    @classmethod
    def validate_package_hash(cls, value: str) -> str:
        if _SHA256.fullmatch(value) is None:
            raise ValueError("invalid_package_hash")
        return value


class InstagramAsset(BaseModel):
    model_config = _MODEL_CONFIG

    asset_id: str = Field(min_length=1, max_length=120)
    kind: Literal[
        "card_png",
        "caption",
        "hashtags",
        "alt_text",
        "package_zip",
        "package_json",
    ]
    object_key: str = Field(min_length=1, max_length=1024)
    mime_type: str = Field(min_length=1, max_length=120)
    checksum: str
    generation_status: Literal["GENERATED", "FAILED"]
    qa_status: Literal["QA_PASS", "NEEDS_REVIEW", "FAILED"]
    layout: InstagramLayout | None = None
    sequence: int | None = Field(default=None, ge=1, le=5)
    width: int | None = Field(default=None, ge=1, le=10000)
    height: int | None = Field(default=None, ge=1, le=10000)

    @field_validator("asset_id")
    @classmethod
    def validate_asset_id(cls, value: str) -> str:
        if _SAFE_ID.fullmatch(value) is None:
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
        if _SHA256.fullmatch(value) is None:
            raise ValueError("invalid_asset_checksum")
        return value

    @model_validator(mode="after")
    def validate_dimensions(self) -> InstagramAsset:
        if self.kind == "card_png":
            if (
                self.layout is None
                or self.sequence is None
                or self.width is None
                or self.height is None
                or (self.width, self.height)
                != layout_dimensions(self.layout)
            ):
                raise ValueError("invalid_layout_dimensions")
        elif any(
            value is not None
            for value in (
                self.layout,
                self.sequence,
                self.width,
                self.height,
            )
        ):
            raise ValueError("unexpected_asset_dimensions")
        return self


class InstagramManifest(BaseModel):
    model_config = _MODEL_CONFIG

    schema_version: Literal["instagram_manifest.v1"]
    base_identity: PublicationIdentity
    status: Literal["QA_PASS", "NEEDS_REVIEW", "FAILED"]
    immutable_prefix: str = Field(min_length=1, max_length=1024)
    package_checksum: str
    assets: tuple[InstagramAsset, ...] = Field(min_length=1, max_length=64)

    @field_validator("immutable_prefix")
    @classmethod
    def validate_prefix(cls, value: str) -> str:
        if not _is_safe_object_key(value):
            raise ValueError("invalid_immutable_prefix")
        return value

    @field_validator("package_checksum")
    @classmethod
    def validate_package_checksum(cls, value: str) -> str:
        if _SHA256.fullmatch(value) is None:
            raise ValueError("invalid_package_checksum")
        return value

    @model_validator(mode="after")
    def validate_assets(self) -> InstagramManifest:
        identity = self.base_identity
        base_suffix = "/".join(
            (
                identity.date_kst.isoformat(),
                identity.briefing_type,
                identity.namespace,
                identity.content_hash,
                "instagram",
            )
        )
        marker = base_suffix + "/"
        if self.immutable_prefix.startswith(marker):
            tail = self.immutable_prefix.removeprefix(marker)
        elif marker in self.immutable_prefix:
            tail = self.immutable_prefix.split(marker, maxsplit=1)[1]
        else:
            raise ValueError("invalid_immutable_prefix")
        tail_parts = tail.split("/")
        if (
            len(tail_parts) != 2
            or _SAFE_ID.fullmatch(tail_parts[0]) is None
            or _SHA256.fullmatch(tail_parts[1]) is None
        ):
            raise ValueError("invalid_immutable_prefix")
        prefix = self.immutable_prefix + "/"
        if any(not asset.object_key.startswith(prefix) for asset in self.assets):
            raise ValueError("asset_outside_immutable_prefix")
        ids = tuple(asset.asset_id for asset in self.assets)
        if len(set(ids)) != len(ids):
            raise ValueError("duplicate_asset_id")
        if self.status == "QA_PASS" and any(
            asset.qa_status != "QA_PASS"
            or asset.generation_status != "GENERATED"
            for asset in self.assets
        ):
            raise ValueError("invalid_manifest_status")
        return self


def layout_dimensions(layout: str) -> tuple[int, int]:
    try:
        return _LAYOUT_DIMENSIONS[layout]
    except KeyError as exc:
        raise ValueError("invalid_instagram_layout") from exc


def validate_instagram_eligibility(package: PublicationPackage) -> None:
    if package.identity.briefing_type not in _ELIGIBLE_BRIEFING_TYPES:
        raise InstagramContractError("unsupported_briefing_type")
    if not package.safety.facts_locked:
        raise InstagramContractError("facts_not_locked")
    if package.safety.unresolved_blocks:
        raise InstagramContractError("unresolved_block")
    if not package.safety.publish_eligible:
        raise InstagramContractError("publication_not_eligible")


def canonical_instagram_hash(
    payload: Mapping[str, object] | BaseModel,
) -> str:
    normalized: object = (
        payload.model_dump(mode="json")
        if isinstance(payload, BaseModel)
        else deepcopy(dict(payload))
    )
    if not isinstance(normalized, dict):
        raise TypeError("instagram payload must be an object")
    normalized.pop("package_hash", None)
    encoded = json.dumps(
        normalized,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _is_safe_object_key(value: str) -> bool:
    segments = value.split("/")
    return bool(
        value
        and not value.startswith("/")
        and not value.endswith("/")
        and "\\" not in value
        and ".." not in segments
        and all(segments)
    )
