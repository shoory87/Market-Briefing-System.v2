from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from market_briefing.cli import main
from market_briefing.config import RuntimeConfig
from market_briefing.durable_idempotency import FileIdempotencyStore
from market_briefing.jsonio import load_json_file
from market_briefing.schema_validation import JsonSchemaValidator, SchemaRegistry
from market_briefing.telegram_sender import (
    TelegramApiResult,
    _now_kst,
    send_telegram_from_run_dir,
)


class TelegramSenderTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(__file__).resolve().parents[1]
        self.validator = JsonSchemaValidator(SchemaRegistry(self.root / "schemas"))
        self.schema = SchemaRegistry(self.root / "schemas").load(
            "telegram-send-manifest.schema.json"
        )

    def test_dry_run_writes_ready_manifest_without_api_call(self) -> None:
        with TemporaryDirectory() as temp_dir:
            run_dir = Path(temp_dir) / "run"
            _write_run_dir(run_dir)
            runtime = RuntimeConfig.load(self.root, env_file=self.root / ".env.example")

            result = send_telegram_from_run_dir(run_dir=run_dir, runtime=runtime)

        manifest = result.manifest
        self.assertEqual(manifest["send_mode"], "dry_run")
        self.assertEqual(manifest["dispatch_decision"], "ready_to_send")
        self.assertEqual(manifest["dispatch_status"], "ready")
        self.assertFalse(manifest["api_call_performed"])
        self.assertEqual(manifest["payload"]["parts"][0]["text"], _PARTS[0])
        self.assertEqual(
            manifest["delivery_policy"]["professional_quality_score"],
            92,
        )
        self.assertEqual(self.validator.validate(manifest, self.schema), [])

    def test_manifest_timestamp_uses_explicit_runtime_timezone(self) -> None:
        runtime = RuntimeConfig.load(
            self.root,
            env_file=self.root / ".env.example",
        )

        with patch(
            "market_briefing.telegram_sender.now_kst",
            return_value=datetime(2026, 7, 13, 16, 20),
        ) as clock:
            value = _now_kst(runtime)

        self.assertEqual(value, "2026-07-13 16:20")
        clock.assert_called_once_with("Asia/Seoul")

    def test_live_requires_confirmation_before_api_call(self) -> None:
        with TemporaryDirectory() as temp_dir:
            run_dir = Path(temp_dir) / "run"
            _write_run_dir(run_dir)
            env_file = _write_env(Path(temp_dir), telegram=True)
            runtime = RuntimeConfig.load(self.root, env_file=env_file)
            calls = []

            result = send_telegram_from_run_dir(
                run_dir=run_dir,
                runtime=runtime,
                mode="live",
                send_message=lambda *args: calls.append(args) or TelegramApiResult(status="sent"),
            )

        self.assertEqual(calls, [])
        self.assertEqual(result.manifest["dispatch_decision"], "blocked_by_policy")
        self.assertEqual(result.manifest["dispatch_status"], "blocked")
        self.assertEqual(result.manifest["error_summary"][0]["category"], "operator_cancelled")

    def test_dry_run_blocks_when_analyst_review_did_not_pass(self) -> None:
        with TemporaryDirectory() as temp_dir:
            run_dir = Path(temp_dir) / "run"
            _write_run_dir(run_dir)
            analyst_review_path = run_dir / "analyst_review.json"
            analyst_review = json.loads(analyst_review_path.read_text(encoding="utf-8"))
            analyst_review["professional_quality_score"] = 95
            analyst_review["issue_codes"] = []
            analyst_review["passed"] = False
            analyst_review_path.write_text(
                json.dumps(analyst_review, ensure_ascii=False),
                encoding="utf-8",
            )
            runtime = RuntimeConfig.load(self.root, env_file=self.root / ".env.example")

            result = send_telegram_from_run_dir(run_dir=run_dir, runtime=runtime)

        self.assertEqual(result.manifest["dispatch_decision"], "repair_required")
        self.assertEqual(result.manifest["dispatch_status"], "blocked")
        self.assertTrue(
            any(
                item["message"] == "analyst_review.passed is false."
                for item in result.manifest["error_summary"]
            )
        )

    def test_live_with_confirmation_sends_each_part(self) -> None:
        with TemporaryDirectory() as temp_dir:
            run_dir = Path(temp_dir) / "run"
            _write_run_dir(run_dir, parts=["첫 번째 발송문입니다.", "두 번째 발송문입니다."])
            env_file = _write_env(Path(temp_dir), telegram=True)
            runtime = RuntimeConfig.load(self.root, env_file=env_file)
            sent_payloads = []

            def fake_send(bot_token, chat_id, payload, timeout_seconds):
                sent_payloads.append((bot_token, chat_id, payload, timeout_seconds))
                return TelegramApiResult(
                    status="sent",
                    message_id=str(len(sent_payloads)),
                )

            result = send_telegram_from_run_dir(
                run_dir=run_dir,
                runtime=runtime,
                mode="live",
                confirm_live_send=True,
                send_message=fake_send,
            )

        self.assertEqual(len(sent_payloads), 2)
        self.assertEqual(result.manifest["dispatch_status"], "sent")
        self.assertTrue(result.manifest["api_call_performed"])
        self.assertEqual(
            [attempt["telegram_message_id"] for attempt in result.manifest["attempts"]],
            ["1", "2"],
        )
        self.assertEqual(self.validator.validate(result.manifest, self.schema), [])

    def test_cloud_live_requires_durable_idempotency_before_api_call(self) -> None:
        with TemporaryDirectory() as temp_dir:
            run_dir = Path(temp_dir) / "run"
            _write_run_dir(run_dir)
            env_file = _write_env(Path(temp_dir), telegram=True)
            runtime = RuntimeConfig.load(self.root, env_file=env_file)
            runtime = RuntimeConfig(
                app_env="cloud",
                timezone=runtime.timezone,
                output_dir=runtime.output_dir,
                log_level=runtime.log_level,
                llm_max_retries=runtime.llm_max_retries,
                llm_timeout_seconds=runtime.llm_timeout_seconds,
                llm_daily_budget_limit=runtime.llm_daily_budget_limit,
                env=runtime.env,
            )
            calls = []

            result = send_telegram_from_run_dir(
                run_dir=run_dir,
                runtime=runtime,
                mode="live",
                confirm_live_send=True,
                send_message=lambda *args: calls.append(args) or TelegramApiResult(status="sent"),
            )

        self.assertEqual(calls, [])
        self.assertEqual(result.manifest["dispatch_decision"], "blocked_by_policy")
        self.assertEqual(result.manifest["dispatch_status"], "blocked")
        self.assertEqual(
            result.manifest["error_summary"][0]["category"],
            "durable_idempotency_required",
        )

    def test_cloud_live_with_durable_store_sends_and_records_idempotency(self) -> None:
        with TemporaryDirectory() as temp_dir:
            run_dir = Path(temp_dir) / "run"
            _write_run_dir(run_dir)
            env_file = _write_env(Path(temp_dir), telegram=True)
            runtime = RuntimeConfig.load(self.root, env_file=env_file)
            runtime = RuntimeConfig(
                app_env="cloud",
                timezone=runtime.timezone,
                output_dir=runtime.output_dir,
                log_level=runtime.log_level,
                llm_max_retries=runtime.llm_max_retries,
                llm_timeout_seconds=runtime.llm_timeout_seconds,
                llm_daily_budget_limit=runtime.llm_daily_budget_limit,
                env={**runtime.env, "TELEGRAM_IDEMPOTENCY_STORE": "file"},
            )
            store = FileIdempotencyStore(Path(temp_dir) / "idempotency")
            calls = []

            result = send_telegram_from_run_dir(
                run_dir=run_dir,
                runtime=runtime,
                mode="live",
                confirm_live_send=True,
                send_message=lambda *args: calls.append(args) or TelegramApiResult(status="sent"),
                idempotency_store=store,
            )
            records = list((Path(temp_dir) / "idempotency").glob("*.json"))
            record = load_json_file(records[0])

        self.assertEqual(len(records), 1)
        self.assertEqual(len(calls), 1)
        self.assertEqual(result.manifest["dispatch_status"], "sent")
        self.assertEqual(record["dispatch_status"], "sent")
        self.assertEqual(record["idempotency_key"], result.manifest["idempotency_key"])

    def test_durable_store_blocks_duplicate_across_run_dirs_before_api_call(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            env_file = _write_env(root, telegram=True)
            runtime = RuntimeConfig.load(self.root, env_file=env_file)
            runtime = RuntimeConfig(
                app_env="cloud",
                timezone=runtime.timezone,
                output_dir=runtime.output_dir,
                log_level=runtime.log_level,
                llm_max_retries=runtime.llm_max_retries,
                llm_timeout_seconds=runtime.llm_timeout_seconds,
                llm_daily_budget_limit=runtime.llm_daily_budget_limit,
                env={**runtime.env, "TELEGRAM_IDEMPOTENCY_STORE": "file"},
            )
            store = FileIdempotencyStore(root / "idempotency")
            first_run = root / "run-1"
            second_run = root / "run-2"
            _write_run_dir(first_run)
            _write_run_dir(second_run)

            first = send_telegram_from_run_dir(
                run_dir=first_run,
                runtime=runtime,
                mode="live",
                confirm_live_send=True,
                send_message=lambda *args: TelegramApiResult(status="sent"),
                idempotency_store=store,
            )
            calls = []
            second = send_telegram_from_run_dir(
                run_dir=second_run,
                runtime=runtime,
                mode="live",
                confirm_live_send=True,
                send_message=lambda *args: calls.append(args) or TelegramApiResult(status="sent"),
                idempotency_store=store,
            )

        self.assertEqual(first.manifest["dispatch_status"], "sent")
        self.assertEqual(calls, [])
        self.assertEqual(second.manifest["dispatch_decision"], "blocked_by_policy")
        self.assertEqual(second.manifest["error_summary"][0]["category"], "duplicate_send")

    def test_live_retries_rate_limited_part_once(self) -> None:
        with TemporaryDirectory() as temp_dir:
            run_dir = Path(temp_dir) / "run"
            _write_run_dir(run_dir)
            env_file = _write_env(Path(temp_dir), telegram=True)
            runtime = RuntimeConfig.load(self.root, env_file=env_file)
            calls = []

            def fake_send(bot_token, chat_id, payload, timeout_seconds):
                calls.append(payload)
                if len(calls) == 1:
                    return TelegramApiResult(
                        status="failed",
                        error_category="telegram_rate_limited",
                        retry_after_seconds=3,
                    )
                return TelegramApiResult(status="sent", message_id="retry-ok")

            result = send_telegram_from_run_dir(
                run_dir=run_dir,
                runtime=runtime,
                mode="live",
                confirm_live_send=True,
                send_message=fake_send,
            )

        self.assertEqual(len(calls), 2)
        self.assertEqual(result.manifest["dispatch_status"], "sent")
        self.assertEqual(
            [attempt["attempt_index"] for attempt in result.manifest["attempts"]],
            [1, 2],
        )
        self.assertEqual(result.manifest["error_summary"], [])

    def test_repair_then_send_is_not_live_ready(self) -> None:
        with TemporaryDirectory() as temp_dir:
            run_dir = Path(temp_dir) / "run"
            _write_run_dir(run_dir, delivery_decision="repair_then_send")
            runtime = RuntimeConfig.load(self.root, env_file=self.root / ".env.example")

            result = send_telegram_from_run_dir(run_dir=run_dir, runtime=runtime)

        self.assertEqual(result.manifest["dispatch_decision"], "repair_required")
        self.assertEqual(result.manifest["dispatch_status"], "blocked")

    def test_blocked_live_send_is_not_confirmed_even_with_operator_flag(self) -> None:
        with TemporaryDirectory() as temp_dir:
            run_dir = Path(temp_dir) / "run"
            _write_run_dir(run_dir, delivery_decision="repair_then_send")
            env_file = _write_env(Path(temp_dir), telegram=True)
            runtime = RuntimeConfig.load(self.root, env_file=env_file)
            calls = []

            result = send_telegram_from_run_dir(
                run_dir=run_dir,
                runtime=runtime,
                mode="live",
                confirm_live_send=True,
                send_message=lambda *args: calls.append(args) or TelegramApiResult(status="sent"),
            )

        self.assertEqual(calls, [])
        self.assertEqual(result.manifest["dispatch_status"], "blocked")
        self.assertFalse(result.manifest["api_call_performed"])
        self.assertFalse(result.manifest["live_send_confirmed"])

    def test_max_parts_exceeded_is_repair_required(self) -> None:
        with TemporaryDirectory() as temp_dir:
            run_dir = Path(temp_dir) / "run"
            _write_run_dir(run_dir, parts=["1부입니다.", "2부입니다.", "3부입니다.", "4부입니다."])
            runtime = RuntimeConfig.load(self.root, env_file=self.root / ".env.example")

            result = send_telegram_from_run_dir(run_dir=run_dir, runtime=runtime)

        self.assertEqual(result.manifest["dispatch_decision"], "repair_required")
        self.assertEqual(result.manifest["dispatch_status"], "blocked")

    def test_after_hours_without_trigger_is_do_not_send(self) -> None:
        with TemporaryDirectory() as temp_dir:
            run_dir = Path(temp_dir) / "run"
            _write_run_dir(run_dir, briefing_type="after_hours_briefing", after_hours_trigger="")
            runtime = RuntimeConfig.load(self.root, env_file=self.root / ".env.example")

            result = send_telegram_from_run_dir(run_dir=run_dir, runtime=runtime)

        self.assertEqual(result.manifest["dispatch_decision"], "do_not_send")
        self.assertEqual(result.manifest["dispatch_status"], "skipped")
        self.assertFalse(result.manifest["api_call_performed"])

    def test_after_hours_quality_gate_do_not_send_is_skipped(self) -> None:
        with TemporaryDirectory() as temp_dir:
            run_dir = Path(temp_dir) / "run"
            _write_run_dir(run_dir, briefing_type="after_hours_briefing", delivery_decision="do_not_send")
            runtime = RuntimeConfig.load(self.root, env_file=self.root / ".env.example")

            result = send_telegram_from_run_dir(run_dir=run_dir, runtime=runtime)

        self.assertEqual(result.manifest["dispatch_decision"], "do_not_send")
        self.assertEqual(result.manifest["dispatch_status"], "skipped")
        self.assertFalse(result.manifest["api_call_performed"])
        self.assertEqual(result.manifest["error_summary"], [])

    def test_existing_sent_manifest_blocks_duplicate_live_send(self) -> None:
        with TemporaryDirectory() as temp_dir:
            run_dir = Path(temp_dir) / "run"
            env_file = _write_env(Path(temp_dir), telegram=True)
            runtime = RuntimeConfig.load(self.root, env_file=env_file)
            _write_run_dir(run_dir)
            first = send_telegram_from_run_dir(run_dir=run_dir, runtime=runtime)
            first.manifest["dispatch_status"] = "sent"
            (run_dir / "telegram_send_manifest.json").write_text(
                json.dumps(first.manifest, ensure_ascii=False),
                encoding="utf-8",
            )

            result = send_telegram_from_run_dir(
                run_dir=run_dir,
                runtime=runtime,
                mode="live",
                confirm_live_send=True,
                send_message=lambda *args: TelegramApiResult(status="sent"),
            )

        self.assertEqual(result.manifest["dispatch_decision"], "blocked_by_policy")
        self.assertEqual(result.manifest["error_summary"][0]["category"], "duplicate_send")
        self.assertFalse(result.manifest["api_call_performed"])

    def test_send_telegram_cli_writes_manifest(self) -> None:
        with TemporaryDirectory() as temp_dir:
            run_dir = Path(temp_dir) / "run"
            _write_run_dir(run_dir)
            with redirect_stdout(StringIO()) as stdout, redirect_stderr(StringIO()):
                code = main(
                    [
                        "send-telegram",
                        "--run-dir",
                        str(run_dir),
                        "--mode",
                        "dry_run",
                        "--env-file",
                        ".env.example",
                    ]
                )
            manifest = load_json_file(run_dir / "telegram_send_manifest.json")

        self.assertEqual(code, 0)
        self.assertIn("dispatch_decision: ready_to_send", stdout.getvalue())
        self.assertEqual(manifest["dispatch_status"], "ready")


_PARTS = ["오후장은 수급과 거래대금으로 오전 시나리오를 검증하는 구간입니다."]


def _write_run_dir(
    run_dir: Path,
    *,
    briefing_type: str = "afternoon_briefing",
    parts: list[str] | None = None,
    delivery_decision: str = "send",
    after_hours_trigger: str | bool = "시간외 거래 변화가 내일 전략을 바꿀 수 있습니다.",
) -> None:
    parts = parts or list(_PARTS)
    run_dir.mkdir(parents=True, exist_ok=True)
    final_briefing = {
        "schema_version": "final_briefing.v1",
        "as_of_kst": "2026-06-12 12:20",
        "briefing_type": briefing_type,
        "title": "오후 브리핑",
        "prompt_profile": "final_writer.test.v1",
        "facts_locked": True,
        "max_parts": 3,
        "parts": parts,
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
    structured = {
        "briefing_type": briefing_type,
        "datetime_kst": "2026-06-12 12:20",
        "delivery_policy": {"schedule_type": "regular"},
        "analyst_take": {"after_hours_trigger": after_hours_trigger},
        "telegram": {"max_parts": 3, "target_parts": 1, "parts": parts},
    }
    quality = {
        "briefing_type": briefing_type,
        "schedule_type": "non_regular" if briefing_type == "after_hours_briefing" else "regular",
        "quality_score": 94,
        "professional_quality": {
            "score": 98,
            "issue_codes": [],
        },
        "status": "send_with_review_recommended",
        "delivery_decision": delivery_decision,
        "block_issues": [],
        "warn_issues": [],
        "quality_flags": {},
        "repair_actions": [],
        "needs_human_review": False,
        "review_summary": "통과",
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
        "reviewer_summary": "통과",
    }
    for name, payload in {
        "final_briefing.json": final_briefing,
        "structured_briefing.json": structured,
        "quality_review.json": quality,
        "analyst_review.json": analyst_review,
    }.items():
        (run_dir / name).write_text(
            json.dumps(payload, ensure_ascii=False),
            encoding="utf-8",
        )
    (run_dir / "telegram_preview.txt").write_text("\n\n".join(parts), encoding="utf-8")


def _write_env(temp: Path, *, telegram: bool) -> Path:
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
                "TELEGRAM_BOT_TOKEN=test-token" if telegram else "TELEGRAM_BOT_TOKEN=",
                "TELEGRAM_CHAT_ID=test-chat" if telegram else "TELEGRAM_CHAT_ID=",
            ]
        ),
        encoding="utf-8",
    )
    return env_file


if __name__ == "__main__":
    unittest.main()
