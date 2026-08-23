from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from importlib import import_module, util
from io import StringIO
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

from market_briefing.market_calendar import load_market_calendar
from market_briefing.cli import main


MODULE_NAME = "market_briefing.phase15ba_scheduled_closing"


class Phase15BAScheduledClosingPlanTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(__file__).resolve().parents[1]
        self.calendar = load_market_calendar(
            self.root / "configs" / "market_calendar.example.json"
        )

    def _module(self):
        spec = util.find_spec(MODULE_NAME)
        self.assertIsNotNone(spec, "Phase 15BA planner module is required")
        return import_module(MODULE_NAME)

    def test_generates_approval_bound_single_closing_window(self) -> None:
        # Given
        module = self._module()
        with TemporaryDirectory() as temp_dir:
            request = _request(module, Path(temp_dir))

            # When
            report = module.generate_phase15ba_scheduled_closing_plan(
                request,
                self.calendar,
            )
            report_dir = request.output_dir / request.date_kst

            # Then
            self.assertEqual(
                report["summary"]["overall_status"],
                "READY_FOR_OPERATOR_APPROVAL",
            )
            self.assertFalse(report["summary"]["operator_approval_received"])
            self.assertEqual(report["target"]["briefing_type"], "closing_briefing")
            self.assertEqual(report["target"]["llm_run_call_budget"], 10)
            plan_markdown = (report_dir / "phase15ba_scheduled_closing_plan.md").read_text(encoding="utf-8")
            self.assertIn("Live LLM repair-capable budget: `10`", plan_markdown)
            self.assertEqual(report["target"]["telegram_mode"], "dry_run")
            self.assertFalse(report["gcp_execution"])
            self.assertFalse(report["telegram_api_execution"])
            for filename in _expected_files():
                self.assertTrue((report_dir / filename).is_file(), filename)

    def test_prepare_changes_only_closing_llm_runtime(self) -> None:
        # Given
        module = self._module()
        with TemporaryDirectory() as temp_dir:
            request = _request(module, Path(temp_dir))
            module.generate_phase15ba_scheduled_closing_plan(request, self.calendar)

            # When
            script = (
                request.output_dir
                / request.date_kst
                / "gcloud_15ba_prepare_closing_live_llm.operator_run.ps1"
            ).read_text(encoding="utf-8")

            # Then
            self.assertEqual(script.count("gcloud run jobs update"), 1)
            self.assertIn("market-briefing-closing-briefing", script)
            self.assertIn("LLM_MODE=live", script)
            self.assertIn("LLM_RUN_CALL_BUDGET=10", script)
            self.assertIn("TELEGRAM_MODE=dry_run", script)
            self.assertIn("2026-07-20 16:05:00", script)
            self.assertIn("2026-07-20 16:18:59", script)
            self.assertNotIn("TELEGRAM_MODE=live", script)
            self.assertNotIn("--confirm-live-send", script)
            self.assertNotIn("--args", script)
            self.assertNotIn("scheduler jobs", script)

    def test_restore_returns_closing_to_safe_defaults(self) -> None:
        # Given
        module = self._module()
        with TemporaryDirectory() as temp_dir:
            request = _request(module, Path(temp_dir))
            module.generate_phase15ba_scheduled_closing_plan(request, self.calendar)

            # When
            script = (
                request.output_dir
                / request.date_kst
                / "gcloud_15ba_restore_closing_defaults.operator_run.ps1"
            ).read_text(encoding="utf-8")

            # Then
            self.assertEqual(script.count("gcloud run jobs update"), 1)
            self.assertIn("LLM_MODE=sample", script)
            self.assertIn("LLM_RUN_CALL_BUDGET=2", script)
            self.assertIn("TELEGRAM_MODE=dry_run", script)
            self.assertNotIn("TELEGRAM_MODE=live", script)
            self.assertNotIn("--args", script)

    def test_windows_tasks_are_one_shot_and_never_overwrite(self) -> None:
        # Given
        module = self._module()
        with TemporaryDirectory() as temp_dir:
            request = _request(module, Path(temp_dir))
            module.generate_phase15ba_scheduled_closing_plan(request, self.calendar)

            # When
            report_dir = request.output_dir / request.date_kst
            register = (
                report_dir / "gcloud_15ba_windows_task_register.operator_run.ps1"
            ).read_text(encoding="utf-8")
            prepare_wrapper = (
                report_dir / "windows_task_15ba_1610_prepare.operator_run.ps1"
            ).read_text(encoding="utf-8")

            # Then
            self.assertIn("Phase15BA-20260720-1610-PrepareClosingLiveLlm", register)
            self.assertIn("Phase15BA-20260720-1635-RestoreClosingDefaults", register)
            self.assertIn("Phase15BA-20260720-1640-FetchVerify", register)
            self.assertIn("Phase15BA-20260720-1705-RestoreFailsafe", register)
            self.assertEqual(register.count("Register-ScheduledTask"), 1)
            self.assertIn("Task already exists", register)
            self.assertNotIn("Unregister-ScheduledTask", register)
            self.assertIn("-StartWhenAvailable $false", register)
            self.assertIn("Korea Standard Time", register)
            self.assertIn("$LASTEXITCODE", prepare_wrapper)
            self.assertIn("gcloud_15ba_precheck.dry_run.ps1", prepare_wrapper)
            self.assertIn(
                "gcloud_15ba_prepare_closing_live_llm.operator_run.ps1",
                prepare_wrapper,
            )

    def test_rejects_non_business_day(self) -> None:
        # Given
        module = self._module()
        request = module.Phase15BAScheduledClosingRequest(
            date_kst="2026-07-18",
            output_dir=Path("outputs/phase15ba"),
            project_id="marketsignalnote-v2",
            region="asia-northeast3",
            durable_output_bucket="marketsignalnote-v2-briefing-artifacts",
            expected_image=(
                "asia-northeast3-docker.pkg.dev/marketsignalnote-v2/market-briefing/"
                "market-briefing-system-v2:phase15az-final-source-guard-20260716-r1"
            ),
        )

        # When / Then
        with self.assertRaises(module.Phase15BAScheduledClosingError):
            module.generate_phase15ba_scheduled_closing_plan(request, self.calendar)

    def test_accepts_verified_calendar_hotfix_image(self) -> None:
        # Given
        module = self._module()
        with TemporaryDirectory() as temp_dir:
            request = module.Phase15BAScheduledClosingRequest(
                date_kst="2026-07-20",
                output_dir=Path(temp_dir),
                project_id="marketsignalnote-v2",
                region="asia-northeast3",
                durable_output_bucket="marketsignalnote-v2-briefing-artifacts",
                expected_image=(
                    "asia-northeast3-docker.pkg.dev/marketsignalnote-v2/market-briefing/"
                    "market-briefing-system-v2:phase15ba-krx-holiday-calendar-20260716-r1"
                ),
            )

            # When
            try:
                report = module.generate_phase15ba_scheduled_closing_plan(
                    request,
                    self.calendar,
                )
            except module.Phase15BAScheduledClosingError:
                report = None

            # Then
            self.assertIsNotNone(report)
            self.assertEqual(
                report["summary"]["overall_status"],
                "READY_FOR_OPERATOR_APPROVAL",
            )
            self.assertEqual(report["target"]["expected_image"], request.expected_image)

    def test_plan_cli_reports_local_artifacts_only(self) -> None:
        # Given
        with TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir) / "phase15ba"
            argv = [
                "phase15ba-scheduled-closing-plan",
                "--date-kst",
                "2026-07-20",
                "--output-dir",
                str(output_dir),
                "--expected-image",
                (
                    "asia-northeast3-docker.pkg.dev/marketsignalnote-v2/market-briefing/"
                    "market-briefing-system-v2:phase15az-final-source-guard-20260716-r1"
                ),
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
                    / "2026-07-20"
                    / "phase15ba_scheduled_closing_plan.json"
                ).is_file()
            )

    def test_all_generated_powershell_scripts_parse(self) -> None:
        # Given
        module = self._module()
        with TemporaryDirectory() as temp_dir:
            request = _request(module, Path(temp_dir))
            module.generate_phase15ba_scheduled_closing_plan(request, self.calendar)
            scripts = sorted((request.output_dir / request.date_kst).glob("*.ps1"))

            # When / Then
            self.assertGreaterEqual(len(scripts), 10)
            for script in scripts:
                escaped = str(script).replace("'", "''")
                result = subprocess.run(
                    [
                        "powershell",
                        "-NoProfile",
                        "-Command",
                        (
                            "$null = [ScriptBlock]::Create("
                            f"[IO.File]::ReadAllText('{escaped}'))"
                        ),
                    ],
                    check=False,
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
                self.assertEqual(result.returncode, 0, f"{script.name}: {result.stderr}")

    def test_windows_wrappers_build_log_path_without_join_path_argument_error(self) -> None:
        # Given
        module = self._module()
        with TemporaryDirectory() as temp_dir:
            request = _request(module, Path(temp_dir))
            module.generate_phase15ba_scheduled_closing_plan(request, self.calendar)
            wrappers = sorted(
                (request.output_dir / request.date_kst).glob("windows_task_15ba_*.ps1")
            )

            # When / Then
            self.assertEqual(len(wrappers), 4)
            for wrapper in wrappers:
                content = wrapper.read_text(encoding="utf-8")
                self.assertIn("$Stamp = Get-Date -Format 'yyyyMMdd_HHmmss'", content)
                self.assertIn("$LogPath = Join-Path $LogDir (", content)
                self.assertNotIn("$LogDir '16", content)


def _request(module, output_dir: Path):
    return module.Phase15BAScheduledClosingRequest(
        date_kst="2026-07-20",
        output_dir=output_dir,
        project_id="marketsignalnote-v2",
        region="asia-northeast3",
        durable_output_bucket="marketsignalnote-v2-briefing-artifacts",
        expected_image=(
            "asia-northeast3-docker.pkg.dev/marketsignalnote-v2/market-briefing/"
            "market-briefing-system-v2:phase15az-final-source-guard-20260716-r1"
        ),
    )


def _expected_files() -> tuple[str, ...]:
    return (
        "phase15ba_scheduled_closing_plan.json",
        "phase15ba_scheduled_closing_plan.md",
        "gcloud_15ba_precheck.dry_run.ps1",
        "gcloud_15ba_prepare_closing_live_llm.operator_run.ps1",
        "gcloud_15ba_restore_closing_defaults.operator_run.ps1",
        "gcloud_15ba_manifest_fetch.dry_run.ps1",
        "gcloud_15ba_windows_task_register.operator_run.ps1",
        "gcloud_15ba_windows_task_status.dry_run.ps1",
        "gcloud_15ba_windows_task_unregister.operator_run.ps1",
        "windows_task_15ba_1610_prepare.operator_run.ps1",
        "windows_task_15ba_1635_restore.operator_run.ps1",
        "windows_task_15ba_1640_fetch_verify.dry_run.ps1",
        "windows_task_15ba_1705_restore_failsafe.operator_run.ps1",
    )


if __name__ == "__main__":
    unittest.main()
