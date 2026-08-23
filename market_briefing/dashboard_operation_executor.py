from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Protocol
from uuid import uuid4

from pydantic import BaseModel, ConfigDict

from .dashboard_confirmation import (
    CONFIRMATION_TTL,
    ConfirmationIntent,
    ConfirmationStore,
)
from .dashboard_operation_audit import DashboardOperationAuditEvent
from .dashboard_operation_errors import (
    DashboardOperationAuditError,
    DashboardOperationConflict,
    DashboardOperationExecutionError,
)
from .dashboard_operation_models import (
    DashboardOperationPlan,
    DashboardOperationRequest,
)
from .dashboard_operations import build_operation_plan
from .dashboard_operation_support import (
    audit_event,
    plan_digest,
    request_from_intent,
    runtime_fingerprint,
    target_names,
)
from .dashboard_runtime_inventory import DashboardRuntimeSnapshot


class _RuntimeInventory(Protocol):
    def load(self) -> DashboardRuntimeSnapshot: ...


class _AuditStore(Protocol):
    def append(self, event: DashboardOperationAuditEvent) -> None: ...


class _OperationExecutor(Protocol):
    def execute(
        self,
        plan: DashboardOperationPlan,
    ) -> DashboardOperationExecutionResult: ...


class _LiveEligibility(Protocol):
    def ensure_eligible(
        self,
        plan: DashboardOperationPlan,
        *,
        now: datetime,
    ) -> None: ...


class DashboardOperationExecutionResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    operation_name: str


class DashboardOperationRequestResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    request_id: str
    plan: DashboardOperationPlan
    requires_confirmation: bool
    confirmation_token: str | None = None
    expires_at: datetime | None = None
    operation_name: str | None = None


class DashboardOperationCoordinator:
    def __init__(
        self,
        *,
        inventory: _RuntimeInventory,
        audit_store: _AuditStore,
        executor: _OperationExecutor,
        confirmation_store: ConfirmationStore,
        request_id_factory: Callable[[], str] | None = None,
        live_eligibility: _LiveEligibility | None = None,
    ) -> None:
        self._inventory = inventory
        self._audit_store = audit_store
        self._executor = executor
        self._confirmation_store = confirmation_store
        self._request_id_factory = request_id_factory or (lambda: uuid4().hex)
        self._live_eligibility = live_eligibility

    def request(
        self,
        request: DashboardOperationRequest,
        *,
        actor_id: str,
        now: datetime | None = None,
    ) -> DashboardOperationRequestResult:
        observed_at = now or datetime.now(UTC)
        plan = build_operation_plan(request)
        self._ensure_live_eligible(plan, observed_at)
        snapshot = self._inventory.load()
        request_id = self._request_id_factory()
        digest = plan_digest(plan)
        fingerprint = runtime_fingerprint(snapshot, target_names(plan))
        self._append(
            audit_event(
                request_id=request_id,
                sequence=1,
                actor_id=actor_id,
                plan=plan,
                status="requested",
                plan_digest=digest,
                runtime_fingerprint=fingerprint,
                created_at=observed_at,
            )
        )
        if plan.requires_confirmation:
            expires_at = observed_at + CONFIRMATION_TTL
            token = self._confirmation_store.issue(
                ConfirmationIntent(
                    request_id=request_id,
                    actor_id=actor_id,
                    operation_kind=plan.kind,
                    target_briefings=target_names(plan),
                    plan_digest=digest,
                    runtime_fingerprint=fingerprint,
                    expires_at=expires_at,
                ),
                now=observed_at,
            )
            return DashboardOperationRequestResult(
                request_id=request_id,
                plan=plan,
                requires_confirmation=True,
                confirmation_token=token,
                expires_at=expires_at,
            )
        result = self._execute(
            request_id=request_id,
            actor_id=actor_id,
            plan=plan,
            plan_digest=digest,
            runtime_fingerprint=fingerprint,
            sequence=2,
            now=observed_at,
        )
        return DashboardOperationRequestResult(
            request_id=request_id,
            plan=plan,
            requires_confirmation=False,
            operation_name=result.operation_name,
        )

    def confirm(
        self,
        token: str,
        *,
        actor_id: str,
        now: datetime | None = None,
    ) -> DashboardOperationExecutionResult:
        observed_at = now or datetime.now(UTC)
        intent = self._confirmation_store.consume(
            token,
            actor_id=actor_id,
            now=observed_at,
        )
        plan = build_operation_plan(request_from_intent(intent))
        if plan_digest(plan) != intent.plan_digest:
            raise DashboardOperationConflict("operation_plan_changed")
        self._ensure_live_eligible(plan, observed_at)
        current = runtime_fingerprint(
            self._inventory.load(),
            intent.target_briefings,
        )
        if current != intent.runtime_fingerprint:
            raise DashboardOperationConflict("runtime_state_changed")
        self._append(
            audit_event(
                request_id=intent.request_id,
                sequence=2,
                actor_id=actor_id,
                plan=plan,
                status="confirmed",
                plan_digest=intent.plan_digest,
                runtime_fingerprint=intent.runtime_fingerprint,
                created_at=observed_at,
            )
        )
        return self._execute(
            request_id=intent.request_id,
            actor_id=actor_id,
            plan=plan,
            plan_digest=intent.plan_digest,
            runtime_fingerprint=intent.runtime_fingerprint,
            sequence=3,
            now=observed_at,
        )

    def _execute(
        self,
        *,
        request_id: str,
        actor_id: str,
        plan: DashboardOperationPlan,
        plan_digest: str,
        runtime_fingerprint: str,
        sequence: int,
        now: datetime,
    ) -> DashboardOperationExecutionResult:
        try:
            result = self._executor.execute(plan)
        except DashboardOperationExecutionError as exc:
            self._append(
                audit_event(
                    request_id=request_id,
                    sequence=sequence,
                    actor_id=actor_id,
                    plan=plan,
                    status="failed",
                    plan_digest=plan_digest,
                    runtime_fingerprint=runtime_fingerprint,
                    created_at=now,
                    safe_error_category=str(exc),
                )
            )
            raise
        self._append(
            audit_event(
                request_id=request_id,
                sequence=sequence,
                actor_id=actor_id,
                plan=plan,
                status="accepted",
                plan_digest=plan_digest,
                runtime_fingerprint=runtime_fingerprint,
                created_at=now,
                operation_name=result.operation_name,
            )
        )
        return result

    def _ensure_live_eligible(
        self,
        plan: DashboardOperationPlan,
        now: datetime,
    ) -> None:
        if not plan.telegram_api_possible:
            return
        if self._live_eligibility is None:
            raise DashboardOperationExecutionError(
                "live_eligibility_unavailable"
            )
        self._live_eligibility.ensure_eligible(plan, now=now)

    def _append(self, event: DashboardOperationAuditEvent) -> None:
        try:
            self._audit_store.append(event)
        except OSError as exc:
            raise DashboardOperationAuditError(
                "operation_audit_write_failed"
            ) from exc
