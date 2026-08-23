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
from market_briefing.jsonio import load_json_file, write_json_file
from market_briefing.phase13_live_smoke import generate_phase13_live_smoke_report
from market_briefing.telegram_sender import TelegramApiResult


class Phase13LiveSmokeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(__file__).resolve().parents[1]

    def test_live_smoke_sends_one_ready_run_with_mock_sender(self) -> None:
        with TemporaryDirectory() as temp_dir:
            temp = Path(temp_dir)
            source_run_dir = temp / "phase13c" / "2026-06-07" / "morning_intraday_briefing"
            output_dir = temp / "phase13d"
            _write_run_dir(source_run_dir)
            report_path = _write_phase13c_report(temp, source_run_dir)
            runtime = _runtime(temp, telegram=True)
            calls = []

            def fake_send(bot_token, chat_id, payload, timeout_seconds):
                calls.append((bot_token, chat_id, payload, timeout_seconds))
                return TelegramApiResult(status="sent", message_id="smoke-1")

            report = generate_phase13_live_smoke_report(
                project_root=self.root,
                input_report_path=report_path,
                output_dir=output_dir,
                runtime=runtime,
                confirm_live_send=True,
                send_message=fake_send,
            )
            manifest = load_json_file(
                output_dir
                / "2026-06-07"
                / "morning_intraday_briefing"
                / "telegram_send_manifest.json"
            )

        self.assertEqual(report["summary"]["overall_status"], "PASS")
        self.assertEqual(len(calls), 1)
        self.assertTrue(report["summary"]["api_call_performed"])
        self.assertEqual(manifest["dispatch_status"], "sent")
        self.assertNotIn("secret-token", json.dumps(report, ensure_ascii=False))

    def test_missing_secret_blocks_live_smoke_without_api_call(self) -> None:
        with TemporaryDirectory() as temp_dir:
            temp = Path(temp_dir)
            source_run_dir = temp / "phase13c" / "2026-06-07" / "morning_intraday_briefing"
            output_dir = temp / "phase13d"
            _write_run_dir(source_run_dir)
            report_path = _write_phase13c_report(temp, source_run_dir)
            runtime = _runtime(temp, telegram=False)
            calls = []

            report = generate_phase13_live_smoke_report(
                project_root=self.root,
                input_report_path=report_path,
                output_dir=output_dir,
                runtime=runtime,
                confirm_live_send=True,
                send_message=lambda *args: calls.append(args) or TelegramApiResult(status="sent"),
            )

        self.assertEqual(report["summary"]["overall_status"], "BLOCKED")
        self.assertEqual(calls, [])
        self.assertFalse(report["summary"]["api_call_performed"])
        self.assertEqual(report["summary"]["dispatch_decision"], "blocked_by_policy")
        self.assertEqual(report["result"]["error_summary"][0]["category"], "missing_secret")

    def test_phase13_live_smoke_cli_reports_blocked_nonzero(self) -> None:
        fake_report = {
            "report_dir": "outputs/phase13d_live_smoke/2026-06-07",
            "briefing_type": "morning_intraday_briefing",
            "summary": {
                "overall_status": "BLOCKED",
                "dispatch_decision": "blocked_by_policy",
                "dispatch_status": "blocked",
                "api_call_performed": False,
                "attempt_count": 0,
            },
            "result": {
                "error_summary": [
                    {"category": "missing_secret", "message": "live mode requires Telegram secrets."}
                ]
            },
        }
        with patch(
            "market_briefing.cli_handlers_phase13_14.generate_phase13_live_smoke_report",
            return_value=fake_report,
        ):
            with redirect_stdout(StringIO()) as stdout, redirect_stderr(StringIO()):
                code = main(["phase13-live-smoke", "--confirm-live-send"])

        self.assertEqual(code, 1)
        self.assertIn("overall_status: BLOCKED", stdout.getvalue())
        self.assertIn("api_call_performed: False", stdout.getvalue())


_PARTS = ["Liquidity breadth confirms the intraday trend, so this test message is ready."]


def _write_run_dir(run_dir: Path) -> None:
    run_dir.mkdir(parents=True, exist_ok=True)
    final_briefing = {
        "schema_version": "final_briefing.v1",
        "as_of_kst": "2026-06-07 10:30",
        "briefing_type": "morning_intraday_briefing",
        "title": "Test morning intraday briefing",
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
        "briefing_type": "morning_intraday_briefing",
        "datetime_kst": "2026-06-07 10:30",
        "analyst_take": {},
        "telegram": {"max_parts": 3, "target_parts": 1, "parts": _PARTS},
    }
    quality_review = {
        "briefing_type": "morning_intraday_briefing",
        "schedule_type": "regular",
        "quality_score": 94,
        "professional_quality": {"score": 92, "issue_codes": []},
        "status": "send_with_review_recommended",
        "delivery_decision": "send",
        "block_issues": [],
        "warn_issues": [],
        "quality_flags": {},
        "repair_actions": [],
        "needs_human_review": False,
        "review_summary": "passed",
    }
    analyst_review = {
        "briefing_type": "morning_intraday_briefing",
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


def _write_phase13c_report(temp: Path, source_run_dir: Path) -> Path:
    report_path = temp / "phase13c" / "2026-06-07" / "phase13_telegram_dry_run_report.json"
    write_json_file(
        report_path,
        {
            "schema_version": "phase13_telegram_dry_run_report.v1",
            "date_kst": "2026-06-07",
            "results": [
                {
                    "briefing_type": "morning_intraday_briefing",
                    "run_dir": str(source_run_dir),
                    "dispatch_decision": "ready_to_send",
                    "dispatch_status": "ready",
                }
            ],
        },
    )
    return report_path


def _runtime(temp: Path, *, telegram: bool) -> RuntimeConfig:
    env = {
        "APP_ENV": "test",
        "TIMEZONE": "Asia/Seoul",
        "OUTPUT_DIR": str(temp / "outputs"),
        "LOG_LEVEL": "INFO",
        "LLM_MAX_RETRIES": "0",
        "LLM_TIMEOUT_SECONDS": "5",
        "LLM_DAILY_BUDGET_LIMIT": "0",
        "TELEGRAM_BOT_TOKEN": "secret-token" if telegram else "",
        "TELEGRAM_CHAT_ID": "secret-chat" if telegram else "",
        "TELEGRAM_MESSAGE_THREAD_ID": "secret-thread" if telegram else "",
    }
    return RuntimeConfig(
        app_env="test",
        timezone="Asia/Seoul",
        output_dir=temp / "outputs",
        log_level="INFO",
        llm_max_retries=0,
        llm_timeout_seconds=5,
        llm_daily_budget_limit=0,
        env=env,
    )


if __name__ == "__main__":
    unittest.main()
