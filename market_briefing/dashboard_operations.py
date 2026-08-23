from __future__ import annotations

from typing import Literal, assert_never

from .dashboard_dry_run import BRIEFING_TYPES
from .dashboard_operation_models import (
    CORE_LIVE_BRIEFINGS,
    DashboardOperationError,
    DashboardOperationKind,
    DashboardOperationPlan,
    DashboardOperationRequest,
    DashboardOperationTarget,
    OperationRisk,
)


def build_operation_plan(
    request: DashboardOperationRequest,
) -> DashboardOperationPlan:
    match request.kind:
        case DashboardOperationKind.RUN_SAMPLE:
            target = _required_target(request)
            return _execution_plan(
                request.kind,
                target,
                llm_mode="sample",
                budget=2,
                risk=OperationRisk.L1,
            )
        case DashboardOperationKind.RUN_PROVIDER:
            target = _required_target(request)
            return _execution_plan(
                request.kind,
                target,
                llm_mode="live",
                budget=6,
                risk=OperationRisk.L1,
            )
        case DashboardOperationKind.RETRY_FAILED:
            target = _required_target(request)
            return _execution_plan(
                request.kind,
                target,
                llm_mode="live",
                budget=6,
                risk=OperationRisk.L2,
            )
        case DashboardOperationKind.PAUSE_SCHEDULER:
            return _scheduler_plan(request, action="pause")
        case DashboardOperationKind.RESUME_SCHEDULER:
            return _scheduler_plan(request, action="resume")
        case DashboardOperationKind.APPLY_SAFE_PROFILE:
            _reject_profile_target(request)
            return _profile_plan(request.kind, core_live=False)
        case DashboardOperationKind.APPLY_CORE3_LIVE_PROFILE:
            _reject_profile_target(request)
            return _profile_plan(request.kind, core_live=True)
        case DashboardOperationKind.RUN_LIVE_DUE:
            target = _required_target(request)
            if target not in CORE_LIVE_BRIEFINGS:
                raise DashboardOperationError(
                    "Live Telegram operations are limited to the core three."
                )
            return _live_execution_plan(request.kind, target)
        case unreachable:
            assert_never(unreachable)


def _required_target(request: DashboardOperationRequest) -> str:
    if request.briefing_type is None:
        raise DashboardOperationError(
            "This operation requires one briefing target."
        )
    return request.briefing_type


def _reject_profile_target(request: DashboardOperationRequest) -> None:
    if request.briefing_type is not None:
        raise DashboardOperationError(
            "Profile operations do not accept a single briefing target."
        )


def _execution_plan(
    kind: DashboardOperationKind,
    briefing_type: str,
    *,
    llm_mode: Literal["sample", "live"],
    budget: int,
    risk: OperationRisk,
) -> DashboardOperationPlan:
    requires_confirmation = risk is not OperationRisk.L1
    target = _target(
        briefing_type,
        llm_mode=llm_mode,
        budget=budget,
        telegram_mode="dry_run",
        execution_only=True,
    )
    return DashboardOperationPlan(
        kind=kind,
        risk=risk,
        targets=(target,),
        requires_confirmation=requires_confirmation,
        telegram_api_possible=False,
        provider_call_budget_total=budget if llm_mode == "live" else 0,
        impact_summary_ko=(
            "Cloud Run Job을 실행 전용 override로 한 번 실행합니다.",
            "Telegram API는 호출하지 않습니다.",
        ),
    )


def _scheduler_plan(
    request: DashboardOperationRequest,
    *,
    action: Literal["pause", "resume"],
) -> DashboardOperationPlan:
    briefing_type = _required_target(request)
    return DashboardOperationPlan(
        kind=request.kind,
        risk=OperationRisk.L2,
        targets=(
            DashboardOperationTarget(
                briefing_type=briefing_type,
                scheduler_action=action,
                execution_only=False,
                confirm_live_send=False,
            ),
        ),
        requires_confirmation=True,
        telegram_api_possible=False,
        provider_call_budget_total=0,
        impact_summary_ko=(
            f"{briefing_type} Scheduler 상태를 변경합니다.",
            "브리핑 Job 설정과 Telegram 모드는 변경하지 않습니다.",
        ),
    )


def _profile_plan(
    kind: DashboardOperationKind,
    *,
    core_live: bool,
) -> DashboardOperationPlan:
    targets = tuple(
        _target(
            briefing_type,
            llm_mode=(
                "live"
                if core_live and briefing_type in CORE_LIVE_BRIEFINGS
                else "sample"
            ),
            budget=(
                8
                if core_live and briefing_type in CORE_LIVE_BRIEFINGS
                else 2
            ),
            telegram_mode=(
                "live"
                if core_live and briefing_type in CORE_LIVE_BRIEFINGS
                else "dry_run"
            ),
            execution_only=False,
        )
        for briefing_type in BRIEFING_TYPES
    )
    summary = (
        (
            "핵심 3종만 자동 실발송 profile로 전환합니다.",
            "나머지 6종은 sample, budget 2, Telegram dry_run을 유지합니다.",
        )
        if core_live
        else (
            "9종 전체를 sample, budget 2, retry 0으로 복구합니다.",
            "모든 Telegram 발송을 dry_run으로 복구합니다.",
        )
    )
    return DashboardOperationPlan(
        kind=kind,
        risk=OperationRisk.L3 if core_live else OperationRisk.L2,
        targets=targets,
        requires_confirmation=True,
        telegram_api_possible=core_live,
        provider_call_budget_total=0,
        impact_summary_ko=summary,
    )


def _live_execution_plan(
    kind: DashboardOperationKind,
    briefing_type: str,
) -> DashboardOperationPlan:
    return DashboardOperationPlan(
        kind=kind,
        risk=OperationRisk.L3,
        targets=(
            _target(
                briefing_type,
                llm_mode="live",
                budget=8,
                telegram_mode="live",
                execution_only=True,
                confirm_live_send=True,
            ),
        ),
        requires_confirmation=True,
        telegram_api_possible=True,
        provider_call_budget_total=8,
        impact_summary_ko=(
            f"{briefing_type}을 provider live 경로로 한 번 실행합니다.",
            "품질·cutoff·idempotency 조건을 통과하면 Telegram API를 호출할 수 있습니다.",
        ),
    )


def _target(
    briefing_type: str,
    *,
    llm_mode: Literal["sample", "live"],
    budget: int,
    telegram_mode: Literal["dry_run", "live"],
    execution_only: bool,
    confirm_live_send: bool = False,
) -> DashboardOperationTarget:
    return DashboardOperationTarget(
        briefing_type=briefing_type,
        llm_mode=llm_mode,
        llm_run_call_budget=budget,
        llm_max_retries=0,
        telegram_mode=telegram_mode,
        execution_only=execution_only,
        confirm_live_send=confirm_live_send,
    )
