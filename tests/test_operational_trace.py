from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest

from market_briefing.operational_trace import summarize_llm_trace


class OperationalTraceTests(unittest.TestCase):
    def test_trace_summary_keeps_only_known_categories_and_counts_real_calls(self) -> None:
        with TemporaryDirectory() as temp_dir:
            run_dir = Path(temp_dir)
            (run_dir / "llm_trace.json").write_text(
                json.dumps(
                    {
                        "calls": [
                            {"status": "success", "provider": "gemini"},
                            {
                                "status": "error",
                                "error_category": "quota_exhausted",
                                "response_body": "DO_NOT_EXPOSE",
                            },
                            {
                                "status": "skipped",
                                "error_category": "provider_cooldown",
                            },
                            {
                                "status": "error",
                                "error_category": "API_KEY=DO_NOT_EXPOSE",
                            },
                        ]
                    }
                ),
                encoding="utf-8",
            )

            summary = summarize_llm_trace(run_dir)
            serialized = json.dumps(summary)

        self.assertEqual(summary["llm_trace_status"], "loaded")
        self.assertEqual(summary["llm_call_count"], 3)
        self.assertEqual(
            summary["llm_error_categories"],
            ["provider_cooldown", "quota_exhausted"],
        )
        self.assertEqual(
            summary["llm_limit_categories"],
            ["provider_cooldown", "quota_exhausted"],
        )
        self.assertNotIn("DO_NOT_EXPOSE", serialized)
        self.assertNotIn("gemini", serialized)

    def test_missing_trace_has_explicit_safe_status(self) -> None:
        with TemporaryDirectory() as temp_dir:
            summary = summarize_llm_trace(Path(temp_dir))

        self.assertEqual(summary["llm_trace_status"], "missing")
        self.assertEqual(summary["llm_call_count"], 0)
        self.assertEqual(summary["llm_error_categories"], [])
        self.assertEqual(summary["llm_limit_categories"], [])


if __name__ == "__main__":
    unittest.main()
