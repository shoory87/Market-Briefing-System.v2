from __future__ import annotations

from contextlib import redirect_stdout
from io import StringIO
import json
import unittest

from market_briefing.operational_events import (
    build_scheduled_operational_event,
    summarize_source_collection,
    emit_scheduled_operational_event,
)


class OperationalEventTests(unittest.TestCase):
    def test_build_event_keeps_only_safe_operational_metadata(self) -> None:
        manifest = {
            "briefing_type": "closing_briefing",
            "date_kst": "2026-07-21",
            "status": "completed",
            "schedule_due": True,
            "collector_mode": "live",
            "llm_mode": "live",
            "llm_run_call_budget": 6,
            "llm_call_count": 4,
            "llm_trace_status": "loaded",
            "llm_error_categories": ["rate_limited"],
            "llm_limit_categories": ["rate_limited"],
            "telegram_mode": "dry_run",
            "steps": [
                {
                    "name": "collect_sources",
                    "status": "completed",
                    "source_count": 3,
                    "source_record_count": 12,
                    "source_required_gap_count": 1,
                    "source_nonblocking_gap_count": 1,
                    "source_status_counts": {
                        "collected": 1,
                        "licensed_required": 1,
                        "source_error": 1,
                    },
                },
                {
                    "name": "run_pipeline",
                    "status": "completed",
                    "quality_score": 95,
                    "professional_quality_score": 98,
                    "delivery_decision": "send",
                    "request_payload": "DO_NOT_EXPOSE",
                },
                {
                    "name": "send_telegram",
                    "status": "dry_run_ready",
                    "dispatch_decision": "ready_to_send",
                    "api_call_performed": False,
                    "manifest": "secret/path.json",
                },
                {
                    "name": "persist_outputs",
                    "status": "completed",
                    "store": "gcs",
                    "namespace": "private/namespace",
                },
            ],
            "errors": [
                {
                    "category": "safe_category",
                    "message": "API_KEY=DO_NOT_EXPOSE",
                }
            ],
            "raw_prompt": "DO_NOT_EXPOSE",
        }

        event = build_scheduled_operational_event(manifest)
        serialized = json.dumps(event, ensure_ascii=False)

        self.assertEqual(event["event_type"], "scheduled_briefing_run")
        self.assertEqual(event["severity"], "ERROR")
        self.assertEqual(event["quality_score"], 95)
        self.assertEqual(event["professional_quality_score"], 98)
        self.assertEqual(event["llm_call_count"], 4)
        self.assertEqual(event["llm_trace_status"], "loaded")
        self.assertEqual(event["llm_limit_categories"], ["rate_limited"])
        self.assertEqual(event["source_count"], 3)
        self.assertEqual(event["source_record_count"], 12)
        self.assertEqual(event["source_required_gap_count"], 1)
        self.assertEqual(event["source_nonblocking_gap_count"], 1)
        self.assertEqual(event["durable_output_status"], "completed")
        self.assertEqual(event["error_categories"], ["safe_category"])
        self.assertNotIn("DO_NOT_EXPOSE", serialized)
        self.assertNotIn("private/namespace", serialized)
        self.assertNotIn("secret/path.json", serialized)

    def test_failed_event_uses_error_severity_without_error_message(self) -> None:
        manifest = {
            "briefing_type": "morning_briefing",
            "date_kst": "2026-07-21",
            "status": "failed",
            "schedule_due": True,
            "collector_mode": "live",
            "llm_mode": "live",
            "llm_run_call_budget": 6,
            "telegram_mode": "dry_run",
            "steps": [],
            "errors": [
                {
                    "category": "provider_error",
                    "message": "Bearer DO_NOT_EXPOSE",
                }
            ],
        }

        event = build_scheduled_operational_event(manifest)

        self.assertEqual(event["severity"], "ERROR")
        self.assertEqual(event["error_categories"], ["provider_error"])
        self.assertNotIn("Bearer", json.dumps(event))

    def test_emit_event_writes_one_compact_json_line(self) -> None:
        manifest = {
            "briefing_type": "weekend_news_briefing",
            "date_kst": "2026-07-19",
            "status": "skipped_not_due",
            "schedule_due": False,
            "collector_mode": "live",
            "llm_mode": "sample",
            "llm_run_call_budget": 2,
            "telegram_mode": "dry_run",
            "steps": [],
            "errors": [],
        }
        stdout = StringIO()

        with redirect_stdout(stdout):
            emit_scheduled_operational_event(manifest)

        lines = stdout.getvalue().splitlines()
        self.assertEqual(len(lines), 1)
        self.assertEqual(json.loads(lines[0])["severity"], "INFO")

    def test_durable_failure_is_error_even_when_run_status_is_completed(self) -> None:
        manifest = {
            "briefing_type": "closing_briefing",
            "date_kst": "2026-07-21",
            "status": "completed",
            "schedule_due": True,
            "collector_mode": "live",
            "llm_mode": "sample",
            "llm_run_call_budget": 2,
            "telegram_mode": "dry_run",
            "steps": [
                {
                    "name": "persist_outputs",
                    "status": "failed",
                    "store": "gcs",
                }
            ],
            "errors": [],
        }

        event = build_scheduled_operational_event(manifest)

        self.assertEqual(event["severity"], "ERROR")
        self.assertEqual(event["durable_output_status"], "failed")

    def test_source_summary_counts_statuses_without_source_details(self) -> None:
        collection_manifest = {
            "sources": [
                {
                    "source_id": "official-a",
                    "status": "collected",
                    "record_count": 7,
                    "notes": ["DO_NOT_EXPOSE"],
                },
                {
                    "source_id": "licensed-b",
                    "status": "licensed_required",
                    "record_count": 0,
                },
                {
                    "source_id": "failed-c",
                    "status": "source_error",
                    "record_count": 0,
                    "error_code": "DO_NOT_EXPOSE",
                },
            ]
        }

        summary = summarize_source_collection(collection_manifest)
        serialized = json.dumps(summary)

        self.assertEqual(summary["source_count"], 3)
        self.assertEqual(summary["source_record_count"], 7)
        self.assertEqual(summary["source_required_gap_count"], 1)
        self.assertEqual(summary["source_nonblocking_gap_count"], 1)
        self.assertEqual(
            summary["source_status_counts"],
            {"collected": 1, "licensed_required": 1, "source_error": 1},
        )
        self.assertNotIn("official-a", serialized)
        self.assertNotIn("DO_NOT_EXPOSE", serialized)


if __name__ == "__main__":
    unittest.main()
