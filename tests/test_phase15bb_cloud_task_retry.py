from __future__ import annotations

from importlib import import_module, util
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

from market_briefing.jsonio import load_json_file
from market_briefing.market_calendar import load_market_calendar


MODULE_NAME = "market_briefing.phase15bb_cloud_task_retry"


class Phase15BBCloudTaskRetryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(__file__).resolve().parents[1]
        self.calendar = load_market_calendar(
            self.root / "configs" / "market_calendar.example.json"
        )

    def _module(self):
        spec = util.find_spec(MODULE_NAME)
        self.assertIsNotNone(spec, "Phase 15BB planner module is required")
        return import_module(MODULE_NAME)

    def test_generates_cloud_native_one_shot_plan_without_execution(self) -> None:
        # Given
        module = self._module()
        with TemporaryDirectory() as temp_dir:
            request = _request(module, Path(temp_dir))

            # When
            report = module.generate_phase15bb_cloud_task_plan(request, self.calendar)
            report_dir = request.output_dir / request.date_kst

            # Then
            self.assertEqual(report["summary"]["overall_status"], "READY_FOR_APPROVAL")
            self.assertFalse(report["gcp_execution"])
            self.assertFalse(report["telegram_api_execution"])
            self.assertFalse(report["windows_task_dependency"])
            self.assertEqual(report["target"]["briefing_type"], "closing_briefing")
            self.assertEqual(report["target"]["llm_run_call_budget"], 10)
            self.assertEqual(report["target"]["llm_max_retries"], 1)
            self.assertEqual(report["target"]["telegram_mode"], "dry_run")
            for filename in _expected_files():
                self.assertTrue((report_dir / filename).is_file(), filename)

    def test_override_body_changes_only_execution_runtime(self) -> None:
        # Given
        module = self._module()
        with TemporaryDirectory() as temp_dir:
            request = _request(module, Path(temp_dir))
            module.generate_phase15bb_cloud_task_plan(request, self.calendar)

            # When
            body = load_json_file(
                request.output_dir
                / request.date_kst
                / "cloud_run_override_request.json"
            )
            override = body["overrides"]["containerOverrides"][0]
            env = {item["name"]: item["value"] for item in override["env"]}

            # Then
            self.assertEqual(
                env,
                {
                    "LLM_MODE": "live",
                    "LLM_RUN_CALL_BUDGET": "10",
                    "LLM_MAX_RETRIES": "1",
                    "TELEGRAM_MODE": "dry_run",
                },
            )
            self.assertNotIn("args", override)
            serialized = str(body)
            self.assertNotIn("TELEGRAM_MODE': 'live", serialized)
            self.assertNotIn("confirm-live-send", serialized)
            self.assertNotIn("TOKEN", serialized.upper())

    def test_default_normalization_is_sample_budget2_for_all_nine_jobs(self) -> None:
        # Given
        module = self._module()
        with TemporaryDirectory() as temp_dir:
            request = _request(module, Path(temp_dir))
            module.generate_phase15bb_cloud_task_plan(request, self.calendar)

            # When
            script = (
                request.output_dir
                / request.date_kst
                / "gcloud_15bb_normalize_defaults.operator_run.ps1"
            ).read_text(encoding="utf-8")

            # Then
            self.assertEqual(script.count("gcloud run jobs update $JobName"), 9)
            self.assertEqual(script.count("LLM_MODE=sample"), 9)
            self.assertEqual(script.count("LLM_RUN_CALL_BUDGET=2"), 9)
            self.assertEqual(script.count("LLM_MAX_RETRIES=0"), 9)
            self.assertEqual(script.count("TELEGRAM_MODE=dry_run"), 9)
            self.assertNotIn("scheduler jobs update", script)
            self.assertNotIn("TELEGRAM_MODE=live", script)

    def test_one_shot_task_uses_oauth_and_never_runs_immediately(self) -> None:
        # Given
        module = self._module()
        with TemporaryDirectory() as temp_dir:
            request = _request(module, Path(temp_dir))
            module.generate_phase15bb_cloud_task_plan(request, self.calendar)

            # When
            script = (
                request.output_dir
                / request.date_kst
                / "gcloud_15bb_schedule_one_shot.operator_run.ps1"
            ).read_text(encoding="utf-8")

            # Then
            self.assertIn("gcloud tasks create-http-task", script)
            self.assertIn("2026-07-21T16:20:00+09:00", script)
            self.assertIn("--oauth-service-account-email", script)
            self.assertIn("--body-file", script)
            self.assertIn("run.googleapis.com/v2/projects", script)
            self.assertNotIn("gcloud tasks run", script)
            self.assertNotIn("gcloud run jobs update", script)
            self.assertNotIn("Register-ScheduledTask", script)
            self.assertIn("Closing Scheduler must be PAUSED", script)

    def test_isolates_only_closing_scheduler_and_cleanup_resumes_it(self) -> None:
        # Given
        module = self._module()
        with TemporaryDirectory() as temp_dir:
            request = _request(module, Path(temp_dir))
            module.generate_phase15bb_cloud_task_plan(request, self.calendar)
            report_dir = request.output_dir / request.date_kst

            # When
            isolate = (
                report_dir / "gcloud_15bb_isolate_closing_scheduler.operator_run.ps1"
            ).read_text(encoding="utf-8")
            cleanup = (
                report_dir / "gcloud_15bb_iam_cleanup.operator_run.ps1"
            ).read_text(encoding="utf-8")

            # Then
            self.assertIn(
                "gcloud scheduler jobs pause $SchedulerJob",
                isolate,
            )
            self.assertNotIn("gcloud run jobs update", isolate)
            self.assertNotIn("morning-briefing", isolate)
            self.assertIn(
                "gcloud scheduler jobs resume $SchedulerJob",
                cleanup,
            )
            self.assertIn("remove-iam-policy-binding", cleanup)

    def test_cleanup_removes_a_remaining_one_shot_task(self) -> None:
        # Given
        module = self._module()
        with TemporaryDirectory() as temp_dir:
            request = _request(module, Path(temp_dir))
            module.generate_phase15bb_cloud_task_plan(request, self.calendar)

            # When
            cleanup = (
                request.output_dir
                / request.date_kst
                / "gcloud_15bb_iam_cleanup.operator_run.ps1"
            ).read_text(encoding="utf-8")

            # Then
            self.assertIn("gcloud tasks describe $TaskId", cleanup)
            self.assertIn("gcloud tasks delete $TaskId", cleanup)
            self.assertIn("$TaskDescribeExit = $LASTEXITCODE", cleanup)

    def test_closeout_wrapper_always_restores_before_final_classification(self) -> None:
        # Given
        module = self._module()
        with TemporaryDirectory() as temp_dir:
            request = _request(module, Path(temp_dir))
            module.generate_phase15bb_cloud_task_plan(request, self.calendar)

            # When
            wrapper = (
                request.output_dir
                / request.date_kst
                / "gcloud_15bb_closeout_with_cleanup.operator_run.ps1"
            ).read_text(encoding="utf-8")

            # Then
            self.assertIn("2026-07-21T16:45:00+09:00", wrapper)
            self.assertIn("Refusing Phase 15BB closeout before the strict window", wrapper)
            self.assertIn("try {", wrapper)
            self.assertIn("finally {", wrapper)
            self.assertIn("gcloud_15bb_manifest_fetch.dry_run.ps1", wrapper)
            self.assertIn("gcloud_15bb_verify.dry_run.ps1", wrapper)
            self.assertIn("gcloud_15bb_normalize_defaults.operator_run.ps1", wrapper)
            self.assertIn("gcloud_15bb_iam_cleanup.operator_run.ps1", wrapper)
            self.assertIn("gcloud_15bb_post_normalization_precheck.dry_run.ps1", wrapper)
            self.assertIn("phase15bb_closeout_verify.dry_run.ps1", wrapper)
            self.assertLess(
                wrapper.index("gcloud_15bb_iam_cleanup.operator_run.ps1"),
                wrapper.index("phase15bb_closeout_verify.dry_run.ps1"),
            )
            self.assertNotIn("TELEGRAM_MODE=live", wrapper)

    def test_setup_uses_job_scoped_override_permission(self) -> None:
        # Given
        module = self._module()
        with TemporaryDirectory() as temp_dir:
            request = _request(module, Path(temp_dir))
            module.generate_phase15bb_cloud_task_plan(request, self.calendar)

            # When
            script = (
                request.output_dir
                / request.date_kst
                / "gcloud_15bb_cloud_tasks_setup.operator_run.ps1"
            ).read_text(encoding="utf-8")

            # Then
            self.assertIn("cloudtasks.googleapis.com", script)
            self.assertIn("gcloud tasks queues create", script)
            self.assertIn("--max-attempts=1", script)
            self.assertIn("gcloud run jobs add-iam-policy-binding $JobName", script)
            self.assertIn("roles/run.developer", script)
            self.assertNotIn("gcloud projects add-iam-policy-binding", script)

    def test_precheck_requires_safe_retry_default_for_all_jobs(self) -> None:
        # Given
        module = self._module()
        with TemporaryDirectory() as temp_dir:
            request = _request(module, Path(temp_dir))
            module.generate_phase15bb_cloud_task_plan(request, self.calendar)

            # When
            script = (
                request.output_dir
                / request.date_kst
                / "gcloud_15bb_post_normalization_precheck.dry_run.ps1"
            ).read_text(encoding="utf-8")

            # Then
            self.assertIn("$EnvMap['LLM_MAX_RETRIES'] -ne '0'", script)

    def test_expected_missing_resources_do_not_abort_powershell_stop_mode(self) -> None:
        # Given
        module = self._module()
        with TemporaryDirectory() as temp_dir:
            request = _request(module, Path(temp_dir))
            module.generate_phase15bb_cloud_task_plan(request, self.calendar)
            report_dir = request.output_dir / request.date_kst

            # When
            setup = (
                report_dir / "gcloud_15bb_cloud_tasks_setup.operator_run.ps1"
            ).read_text(encoding="utf-8")
            schedule = (
                report_dir / "gcloud_15bb_schedule_one_shot.operator_run.ps1"
            ).read_text(encoding="utf-8")
            status = (
                report_dir / "gcloud_15bb_status.dry_run.ps1"
            ).read_text(encoding="utf-8")

            # Then
            for script, exit_variable in (
                (setup, "$QueueDescribeExit"),
                (schedule, "$TaskDescribeExit"),
                (status, "$TaskStatusExit"),
            ):
                self.assertIn("$ErrorActionPreference = 'Continue'", script)
                self.assertIn(f"{exit_variable} = $LASTEXITCODE", script)
                self.assertIn("$ErrorActionPreference = 'Stop'", script)

    def test_verification_reuses_strict_scheduled_closing_contract(self) -> None:
        # Given
        module = self._module()
        with TemporaryDirectory() as temp_dir:
            request = _request(module, Path(temp_dir))
            module.generate_phase15bb_cloud_task_plan(request, self.calendar)

            # When
            script = (
                request.output_dir
                / request.date_kst
                / "gcloud_15bb_verify.dry_run.ps1"
            ).read_text(encoding="utf-8")

            # Then
            self.assertIn("phase15ba-scheduled-closing-verification", script)
            self.assertIn("phase15bb_cloud_task_plan.json", script)
            self.assertIn("--strict-after-window", script)
            self.assertNotIn("gcloud run jobs update", script)
            self.assertNotIn("gcloud tasks run", script)

    def test_rejects_non_business_day(self) -> None:
        # Given
        module = self._module()
        request = _request(module, Path("outputs/phase15bb"), date_kst="2026-07-19")

        # When / Then
        with self.assertRaises(module.Phase15BBCloudTaskPlanError):
            module.generate_phase15bb_cloud_task_plan(request, self.calendar)

    def test_generated_powershell_scripts_parse(self) -> None:
        # Given
        module = self._module()
        with TemporaryDirectory() as temp_dir:
            request = _request(module, Path(temp_dir))
            module.generate_phase15bb_cloud_task_plan(request, self.calendar)
            scripts = sorted((request.output_dir / request.date_kst).glob("*.ps1"))

            # When / Then
            self.assertGreaterEqual(len(scripts), 7)
            for script in scripts:
                escaped = str(script).replace("'", "''")
                result = subprocess.run(
                    [
                        "powershell",
                        "-NoProfile",
                        "-Command",
                        "$null = [ScriptBlock]::Create("
                        f"[IO.File]::ReadAllText('{escaped}'))",
                    ],
                    check=False,
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
                self.assertEqual(result.returncode, 0, f"{script.name}: {result.stderr}")


def _request(module, output_dir: Path, *, date_kst: str = "2026-07-21"):
    return module.Phase15BBCloudTaskRequest(
        date_kst=date_kst,
        output_dir=output_dir,
        project_id="marketsignalnote-v2",
        region="asia-northeast3",
        durable_output_bucket="marketsignalnote-v2-briefing-artifacts",
        expected_image=(
            "asia-northeast3-docker.pkg.dev/marketsignalnote-v2/market-briefing/"
            "market-briefing-system-v2:phase15ba-krx-holiday-calendar-20260716-r1"
        ),
        service_account=(
            "market-briefing-scheduler@marketsignalnote-v2.iam.gserviceaccount.com"
        ),
    )


def _expected_files() -> tuple[str, ...]:
    return (
        "phase15bb_cloud_task_plan.json",
        "phase15bb_cloud_task_plan.md",
        "cloud_run_override_request.json",
        "gcloud_15bb_current_state.dry_run.ps1",
        "gcloud_15bb_normalize_defaults.operator_run.ps1",
        "gcloud_15bb_post_normalization_precheck.dry_run.ps1",
        "gcloud_15bb_cloud_tasks_setup.operator_run.ps1",
        "gcloud_15bb_isolate_closing_scheduler.operator_run.ps1",
        "gcloud_15bb_schedule_one_shot.operator_run.ps1",
        "gcloud_15bb_status.dry_run.ps1",
        "gcloud_15bb_manifest_fetch.dry_run.ps1",
        "gcloud_15bb_verify.dry_run.ps1",
        "gcloud_15bb_iam_cleanup.operator_run.ps1",
        "gcloud_15bb_closeout_with_cleanup.operator_run.ps1",
        "phase15bb_closeout_plan.json",
        "phase15bb_closeout_plan.md",
        "gcloud_15bb_closeout_snapshot.dry_run.ps1",
        "phase15bb_closeout_verify.dry_run.ps1",
    )


if __name__ == "__main__":
    unittest.main()
