from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum
from typing import TypeVar, assert_never

from pydantic import BaseModel, ConfigDict, Field


_MODEL_CONFIG = ConfigDict(extra="ignore", frozen=True)


@dataclass(frozen=True, slots=True)
class DashboardArtifactError(Exception):
    code: str

    def __str__(self) -> str:
        return self.code


class _ScheduledManifest(BaseModel):
    model_config = _MODEL_CONFIG

    briefing_type: str
    date_kst: date
    as_of_kst: str
    status: str
    completed_at_utc: datetime | None = None


class _ProfessionalQuality(BaseModel):
    model_config = _MODEL_CONFIG

    score: int | None = None
    issue_codes: tuple[str, ...] = ()


class _ReviewIssue(BaseModel):
    model_config = _MODEL_CONFIG

    code: str


class _QualityReview(BaseModel):
    model_config = _MODEL_CONFIG

    quality_score: int | None = None
    professional_quality: _ProfessionalQuality = Field(
        default_factory=_ProfessionalQuality,
    )
    delivery_decision: str | None = None
    block_issues: tuple[str | _ReviewIssue, ...] = ()
    warn_issues: tuple[str | _ReviewIssue, ...] = ()


class _AnalystReview(BaseModel):
    model_config = _MODEL_CONFIG

    professional_quality_score: int | None = None
    issue_codes: tuple[str, ...] = ()
    passed: bool = False


class _TelegramManifest(BaseModel):
    model_config = _MODEL_CONFIG

    send_mode: str = "dry_run"
    dispatch_decision: str | None = None
    dispatch_status: str | None = None
    api_call_performed: bool = False
    live_send_confirmed: bool = False


class _DurableManifest(BaseModel):
    model_config = _MODEL_CONFIG

    status: str | None = None


@dataclass(frozen=True, slots=True)
class _ArtifactSet:
    quality: _QualityReview | None
    analyst: _AnalystReview | None
    telegram: _TelegramManifest | None
    durable: _DurableManifest | None


_ModelT = TypeVar("_ModelT", bound=BaseModel)


class DashboardStatus(StrEnum):
    NORMAL = "normal"
    RUNNING = "running"
    REVIEW = "review"
    FAILED = "failed"
    PENDING = "pending"


class DashboardRun(BaseModel):
    model_config = ConfigDict(frozen=True)

    namespace: str
    briefing_type: str
    date_kst: date
    as_of_kst: str
    status: DashboardStatus
    pipeline_status: str
    quality_score: int | None
    professional_score: int | None
    analyst_score: int | None
    delivery_decision: str | None
    telegram_dispatch_status: str | None
    telegram_api_call_performed: bool
    live_send_confirmed: bool
    durable_status: str | None
    issue_codes: tuple[str, ...]
    updated_at: datetime | None


def parse_dashboard_run(
    namespace: str,
    artifacts: Mapping[str, object],
) -> DashboardRun:
    scheduled_raw = artifacts.get("scheduled_job_run_manifest.json")
    if scheduled_raw is None:
        raise DashboardArtifactError(code="missing_scheduled_manifest")
    scheduled = _ScheduledManifest.model_validate(scheduled_raw)

    artifact_set = _ArtifactSet(
        quality=_optional_model(artifacts, "quality_review.json", _QualityReview),
        analyst=_optional_model(artifacts, "analyst_review.json", _AnalystReview),
        telegram=_optional_model(
            artifacts,
            "telegram_send_manifest.json",
            _TelegramManifest,
        ),
        durable=_optional_model(
            artifacts,
            "durable_output_manifest.json",
            _DurableManifest,
        ),
    )
    issues = _issue_codes(artifact_set)
    status = _dashboard_status(scheduled, artifact_set, issues)

    return DashboardRun(
        namespace=namespace,
        briefing_type=scheduled.briefing_type,
        date_kst=scheduled.date_kst,
        as_of_kst=scheduled.as_of_kst,
        status=status,
        pipeline_status=scheduled.status,
        quality_score=artifact_set.quality.quality_score if artifact_set.quality else None,
        professional_score=(
            artifact_set.quality.professional_quality.score
            if artifact_set.quality
            else None
        ),
        analyst_score=(
            artifact_set.analyst.professional_quality_score
            if artifact_set.analyst
            else None
        ),
        delivery_decision=(
            artifact_set.quality.delivery_decision if artifact_set.quality else None
        ),
        telegram_dispatch_status=(
            artifact_set.telegram.dispatch_status if artifact_set.telegram else None
        ),
        telegram_api_call_performed=(
            artifact_set.telegram.api_call_performed if artifact_set.telegram else False
        ),
        live_send_confirmed=(
            artifact_set.telegram.live_send_confirmed if artifact_set.telegram else False
        ),
        durable_status=artifact_set.durable.status if artifact_set.durable else None,
        issue_codes=issues,
        updated_at=scheduled.completed_at_utc,
    )


def _optional_model(
    artifacts: Mapping[str, object],
    filename: str,
    model_type: type[_ModelT],
) -> _ModelT | None:
    raw = artifacts.get(filename)
    return model_type.model_validate(raw) if raw is not None else None


def _issue_codes(artifacts: _ArtifactSet) -> tuple[str, ...]:
    codes: list[str] = []
    if artifacts.quality:
        codes.extend(_review_issue_codes(artifacts.quality.block_issues))
        codes.extend(_review_issue_codes(artifacts.quality.warn_issues))
        codes.extend(artifacts.quality.professional_quality.issue_codes)
    else:
        codes.append("missing_quality_review")
    if artifacts.analyst:
        codes.extend(artifacts.analyst.issue_codes)
    else:
        codes.append("missing_analyst_review")
    if artifacts.telegram:
        if (
            artifacts.telegram.send_mode == "dry_run"
            and artifacts.telegram.api_call_performed
        ):
            codes.append("unexpected_telegram_api_call")
    else:
        codes.append("missing_telegram_manifest")
    if artifacts.durable is None:
        codes.append("missing_durable_manifest")
    return tuple(dict.fromkeys(codes))


def _dashboard_status(
    scheduled: _ScheduledManifest,
    artifacts: _ArtifactSet,
    issues: tuple[str, ...],
) -> DashboardStatus:
    if scheduled.status in {"running", "started"}:
        return DashboardStatus.RUNNING
    if scheduled.status in {"skipped_not_due", "not_due", "pending"}:
        return DashboardStatus.PENDING
    block_issues = (
        _review_issue_codes(artifacts.quality.block_issues)
        if artifacts.quality
        else ()
    )
    unsafe_telegram = "unexpected_telegram_api_call" in issues
    if scheduled.status in {"failed", "repair_required"} or block_issues or unsafe_telegram:
        return DashboardStatus.FAILED
    if _requires_review(artifacts, issues):
        return DashboardStatus.REVIEW
    return DashboardStatus.NORMAL


def _requires_review(
    artifacts: _ArtifactSet,
    issues: tuple[str, ...],
) -> bool:
    if issues:
        return True
    if artifacts.quality is None or artifacts.quality.quality_score is None:
        return True
    if (
        artifacts.quality.quality_score < 85
        or (artifacts.quality.professional_quality.score or 0) < 88
    ):
        return True
    if artifacts.analyst is None:
        return True
    if (
        not artifacts.analyst.passed
        or (artifacts.analyst.professional_quality_score or 0) < 88
    ):
        return True
    return artifacts.durable is None or artifacts.durable.status != "completed"


def _review_issue_codes(
    issues: tuple[str | _ReviewIssue, ...],
) -> tuple[str, ...]:
    codes: list[str] = []
    for issue in issues:
        match issue:
            case str() as code:
                codes.append(code)
            case _ReviewIssue(code=code):
                codes.append(code)
            case _ as unreachable:
                assert_never(unreachable)
    return tuple(codes)
