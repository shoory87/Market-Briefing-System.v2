from __future__ import annotations

from datetime import datetime
import hashlib
import json

from .dashboard_confirmation import ConfirmationIntent
from .dashboard_operation_audit import (
    DashboardOperationAuditEvent,
    DashboardOperationAuditStatus,
)
from .dashboard_operation_models import (
    DashboardOperationKind,
    DashboardOperationPlan,
    DashboardOperationRequest,
)
from .dashboard_runtime_inventory import DashboardRuntimeSnapshot
from .errors import MarketBriefingError
from .json_types import JsonValue


class DashboardOperationSupportError(MarketBriefingError):
    """Raised when a confirmation cannot be reconstructed safely."""


def request_from_intent(
    intent: ConfirmationIntent,
) -> DashboardOperationRequest:
    profile_kinds = {
        DashboardOperationKind.APPLY_SAFE_PROFILE,
        DashboardOperationKind.APPLY_CORE3_LIVE_PROFILE,
    }
    if intent.operation_kind in profile_kinds:
        briefing_type = None
    elif len(intent.target_briefings) == 1:
        briefing_type = intent.target_briefings[0]
    else:
        raise DashboardOperationSupportError("confirmation_target_invalid")
    return DashboardOperationRequest(
        kind=intent.operation_kind,
        briefing_type=briefing_type,
    )


def target_names(plan: DashboardOperationPlan) -> tuple[str, ...]:
    return tuple(target.briefing_type for target in plan.targets)


def plan_digest(plan: DashboardOperationPlan) -> str:
    return _json_digest(plan.model_dump(mode="json"))


def runtime_fingerprint(
    snapshot: DashboardRuntimeSnapshot,
    target_briefings: tuple[str, ...],
) -> str:
    targets = set(target_briefings)
    state_values = [
        {
            "briefing_type": state.briefing_type,
            "llm_mode": state.llm_mode,
            "llm_run_call_budget": state.llm_run_call_budget,
            "llm_max_retries": state.llm_max_retries,
            "telegram_mode": state.telegram_mode,
            "scheduler_state": state.scheduler_state,
            "safety_issue_codes": list(state.safety_issue_codes),
        }
        for state in snapshot.states
        if state.briefing_type in targets
    ]
    if len(state_values) != len(targets):
        raise DashboardOperationSupportError("runtime_target_missing")
    return _json_digest(state_values)


def audit_event(
    *,
    request_id: str,
    sequence: int,
    actor_id: str,
    plan: DashboardOperationPlan,
    status: DashboardOperationAuditStatus,
    plan_digest: str,
    runtime_fingerprint: str,
    created_at: datetime,
    operation_name: str | None = None,
    safe_error_category: str | None = None,
) -> DashboardOperationAuditEvent:
    return DashboardOperationAuditEvent(
        request_id=request_id,
        sequence=sequence,
        created_at=created_at,
        actor_id=actor_id,
        operation_kind=plan.kind,
        risk=plan.risk,
        target_briefings=target_names(plan),
        status=status,
        plan_digest=plan_digest,
        runtime_fingerprint=runtime_fingerprint,
        operation_name=operation_name,
        safe_error_category=safe_error_category,
    )


def _json_digest(value: JsonValue) -> str:
    canonical = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
