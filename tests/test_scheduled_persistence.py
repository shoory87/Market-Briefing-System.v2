from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from market_briefing.config import RuntimeConfig
from market_briefing.durable_outputs import DurableOutputError
from market_briefing.scheduled_persistence import persist_outputs_and_emit


class ScheduledPersistenceTests(unittest.TestCase):
    def test_cloud_durable_error_marks_scheduled_run_failed_and_emits(self) -> None:
        with TemporaryDirectory() as temp_dir:
            run_dir = Path(temp_dir)
            runtime = RuntimeConfig(
                app_env="cloud",
                timezone="Asia/Seoul",
                output_dir=run_dir,
                log_level="INFO",
                llm_max_retries=0,
                llm_timeout_seconds=10,
                llm_daily_budget_limit=0,
                env={},
                llm_run_call_budget=2,
            )
            manifest = {
                "briefing_type": "closing_briefing",
                "date_kst": "2026-07-21",
                "as_of_kst": "2026-07-21 16:10",
                "status": "completed",
                "steps": [],
                "errors": [],
            }

            with patch(
                "market_briefing.scheduled_persistence.persist_run_outputs",
                side_effect=DurableOutputError("DO_NOT_EXPOSE"),
            ), patch(
                "market_briefing.scheduled_persistence.emit_scheduled_operational_event"
            ) as emit_event:
                with self.assertRaises(DurableOutputError):
                    persist_outputs_and_emit(
                        run_dir=run_dir,
                        runtime=runtime,
                        manifest=manifest,
                    )

        self.assertEqual(manifest["status"], "failed")
        self.assertEqual(
            manifest["errors"],
            [
                {
                    "category": "durable_output_upload_failed",
                    "error_type": "DurableOutputError",
                }
            ],
        )
        emit_event.assert_called_once_with(manifest)


if __name__ == "__main__":
    unittest.main()
