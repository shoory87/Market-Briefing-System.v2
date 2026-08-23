from __future__ import annotations

from contextlib import redirect_stdout
from importlib import import_module, util
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest


MODULE_NAME = "market_briefing.phase17_image_deployment_plan"


class Phase17ImageDeploymentPlanTests(unittest.TestCase):
    def _module(self):
        spec = util.find_spec(MODULE_NAME)
        self.assertIsNotNone(spec, "Phase 17 image deployment planner is required")
        return import_module(MODULE_NAME)

    def _request(self, module, output_dir: Path):
        return module.Phase17ImageDeploymentRequest(
            date_kst="2026-07-21",
            output_dir=output_dir,
            project_id="marketsignalnote-v2",
            region="asia-northeast3",
            repository="market-briefing",
            image_name="market-briefing-system-v2",
            current_image_tag="phase15ba-krx-holiday-calendar-20260716-r1",
            target_image_tag="phase17-operational-events-20260721-r1",
        )

    def test_plan_requires_phase15bb_closeout_and_safe_defaults(self) -> None:
        # Given
        module = self._module()
        with TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir)

            # When
            report = module.generate_phase17_image_deployment_plan(
                self._request(module, output_dir)
            )

            # Then
            self.assertEqual(report["status"], "WAITING_FOR_PHASE15BB_CLOSEOUT")
            self.assertFalse(report["gcp_mutation_performed"])
            self.assertTrue(report["operator_approval_required"])
            self.assertEqual(report["job_count"], 9)
            self.assertEqual(report["expected_runtime"]["llm_mode"], "sample")
            self.assertEqual(report["expected_runtime"]["llm_run_call_budget"], 2)
            self.assertEqual(report["expected_runtime"]["telegram_mode"], "dry_run")
            self.assertTrue(report["phase15bb_closeout_required"])

    def test_precheck_blocks_temporary_iam_and_non_sample_runtime(self) -> None:
        # Given
        module = self._module()
        with TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir)
            module.generate_phase17_image_deployment_plan(
                self._request(module, output_dir)
            )

            # When
            script = (
                output_dir
                / "2026-07-21"
                / "gcloud_17_image_precheck.dry_run.ps1"
            ).read_text(encoding="utf-8")

            # Then
            self.assertIn("roles/run.developer", script)
            self.assertIn("scheduler-market-briefing-closing-briefing", script)
            self.assertIn("state", script)
            self.assertIn("ENABLED", script)
            self.assertIn("LLM_MODE", script)
            self.assertIn("'sample'", script)
            self.assertIn("LLM_RUN_CALL_BUDGET", script)
            self.assertIn("TELEGRAM_MODE", script)
            self.assertIn("COLLECTOR_MODE", script)
            self.assertIn("--due-only", script)
            self.assertNotIn("TELEGRAM_MODE=live", script)

    def test_image_update_changes_only_the_nine_job_images(self) -> None:
        # Given
        module = self._module()
        with TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir)
            module.generate_phase17_image_deployment_plan(
                self._request(module, output_dir)
            )

            # When
            script = (
                output_dir
                / "2026-07-21"
                / "gcloud_17_update_images.operator_run.ps1"
            ).read_text(encoding="utf-8")

            # Then
            self.assertIn("[switch]$ConfirmImageUpdate", script)
            self.assertEqual(script.count('--image "$TargetImage"'), 9)
            self.assertEqual(script.count('--image "$CurrentImage"'), 1)
            self.assertIn("phase17-operational-events-20260721-r1", script)
            self.assertNotIn("--update-env-vars", script)
            self.assertNotIn("--set-env-vars", script)
            self.assertNotIn("--args", script)
            self.assertNotIn("scheduler jobs pause", script.lower())
            self.assertNotIn("scheduler jobs resume", script.lower())
            self.assertNotIn("scheduler jobs update", script.lower())
            self.assertNotIn("scheduler jobs delete", script.lower())
            self.assertNotIn("scheduler jobs create", script.lower())
            self.assertNotIn("gcloud run jobs execute", script)
            self.assertNotIn("TELEGRAM_MODE=live", script)

    def test_build_and_rollback_require_separate_approval(self) -> None:
        # Given
        module = self._module()
        with TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir)
            module.generate_phase17_image_deployment_plan(
                self._request(module, output_dir)
            )

            # When
            build = (
                output_dir / "2026-07-21" / "gcloud_17_build.operator_run.ps1"
            ).read_text(encoding="utf-8")
            rollback = (
                output_dir
                / "2026-07-21"
                / "gcloud_17_rollback_images.operator_run.ps1"
            ).read_text(encoding="utf-8")

            # Then
            self.assertIn("[switch]$ConfirmBuild", build)
            self.assertIn("gcloud builds submit", build)
            self.assertIn("roles/run.developer", build)
            self.assertIn("scheduler jobs describe", build)
            self.assertIn("LLM_MODE", build)
            self.assertIn("phase15ba-krx-holiday-calendar-20260716-r1", build)
            self.assertLess(
                build.index("scheduler jobs describe"),
                build.index("gcloud builds submit"),
            )
            self.assertIn("[switch]$ConfirmRollback", rollback)
            self.assertEqual(rollback.count("gcloud run jobs update"), 1)
            self.assertNotIn("--update-env-vars", rollback)
            self.assertNotIn("scheduler jobs pause", rollback.lower())
            self.assertNotIn("scheduler jobs resume", rollback.lower())
            self.assertNotIn("scheduler jobs update", rollback.lower())
            self.assertNotIn("scheduler jobs delete", rollback.lower())
            self.assertNotIn("scheduler jobs create", rollback.lower())

    def test_partial_image_update_rolls_back_updated_jobs(self) -> None:
        # Given
        module = self._module()
        with TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir)
            module.generate_phase17_image_deployment_plan(
                self._request(module, output_dir)
            )

            # When
            update = (
                output_dir
                / "2026-07-21"
                / "gcloud_17_update_images.operator_run.ps1"
            ).read_text(encoding="utf-8")
            rollback = (
                output_dir
                / "2026-07-21"
                / "gcloud_17_rollback_images.operator_run.ps1"
            ).read_text(encoding="utf-8")

            # Then
            self.assertIn("catch", update)
            self.assertIn("foreach ($Expected in $Jobs)", update)
            self.assertIn("if ($Container.image -eq $TargetImage)", update)
            self.assertIn("$RollbackFailures", update)
            self.assertIn("$CurrentImage", update)
            self.assertIn("Partial deployment rollback failed", update)
            self.assertIn("$AllowedImages", rollback)
            self.assertIn("if ($Container.image -eq $TargetImage)", rollback)
            self.assertIn("$RollbackFailures", rollback)
            self.assertIn("Rollback convergence verification failed", rollback)
            self.assertIn("phase15ba-krx-holiday-calendar-20260716-r1", rollback)
            self.assertIn("phase17-operational-events-20260721-r1", rollback)

    def test_rejects_mutable_or_equal_image_tags(self) -> None:
        # Given
        module = self._module()
        with TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir)
            request = module.Phase17ImageDeploymentRequest(
                date_kst="2026-07-21",
                output_dir=output_dir,
                project_id="marketsignalnote-v2",
                region="asia-northeast3",
                repository="market-briefing",
                image_name="market-briefing-system-v2",
                current_image_tag="phase15ba-krx-holiday-calendar-20260716-r1",
                target_image_tag="latest",
            )

            # When / Then
            with self.assertRaises(module.Phase17ImageDeploymentPlanError):
                module.generate_phase17_image_deployment_plan(request)

            equal_request = module.Phase17ImageDeploymentRequest(
                date_kst="2026-07-21",
                output_dir=output_dir,
                project_id="marketsignalnote-v2",
                region="asia-northeast3",
                repository="market-briefing",
                image_name="market-briefing-system-v2",
                current_image_tag="phase15ba-krx-holiday-calendar-20260716-r1",
                target_image_tag="phase15ba-krx-holiday-calendar-20260716-r1",
            )
            with self.assertRaises(module.Phase17ImageDeploymentPlanError):
                module.generate_phase17_image_deployment_plan(equal_request)

    def test_module_cli_generates_plan_without_cloud_execution(self) -> None:
        # Given
        module = self._module()
        with TemporaryDirectory() as temp_dir:
            argv = [
                "--date-kst",
                "2026-07-21",
                "--output-dir",
                temp_dir,
                "--project-id",
                "marketsignalnote-v2",
                "--current-image-tag",
                "phase15ba-krx-holiday-calendar-20260716-r1",
                "--target-image-tag",
                "phase17-operational-events-20260721-r1",
            ]

            # When
            with redirect_stdout(StringIO()) as stdout:
                code = module.main(argv)

            # Then
            self.assertEqual(code, 0)
            self.assertIn("WAITING_FOR_PHASE15BB_CLOSEOUT", stdout.getvalue())
            self.assertIn("gcp_mutation_performed: False", stdout.getvalue())


if __name__ == "__main__":
    unittest.main()
