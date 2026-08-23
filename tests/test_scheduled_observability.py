from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from market_briefing.cli import main
from market_briefing.scheduled_job import ScheduledBriefingJobError


class ScheduledObservabilityTests(unittest.TestCase):
    def test_not_due_run_emits_exactly_one_operational_event(self) -> None:
        with TemporaryDirectory() as temp_dir:
            env_file = Path(temp_dir) / ".env"
            env_file.write_text("DURABLE_OUTPUT_STORE=local\n", encoding="utf-8")
            with patch(
                "market_briefing.scheduled_persistence.emit_scheduled_operational_event"
            ) as emit_event, redirect_stdout(StringIO()), redirect_stderr(StringIO()):
                code = main(
                    [
                        "scheduled-briefing-job",
                        "--briefing-type",
                        "morning_briefing",
                        "--date-kst",
                        "2026-06-13",
                        "--output-dir",
                        str(Path(temp_dir) / "outputs"),
                        "--env-file",
                        str(env_file),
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
        emit_event.assert_called_once()
        self.assertEqual(emit_event.call_args.args[0]["status"], "skipped_not_due")

    def test_failed_run_emits_redacted_operational_manifest_once(self) -> None:
        with TemporaryDirectory() as temp_dir:
            env_file = Path(temp_dir) / ".env"
            env_file.write_text("DURABLE_OUTPUT_STORE=local\n", encoding="utf-8")
            with patch(
                "market_briefing.scheduled_job.now_kst",
                return_value=datetime.fromisoformat("2026-06-04T08:01:00+09:00"),
            ), patch(
                "market_briefing.scheduled_job.write_collection_skeleton",
                side_effect=ScheduledBriefingJobError("API_KEY=DO_NOT_EXPOSE"),
            ), patch(
                "market_briefing.scheduled_job.emit_scheduled_operational_event"
            ) as emit_event, redirect_stdout(StringIO()), redirect_stderr(StringIO()):
                code = main(
                    [
                        "scheduled-briefing-job",
                        "--briefing-type",
                        "morning_briefing",
                        "--date-kst",
                        "2026-06-04",
                        "--output-dir",
                        str(Path(temp_dir) / "outputs"),
                        "--env-file",
                        str(env_file),
                        "--collector-mode",
                        "planned",
                        "--llm-mode",
                        "sample",
                        "--telegram-mode",
                        "dry_run",
                        "--due-only",
                    ]
                )

        self.assertEqual(code, 2)
        emit_event.assert_called_once()
        emitted_manifest = emit_event.call_args.args[0]
        self.assertEqual(emitted_manifest["status"], "failed")
        self.assertEqual(
            emitted_manifest["errors"],
            [
                {
                    "category": "scheduled_job_error",
                    "error_type": "ScheduledBriefingJobError",
                }
            ],
        )


if __name__ == "__main__":
    unittest.main()
