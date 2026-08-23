from __future__ import annotations

import unittest

from market_briefing.dashboard_dry_run import (
    DashboardAuditError,
    DashboardDryRunCoordinator,
    DryRunMode,
    DryRunRequest,
    build_dry_run_plan,
)


class FakeAuditStore:
    def __init__(self, *, fail: bool = False) -> None:
        self.fail = fail
        self.events: list[str] = []

    def append(self, event: object) -> None:
        if self.fail:
            raise OSError("audit unavailable")
        self.events.append(getattr(event, "status"))


class FakeLauncher:
    def __init__(self) -> None:
        self.plans: list[object] = []

    def launch(self, plan: object) -> str:
        self.plans.append(plan)
        return "operations/safe-dry-run-1"


class DashboardDryRunTests(unittest.TestCase):
    def test_sample_plan_uses_fixed_safe_overrides(self) -> None:
        plan = build_dry_run_plan(
            DryRunRequest(
                briefing_type="closing_briefing",
                mode=DryRunMode.SAMPLE,
            )
        )

        self.assertEqual(plan.llm_mode, "sample")
        self.assertEqual(plan.llm_run_call_budget, 2)
        self.assertEqual(plan.telegram_mode, "dry_run")
        self.assertFalse(plan.confirm_live_send)

    def test_provider_plan_keeps_telegram_dry_run_and_budget_six(self) -> None:
        plan = build_dry_run_plan(
            DryRunRequest(
                briefing_type="afternoon_briefing",
                mode=DryRunMode.PROVIDER,
            )
        )

        self.assertEqual(plan.llm_mode, "live")
        self.assertEqual(plan.llm_run_call_budget, 6)
        self.assertEqual(plan.telegram_mode, "dry_run")
        self.assertFalse(plan.confirm_live_send)

    def test_unknown_briefing_type_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            DryRunRequest(briefing_type="unexpected", mode=DryRunMode.SAMPLE)

    def test_audit_failure_blocks_launcher(self) -> None:
        launcher = FakeLauncher()
        coordinator = DashboardDryRunCoordinator(FakeAuditStore(fail=True), launcher)

        with self.assertRaises(DashboardAuditError):
            coordinator.request(
                DryRunRequest(
                    briefing_type="morning_briefing",
                    mode=DryRunMode.SAMPLE,
                ),
                actor_id="local-test",
            )

        self.assertEqual(launcher.plans, [])

    def test_success_records_requested_and_accepted_events(self) -> None:
        audit = FakeAuditStore()
        launcher = FakeLauncher()
        coordinator = DashboardDryRunCoordinator(audit, launcher)

        result = coordinator.request(
            DryRunRequest(
                briefing_type="morning_intraday_briefing",
                mode=DryRunMode.PROVIDER,
            ),
            actor_id="local-test",
        )

        self.assertEqual(result.operation_name, "operations/safe-dry-run-1")
        self.assertEqual(audit.events, ["requested", "accepted"])
        self.assertEqual(len(launcher.plans), 1)


if __name__ == "__main__":
    unittest.main()
