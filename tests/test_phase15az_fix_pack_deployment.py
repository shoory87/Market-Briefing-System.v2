from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from importlib import import_module, util
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from market_briefing.cli import main


MODULE_NAME = "market_briefing.phase15az_fix_pack_deployment"


class Phase15AZFixPackDeploymentTests(unittest.TestCase):
    def _module(self):
        spec = util.find_spec(MODULE_NAME)
        self.assertIsNotNone(spec, "Phase 15AZ deployment planner module is required")
        return import_module(MODULE_NAME)

    def test_generates_image_only_plan_for_all_nine_jobs(self) -> None:
        # Given
        module = self._module()
        with TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir) / "phase15az"
            request = module.Phase15AZDeploymentRequest(
                date_kst="2026-07-16",
                output_dir=output_dir,
                project_id="marketsignalnote-v2",
                region="asia-northeast3",
                repository="market-briefing",
                image_name="market-briefing-system-v2",
                current_image_tag="phase15aw-mixed-market-scope-20260715-r1",
                target_image_tag="phase15az-final-source-guard-20260716-r1",
            )

            # When
            report = module.generate_phase15az_fix_pack_deployment_plan(request)
            report_dir = output_dir / "2026-07-16"

            # Then
            self.assertEqual(report["summary"]["overall_status"], "READY_FOR_OPERATOR_APPROVAL")
            self.assertEqual(report["summary"]["job_count"], 9)
            self.assertFalse(report["gcp_execution"])
            self.assertFalse(report["telegram_api_execution"])
            self.assertTrue(report["summary"]["broad_live_telegram_closed"])
            self.assertEqual(
                report["expected_runtime"]["llm_modes"]["closing_briefing"],
                "sample",
            )
            self.assertEqual(
                report["expected_runtime"]["llm_modes"]["afternoon_briefing"],
                "live",
            )
            for filename in (
                "phase15az_fix_pack_deployment_plan.json",
                "phase15az_fix_pack_deployment_plan.md",
                "gcloud_15az_precheck.dry_run.ps1",
                "gcloud_15az_build.operator_run.ps1",
                "gcloud_15az_update_image.operator_run.ps1",
                "gcloud_15az_verify.dry_run.ps1",
                "gcloud_15az_closing_provider_smoke.operator_run.ps1",
                "gcloud_15az_restore_closing.operator_run.ps1",
            ):
                self.assertTrue((report_dir / filename).is_file(), filename)

    def test_image_update_preserves_runtime_configuration(self) -> None:
        # Given
        module = self._module()
        with TemporaryDirectory() as temp_dir:
            request = module.Phase15AZDeploymentRequest(
                date_kst="2026-07-16",
                output_dir=Path(temp_dir),
                project_id="marketsignalnote-v2",
                region="asia-northeast3",
                repository="market-briefing",
                image_name="market-briefing-system-v2",
                current_image_tag="phase15aw-mixed-market-scope-20260715-r1",
                target_image_tag="phase15az-final-source-guard-20260716-r1",
            )
            report = module.generate_phase15az_fix_pack_deployment_plan(request)

            # When
            script = (
                Path(temp_dir)
                / "2026-07-16"
                / "gcloud_15az_update_image.operator_run.ps1"
            ).read_text(encoding="utf-8")

            # Then
            self.assertEqual(script.count("gcloud run jobs update"), 9)
            self.assertIn("phase15az-final-source-guard-20260716-r1", script)
            self.assertNotIn("--update-env-vars", script)
            self.assertNotIn("--set-env-vars", script)
            self.assertNotIn("--args", script)
            self.assertNotIn("scheduler", script.lower())
            self.assertNotIn("TELEGRAM_MODE=live", script)
            self.assertNotIn("LLM_MODE=", script)

    def test_precheck_locks_mixed_llm_modes_and_safe_defaults(self) -> None:
        # Given
        module = self._module()
        with TemporaryDirectory() as temp_dir:
            request = module.Phase15AZDeploymentRequest(
                date_kst="2026-07-16",
                output_dir=Path(temp_dir),
                project_id="marketsignalnote-v2",
                region="asia-northeast3",
                repository="market-briefing",
                image_name="market-briefing-system-v2",
                current_image_tag="phase15aw-mixed-market-scope-20260715-r1",
                target_image_tag="phase15az-final-source-guard-20260716-r1",
            )
            module.generate_phase15az_fix_pack_deployment_plan(request)

            # When
            script = (
                Path(temp_dir) / "2026-07-16" / "gcloud_15az_precheck.dry_run.ps1"
            ).read_text(encoding="utf-8")

            # Then
            self.assertIn("closing_briefing", script)
            self.assertIn("ExpectedLlmMode = 'sample'", script)
            self.assertIn("ExpectedLlmMode = 'live'", script)
            self.assertIn("TELEGRAM_MODE", script)
            self.assertIn("LLM_RUN_CALL_BUDGET", script)
            self.assertIn("LLM_MAX_RETRIES", script)
            self.assertIn("COLLECTOR_MODE", script)
            self.assertIn("--due-only", script)
            self.assertIn("phase15aw-mixed-market-scope-20260715-r1", script)
            self.assertNotIn("TELEGRAM_MODE=live", script)

    def test_precheck_supports_all_sample_safe_baseline(self) -> None:
        # Given
        module = self._module()
        with TemporaryDirectory() as temp_dir:
            request = module.Phase15AZDeploymentRequest(
                date_kst="2026-07-21",
                output_dir=Path(temp_dir),
                project_id="marketsignalnote-v2",
                region="asia-northeast3",
                repository="market-briefing",
                image_name="market-briefing-system-v2",
                current_image_tag="phase15ba-krx-holiday-calendar-20260716-r1",
                target_image_tag="phase15bb-liquidity-source-lock-20260721-r1",
                runtime_profile="all_sample",
            )

            # When
            report = module.generate_phase15az_fix_pack_deployment_plan(request)
            script = (
                Path(temp_dir) / "2026-07-21" / "gcloud_15az_precheck.dry_run.ps1"
            ).read_text(encoding="utf-8")

            # Then
            self.assertEqual(
                set(report["expected_runtime"]["llm_modes"].values()),
                {"sample"},
            )
            self.assertEqual(
                {job["llm_mode"] for job in report["jobs"]},
                {"sample"},
            )
            self.assertEqual(script.count("ExpectedLlmMode = 'sample'"), 9)
            self.assertNotIn("ExpectedLlmMode = 'live'", script)

    def test_closing_smoke_is_dry_run_and_restores_sample_mode(self) -> None:
        # Given
        module = self._module()
        with TemporaryDirectory() as temp_dir:
            request = module.Phase15AZDeploymentRequest(
                date_kst="2026-07-16",
                output_dir=Path(temp_dir),
                project_id="marketsignalnote-v2",
                region="asia-northeast3",
                repository="market-briefing",
                image_name="market-briefing-system-v2",
                current_image_tag="phase15aw-mixed-market-scope-20260715-r1",
                target_image_tag="phase15az-final-source-guard-20260716-r1",
            )
            report = module.generate_phase15az_fix_pack_deployment_plan(request)

            # When
            script = (
                Path(temp_dir)
                / "2026-07-16"
                / "gcloud_15az_closing_provider_smoke.operator_run.ps1"
            ).read_text(encoding="utf-8")
            plan_markdown = (
                Path(temp_dir)
                / "2026-07-16"
                / "phase15az_fix_pack_deployment_plan.md"
            ).read_text(encoding="utf-8")

            # Then
            self.assertIn("market-briefing-closing-briefing", script)
            self.assertIn("LLM_MODE=live", script)
            self.assertIn("LLM_RUN_CALL_BUDGET=10", script)
            self.assertEqual(
                report["expected_runtime"]["closing_provider_smoke_budget"],
                10,
            )
            self.assertIn("LLM_MAX_RETRIES=1", script)
            self.assertEqual(
                report["expected_runtime"]["closing_provider_smoke_max_retries"],
                1,
            )
            self.assertIn("TELEGRAM_MODE=dry_run", script)
            self.assertIn("finally", script)
            self.assertIn("LLM_MODE=sample", script)
            self.assertIn("LLM_RUN_CALL_BUDGET=2", script)
            self.assertIn("LLM_MAX_RETRIES=0", script)
            self.assertNotIn("--confirm-live-send", script)
            self.assertNotIn("TELEGRAM_MODE=live", script)
            self.assertNotIn("scheduler", script.lower())
            self.assertIn("repair-capable budget: `10`", plan_markdown)

    def test_rejects_mutable_or_ambiguous_image_tags(self) -> None:
        # Given
        module = self._module()
        request = module.Phase15AZDeploymentRequest(
            date_kst="2026-07-16",
            output_dir=Path("outputs/phase15az"),
            project_id="marketsignalnote-v2",
            region="asia-northeast3",
            repository="market-briefing",
            image_name="market-briefing-system-v2",
            current_image_tag="phase15aw-mixed-market-scope-20260715-r1",
            target_image_tag="latest",
        )

        # When / Then
        with self.assertRaises(module.Phase15AZDeploymentPlanError):
            module.generate_phase15az_fix_pack_deployment_plan(request)

    def test_cli_generates_plan_without_gcp_execution(self) -> None:
        # Given
        with TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir) / "phase15az"
            argv = [
                "phase15az-fix-pack-deployment-plan",
                "--date-kst",
                "2026-07-16",
                "--output-dir",
                str(output_dir),
                "--current-image-tag",
                "phase15aw-mixed-market-scope-20260715-r1",
                "--target-image-tag",
                "phase15az-final-source-guard-20260716-r1",
            ]

            # When
            with redirect_stdout(StringIO()) as stdout, redirect_stderr(StringIO()):
                try:
                    code = main(argv)
                except SystemExit as exc:
                    code = int(exc.code)

            # Then
            self.assertEqual(code, 0)
            self.assertIn("READY_FOR_OPERATOR_APPROVAL", stdout.getvalue())
            self.assertIn("gcp_execution: False", stdout.getvalue())
            self.assertTrue(
                (
                    output_dir
                    / "2026-07-16"
                    / "phase15az_fix_pack_deployment_plan.json"
                ).is_file()
            )


if __name__ == "__main__":
    unittest.main()
