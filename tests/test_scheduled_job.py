from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from market_briefing.cli import main
from market_briefing.jsonio import load_json_file
from market_briefing.scheduled_job import _status_from_telegram


class ScheduledBriefingJobTests(unittest.TestCase):
    def test_due_only_skips_due_date_before_scheduled_send_time(self) -> None:
        with TemporaryDirectory() as temp_dir:
            with patch(
                "market_briefing.scheduled_job.now_kst",
                return_value=datetime.fromisoformat("2026-06-04T07:59:00+09:00"),
            ), patch(
                "market_briefing.scheduled_job.write_collection_skeleton"
            ) as collect_sources, redirect_stdout(StringIO()), redirect_stderr(StringIO()):
                code = main(
                    [
                        "scheduled-briefing-job",
                        "--briefing-type",
                        "morning_briefing",
                        "--date-kst",
                        "2026-06-04",
                        "--output-dir",
                        temp_dir,
                        "--collector-mode",
                        "planned",
                        "--llm-mode",
                        "sample",
                        "--telegram-mode",
                        "dry_run",
                        "--due-only",
                    ]
                )
            manifest = load_json_file(
                Path(temp_dir)
                / "2026-06-04"
                / "morning_briefing"
                / "scheduled_job_run_manifest.json"
            )

        self.assertEqual(code, 0)
        collect_sources.assert_not_called()
        self.assertEqual(manifest["status"], "skipped_not_due")
        self.assertTrue(manifest["calendar_due"])
        self.assertFalse(manifest["time_due"])
        self.assertFalse(manifest["schedule_due"])
        self.assertEqual(manifest["send_at_kst"], "2026-06-04 08:00")
        self.assertEqual(manifest["steps"][0]["name"], "send_time_gate")

    def test_due_only_skips_not_due_briefing_without_pipeline_execution(self) -> None:
        with TemporaryDirectory() as temp_dir:
            with redirect_stdout(StringIO()) as stdout, redirect_stderr(StringIO()):
                code = main(
                    [
                        "scheduled-briefing-job",
                        "--briefing-type",
                        "morning_briefing",
                        "--date-kst",
                        "2026-06-13",
                        "--output-dir",
                        temp_dir,
                        "--collector-mode",
                        "planned",
                        "--llm-mode",
                        "sample",
                        "--telegram-mode",
                        "dry_run",
                        "--due-only",
                    ]
                )

        self.assertEqual(code, 0)
        self.assertIn("status: skipped_not_due", stdout.getvalue())
        self.assertIn("schedule_due: False", stdout.getvalue())

    def test_not_due_scheduled_job_persists_outputs_when_store_is_configured(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            env_file = root / ".env"
            output_dir = root / "outputs"
            durable_dir = root / "durable"
            env_file.write_text(
                "\n".join(
                    [
                        f"OUTPUT_DIR={output_dir}",
                        "DURABLE_OUTPUT_STORE=file",
                        f"DURABLE_OUTPUT_FILE_DIR={durable_dir}",
                    ]
                ),
                encoding="utf-8",
            )
            with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
                code = main(
                    [
                        "scheduled-briefing-job",
                        "--briefing-type",
                        "morning_briefing",
                        "--date-kst",
                        "2026-06-13",
                        "--env-file",
                        str(env_file),
                        "--due-only",
                    ]
                )
            run_dir = output_dir / "2026-06-13" / "morning_briefing"
            durable_manifest = load_json_file(run_dir / "durable_output_manifest.json")
            scheduled_manifest = load_json_file(run_dir / "scheduled_job_run_manifest.json")
            scheduled_copy_exists = (
                durable_dir / "2026-06-13" / "morning_briefing" / "scheduled_job_run_manifest.json"
            ).exists()
            durable_copy_exists = (
                durable_dir / "2026-06-13" / "morning_briefing" / "durable_output_manifest.json"
            ).exists()
            durable_copy = durable_dir / "2026-06-13" / "morning_briefing" / "durable_output_manifest.json"
            durable_copy_manifest = load_json_file(durable_copy)
            durable_manifest_size = (run_dir / "durable_output_manifest.json").stat().st_size

        self.assertEqual(code, 0)
        self.assertEqual(durable_manifest["status"], "completed")
        self.assertEqual(durable_manifest["store"], "file")
        self.assertEqual(durable_manifest["file_count"], 2)
        self.assertIn(
            "durable_output_manifest.json",
            {item["relative_path"] for item in durable_manifest["files"]},
        )
        self.assertTrue(scheduled_copy_exists)
        self.assertTrue(durable_copy_exists)
        self.assertEqual(durable_copy_manifest, durable_manifest)
        self.assertEqual(
            next(
                item["size_bytes"]
                for item in durable_manifest["files"]
                if item["relative_path"] == "durable_output_manifest.json"
            ),
            durable_manifest_size,
        )
        self.assertEqual(scheduled_manifest["steps"][-1]["name"], "persist_outputs")
        self.assertEqual(scheduled_manifest["steps"][-1]["status"], "completed")

    def test_durable_outputs_use_run_id_namespace_when_available(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            env_file = root / ".env"
            output_dir = root / "outputs"
            durable_dir = root / "durable"
            env_file.write_text(
                "\n".join(
                    [
                        f"OUTPUT_DIR={output_dir}",
                        "DURABLE_OUTPUT_STORE=file",
                        f"DURABLE_OUTPUT_FILE_DIR={durable_dir}",
                        "DURABLE_OUTPUT_RUN_ID=cloud-execution-123",
                    ]
                ),
                encoding="utf-8",
            )
            with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
                code = main(
                    [
                        "scheduled-briefing-job",
                        "--briefing-type",
                        "morning_briefing",
                        "--date-kst",
                        "2026-06-13",
                        "--env-file",
                        str(env_file),
                        "--due-only",
                    ]
                )
            run_dir = output_dir / "2026-06-13" / "morning_briefing"
            durable_manifest = load_json_file(run_dir / "durable_output_manifest.json")
            scheduled_manifest = load_json_file(run_dir / "scheduled_job_run_manifest.json")
            namespaced_copy = (
                durable_dir
                / "2026-06-13"
                / "morning_briefing"
                / "cloud-execution-123"
                / "scheduled_job_run_manifest.json"
            )
            namespaced_copy_exists = namespaced_copy.exists()

        self.assertEqual(code, 0)
        self.assertEqual(
            durable_manifest["namespace"],
            "2026-06-13/morning_briefing/cloud-execution-123",
        )
        self.assertEqual(
            scheduled_manifest["durable_output_namespace"],
            "2026-06-13/morning_briefing/cloud-execution-123",
        )
        self.assertEqual(
            scheduled_manifest["steps"][-1]["namespace"],
            "2026-06-13/morning_briefing/cloud-execution-123",
        )
        self.assertTrue(namespaced_copy_exists)

    def test_telegram_repair_required_is_not_completed(self) -> None:
        status = _status_from_telegram(
            {
                "dispatch_decision": "repair_required",
                "dispatch_status": "blocked",
            }
        )

        self.assertEqual(status, "repair_required")

    def test_scheduled_job_cli_returns_nonzero_for_repair_required(self) -> None:
        fake_manifest = {
            "run_dir": "outputs/test/2026-06-03/morning_intraday_briefing",
            "briefing_type": "morning_intraday_briefing",
            "date_kst": "2026-06-03",
            "as_of_kst": "2026-06-03 10:30",
            "status": "repair_required",
            "schedule_due": True,
            "steps": [],
        }

        with patch(
            "market_briefing.cli_handlers_automation.run_scheduled_briefing_job",
            return_value=fake_manifest,
        ):
            with redirect_stdout(StringIO()) as stdout, redirect_stderr(StringIO()):
                code = main(
                    [
                        "scheduled-briefing-job",
                        "--briefing-type",
                        "morning_intraday_briefing",
                        "--date-kst",
                        "2026-06-03",
                        "--telegram-mode",
                        "dry_run",
                    ]
                )

        self.assertEqual(code, 1)
        self.assertIn("status: repair_required", stdout.getvalue())

    def test_scheduled_job_cli_uses_runtime_env_mode_defaults(self) -> None:
        fake_manifest = {
            "run_dir": "outputs/test/2026-06-03/morning_intraday_briefing",
            "briefing_type": "morning_intraday_briefing",
            "date_kst": "2026-06-03",
            "as_of_kst": "2026-06-03 10:30",
            "status": "completed",
            "schedule_due": True,
            "steps": [],
        }

        with TemporaryDirectory() as temp_dir:
            env_file = Path(temp_dir) / ".env"
            env_file.write_text(
                "\n".join(
                    [
                        "COLLECTOR_MODE=live",
                        "LLM_MODE=live",
                        "TELEGRAM_MODE=dry_run",
                        f"OUTPUT_DIR={Path(temp_dir) / 'outputs'}",
                    ]
                ),
                encoding="utf-8",
            )
            with patch(
                "market_briefing.cli_handlers_automation.run_scheduled_briefing_job",
                return_value=fake_manifest,
            ) as scheduled:
                with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
                    code = main(
                        [
                            "scheduled-briefing-job",
                            "--briefing-type",
                            "morning_intraday_briefing",
                            "--date-kst",
                            "2026-06-03",
                            "--env-file",
                            str(env_file),
                            "--due-only",
                        ]
                    )

        self.assertEqual(code, 0)
        kwargs = scheduled.call_args.kwargs
        self.assertEqual(kwargs["collector_mode"], "live")
        self.assertEqual(kwargs["llm_mode"], "live")
        self.assertEqual(kwargs["telegram_mode"], "dry_run")


if __name__ == "__main__":
    unittest.main()
