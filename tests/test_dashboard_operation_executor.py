from __future__ import annotations

from datetime import UTC, datetime
import unittest

from market_briefing.dashboard_confirmation import ConfirmationStore
from market_briefing.dashboard_operation_executor import (
    DashboardOperationAuditError,
    DashboardOperationConflict,
    DashboardOperationCoordinator,
    DashboardOperationExecutionError,
    DashboardOperationExecutionResult,
)
from market_briefing.dashboard_operation_audit import (
    DashboardOperationAuditEvent,
)
from market_briefing.dashboard_operation_models import (
    DashboardOperationKind,
    DashboardOperationPlan,
    DashboardOperationRequest,
)
from market_briefing.dashboard_runtime_inventory import (
    BriefingRuntimeState,
    DashboardRuntimeSnapshot,
)


NOW = datetime(2026, 7, 25, 8, 0, tzinfo=UTC)
ACTOR = "accounts.google.com:operator@example.com"


def _state(
    briefing_type: str,
    *,
    scheduler_state: str = "enabled",
) -> BriefingRuntimeState:
    suffix = briefing_type.replace("_", "-")
    return BriefingRuntimeState(
        briefing_type=briefing_type,
        job_name=f"market-briefing-{suffix}",
        scheduler_name=f"scheduler-market-briefing-{suffix}",
        llm_mode="sample",
        llm_run_call_budget=2,
        llm_max_retries=0,
        telegram_mode="dry_run",
        scheduler_state=scheduler_state,
        next_run_time=None,
        safety_violation=False,
        safety_issue_codes=(),
    )


def _snapshot(
    *,
    closing_scheduler_state: str = "enabled",
) -> DashboardRuntimeSnapshot:
    states = (
        _state(
            "closing_briefing",
            scheduler_state=closing_scheduler_state,
        ),
    )
    return DashboardRuntimeSnapshot(
        states=states,
        has_safety_violation=False,
    )


class _Inventory:
    def __init__(self, snapshot: DashboardRuntimeSnapshot) -> None:
        self.snapshot = snapshot

    def load(self) -> DashboardRuntimeSnapshot:
        return self.snapshot


class _Audit:
    def __init__(self, *, fail_status: str | None = None) -> None:
        self.fail_status = fail_status
        self.events: list[str] = []

    def append(self, event: DashboardOperationAuditEvent) -> None:
        status = str(event.status)
        if status == self.fail_status:
            raise OSError("audit unavailable")
        self.events.append(status)


class _Executor:
    def __init__(self) -> None:
        self.calls: list[DashboardOperationPlan] = []

    def execute(
        self,
        plan: DashboardOperationPlan,
    ) -> DashboardOperationExecutionResult:
        self.calls.append(plan)
        return DashboardOperationExecutionResult(
            operation_name="operations/dashboard-operation-1"
        )


class _Eligibility:
    def __init__(self) -> None:
        self.calls: list[tuple[DashboardOperationPlan, datetime]] = []

    def ensure_eligible(
        self,
        plan: DashboardOperationPlan,
        *,
        now: datetime,
    ) -> None:
        self.calls.append((plan, now))


class DashboardOperationCoordinatorTests(unittest.TestCase):
    def _coordinator(
        self,
        *,
        inventory: _Inventory | None = None,
        audit: _Audit | None = None,
        executor: _Executor | None = None,
        eligibility: _Eligibility | None = None,
    ) -> tuple[DashboardOperationCoordinator, _Audit, _Executor, _Inventory]:
        resolved_inventory = inventory or _Inventory(_snapshot())
        resolved_audit = audit or _Audit()
        resolved_executor = executor or _Executor()
        coordinator = DashboardOperationCoordinator(
            inventory=resolved_inventory,
            audit_store=resolved_audit,
            executor=resolved_executor,
            confirmation_store=ConfirmationStore(
                token_factory=lambda: "confirmation-token"
            ),
            request_id_factory=lambda: "request-1",
            live_eligibility=eligibility,
        )
        return coordinator, resolved_audit, resolved_executor, resolved_inventory

    def test_l1_operation_executes_after_requested_audit(self) -> None:
        coordinator, audit, executor, _ = self._coordinator()

        result = coordinator.request(
            DashboardOperationRequest(
                kind=DashboardOperationKind.RUN_SAMPLE,
                briefing_type="closing_briefing",
            ),
            actor_id=ACTOR,
            now=NOW,
        )

        self.assertFalse(result.requires_confirmation)
        self.assertEqual(
            result.operation_name,
            "operations/dashboard-operation-1",
        )
        self.assertEqual(audit.events, ["requested", "accepted"])
        self.assertEqual(len(executor.calls), 1)

    def test_l2_operation_requires_confirmation_before_execution(self) -> None:
        coordinator, audit, executor, _ = self._coordinator()

        preview = coordinator.request(
            DashboardOperationRequest(
                kind=DashboardOperationKind.PAUSE_SCHEDULER,
                briefing_type="closing_briefing",
            ),
            actor_id=ACTOR,
            now=NOW,
        )

        self.assertTrue(preview.requires_confirmation)
        self.assertEqual(preview.confirmation_token, "confirmation-token")
        self.assertEqual(audit.events, ["requested"])
        self.assertEqual(executor.calls, [])

        result = coordinator.confirm(
            preview.confirmation_token or "",
            actor_id=ACTOR,
            now=NOW,
        )

        self.assertEqual(
            result.operation_name,
            "operations/dashboard-operation-1",
        )
        self.assertEqual(audit.events, ["requested", "confirmed", "accepted"])
        self.assertEqual(len(executor.calls), 1)

    def test_execute_rejects_changed_runtime_fingerprint(self) -> None:
        coordinator, audit, executor, inventory = self._coordinator()
        preview = coordinator.request(
            DashboardOperationRequest(
                kind=DashboardOperationKind.PAUSE_SCHEDULER,
                briefing_type="closing_briefing",
            ),
            actor_id=ACTOR,
            now=NOW,
        )
        inventory.snapshot = _snapshot(closing_scheduler_state="paused")

        with self.assertRaises(DashboardOperationConflict) as raised:
            coordinator.confirm(
                preview.confirmation_token or "",
                actor_id=ACTOR,
                now=NOW,
            )

        self.assertEqual(str(raised.exception), "runtime_state_changed")
        self.assertEqual(audit.events, ["requested"])
        self.assertEqual(executor.calls, [])

    def test_confirmed_audit_failure_blocks_executor(self) -> None:
        audit = _Audit(fail_status="confirmed")
        coordinator, _, executor, _ = self._coordinator(audit=audit)
        preview = coordinator.request(
            DashboardOperationRequest(
                kind=DashboardOperationKind.PAUSE_SCHEDULER,
                briefing_type="closing_briefing",
            ),
            actor_id=ACTOR,
            now=NOW,
        )

        with self.assertRaises(DashboardOperationAuditError):
            coordinator.confirm(
                preview.confirmation_token or "",
                actor_id=ACTOR,
                now=NOW,
            )

        self.assertEqual(executor.calls, [])

    def test_requested_audit_failure_blocks_immediate_executor(self) -> None:
        audit = _Audit(fail_status="requested")
        coordinator, _, executor, _ = self._coordinator(audit=audit)

        with self.assertRaises(DashboardOperationAuditError):
            coordinator.request(
                DashboardOperationRequest(
                    kind=DashboardOperationKind.RUN_SAMPLE,
                    briefing_type="closing_briefing",
                ),
                actor_id=ACTOR,
                now=NOW,
            )

        self.assertEqual(executor.calls, [])

    def test_live_request_fails_closed_without_eligibility_checker(self) -> None:
        coordinator, audit, executor, _ = self._coordinator()

        with self.assertRaises(DashboardOperationExecutionError) as raised:
            coordinator.request(
                DashboardOperationRequest(
                    kind=DashboardOperationKind.RUN_LIVE_DUE,
                    briefing_type="closing_briefing",
                ),
                actor_id=ACTOR,
                now=NOW,
            )

        self.assertEqual(str(raised.exception), "live_eligibility_unavailable")
        self.assertEqual(audit.events, [])
        self.assertEqual(executor.calls, [])

    def test_live_eligibility_is_checked_at_preview_and_confirmation(
        self,
    ) -> None:
        eligibility = _Eligibility()
        coordinator, audit, executor, _ = self._coordinator(
            eligibility=eligibility
        )

        preview = coordinator.request(
            DashboardOperationRequest(
                kind=DashboardOperationKind.RUN_LIVE_DUE,
                briefing_type="closing_briefing",
            ),
            actor_id=ACTOR,
            now=NOW,
        )
        coordinator.confirm(
            preview.confirmation_token or "",
            actor_id=ACTOR,
            now=NOW,
        )

        self.assertEqual(len(eligibility.calls), 2)
        self.assertEqual(audit.events, ["requested", "confirmed", "accepted"])
        self.assertEqual(len(executor.calls), 1)


if __name__ == "__main__":
    unittest.main()
