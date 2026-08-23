from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue

from .dashboard_dry_run import BRIEFING_TYPES
from .dashboard_operation_models import (
    CORE_LIVE_BRIEFINGS,
    UnsupportedBriefingTypeError,
)


class _RuntimeEnv(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    name: str
    value: str | None = None


class _Container(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    env: tuple[_RuntimeEnv, ...] = ()


class _ExecutionTemplate(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    containers: tuple[_Container, ...] = ()


class _JobTemplate(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    template: _ExecutionTemplate = Field(default_factory=_ExecutionTemplate)


class _JobPayload(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    name: str
    template: _JobTemplate = Field(default_factory=_JobTemplate)


class _SchedulerPayload(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    name: str
    state: str = ""
    schedule_time: datetime | None = Field(default=None, alias="scheduleTime")


class BriefingRuntimeState(BaseModel):
    model_config = ConfigDict(frozen=True)

    briefing_type: str
    job_name: str
    scheduler_name: str
    llm_mode: Literal["sample", "live", "unknown"]
    llm_run_call_budget: int | None
    llm_max_retries: int | None
    telegram_mode: Literal["dry_run", "live", "unknown"]
    scheduler_state: Literal["enabled", "paused", "unknown"]
    next_run_time: datetime | None
    safety_violation: bool
    safety_issue_codes: tuple[str, ...]


class DashboardRuntimeSnapshot(BaseModel):
    model_config = ConfigDict(frozen=True)

    states: tuple[BriefingRuntimeState, ...]
    has_safety_violation: bool


def parse_runtime_state(
    *,
    briefing_type: str,
    job_payload: Mapping[str, JsonValue],
    scheduler_payload: Mapping[str, JsonValue],
) -> BriefingRuntimeState:
    if briefing_type not in BRIEFING_TYPES:
        raise UnsupportedBriefingTypeError(briefing_type)
    job = _JobPayload.model_validate(job_payload)
    scheduler = _SchedulerPayload.model_validate(scheduler_payload)
    env = _direct_env(job)
    llm_mode = _mode(env.get("LLM_MODE"))
    budget = _non_negative_int(env.get("LLM_RUN_CALL_BUDGET"))
    retries = _non_negative_int(env.get("LLM_MAX_RETRIES"))
    telegram_mode = _telegram_mode(env.get("TELEGRAM_MODE"))
    scheduler_state = _scheduler_state(scheduler.state)
    issues = _safety_issues(
        briefing_type=briefing_type,
        llm_mode=llm_mode,
        budget=budget,
        retries=retries,
        telegram_mode=telegram_mode,
        scheduler_state=scheduler_state,
    )
    return BriefingRuntimeState(
        briefing_type=briefing_type,
        job_name=job.name.rsplit("/", 1)[-1],
        scheduler_name=scheduler.name.rsplit("/", 1)[-1],
        llm_mode=llm_mode,
        llm_run_call_budget=budget,
        llm_max_retries=retries,
        telegram_mode=telegram_mode,
        scheduler_state=scheduler_state,
        next_run_time=scheduler.schedule_time,
        safety_violation=bool(issues),
        safety_issue_codes=issues,
    )


def _direct_env(job: _JobPayload) -> dict[str, str]:
    if not job.template.template.containers:
        return {}
    return {
        item.name: item.value
        for item in job.template.template.containers[0].env
        if item.value is not None
    }


def _mode(value: str | None) -> Literal["sample", "live", "unknown"]:
    return value if value in {"sample", "live"} else "unknown"


def _telegram_mode(
    value: str | None,
) -> Literal["dry_run", "live", "unknown"]:
    return value if value in {"dry_run", "live"} else "unknown"


def _scheduler_state(
    value: str,
) -> Literal["enabled", "paused", "unknown"]:
    normalized = value.lower()
    return normalized if normalized in {"enabled", "paused"} else "unknown"


def _non_negative_int(value: str | None) -> int | None:
    try:
        parsed = int(value) if value is not None else None
    except ValueError:
        return None
    return parsed if parsed is not None and parsed >= 0 else None


def _safety_issues(
    *,
    briefing_type: str,
    llm_mode: str,
    budget: int | None,
    retries: int | None,
    telegram_mode: str,
    scheduler_state: str,
) -> tuple[str, ...]:
    issues: list[str] = []
    if (
        llm_mode == "unknown"
        or budget is None
        or retries is None
        or telegram_mode == "unknown"
        or scheduler_state == "unknown"
    ):
        issues.append("runtime_value_unknown")
    if telegram_mode == "live" and briefing_type not in CORE_LIVE_BRIEFINGS:
        issues.append("non_core_live")
    if telegram_mode == "live" and (
        llm_mode != "live" or budget != 8 or retries != 0
    ):
        issues.append("live_profile_mismatch")
    if telegram_mode == "dry_run" and (
        llm_mode != "sample" or budget != 2 or retries != 0
    ):
        issues.append("safe_profile_mismatch")
    return tuple(issues)
