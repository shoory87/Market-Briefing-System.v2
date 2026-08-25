from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from market_briefing.config import RuntimeConfig
from market_briefing.durable_output_models import DurableOutputResult
from market_briefing.durable_outputs import DurableOutputError
from market_briefing.json_types import JsonObject
from market_briefing.scheduled_persistence import persist_outputs_and_emit


class ScheduledPersistenceTests(unittest.TestCase):
    def test_post_persistence_hook_runs_after_second_final_upload_pass(self) -> None:
        # Given
        with TemporaryDirectory() as temp_dir:
            run_dir = Path(temp_dir)
            runtime = RuntimeConfig.load(
                Path(__file__).resolve().parents[1],
                env_file=Path(__file__).resolve().parents[1] / ".env.example",
            )
            manifest: JsonObject = {
                "briefing_type": "closing_briefing",
                "date_kst": "2026-08-23",
                "as_of_kst": "2026-08-23 16:10",
                "status": "partial_sent",
                "steps": [],
                "errors": [],
            }
            first = DurableOutputResult(
                "memory",
                run_dir / "durable_output_manifest.json",
                {
                    "namespace": "first",
                    "store": "memory",
                    "status": "completed",
                    "file_count": 1,
                },
            )
            final = DurableOutputResult(
                "memory",
                run_dir / "durable_output_manifest.json",
                {
                    "namespace": "final",
                    "store": "memory",
                    "status": "completed",
                    "file_count": 2,
                },
                evidence_verified=True,
            )
            hook_call_counts: list[int] = []

            # When
            with patch(
                "market_briefing.scheduled_persistence.persist_run_outputs",
                side_effect=(first, final),
            ) as persist:
                persist_outputs_and_emit(
                    run_dir=run_dir,
                    runtime=runtime,
                    manifest=manifest,
                    post_persistence=lambda result: hook_call_counts.append(
                        persist.call_count
                    ),
                )

        # Then
        self.assertEqual(persist.call_count, 2)
        self.assertEqual(hook_call_counts, [2])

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
            manifest: JsonObject = {
                "briefing_type": "closing_briefing",
                "date_kst": "2026-07-21",
                "as_of_kst": "2026-07-21 16:10",
                "status": "completed",
                "steps": [],
                "errors": [],
            }

            with (
                patch(
                    "market_briefing.scheduled_persistence.persist_run_outputs",
                    side_effect=DurableOutputError("DO_NOT_EXPOSE"),
                ),
                patch(
                    "market_briefing.scheduled_persistence.emit_scheduled_operational_event"
                ) as emit_event,
                self.assertRaises(DurableOutputError),
            ):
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
    _ = unittest.main()
