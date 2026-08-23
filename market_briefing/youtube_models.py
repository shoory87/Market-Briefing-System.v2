from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import re
from typing import Literal, Mapping

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .errors import MarketBriefingError
from .publication_models import PublicationIdentity, PublicationPackage


YouTubeSegmentRole = Literal[
    "opening",
    "market_character",
    "judgment",
    "liquidity",
    "context",
    "base_case",
    "risk_case",
    "checkpoints",
    "disclosure",
]
YouTubeTransitionId = Literal[
    "opening_context",
    "market_bridge",
    "evidence_bridge",
    "scenario_bridge",
    "checkpoint_bridge",
    "closing_check",
    "short_hook",
    "short_bridge",
    "short_close",
]
_MODEL_CONFIG = ConfigDict(extra="forbid", frozen=True)
_SAFE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,255}")
_SHA256 = re.compile(r"[a-f0-9]{64}")
_TIMECODE = re.compile(r"\d{2}:\d{2}")
_ELIGIBLE_BRIEFING_TYPES = {
    "weekly_strategy_report",
    "monthly_strategy_report",
}
_MIN_APPROVED_FACT_CHARACTERS = 1200
_YOUTUBE_ASSET_CONTRACT = {
    "youtube-package-json": (
        "package_json",
        "youtube_package.json",
        "application/json",
    ),
    "long-script": (
        "long_script",
        "long_script.md",
        "text/markdown; charset=utf-8",
    ),
    "shorts-script": (
        "shorts_script",
        "shorts_script.md",
        "text/markdown; charset=utf-8",
    ),
    "video-prompt": (
        "video_prompt",
        "video_prompt.md",
        "text/markdown; charset=utf-8",
    ),
    "youtube-package-zip": (
        "package_zip",
        "youtube-package.zip",
        "application/zip",
    ),
}


class YouTubeContractError(MarketBriefingError):
    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


class YouTubeDurationProfile(BaseModel):
    model_config = _MODEL_CONFIG

    profile_id: Literal["ko-spoken-chars.v1"]
    chars_per_second: Literal[4]


class YouTubeFact(BaseModel):
    model_config = _MODEL_CONFIG

    fact_id: str = Field(min_length=1, max_length=120)
    source_path: str = Field(min_length=1, max_length=300)
    text: str = Field(min_length=1, max_length=8000)
    source_labels: tuple[str, ...] = Field(default=(), max_length=8)
    data_refs: tuple[str, ...] = Field(default=(), max_length=100)

    @field_validator("fact_id", "source_path")
    @classmethod
    def validate_safe_id(cls, value: str) -> str:
        if _SAFE_ID.fullmatch(value) is None:
            raise ValueError("invalid_youtube_fact_id")
        return value

    @field_validator("source_labels", "data_refs")
    @classmethod
    def validate_unique_values(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if len(set(value)) != len(value):
            raise ValueError("duplicate_youtube_reference")
        return value


class YouTubeSegment(BaseModel):
    model_config = _MODEL_CONFIG

    segment_id: str = Field(min_length=1, max_length=120)
    sequence: int = Field(ge=1, le=64)
    role: YouTubeSegmentRole
    fact_ids: tuple[str, ...] = Field(min_length=1, max_length=20)
    transition_id: YouTubeTransitionId
    estimated_seconds: int = Field(ge=1, le=180)

    @field_validator("segment_id")
    @classmethod
    def validate_segment_id(cls, value: str) -> str:
        if _SAFE_ID.fullmatch(value) is None:
            raise ValueError("invalid_youtube_segment_id")
        return value

    @field_validator("fact_ids")
    @classmethod
    def validate_fact_ids(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if len(set(value)) != len(value):
            raise ValueError("duplicate_segment_fact")
        return value


class YouTubeScript(BaseModel):
    model_config = _MODEL_CONFIG

    estimated_seconds: int = Field(ge=1, le=480)
    segments: tuple[YouTubeSegment, ...] = Field(min_length=1, max_length=64)

    @model_validator(mode="after")
    def validate_script(self) -> YouTubeScript:
        sequences = tuple(segment.sequence for segment in self.segments)
        if sequences != tuple(range(1, len(self.segments) + 1)):
            raise ValueError("invalid_youtube_segment_sequence")
        ids = tuple(segment.segment_id for segment in self.segments)
        if len(set(ids)) != len(ids):
            raise ValueError("duplicate_youtube_segment_id")
        if sum(segment.estimated_seconds for segment in self.segments) != self.estimated_seconds:
            raise ValueError("invalid_youtube_duration_sum")
        return self


class YouTubeChapter(BaseModel):
    model_config = _MODEL_CONFIG

    chapter_id: str = Field(min_length=1, max_length=120)
    sequence: int = Field(ge=1, le=32)
    start_seconds: int = Field(ge=0, le=480)
    timecode: str
    title: str = Field(min_length=1, max_length=180)
    segment_ids: tuple[str, ...] = Field(min_length=1, max_length=32)

    @field_validator("chapter_id")
    @classmethod
    def validate_chapter_id(cls, value: str) -> str:
        if _SAFE_ID.fullmatch(value) is None:
            raise ValueError("invalid_youtube_chapter_id")
        return value

    @field_validator("timecode")
    @classmethod
    def validate_timecode_pattern(cls, value: str) -> str:
        if _TIMECODE.fullmatch(value) is None:
            raise ValueError("invalid_youtube_timecode")
        return value

    @model_validator(mode="after")
    def validate_timecode_value(self) -> YouTubeChapter:
        if self.timecode != format_youtube_timecode(self.start_seconds):
            raise ValueError("invalid_youtube_timecode")
        if len(set(self.segment_ids)) != len(self.segment_ids):
            raise ValueError("duplicate_chapter_segment")
        return self


class YouTubeSceneSuggestion(BaseModel):
    model_config = _MODEL_CONFIG

    scene_id: str = Field(min_length=1, max_length=120)
    sequence: int = Field(ge=1, le=64)
    segment_id: str = Field(min_length=1, max_length=120)
    broll_category: Literal[
        "market_board",
        "data_chart",
        "industry_facility",
        "calendar",
        "source_card",
        "neutral_background",
    ]
    chart_data_refs: tuple[str, ...] = Field(default=(), max_length=20)

    @field_validator("scene_id", "segment_id")
    @classmethod
    def validate_scene_ids(cls, value: str) -> str:
        if _SAFE_ID.fullmatch(value) is None:
            raise ValueError("invalid_youtube_scene_id")
        return value

    @field_validator("chart_data_refs")
    @classmethod
    def validate_chart_refs(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if len(set(value)) != len(value):
            raise ValueError("duplicate_chart_data_ref")
        return value


class YouTubeEditorial(BaseModel):
    model_config = _MODEL_CONFIG

    facts: tuple[YouTubeFact, ...] = Field(min_length=1, max_length=256)
    title_candidates: tuple[str, ...] = Field(min_length=3, max_length=3)
    thumbnail_candidates: tuple[str, ...] = Field(min_length=2, max_length=3)
    description: str = Field(min_length=1, max_length=5000)
    long_script: YouTubeScript
    shorts_script: YouTubeScript
    chapters: tuple[YouTubeChapter, ...] = Field(min_length=1, max_length=32)
    pinned_comment: str = Field(min_length=1, max_length=1500)
    scenes: tuple[YouTubeSceneSuggestion, ...] = Field(min_length=1, max_length=64)
    source_labels: tuple[str, ...] = Field(default=(), max_length=20)
    disclosure: str = Field(min_length=1, max_length=1000)

    @field_validator("title_candidates")
    @classmethod
    def validate_title_candidates(
        cls,
        value: tuple[str, ...],
    ) -> tuple[str, ...]:
        if any(not item or len(item) > 180 for item in value):
            raise ValueError("invalid_youtube_title_length")
        return value

    @field_validator("thumbnail_candidates")
    @classmethod
    def validate_thumbnail_candidates(
        cls,
        value: tuple[str, ...],
    ) -> tuple[str, ...]:
        if any(not item or len(item) > 60 for item in value):
            raise ValueError("invalid_youtube_thumbnail_length")
        return value

    @field_validator("source_labels")
    @classmethod
    def validate_source_labels(
        cls,
        value: tuple[str, ...],
    ) -> tuple[str, ...]:
        if any(not item or len(item) > 300 for item in value):
            raise ValueError("invalid_youtube_source_label")
        if len(set(value)) != len(value):
            raise ValueError("duplicate_youtube_source_label")
        return value

    @model_validator(mode="after")
    def validate_editorial(self) -> YouTubeEditorial:
        if len(set(self.title_candidates)) != len(self.title_candidates):
            raise ValueError("duplicate_youtube_title")
        if len(set(self.thumbnail_candidates)) != len(self.thumbnail_candidates):
            raise ValueError("duplicate_youtube_thumbnail")
        fact_map = {fact.fact_id: fact for fact in self.facts}
        if len(fact_map) != len(self.facts):
            raise ValueError("duplicate_youtube_fact_id")
        long_ids = {segment.segment_id for segment in self.long_script.segments}
        short_ids = {segment.segment_id for segment in self.shorts_script.segments}
        if long_ids & short_ids:
            raise ValueError("duplicate_youtube_segment_id")
        all_segments = {
            segment.segment_id: segment
            for segment in (*self.long_script.segments, *self.shorts_script.segments)
        }
        if any(
            fact_id not in fact_map
            for segment in all_segments.values()
            for fact_id in segment.fact_ids
        ):
            raise ValueError("unknown_youtube_fact_id")
        if not 300 <= self.long_script.estimated_seconds <= 480:
            raise ValueError("invalid_youtube_long_duration")
        if not 1 <= self.shorts_script.estimated_seconds <= 60:
            raise ValueError("invalid_youtube_shorts_duration")
        chapter_sequences = tuple(chapter.sequence for chapter in self.chapters)
        if chapter_sequences != tuple(range(1, len(self.chapters) + 1)):
            raise ValueError("invalid_youtube_chapter_sequence")
        starts = tuple(chapter.start_seconds for chapter in self.chapters)
        if not starts or starts[0] != 0 or any(
            left >= right for left, right in zip(starts, starts[1:])
        ):
            raise ValueError("invalid_youtube_chapter_start")
        chapter_segment_ids = tuple(
            segment_id
            for chapter in self.chapters
            for segment_id in chapter.segment_ids
        )
        if (
            set(chapter_segment_ids) != long_ids
            or len(chapter_segment_ids) != len(set(chapter_segment_ids))
        ):
            raise ValueError("invalid_youtube_chapter_segments")
        scene_sequences = tuple(scene.sequence for scene in self.scenes)
        if scene_sequences != tuple(range(1, len(self.scenes) + 1)):
            raise ValueError("invalid_youtube_scene_sequence")
        scene_ids = tuple(scene.scene_id for scene in self.scenes)
        if len(set(scene_ids)) != len(scene_ids):
            raise ValueError("duplicate_youtube_scene_id")
        for scene in self.scenes:
            segment = all_segments.get(scene.segment_id)
            if segment is None:
                raise ValueError("unknown_youtube_scene_segment")
            allowed_refs = {
                data_ref
                for fact_id in segment.fact_ids
                for data_ref in fact_map[fact_id].data_refs
            }
            if not set(scene.chart_data_refs) <= allowed_refs:
                raise ValueError("unknown_youtube_chart_data_ref")
        return self


class YouTubePackage(BaseModel):
    model_config = _MODEL_CONFIG

    schema_version: Literal["youtube_package.v1"]
    base_identity: PublicationIdentity
    adapter_version: str = Field(min_length=1, max_length=120)
    duration_profile: YouTubeDurationProfile
    editorial: YouTubeEditorial
    package_hash: str

    @field_validator("adapter_version")
    @classmethod
    def validate_adapter_version(cls, value: str) -> str:
        if _SAFE_ID.fullmatch(value) is None:
            raise ValueError("invalid_youtube_adapter_version")
        return value

    @field_validator("package_hash")
    @classmethod
    def validate_package_hash(cls, value: str) -> str:
        if _SHA256.fullmatch(value) is None:
            raise ValueError("invalid_youtube_package_hash")
        return value


class YouTubeAsset(BaseModel):
    model_config = _MODEL_CONFIG

    asset_id: str = Field(min_length=1, max_length=120)
    kind: Literal[
        "package_json",
        "long_script",
        "shorts_script",
        "video_prompt",
        "package_zip",
    ]
    object_key: str = Field(min_length=1, max_length=1024)
    mime_type: str = Field(min_length=1, max_length=120)
    checksum: str
    generation_status: Literal["GENERATED", "FAILED"]
    qa_status: Literal["QA_PASS", "NEEDS_REVIEW", "FAILED"]

    @field_validator("asset_id")
    @classmethod
    def validate_asset_id(cls, value: str) -> str:
        if _SAFE_ID.fullmatch(value) is None:
            raise ValueError("invalid_youtube_asset_id")
        return value

    @field_validator("object_key")
    @classmethod
    def validate_object_key(cls, value: str) -> str:
        if not _is_safe_object_key(value):
            raise ValueError("invalid_youtube_object_key")
        return value

    @field_validator("checksum")
    @classmethod
    def validate_checksum(cls, value: str) -> str:
        if _SHA256.fullmatch(value) is None:
            raise ValueError("invalid_youtube_checksum")
        return value


class YouTubeManifest(BaseModel):
    model_config = _MODEL_CONFIG

    schema_version: Literal["youtube_manifest.v1"]
    base_identity: PublicationIdentity
    status: Literal["QA_PASS", "NEEDS_REVIEW", "FAILED"]
    immutable_prefix: str = Field(min_length=1, max_length=1024)
    package_checksum: str
    assets: tuple[YouTubeAsset, ...] = Field(min_length=5, max_length=5)

    @field_validator("immutable_prefix")
    @classmethod
    def validate_prefix(cls, value: str) -> str:
        if not _is_safe_object_key(value):
            raise ValueError("invalid_youtube_immutable_prefix")
        return value

    @field_validator("package_checksum")
    @classmethod
    def validate_package_checksum(cls, value: str) -> str:
        if _SHA256.fullmatch(value) is None:
            raise ValueError("invalid_youtube_package_checksum")
        return value

    @model_validator(mode="after")
    def validate_manifest(self) -> YouTubeManifest:
        identity = self.base_identity
        marker = "/".join(
            (
                identity.date_kst.isoformat(),
                identity.briefing_type,
                identity.namespace,
                identity.content_hash,
                "youtube",
            )
        ) + "/"
        if self.immutable_prefix.startswith(marker):
            tail = self.immutable_prefix.removeprefix(marker)
        elif marker in self.immutable_prefix:
            tail = self.immutable_prefix.split(marker, maxsplit=1)[1]
        else:
            raise ValueError("invalid_youtube_immutable_prefix")
        tail_parts = tail.split("/")
        if (
            len(tail_parts) != 2
            or _SAFE_ID.fullmatch(tail_parts[0]) is None
            or _SHA256.fullmatch(tail_parts[1]) is None
        ):
            raise ValueError("invalid_youtube_immutable_prefix")
        prefix = self.immutable_prefix + "/"
        if any(not asset.object_key.startswith(prefix) for asset in self.assets):
            raise ValueError("youtube_asset_outside_prefix")
        asset_ids = tuple(asset.asset_id for asset in self.assets)
        if len(set(asset_ids)) != len(asset_ids):
            raise ValueError("duplicate_youtube_asset_id")
        if set(asset_ids) != set(_YOUTUBE_ASSET_CONTRACT):
            raise ValueError("invalid_youtube_asset_set")
        for asset in self.assets:
            kind, filename, mime_type = _YOUTUBE_ASSET_CONTRACT[asset.asset_id]
            if (
                asset.kind != kind
                or asset.object_key != prefix + filename
                or asset.mime_type != mime_type
            ):
                raise ValueError("invalid_youtube_asset_contract")
        if self.status == "QA_PASS" and any(
            asset.generation_status != "GENERATED" or asset.qa_status != "QA_PASS"
            for asset in self.assets
        ):
            raise ValueError("invalid_youtube_manifest_status")
        return self


def canonical_youtube_hash(payload: Mapping[str, object] | BaseModel) -> str:
    normalized: object = (
        payload.model_dump(mode="json")
        if isinstance(payload, BaseModel)
        else deepcopy(dict(payload))
    )
    if not isinstance(normalized, dict):
        raise TypeError("youtube payload must be an object")
    normalized.pop("package_hash", None)
    encoded = json.dumps(
        normalized,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def validate_youtube_eligibility(package: PublicationPackage) -> None:
    if package.identity.briefing_type not in _ELIGIBLE_BRIEFING_TYPES:
        raise YouTubeContractError("unsupported_briefing_type")
    if not package.safety.facts_locked:
        raise YouTubeContractError("facts_not_locked")
    if package.safety.unresolved_blocks:
        raise YouTubeContractError("unresolved_block")
    if not package.safety.publish_eligible:
        raise YouTubeContractError("publication_not_eligible")
    approved_characters = sum(
        len("".join(text.split())) for _, text in iter_youtube_fact_values(package)
    )
    if approved_characters < _MIN_APPROVED_FACT_CHARACTERS:
        raise YouTubeContractError("insufficient_youtube_facts")


def iter_youtube_fact_values(
    package: PublicationPackage,
) -> tuple[tuple[str, str], ...]:
    editorial = package.editorial
    values: list[tuple[str, str]] = [
        ("editorial.title", editorial.title),
        ("editorial.summary", editorial.summary),
        ("editorial.market_character", editorial.market_character),
        ("editorial.core_judgment", editorial.core_judgment),
    ]
    for name in ("liquidity_quality", "base_case", "risk_case"):
        value = getattr(editorial, name)
        if value:
            values.append((f"editorial.{name}", value))
    values.extend(
        (f"editorial.checkpoints.{index:02d}", text)
        for index, text in enumerate(editorial.checkpoints, start=1)
    )
    for section_index, section in enumerate(editorial.sections, start=1):
        base = f"editorial.sections.{section_index:02d}"
        values.append((base + ".title", section.title))
        values.extend(
            (base + f".lines.{line_index:02d}", text)
            for line_index, text in enumerate(section.lines, start=1)
        )
        if section.analyst_comment:
            values.append((base + ".analyst_comment", section.analyst_comment))
    values.append(("editorial.disclosure", editorial.disclosure))
    deduplicated: list[tuple[str, str]] = []
    seen: set[str] = set()
    for source_path, text in values:
        if text not in seen:
            seen.add(text)
            deduplicated.append((source_path, text))
    return tuple(deduplicated)


def format_youtube_timecode(seconds: int) -> str:
    minutes, remaining = divmod(seconds, 60)
    return f"{minutes:02d}:{remaining:02d}"


def _is_safe_object_key(value: str) -> bool:
    parts = value.split("/")
    return bool(
        value
        and not value.startswith("/")
        and not value.endswith("/")
        and "\\" not in value
        and ".." not in parts
        and all(parts)
    )
