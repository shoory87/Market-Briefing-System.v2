from __future__ import annotations

import importlib.util
import importlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tests.phase15bc_fakes import write_inputs


class Phase15BCInputPreflightTests(unittest.TestCase):
    def test_input_preflight_module_is_available(self) -> None:
        spec = importlib.util.find_spec("market_briefing.phase15bc_input_preflight")

        self.assertIsNotNone(spec)

    def test_valid_live_source_inputs_pass_for_all_nine_types(self) -> None:
        module = importlib.import_module("market_briefing.phase15bc_input_preflight")
        evaluator = getattr(module, "evaluate_phase15bc_input_preflight", None)
        self.assertTrue(callable(evaluator))
        with TemporaryDirectory() as temp_dir:
            input_dir = Path(temp_dir) / "2026-07-20"
            write_inputs(input_dir)

            report = evaluator(input_dir=input_dir)

        self.assertEqual(report["status"], "PASS")
        self.assertEqual(report["valid_input_count"], 9)
        self.assertEqual(report["live_source_ready_count"], 9)
        self.assertEqual(report["issue_count"], 0)

    def test_structural_failure_does_not_add_secondary_live_mode_noise(self) -> None:
        module = importlib.import_module("market_briefing.phase15bc_input_preflight")
        with TemporaryDirectory() as temp_dir:
            input_dir = Path(temp_dir) / "2026-07-20"
            write_inputs(input_dir)
            path = input_dir / "morning_briefing" / "briefing_input.json"
            payload = json.loads(path.read_text(encoding="utf-8"))
            payload["briefing_type"] = "closing_briefing"
            del payload["collection_summary"]
            path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

            report = module.evaluate_phase15bc_input_preflight(input_dir=input_dir)

        result = next(
            item for item in report["results"] if item["briefing_type"] == "morning_briefing"
        )
        self.assertEqual(report["status"], "FAIL")
        self.assertEqual(
            result["issue_codes"],
            ["briefing_type_mismatch", "missing_collection_summary"],
        )

    def test_planned_inputs_are_structurally_valid_but_need_live_source_review(self) -> None:
        module = importlib.import_module("market_briefing.phase15bc_input_preflight")
        with TemporaryDirectory() as temp_dir:
            input_dir = Path(temp_dir) / "2026-07-20"
            write_inputs(
                input_dir,
                collector_mode="planned",
                network_execution="not_executed",
            )

            report = module.evaluate_phase15bc_input_preflight(input_dir=input_dir)

        self.assertEqual(report["status"], "NEEDS_REVIEW")
        self.assertEqual(report["valid_input_count"], 9)
        self.assertEqual(report["live_source_ready_count"], 0)
        self.assertEqual(report["live_issue_count"], 18)

    def test_metadata_only_live_input_fails_structural_preflight(self) -> None:
        module = importlib.import_module("market_briefing.phase15bc_input_preflight")
        with TemporaryDirectory() as temp_dir:
            input_dir = Path(temp_dir) / "2026-07-20"
            write_inputs(input_dir)
            path = input_dir / "morning_briefing" / "briefing_input.json"
            payload = json.loads(path.read_text(encoding="utf-8"))
            payload["raw_data"] = {}
            payload["source_health"] = {}
            payload["collection_manifest_path"] = ""
            payload["collection_summary"]["source_count"] = 0
            payload["collection_summary"]["status_counts"] = {}
            path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

            report = module.evaluate_phase15bc_input_preflight(input_dir=input_dir)

        result = next(
            item for item in report["results"] if item["briefing_type"] == "morning_briefing"
        )
        self.assertEqual(report["status"], "FAIL")
        self.assertEqual(
            result["issue_codes"],
            [
                "empty_raw_data",
                "empty_source_health",
                "missing_collection_manifest_path",
                "invalid_source_count",
                "empty_status_counts",
            ],
        )

    def test_live_input_without_collected_source_needs_review(self) -> None:
        module = importlib.import_module("market_briefing.phase15bc_input_preflight")
        with TemporaryDirectory() as temp_dir:
            input_dir = Path(temp_dir) / "2026-07-20"
            write_inputs(input_dir)
            path = input_dir / "morning_briefing" / "briefing_input.json"
            payload = json.loads(path.read_text(encoding="utf-8"))
            payload["collection_summary"]["status_counts"] = {"source_error": 1}
            path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

            report = module.evaluate_phase15bc_input_preflight(input_dir=input_dir)

        result = next(
            item for item in report["results"] if item["briefing_type"] == "morning_briefing"
        )
        self.assertEqual(report["status"], "NEEDS_REVIEW")
        self.assertEqual(result["live_issue_codes"], ["no_collected_source"])


if __name__ == "__main__":
    unittest.main()
