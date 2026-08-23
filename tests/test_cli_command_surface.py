from __future__ import annotations

import argparse
from datetime import date
import unittest

from market_briefing.cli import build_parser


EXPECTED_COMMANDS = (
    "validate",
    "validate-samples",
    "source-plan",
    "collector-secrets",
    "collect-sources",
    "promote-collection",
    "automation-plan",
    "scheduled-briefing-job",
    "build-evidence",
    "quality-review",
    "render-telegram",
    "send-telegram",
    "llm-check",
    "run",
    "eval-report",
    "phase10-sample-dry-run",
    "phase11-live-llm-dry-run",
    "phase13-telegram-dry-run",
    "phase13-live-smoke",
    "phase14-deployment-dry-run",
    "phase14b-deployment-hardening",
    "phase15e-scheduler-resume-plan",
    "phase15g-first-window-monitoring-plan",
    "phase15h-first-window-verification",
    "phase15i-pre-live-security-gate",
    "phase15l-provider-rerun-plan",
    "phase15aa-live-approval-checklist",
    "phase15ab-limited-scheduled-dry-run",
    "phase15ad-live-canary-plan",
    "phase15ad-live-canary-verification",
    "phase15ae-limited-live-rollout-plan",
    "phase15ae-limited-live-rollout-verification",
    "phase15ag-provider-capacity-decision",
    "phase15az-fix-pack-deployment-plan",
    "phase15ba-scheduled-closing-plan",
    "phase15ba-scheduled-closing-verification",
    "phase15bc-nine-briefing-campaign",
    "phase15bd-controlled-production-rollout-plan",
    "phase15bd-closeout-plan",
    "phase15bd-closeout-verify",
    "phase17-observability-plan",
    "phase17-observability-closeout",
    "phase17-admin-alert-plan",
    "phase17-admin-alert-closeout",
    "phase18-dashboard-authenticated-qa-report",
    "phase18-dashboard-confirmation-reuse-contract",
    "phase18-dashboard-production-smoke-report",
    "phase18-dashboard-operations-closeout",
    "final-regression-closeout",
    "publication-build",
    "publication-build-gcs",
    "instagram-build",
    "instagram-build-gcs",
    "youtube-build",
    "youtube-build-gcs",
)


class CliCommandSurfaceTests(unittest.TestCase):
    def test_all_commands_have_a_callable_handler(self) -> None:
        parser = build_parser()
        subparsers = next(
            action
            for action in parser._actions
            if isinstance(action, argparse._SubParsersAction)
        )

        self.assertEqual(tuple(subparsers.choices), EXPECTED_COMMANDS)
        for command, command_parser in subparsers.choices.items():
            with self.subTest(command=command):
                self.assertTrue(callable(command_parser.get_default("func")))

    def test_final_regression_closeout_has_a_date_default(self) -> None:
        parser = build_parser()

        args = parser.parse_args(["final-regression-closeout"])

        self.assertEqual(date.fromisoformat(args.date_kst).isoformat(), args.date_kst)
        self.assertEqual(args.project_root, ".")


if __name__ == "__main__":
    unittest.main()
