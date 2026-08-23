from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from market_briefing.automation import build_automation_plan, load_automation_schedule
from market_briefing.cli import main
from market_briefing.market_calendar import load_market_calendar


class AutomationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(__file__).resolve().parents[1]
        self.schedule = load_automation_schedule(
            self.root / "configs" / "automation_schedule.example.json"
        )
        self.calendar = load_market_calendar(
            self.root / "configs" / "market_calendar.example.json"
        )

    def test_loads_all_operational_jobs(self) -> None:
        briefing_types = {job["briefing_type"] for job in self.schedule.jobs}

        self.assertEqual(self.schedule.schema_version, "automation_schedule.v1")
        self.assertEqual(len(self.schedule.jobs), 9)
        self.assertIn("morning_intraday_briefing", briefing_types)
        self.assertIn("after_hours_briefing", briefing_types)

    def test_builds_full_day_automation_plan(self) -> None:
        plan = build_automation_plan(
            schedule=self.schedule,
            date_kst="2026-06-04",
            output_dir=self.root / "outputs",
            market_calendar=self.calendar,
        )
        after_hours = [
            job for job in plan["jobs"] if job["briefing_type"] == "after_hours_briefing"
        ][0]

        self.assertEqual(plan["schema_version"], "automation_plan.v1")
        self.assertEqual(plan["automation_stage"], "phase4_local_dry_run")
        self.assertEqual(plan["collector_mode"], "planned")
        self.assertEqual(plan["job_count"], 9)
        self.assertEqual(plan["due_job_count"], 6)
        self.assertEqual(plan["status_summary"]["planned"], 6)
        self.assertEqual(plan["status_summary"]["skipped_not_due"], 3)
        self.assertEqual(after_hours["delivery_mode"], "conditional_send")
        self.assertEqual(after_hours["status"], "planned")
        self.assertEqual(after_hours["as_of_kst"], "2026-06-04 20:20")
        self.assertIn("collect-sources", after_hours["commands"][0])
        self.assertIn("--collector-mode planned", after_hours["commands"][0])
        self.assertIn("briefing_input.json", after_hours["commands"][1])
        self.assertNotIn("--require-evidence-match", after_hours["commands"][1])
        self.assertTrue(after_hours["briefing_input_path"].endswith("briefing_input.json"))

    def test_build_plan_propagates_schedule_path_to_collection_command(self) -> None:
        plan = build_automation_plan(
            schedule=self.schedule,
            date_kst="2026-06-04",
            output_dir=self.root / "outputs",
            briefing_type="after_hours_briefing",
            market_calendar=self.calendar,
            schedule_path="configs/custom_schedule.json",
        )

        collect_command = plan["jobs"][0]["commands"][0]

        self.assertEqual(plan["schedule_path"], "configs/custom_schedule.json")
        self.assertIn('--schedule "configs/custom_schedule.json"', collect_command)

    def test_automation_plan_cli_writes_filtered_plan(self) -> None:
        with TemporaryDirectory() as temp_dir:
            with redirect_stdout(StringIO()) as stdout, redirect_stderr(StringIO()):
                code = main(
                    [
                        "automation-plan",
                        "--date-kst",
                        "2026-06-04",
                        "--briefing-type",
                        "closing_briefing",
                        "--output-dir",
                        temp_dir,
                    ]
                )

            plan_path = Path(temp_dir) / "2026-06-04" / "automation" / "automation_plan.json"
            plan = json.loads(plan_path.read_text(encoding="utf-8"))

        self.assertEqual(code, 0)
        self.assertIn("job_count: 1", stdout.getvalue())
        self.assertEqual(plan["job_count"], 1)
        self.assertEqual(plan["jobs"][0]["briefing_type"], "closing_briefing")
        self.assertEqual(plan["jobs"][0]["cutoff_time_kst"], "16:10")
        self.assertEqual(plan["jobs"][0]["status"], "planned")
        self.assertIn(
            '--schedule "configs/automation_schedule.example.json"',
            plan["jobs"][0]["commands"][0],
        )

    def test_automation_plan_cli_can_generate_live_ready_commands(self) -> None:
        with TemporaryDirectory() as temp_dir:
            with redirect_stdout(StringIO()) as stdout, redirect_stderr(StringIO()):
                code = main(
                    [
                        "automation-plan",
                        "--date-kst",
                        "2026-06-04",
                        "--briefing-type",
                        "after_hours_briefing",
                        "--llm-mode",
                        "live",
                        "--collector-mode",
                        "live",
                        "--output-dir",
                        temp_dir,
                    ]
                )

            plan_path = Path(temp_dir) / "2026-06-04" / "automation" / "automation_plan.json"
            plan = json.loads(plan_path.read_text(encoding="utf-8"))

        self.assertEqual(code, 0)
        self.assertIn("llm_mode: live", stdout.getvalue())
        self.assertIn("collector_mode: live", stdout.getvalue())
        self.assertEqual(plan["llm_mode"], "live")
        self.assertEqual(plan["collector_mode"], "live")
        self.assertIn("--collector-mode live", plan["jobs"][0]["commands"][0])
        self.assertIn("--llm-mode live", plan["jobs"][0]["commands"][1])
        self.assertEqual(
            plan["jobs"][0]["execution_policy"]["telegram_delivery"],
            "preview_only",
        )

    def test_automation_plan_due_only_filters_not_due_jobs(self) -> None:
        with TemporaryDirectory() as temp_dir:
            with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
                code = main(
                    [
                        "automation-plan",
                        "--date-kst",
                        "2026-06-04",
                        "--due-only",
                        "--output-dir",
                        temp_dir,
                    ]
                )

            plan_path = Path(temp_dir) / "2026-06-04" / "automation" / "automation_plan.json"
            plan = json.loads(plan_path.read_text(encoding="utf-8"))

        self.assertEqual(code, 0)
        self.assertEqual(plan["job_count"], 6)
        self.assertTrue(all(job["status"] == "planned" for job in plan["jobs"]))


if __name__ == "__main__":
    unittest.main()
