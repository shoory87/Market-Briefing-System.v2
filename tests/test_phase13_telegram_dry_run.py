from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from market_briefing.cli import main
from market_briefing.config import RuntimeConfig
from market_briefing.jsonio import load_json_file
from market_briefing.phase13_telegram_dry_run import (
    generate_phase13_telegram_dry_run_report,
)


class Phase13TelegramDryRunTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(__file__).resolve().parents[1]

    def test_generates_manifests_and_report_without_api_calls(self) -> None:
        with TemporaryDirectory() as temp_dir:
            temp = Path(temp_dir)
            input_dir = temp / "phase10" / "2026-06-07"
            output_dir = temp / "phase13"
            _write_run_dir(input_dir / "afternoon_briefing")
            _write_run_dir(
                input_dir / "closing_briefing",
                briefing_type="closing_briefing",
                delivery_decision="repair_then_send",
            )
            _write_run_dir(
                input_dir / "after_hours_briefing",
                briefing_type="after_hours_briefing",
                after_hours_trigger="",
            )
            runtime = RuntimeConfig.load(self.root, env_file=_write_env(temp))

            report = generate_phase13_telegram_dry_run_report(
                project_root=self.root,
                input_dir=input_dir,
                output_dir=output_dir,
                runtime=runtime,
                briefing_types=(
                    "afternoon_briefing",
                    "closing_briefing",
                    "after_hours_briefing",
                ),
            )
            saved = load_json_file(
                output_dir
                / "2026-06-07"
                / "phase13_telegram_dry_run_report.json"
            )
            markdown = (
                output_dir
                / "2026-06-07"
                / "phase13_telegram_dry_run_report.md"
            ).read_text(encoding="utf-8")
            manifests = {
                briefing_type: load_json_file(
                    output_dir
                    / "2026-06-07"
                    / briefing_type
                    / "telegram_send_manifest.json"
                )
                for briefing_type in (
                    "afternoon_briefing",
                    "closing_briefing",
                    "after_hours_briefing",
                )
            }

        self.assertEqual(report["summary"]["overall_status"], "PASS")
        self.assertEqual(report["summary"]["success_count"], 3)
        self.assertEqual(report["summary"]["api_call_performed_count"], 0)
        self.assertEqual(report["summary"]["secret_exposure_count"], 0)
        self.assertEqual(
            report["summary"]["dispatch_decision_counts"],
            {"ready_to_send": 1, "repair_required": 1, "do_not_send": 1},
        )
        self.assertEqual(saved["summary"]["status_counts"]["PASS"], 3)
        self.assertIn("| Briefing | Status | Decision |", markdown)
        for manifest in manifests.values():
            self.assertFalse(manifest["api_call_performed"])
            self.assertNotIn("secret-token", json.dumps(manifest, ensure_ascii=False))

    def test_missing_input_is_fail_but_other_runs_continue(self) -> None:
        with TemporaryDirectory() as temp_dir:
            temp = Path(temp_dir)
            input_dir = temp / "phase10" / "2026-06-07"
            output_dir = temp / "phase13"
            _write_run_dir(input_dir / "afternoon_briefing")
            runtime = RuntimeConfig.load(self.root, env_file=self.root / ".env.example")

            report = generate_phase13_telegram_dry_run_report(
                project_root=self.root,
                input_dir=input_dir,
                output_dir=output_dir,
                runtime=runtime,
                briefing_types=("afternoon_briefing", "closing_briefing"),
            )

        self.assertEqual(report["summary"]["overall_status"], "FAIL")
        self.assertEqual(report["summary"]["success_count"], 1)
        self.assertEqual(report["summary"]["status_counts"]["FAIL"], 1)
        missing = [
            item
            for item in report["results"]
            if item["briefing_type"] == "closing_briefing"
        ][0]
        self.assertEqual(missing["error_type"], "missing_input_artifact")

    def test_phase13_cli_reports_paths_and_returns_zero_without_fail(self) -> None:
        fake_report = {
            "briefing_count": 9,
            "report_dir": "outputs/phase13_telegram_dry_run/2026-06-07",
            "summary": {
                "overall_status": "PASS",
                "status_counts": {"PASS": 9, "NEEDS_REVIEW": 0, "FAIL": 0},
                "success_count": 9,
                "dispatch_decision_counts": {"ready_to_send": 7, "repair_required": 1, "do_not_send": 1},
                "api_call_performed_count": 0,
                "operator_review_required_count": 2,
            },
        }
        with patch(
            "market_briefing.cli_handlers_phase13_14.generate_phase13_telegram_dry_run_report",
            return_value=fake_report,
        ):
            with redirect_stdout(StringIO()) as stdout, redirect_stderr(StringIO()):
                code = main(["phase13-telegram-dry-run"])

        self.assertEqual(code, 0)
        self.assertIn("phase13_telegram_dry_run_report.json", stdout.getvalue())
        self.assertIn("api_call_performed_count: 0", stdout.getvalue())


_PARTS = [
    "Liquidity is concentrated in the index leaders, so the close needs confirmation from turnover breadth.",
]


def _write_run_dir(
    run_dir: Path,
    *,
    briefing_type: str = "afternoon_briefing",
    delivery_decision: str = "send",
    after_hours_trigger: str | bool = "After-hours movement changes the next session checklist.",
) -> None:
    run_dir.mkdir(parents=True, exist_ok=True)
    final_briefing = {
        "schema_version": "final_briefing.v1",
        "as_of_kst": "2026-06-07 12:20",
        "briefing_type": briefing_type,
        "title": "Test briefing",
        "prompt_profile": "final_writer.test.v1",
        "facts_locked": True,
        "max_parts": 3,
        "parts": _PARTS,
        "source_refs": [],
        "derived_from": {
            "master_context": "master_context.json",
            "evidence_pack": "evidence_pack.json",
            "event_clusters": "event_clusters.json",
            "analysis_output": "analysis_output.json",
            "structured_briefing": "structured_briefing.json",
            "analyst_memo": "analyst_memo.json",
        },
    }
    structured_briefing = {
        "briefing_type": briefing_type,
        "datetime_kst": "2026-06-07 12:20",
        "analyst_take": {"after_hours_trigger": after_hours_trigger},
        "telegram": {"max_parts": 3, "target_parts": 1, "parts": _PARTS},
    }
    quality_review = {
        "briefing_type": briefing_type,
        "schedule_type": "non_regular" if briefing_type == "after_hours_briefing" else "regular",
        "quality_score": 94,
        "professional_quality": {"score": 92, "issue_codes": []},
        "status": "send_with_review_recommended",
        "delivery_decision": delivery_decision,
        "block_issues": [],
        "warn_issues": [],
        "quality_flags": {},
        "repair_actions": [],
        "needs_human_review": False,
        "review_summary": "passed",
    }
    analyst_review = {
        "briefing_type": briefing_type,
        "reviewer_step": "test",
        "professional_quality_score": 92,
        "passed": True,
        "issue_codes": [],
        "dimension_scores": [],
        "rewrite_instructions": [],
        "facts_locked": True,
        "reviewer_summary": "passed",
    }
    for name, payload in {
        "final_briefing.json": final_briefing,
        "structured_briefing.json": structured_briefing,
        "quality_review.json": quality_review,
        "analyst_review.json": analyst_review,
    }.items():
        (run_dir / name).write_text(
            json.dumps(payload, ensure_ascii=False),
            encoding="utf-8",
        )
    (run_dir / "telegram_preview.txt").write_text(
        "\n\n".join(_PARTS),
        encoding="utf-8",
    )


def _write_env(temp: Path) -> Path:
    env_file = temp / ".env.test"
    env_file.write_text(
        "\n".join(
            [
                "APP_ENV=test",
                "TIMEZONE=Asia/Seoul",
                "OUTPUT_DIR=outputs",
                "LOG_LEVEL=INFO",
                "LLM_MAX_RETRIES=0",
                "LLM_TIMEOUT_SECONDS=5",
                "LLM_DAILY_BUDGET_LIMIT=0",
                "TELEGRAM_BOT_TOKEN=secret-token",
                "TELEGRAM_CHAT_ID=secret-chat",
                "TELEGRAM_MESSAGE_THREAD_ID=secret-thread",
            ]
        ),
        encoding="utf-8",
    )
    return env_file


if __name__ == "__main__":
    unittest.main()
