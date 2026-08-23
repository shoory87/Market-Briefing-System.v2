from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from typing import Literal, Protocol
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator


BRIEFING_TYPES = (
    "morning_briefing",
    "morning_intraday_briefing",
    "afternoon_briefing",
    "afternoon_intraday_briefing",
    "closing_briefing",
    "weekend_news_briefing",
    "weekly_strategy_report",
    "monthly_strategy_report",
    "after_hours_briefing",
)


class DryRunMode(StrEnum):
    SAMPLE = "sample"
    PROVIDER = "provider"


class DryRunRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    briefing_type: str
    mode: DryRunMode

    @field_validator("briefing_type")
    @classmethod
    def validate_briefing_type(cls, value: str) -> str:
        if value not in BRIEFING_TYPES:
            raise ValueError("unsupported briefing type")
        return value


class DryRunPlan(BaseModel):
    model_config = ConfigDict(frozen=True)

    briefing_type: str
    cloud_run_job: str
    mode: DryRunMode
    llm_mode: str
    llm_run_call_budget: int
    telegram_mode: str
    confirm_live_send: bool
    preserve_due_only: bool


class DryRunAuditEvent(BaseModel):
    model_config = ConfigDict(frozen=True)

    request_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    created_at: datetime
    actor_id: str = Field(min_length=1, max_length=320)
    briefing_type: str
    mode: DryRunMode
    status: Literal["requested", "accepted", "failed"]
    operation_name: str | None = Field(default=None, max_length=512)


class DryRunResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    request_id: str
    operation_name: str


class DashboardAuditStore(Protocol):
    def append(self, event: DryRunAuditEvent) -> None: ...


class DashboardDryRunLauncher(Protocol):
    def launch(self, plan: DryRunPlan) -> str: ...


class DashboardAuditError(RuntimeError):
    pass


class DashboardLaunchError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class _AuditContext:
    request_id: str
    actor_id: str
    plan: DryRunPlan


def build_dry_run_plan(request: DryRunRequest) -> DryRunPlan:
    llm_mode = "sample" if request.mode is DryRunMode.SAMPLE else "live"
    budget = 2 if request.mode is DryRunMode.SAMPLE else 6
    return DryRunPlan(
        briefing_type=request.briefing_type,
        cloud_run_job=f"market-briefing-{request.briefing_type.replace('_', '-')}",
        mode=request.mode,
        llm_mode=llm_mode,
        llm_run_call_budget=budget,
        telegram_mode="dry_run",
        confirm_live_send=False,
        preserve_due_only=True,
    )


class DashboardDryRunCoordinator:
    def __init__(
        self,
        audit_store: DashboardAuditStore,
        launcher: DashboardDryRunLauncher,
    ) -> None:
        self._audit_store = audit_store
        self._launcher = launcher

    def request(self, request: DryRunRequest, actor_id: str) -> DryRunResult:
        plan = build_dry_run_plan(request)
        request_id = uuid4().hex
        context = _AuditContext(request_id, actor_id, plan)
        self._append_audit(_event(context, "requested"))
        try:
            operation_name = self._launcher.launch(plan)
        except DashboardLaunchError:
            self._append_audit(_event(context, "failed"))
            raise
        self._append_audit(
            _event(context, "accepted", operation_name)
        )
        return DryRunResult(request_id=request_id, operation_name=operation_name)

    def _append_audit(self, event: DryRunAuditEvent) -> None:
        try:
            self._audit_store.append(event)
        except OSError as exc:
            raise DashboardAuditError("audit_write_failed") from exc


def _event(
    context: _AuditContext,
    status: str,
    operation_name: str | None = None,
) -> DryRunAuditEvent:
    return DryRunAuditEvent(
        request_id=context.request_id,
        created_at=datetime.now(UTC),
        actor_id=context.actor_id,
        briefing_type=context.plan.briefing_type,
        mode=context.plan.mode,
        status=status,
        operation_name=operation_name,
    )
