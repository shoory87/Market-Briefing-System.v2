from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time
import hashlib
import json
from pathlib import Path
import re
from typing import Any
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .errors import MarketBriefingError
from .publication_models import (
    PublicationEditorial,
    PublicationIdentity,
    PublicationPackage,
    PublicationSafety,
    PublicationSection,
    canonical_content_hash,
)
from .publication_safety import safe_source_ref, validate_publication_text


_INPUT_MODEL_CONFIG = ConfigDict(extra="ignore", frozen=True)
_SAFE_NAMESPACE_SEGMENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,255}")
PUBLICATION_SOURCE_FILENAMES = (
    "scheduled_job_run_manifest.json",
    "durable_output_manifest.json",
    "structured_briefing.json",
    "final_briefing.json",
    "quality_review.json",
    "analyst_review.json",
)
_DISCLOSURE = "이 자료는 투자 판단을 위한 정보이며 투자 권유가 아닙니다."


class PublicationBuildError(MarketBriefingError):
    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


class _ScheduledManifest(BaseModel):
    model_config = _INPUT_MODEL_CONFIG

    briefing_type: str
    date_kst: date
    status: str
    durable_output_namespace: str
    started_at_utc: datetime | None = None


class _DurableManifest(BaseModel):
    model_config = _INPUT_MODEL_CONFIG

    briefing_type: str
    date_kst: date
    namespace: str
    status: str


class _StructuredAnalystTake(BaseModel):
    model_config = _INPUT_MODEL_CONFIG

    market_character: str = Field(min_length=1)
    core_judgment: str = Field(min_length=1)
    liquidity_quality: str | None = None
    base_case: str | None = None
    risk_case: str | None = None
    next_checkpoints: tuple[str, ...] = ()
    next_week_checkpoints: tuple[str, ...] = ()
    next_month_checkpoints: tuple[str, ...] = ()
    what_to_watch: tuple[str, ...] = ()


class _StructuredSection(BaseModel):
    model_config = _INPUT_MODEL_CONFIG

    section_id: str
    title: str
    importance: int = 0
    lines: tuple[str, ...] = Field(min_length=1)
    analyst_comment: str | None = None
    data_refs: tuple[str, ...] = ()


class _StructuredSource(BaseModel):
    model_config = _INPUT_MODEL_CONFIG

    source: str
    title: str
    source_tier: str = "S"
    verification_status: str = "confirmed"


class _StructuredBriefing(BaseModel):
    model_config = _INPUT_MODEL_CONFIG

    briefing_type: str
    title: str
    one_line: str = Field(min_length=1)
    analyst_take: _StructuredAnalystTake
    sections: tuple[_StructuredSection, ...] = Field(min_length=1)
    source_refs: tuple[_StructuredSource, ...] = ()


class _FinalBriefing(BaseModel):
    model_config = _INPUT_MODEL_CONFIG

    briefing_type: str
    title: str = Field(min_length=1)
    facts_locked: bool
    parts: tuple[str, ...] = Field(min_length=1)


class _ProfessionalQuality(BaseModel):
    model_config = _INPUT_MODEL_CONFIG

    score: int = Field(ge=0, le=100)
    passed: bool


class _QualityReview(BaseModel):
    model_config = _INPUT_MODEL_CONFIG

    quality_score: int = Field(ge=0, le=100)
    delivery_decision: str
    block_issues: tuple[Any, ...] = ()
    professional_quality: _ProfessionalQuality


class _AnalystReview(BaseModel):
    model_config = _INPUT_MODEL_CONFIG

    passed: bool
    professional_quality_score: int = Field(ge=0, le=100)
    issue_codes: tuple[str, ...] = ()
    facts_locked: bool


@dataclass(frozen=True, slots=True)
class PublicationSourceBundle:
    namespace: str
    payloads: dict[str, dict[str, object]]
    source_artifact_hashes: dict[str, str]

    @classmethod
    def from_directory(
        cls,
        path: Path,
        *,
        namespace: str,
    ) -> PublicationSourceBundle:
        artifacts: dict[str, bytes] = {}
        for filename in PUBLICATION_SOURCE_FILENAMES:
            artifact_path = path / filename
            if not artifact_path.is_file():
                raise PublicationBuildError("missing_publication_artifact")
            try:
                artifacts[filename] = artifact_path.read_bytes()
            except OSError as exc:
                raise PublicationBuildError(
                    "invalid_publication_artifact"
                ) from exc
        return cls.from_bytes(artifacts, namespace=namespace)

    @classmethod
    def from_bytes(
        cls,
        artifacts: dict[str, bytes],
        *,
        namespace: str,
    ) -> PublicationSourceBundle:
        payloads: dict[str, dict[str, object]] = {}
        source_hashes: dict[str, str] = {}
        for filename in PUBLICATION_SOURCE_FILENAMES:
            try:
                raw = artifacts[filename]
                payload = json.loads(raw.decode("utf-8"))
            except KeyError as exc:
                raise PublicationBuildError(
                    "missing_publication_artifact"
                ) from exc
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise PublicationBuildError(
                    "invalid_publication_artifact"
                ) from exc
            if not isinstance(payload, dict):
                raise PublicationBuildError("invalid_publication_artifact")
            payloads[filename] = payload
            source_hashes[filename] = hashlib.sha256(raw).hexdigest()
        return cls(
            namespace=namespace,
            payloads=payloads,
            source_artifact_hashes=source_hashes,
        )


def build_publication_package(
    bundle: PublicationSourceBundle,
    *,
    created_at: datetime | None = None,
) -> PublicationPackage:
    try:
        scheduled = _ScheduledManifest.model_validate(
            bundle.payloads["scheduled_job_run_manifest.json"]
        )
        durable = _DurableManifest.model_validate(
            bundle.payloads["durable_output_manifest.json"]
        )
        structured = _StructuredBriefing.model_validate(
            bundle.payloads["structured_briefing.json"]
        )
        final = _FinalBriefing.model_validate(
            bundle.payloads["final_briefing.json"]
        )
        quality = _QualityReview.model_validate(
            bundle.payloads["quality_review.json"]
        )
        analyst = _AnalystReview.model_validate(
            bundle.payloads["analyst_review.json"]
        )
    except (KeyError, ValidationError) as exc:
        raise PublicationBuildError("invalid_publication_artifact") from exc

    execution_namespace = _validate_identity(
        bundle,
        scheduled,
        durable,
        structured,
        final,
    )
    _validate_approval(scheduled, durable, final, quality, analyst)
    resolved_created_at = (
        created_at
        or scheduled.started_at_utc
        or datetime.combine(
            scheduled.date_kst,
            time.min,
            ZoneInfo("Asia/Seoul"),
        )
    )

    editorial = _build_editorial(structured, final)
    safety = PublicationSafety(
        facts_locked=final.facts_locked and analyst.facts_locked,
        quality_score=quality.quality_score,
        professional_score=quality.professional_quality.score,
        analyst_score=analyst.professional_quality_score,
        unresolved_blocks=(),
        publish_eligible=True,
    )
    identity_seed = PublicationIdentity(
        schema_version="publication_package.v1",
        date_kst=scheduled.date_kst,
        briefing_type=scheduled.briefing_type,
        namespace=execution_namespace,
        package_version="publication-renderer.v1",
        created_at=resolved_created_at,
        source_artifact_hashes=dict(bundle.source_artifact_hashes),
        content_hash="0" * 64,
    )
    package_seed = PublicationPackage(
        identity=identity_seed,
        editorial=editorial,
        safety=safety,
        channel_assets=(),
    )
    content_hash = canonical_content_hash(package_seed)
    return package_seed.model_copy(
        update={
            "identity": identity_seed.model_copy(
                update={"content_hash": content_hash}
            )
        }
    )


def _validate_identity(
    bundle: PublicationSourceBundle,
    scheduled: _ScheduledManifest,
    durable: _DurableManifest,
    structured: _StructuredBriefing,
    final: _FinalBriefing,
) -> str:
    types = {
        scheduled.briefing_type,
        durable.briefing_type,
        structured.briefing_type,
        final.briefing_type,
    }
    if (
        len(types) != 1
        or scheduled.date_kst != durable.date_kst
        or scheduled.durable_output_namespace != durable.namespace
    ):
        raise PublicationBuildError("identity_mismatch")

    durable_namespace = scheduled.durable_output_namespace
    segments = durable_namespace.split("/")
    if len(segments) == 1:
        execution_namespace = segments[0]
        bundle_matches = bundle.namespace == execution_namespace
    elif len(segments) == 3:
        date_segment, briefing_type_segment, execution_namespace = segments
        bundle_matches = bundle.namespace in {
            durable_namespace,
            execution_namespace,
        }
        if (
            date_segment != scheduled.date_kst.isoformat()
            or briefing_type_segment != scheduled.briefing_type
        ):
            raise PublicationBuildError("identity_mismatch")
    else:
        raise PublicationBuildError("identity_mismatch")

    if (
        not bundle_matches
        or _SAFE_NAMESPACE_SEGMENT.fullmatch(execution_namespace) is None
    ):
        raise PublicationBuildError("identity_mismatch")
    return execution_namespace


def _validate_approval(
    scheduled: _ScheduledManifest,
    durable: _DurableManifest,
    final: _FinalBriefing,
    quality: _QualityReview,
    analyst: _AnalystReview,
) -> None:
    if scheduled.status != "completed":
        raise PublicationBuildError("scheduled_not_completed")
    if durable.status != "completed":
        raise PublicationBuildError("durable_not_completed")
    if not final.facts_locked or not analyst.facts_locked:
        raise PublicationBuildError("facts_not_locked")
    if quality.block_issues:
        raise PublicationBuildError("unresolved_block")
    if (
        quality.delivery_decision != "send"
        or not quality.professional_quality.passed
        or not analyst.passed
    ):
        raise PublicationBuildError("review_not_passed")


def _build_editorial(
    structured: _StructuredBriefing,
    final: _FinalBriefing,
) -> PublicationEditorial:
    take = structured.analyst_take
    checkpoints = _first_nonempty(
        take.next_checkpoints,
        take.next_week_checkpoints,
        take.next_month_checkpoints,
        take.what_to_watch,
    )
    sections = tuple(
        PublicationSection(
            section_id=section.section_id,
            title=section.title,
            lines=section.lines,
            analyst_comment=section.analyst_comment,
            data_refs=section.data_refs,
        )
        for section in sorted(
            structured.sections,
            key=lambda item: item.importance,
            reverse=True,
        )
    )
    sources = tuple(
        safe_source_ref(source.source, source.title).model_copy(
            update={
                "source_tier": source.source_tier,
                "verification_status": source.verification_status,
            }
        )
        for source in structured.source_refs
    )
    editorial = PublicationEditorial(
        title=final.title,
        summary=structured.one_line,
        market_character=take.market_character,
        core_judgment=take.core_judgment,
        liquidity_quality=take.liquidity_quality,
        base_case=take.base_case,
        risk_case=take.risk_case,
        checkpoints=checkpoints,
        sections=sections,
        sources=sources,
        disclosure=_DISCLOSURE,
    )
    _validate_editorial_text(editorial)
    return editorial


def _validate_editorial_text(editorial: PublicationEditorial) -> None:
    texts: list[str] = [
        editorial.title,
        editorial.summary,
        editorial.market_character,
        editorial.core_judgment,
        editorial.disclosure,
        *editorial.checkpoints,
    ]
    for optional in (
        editorial.liquidity_quality,
        editorial.base_case,
        editorial.risk_case,
    ):
        if optional:
            texts.append(optional)
    for section in editorial.sections:
        texts.extend((section.title, *section.lines))
        if section.analyst_comment:
            texts.append(section.analyst_comment)
    for source in editorial.sources:
        texts.extend((source.label, source.title))
    for text in texts:
        validate_publication_text(text)


def _first_nonempty(*values: tuple[str, ...]) -> tuple[str, ...]:
    return next((value for value in values if value), ())
