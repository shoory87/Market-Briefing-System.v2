from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from market_briefing.final_completion_report import (
    CompletionEvidencePaths,
    FinalCompletionReportError,
    generate_final_completion_report,
)
from market_briefing.final_completion_cli import (
    _build_parser,
    _evidence_paths,
    main as completion_main,
)
from tests.final_completion_test_data import (
    read_json,
    report_with_channel_mismatch,
    write_complete_evidence,
    write_json,
    write_required_evidence,
)


class FinalCompletionReportTests(unittest.TestCase):
    def test_cli_in_progress_returns_exit_two(self) -> None:
        with (
            patch(
                "market_briefing.final_completion_cli.generate_final_completion_report",
                return_value={
                    "status": "IN_PROGRESS",
                    "completed_gate_count": 15,
                    "pending_gate_count": 1,
                },
            ),
            redirect_stdout(StringIO()),
        ):
            code = completion_main(
                ["--date-kst", "2026-08-23", "--project-root", "."]
            )

        self.assertEqual(code, 2)

    def test_cli_pass_returns_exit_zero(self) -> None:
        with (
            patch(
                "market_briefing.final_completion_cli.generate_final_completion_report",
                return_value={
                    "status": "PASS",
                    "completed_gate_count": 16,
                    "pending_gate_count": 0,
                },
            ),
            redirect_stdout(StringIO()),
        ):
            code = completion_main(
                ["--date-kst", "2026-08-23", "--project-root", "."]
            )

        self.assertEqual(code, 0)

    def test_cli_invalid_date_returns_concise_error(self) -> None:
        with redirect_stderr(StringIO()) as stderr:
            code = completion_main(
                [
                    "--date-kst",
                    "invalid",
                    "--project-root",
                    ".",
                ]
            )

        self.assertEqual(code, 2)
        self.assertEqual(
            stderr.getvalue(),
            "error: date_kst must be YYYY-MM-DD.\n",
        )

    def test_cli_project_root_resolves_current_v3_evidence(self) -> None:
        parser = _build_parser()

        args = parser.parse_args(
            [
                "--date-kst",
                "2026-08-23",
                "--project-root",
                ".",
            ]
        )
        evidence = _evidence_paths(args)

        self.assertEqual(
            evidence.channel_release_acceptance,
            Path("output/channel-release-queue")
            / "channel-release-queue-production-acceptance-20260823.json",
        )
        self.assertEqual(
            evidence.final_regression_report,
            Path("outputs/final_regression_closeout/2026-08-23")
            / "final_regression_report.json",
        )
        self.assertNotIn(
            "phase15bd_rollout_report",
            CompletionEvidencePaths.__dataclass_fields__,
        )

    def test_report_rejects_legacy_false_pass_without_new_operational_gates(
        self,
    ) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            evidence = write_required_evidence(root)
            legacy_only = CompletionEvidencePaths(
                phase15bb_closeout=evidence.phase15bb_closeout,
                phase15bc_campaign=evidence.phase15bc_campaign,
                phase15bd_plan=evidence.phase15bd_plan,
                dashboard_build=evidence.dashboard_build,
                dashboard_readiness=evidence.dashboard_readiness,
                phase17_observability_plan=evidence.phase17_observability_plan,
                dashboard_deployment_report=write_json(
                    root / "dashboard.json",
                    {"status": "PASS"},
                ),
                phase17_closeout_report=write_json(
                    root / "phase17.json",
                    {"status": "PASS"},
                ),
            )

            report = generate_final_completion_report(
                evidence=legacy_only,
                date_kst="2026-07-25",
                output_dir=root / "reports",
            )

        self.assertEqual(report["status"], "IN_PROGRESS")
        self.assertIn(
            "phase17a_private_admin_alert_closeout",
            report["pending_gates"],
        )
        self.assertIn(
            "phase18_dashboard_operations_closeout",
            report["pending_gates"],
        )
        self.assertIn("final_regression_validation", report["pending_gates"])

    def test_report_keeps_completion_open_when_final_evidence_is_absent(
        self,
    ) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            report = generate_final_completion_report(
                evidence=write_required_evidence(root),
                date_kst="2026-07-25",
                output_dir=root / "reports",
            )
            saved = read_json(
                root / "reports" / "2026-07-25" / "final_completion_report.json"
            )
            markdown = (
                root / "reports" / "2026-07-25" / "final_completion_report.md"
            ).read_text(encoding="utf-8")

        self.assertEqual(report["status"], "IN_PROGRESS")
        self.assertEqual(saved["schema_version"], "final_completion_report.v3")
        self.assertEqual(saved["completed_gate_count"], 3)
        self.assertEqual(saved["pending_gate_count"], 13)
        self.assertFalse(saved["external_mutation_performed"])
        self.assertIn(
            "프로젝트는 아직 완료로 판정할 수 없습니다.",
            markdown,
        )
        self.assertEqual(
            saved["next_approval_candidates"],
            report["next_approval_candidates"],
        )
        self.assertEqual(
            report["next_approval_candidates"][0],
            "Complete the Phase 16 private Dashboard deployment",
        )

    def test_report_v3_requires_current_operational_scope(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            legacy_evidence = replace(
                write_complete_evidence(root),
                phase19_window_report=None,
                phase19_security_report=None,
                publication_smoke_report=None,
                instagram_smoke_report=None,
                youtube_smoke_report=None,
                subscriber_web_summary=None,
                subscriber_web_pilot_gate=None,
                subscriber_freshness_closeout=None,
                channel_release_deployment=None,
                channel_release_acceptance=None,
            )

            report = generate_final_completion_report(
                evidence=legacy_evidence,
                date_kst="2026-08-23",
                output_dir=root / "reports",
            )

        self.assertEqual(report["schema_version"], "final_completion_report.v3")
        self.assertEqual(report["status"], "IN_PROGRESS")
        self.assertIn(
            "phase19_core3_scheduled_dry_run_closeout",
            report["pending_gates"],
        )
        self.assertIn(
            "phase23_subscriber_web_runapp_pilot",
            report["pending_gates"],
        )
        self.assertIn(
            "channel_release_queue_production_acceptance",
            report["pending_gates"],
        )

    def test_report_is_pass_only_when_all_strict_evidence_is_pass(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            report = generate_final_completion_report(
                evidence=write_complete_evidence(root),
                date_kst="2026-08-23",
                output_dir=root / "reports",
            )
            markdown = (
                root / "reports" / "2026-08-23" / "final_completion_report.md"
            ).read_text(encoding="utf-8")

        self.assertEqual(report["status"], "PASS")
        self.assertEqual(report["pending_gate_count"], 0)
        self.assertEqual(report["completed_gate_count"], 16)
        self.assertEqual(
            report["supersessions"],
            [
                {
                    "superseded_gate": "phase15bd_controlled_production_rollout",
                    "superseding_gate": "phase19_core3_scheduled_dry_run_closeout",
                }
            ],
        )
        self.assertIn("프로젝트 완료: PASS", markdown)

    def test_report_rejects_regression_count_1245(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            evidence = write_complete_evidence(root)
            regression_path = evidence.final_regression_report
            self.assertIsNotNone(regression_path)
            regression = read_json(regression_path or root / "missing.json")
            regression["unittest_count"] = 1245
            write_json(regression_path or root / "missing.json", regression)

            report = generate_final_completion_report(
                evidence=evidence,
                date_kst="2026-08-23",
                output_dir=root / "reports",
            )

        self.assertIn("final_regression_validation", report["pending_gates"])

    def test_report_accepts_regression_count_1246(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            report = generate_final_completion_report(
                evidence=write_complete_evidence(root),
                date_kst="2026-08-23",
                output_dir=root / "reports",
            )

        self.assertNotIn("final_regression_validation", report["pending_gates"])

    def test_report_rejects_channel_deployment_date_mismatch(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            evidence = write_complete_evidence(root)
            deployment_path = evidence.channel_release_deployment
            self.assertIsNotNone(deployment_path)
            deployment = read_json(deployment_path or root / "missing.json")
            deployment["date_kst"] = "2026-08-22"
            write_json(deployment_path or root / "missing.json", deployment)

            report = generate_final_completion_report(
                evidence=evidence,
                date_kst="2026-08-23",
                output_dir=root / "reports",
            )

        self.assertIn("channel_release_queue_deployment", report["pending_gates"])

    def test_report_rejects_channel_acceptance_date_mismatch(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            evidence = write_complete_evidence(root)
            acceptance_path = evidence.channel_release_acceptance
            self.assertIsNotNone(acceptance_path)
            acceptance = read_json(acceptance_path or root / "missing.json")
            acceptance["date_kst"] = "2026-08-22"
            write_json(acceptance_path or root / "missing.json", acceptance)

            report = generate_final_completion_report(
                evidence=evidence,
                date_kst="2026-08-23",
                output_dir=root / "reports",
            )

        self.assertIn(
            "channel_release_queue_production_acceptance",
            report["pending_gates"],
        )

    def test_report_rejects_channel_project_mismatch(self) -> None:
        with TemporaryDirectory() as temp_dir:
            report = report_with_channel_mismatch(Path(temp_dir), "project")

        self.assertIn(
            "channel_release_queue_production_acceptance",
            report["pending_gates"],
        )

    def test_report_rejects_channel_region_mismatch(self) -> None:
        with TemporaryDirectory() as temp_dir:
            report = report_with_channel_mismatch(Path(temp_dir), "region")

        self.assertIn(
            "channel_release_queue_production_acceptance",
            report["pending_gates"],
        )

    def test_report_rejects_channel_revision_mismatch(self) -> None:
        with TemporaryDirectory() as temp_dir:
            report = report_with_channel_mismatch(Path(temp_dir), "revision")

        self.assertIn(
            "channel_release_queue_production_acceptance",
            report["pending_gates"],
        )

    def test_report_rejects_channel_traffic_mismatch(self) -> None:
        with TemporaryDirectory() as temp_dir:
            report = report_with_channel_mismatch(Path(temp_dir), "traffic")

        self.assertIn(
            "channel_release_queue_production_acceptance",
            report["pending_gates"],
        )

    def test_report_rejects_channel_iap_mismatch(self) -> None:
        with TemporaryDirectory() as temp_dir:
            report = report_with_channel_mismatch(Path(temp_dir), "iap")

        self.assertIn(
            "channel_release_queue_production_acceptance",
            report["pending_gates"],
        )

    def test_report_rejects_operations_without_sample_and_restore_evidence(
        self,
    ) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            evidence = write_complete_evidence(root)
            operations_path = evidence.dashboard_operations_closeout_report
            self.assertIsNotNone(operations_path)
            operations = read_json(operations_path or root / "missing.json")
            operations.pop("sample_operation_pass", None)
            operations.pop("safety_restore_pass", None)
            write_json(
                operations_path or root / "missing.json",
                operations,
            )

            report = generate_final_completion_report(
                evidence=evidence,
                date_kst="2026-08-23",
                output_dir=root / "reports",
            )

        self.assertEqual(report["status"], "IN_PROGRESS")
        self.assertIn(
            "phase18_dashboard_operations_closeout",
            report["pending_gates"],
        )

    def test_report_rejects_foundational_evidence_that_is_not_pass(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            evidence = write_required_evidence(root, campaign_status="FAIL")

            with self.assertRaises(FinalCompletionReportError):
                generate_final_completion_report(
                    evidence=evidence,
                    date_kst="2026-07-25",
                    output_dir=root / "reports",
                )

    def test_phase17_candidate_names_only_remaining_policy_channel_work(
        self,
    ) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            evidence = replace(
                write_complete_evidence(root),
                phase17_closeout_report=None,
            )

            report = generate_final_completion_report(
                evidence=evidence,
                date_kst="2026-08-23",
                output_dir=root / "reports",
            )

        self.assertIn(
            "Complete Phase 17 alert policies and private channel binding",
            report["next_approval_candidates"],
        )

if __name__ == "__main__":
    unittest.main()
