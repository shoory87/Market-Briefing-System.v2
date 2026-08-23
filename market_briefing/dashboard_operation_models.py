from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Final, Literal

from pydantic import BaseModel, ConfigDict, field_validator

from .dashboard_dry_run import BRIEFING_TYPES
from .errors import MarketBriefingError


CORE_LIVE_BRIEFINGS: Final = frozenset(
    {
        "morning_intraday_briefing",
        "afternoon_briefing",
        "closing_briefing",
    }
)


class DashboardOperationError(MarketBriefingError):
    """Raised when an operations request crosses the approved safety boundary."""


@dataclass(frozen=True, slots=True)
class UnsupportedBriefingTypeError(ValueError):
    briefing_type: str

    def __str__(self) -> str:
        return "unsupported_briefing_type"


class DashboardOperationKind(StrEnum):
    RUN_SAMPLE = "run_sample"
    RUN_PROVIDER = "run_provider"
    RETRY_FAILED = "retry_failed"
    PAUSE_SCHEDULER = "pause_scheduler"
    RESUME_SCHEDULER = "resume_scheduler"
    APPLY_SAFE_PROFILE = "apply_safe_profile"
    APPLY_CORE3_LIVE_PROFILE = "apply_core3_live_profile"
    RUN_LIVE_DUE = "run_live_due"


class OperationRisk(StrEnum):
    L1 = "l1"
    L2 = "l2"
    L3 = "l3"


class DashboardOperationRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    kind: DashboardOperationKind
    briefing_type: str | None = None

    @field_validator("briefing_type")
    @classmethod
    def validate_briefing_type(cls, value: str | None) -> str | None:
        if value is not None and value not in BRIEFING_TYPES:
            raise UnsupportedBriefingTypeError(value)
        return value


class DashboardOperationTarget(BaseModel):
    model_config = ConfigDict(frozen=True)

    briefing_type: str
    llm_mode: Literal["sample", "live"] | None = None
    llm_run_call_budget: int | None = None
    llm_max_retries: int | None = None
    telegram_mode: Literal["dry_run", "live"] | None = None
    scheduler_action: Literal["unchanged", "pause", "resume"] = "unchanged"
    execution_only: bool
    confirm_live_send: bool


class DashboardOperationPlan(BaseModel):
    model_config = ConfigDict(frozen=True)

    kind: DashboardOperationKind
    risk: OperationRisk
    targets: tuple[DashboardOperationTarget, ...]
    requires_confirmation: bool
    telegram_api_possible: bool
    provider_call_budget_total: int
    impact_summary_ko: tuple[str, ...]
