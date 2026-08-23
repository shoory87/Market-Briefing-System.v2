from __future__ import annotations

import unittest

from market_briefing.dashboard_dry_run import BRIEFING_TYPES
from market_briefing.dashboard_operations import (
    CORE_LIVE_BRIEFINGS,
    DashboardOperationError,
    DashboardOperationKind,
    DashboardOperationRequest,
    OperationRisk,
    build_operation_plan,
)


class DashboardOperationPlanTests(unittest.TestCase):
    def test_sample_run_uses_fixed_safe_execution_profile(self) -> None:
        plan = build_operation_plan(
            DashboardOperationRequest(
                kind=DashboardOperationKind.RUN_SAMPLE,
                briefing_type="closing_briefing",
            )
        )

        self.assertEqual(plan.risk, OperationRisk.L1)
        self.assertFalse(plan.requires_confirmation)
        self.assertEqual(len(plan.targets), 1)
        target = plan.targets[0]
        self.assertEqual(target.llm_mode, "sample")
        self.assertEqual(target.llm_run_call_budget, 2)
        self.assertEqual(target.llm_max_retries, 0)
        self.assertEqual(target.telegram_mode, "dry_run")
        self.assertTrue(target.execution_only)
        self.assertFalse(target.confirm_live_send)

    def test_provider_run_keeps_telegram_dry_run(self) -> None:
        plan = build_operation_plan(
            DashboardOperationRequest(
                kind=DashboardOperationKind.RUN_PROVIDER,
                briefing_type="afternoon_briefing",
            )
        )

        target = plan.targets[0]
        self.assertEqual(target.llm_mode, "live")
        self.assertEqual(target.llm_run_call_budget, 6)
        self.assertEqual(target.telegram_mode, "dry_run")
        self.assertFalse(plan.telegram_api_possible)

    def test_live_operation_rejects_non_core_briefing(self) -> None:
        with self.assertRaises(DashboardOperationError):
            build_operation_plan(
                DashboardOperationRequest(
                    kind=DashboardOperationKind.RUN_LIVE_DUE,
                    briefing_type="morning_briefing",
                )
            )

    def test_live_operation_is_l3_and_requires_confirmation(self) -> None:
        plan = build_operation_plan(
            DashboardOperationRequest(
                kind=DashboardOperationKind.RUN_LIVE_DUE,
                briefing_type="morning_intraday_briefing",
            )
        )

        self.assertEqual(plan.risk, OperationRisk.L3)
        self.assertTrue(plan.requires_confirmation)
        self.assertTrue(plan.telegram_api_possible)
        self.assertTrue(plan.targets[0].confirm_live_send)
        self.assertEqual(plan.targets[0].telegram_mode, "live")

    def test_safe_profile_covers_all_nine_briefings(self) -> None:
        plan = build_operation_plan(
            DashboardOperationRequest(
                kind=DashboardOperationKind.APPLY_SAFE_PROFILE,
            )
        )

        self.assertEqual(
            {target.briefing_type for target in plan.targets},
            set(BRIEFING_TYPES),
        )
        self.assertTrue(
            all(target.telegram_mode == "dry_run" for target in plan.targets)
        )
        self.assertTrue(
            all(target.llm_run_call_budget == 2 for target in plan.targets)
        )

    def test_core_live_profile_keeps_non_core_briefings_safe(self) -> None:
        plan = build_operation_plan(
            DashboardOperationRequest(
                kind=DashboardOperationKind.APPLY_CORE3_LIVE_PROFILE,
            )
        )

        self.assertEqual(plan.risk, OperationRisk.L3)
        self.assertTrue(plan.requires_confirmation)
        live_targets = {
            target.briefing_type
            for target in plan.targets
            if target.telegram_mode == "live"
        }
        self.assertEqual(live_targets, set(CORE_LIVE_BRIEFINGS))
        for target in plan.targets:
            if target.briefing_type not in CORE_LIVE_BRIEFINGS:
                self.assertEqual(target.llm_mode, "sample")
                self.assertEqual(target.llm_run_call_budget, 2)
                self.assertEqual(target.telegram_mode, "dry_run")

    def test_single_target_operation_requires_briefing_type(self) -> None:
        with self.assertRaises(DashboardOperationError):
            build_operation_plan(
                DashboardOperationRequest(
                    kind=DashboardOperationKind.PAUSE_SCHEDULER,
                )
            )

    def test_profile_operation_rejects_single_briefing_target(self) -> None:
        with self.assertRaises(DashboardOperationError):
            build_operation_plan(
                DashboardOperationRequest(
                    kind=DashboardOperationKind.APPLY_SAFE_PROFILE,
                    briefing_type="closing_briefing",
                )
            )

    def test_unknown_briefing_type_is_rejected_at_boundary(self) -> None:
        with self.assertRaises(ValueError):
            DashboardOperationRequest(
                kind=DashboardOperationKind.RUN_SAMPLE,
                briefing_type="unexpected",
            )


if __name__ == "__main__":
    unittest.main()
