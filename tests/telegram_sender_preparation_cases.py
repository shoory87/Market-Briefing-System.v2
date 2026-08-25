from __future__ import annotations

from datetime import datetime
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from market_briefing.config import RuntimeConfig
from market_briefing.json_types import JsonObject, json_list, json_object
from market_briefing.jsonio import load_json_file
from market_briefing.telegram_sender import (
    TelegramApiResult,
    format_now_kst,
    send_telegram_from_run_dir,
)
from tests.telegram_sender_test_support import (
    PARTS,
    TelegramSendCall,
    TelegramSenderTestCase,
    cloud_runtime,
    fixed_sender,
    write_env,
    write_run_dir,
)


class TelegramSenderPreparationTests(TelegramSenderTestCase):
    def test_dry_run_writes_ready_manifest_without_api_call(self) -> None:
        # Given
        with TemporaryDirectory() as temp_dir:
            run_dir = Path(temp_dir) / "run"
            write_run_dir(run_dir)
            runtime = RuntimeConfig.load(self.root, env_file=self.root / ".env.example")

            # When
            result = send_telegram_from_run_dir(run_dir=run_dir, runtime=runtime)

        # Then
        manifest = result.manifest
        self.assertEqual(manifest["send_mode"], "dry_run")
        self.assertEqual(manifest["dispatch_decision"], "ready_to_send")
        self.assertEqual(manifest["dispatch_status"], "ready")
        self.assertFalse(manifest["api_call_performed"])
        payload = json_object(manifest["payload"])
        first_part = json_object(json_list(payload["parts"])[0])
        delivery_policy = json_object(manifest["delivery_policy"])
        self.assertEqual(first_part["text"], PARTS[0])
        self.assertEqual(delivery_policy["professional_quality_score"], 92)
        self.assertEqual(self.validator.validate(manifest, self.schema), [])

    def test_manifest_timestamp_uses_explicit_runtime_timezone(self) -> None:
        # Given
        runtime = RuntimeConfig.load(self.root, env_file=self.root / ".env.example")

        # When
        with patch(
            "market_briefing.telegram_sender.now_kst",
            return_value=datetime.fromisoformat("2026-07-13T16:20:00"),
        ) as clock:
            value = format_now_kst(runtime)

        # Then
        self.assertEqual(value, "2026-07-13 16:20")
        clock.assert_called_once_with("Asia/Seoul")

    def test_live_requires_confirmation_before_api_call(self) -> None:
        # Given
        with TemporaryDirectory() as temp_dir:
            run_dir = Path(temp_dir) / "run"
            write_run_dir(run_dir)
            runtime = RuntimeConfig.load(
                self.root, env_file=write_env(Path(temp_dir), telegram=True)
            )
            calls: list[TelegramSendCall] = []

            # When
            result = send_telegram_from_run_dir(
                run_dir=run_dir,
                runtime=runtime,
                mode="live",
                send_message=fixed_sender(TelegramApiResult(status="sent"), calls),
            )

        # Then
        self.assertEqual(calls, [])
        self.assertEqual(result.manifest["dispatch_decision"], "blocked_by_policy")
        self.assertEqual(result.manifest["dispatch_status"], "blocked")
        first_error = json_object(json_list(result.manifest["error_summary"])[0])
        self.assertEqual(first_error["category"], "operator_cancelled")

    def test_dry_run_blocks_when_analyst_review_did_not_pass(self) -> None:
        # Given
        with TemporaryDirectory() as temp_dir:
            run_dir = Path(temp_dir) / "run"
            write_run_dir(run_dir)
            path = run_dir / "analyst_review.json"
            review = load_json_file(path)
            review["passed"] = False
            _ = path.write_text(
                json.dumps(review, ensure_ascii=False), encoding="utf-8"
            )
            runtime = RuntimeConfig.load(self.root, env_file=self.root / ".env.example")

            # When
            result = send_telegram_from_run_dir(run_dir=run_dir, runtime=runtime)

        # Then
        self.assertEqual(result.manifest["dispatch_decision"], "repair_required")
        self.assertTrue(
            any(
                json_object(item)["message"] == "analyst_review.passed is false."
                for item in json_list(result.manifest["error_summary"])
            )
        )

    def test_live_with_confirmation_sends_each_part(self) -> None:
        # Given
        with TemporaryDirectory() as temp_dir:
            run_dir = Path(temp_dir) / "run"
            write_run_dir(
                run_dir, parts=["첫 번째 발송문입니다.", "두 번째 발송문입니다."]
            )
            runtime = RuntimeConfig.load(
                self.root, env_file=write_env(Path(temp_dir), telegram=True)
            )
            sent_payloads: list[TelegramSendCall] = []

            def fake_send(
                bot_token: str,
                chat_id: str,
                payload: JsonObject,
                timeout_seconds: int,
            ) -> TelegramApiResult:
                sent_payloads.append((bot_token, chat_id, payload, timeout_seconds))
                return TelegramApiResult(
                    status="sent", message_id=str(len(sent_payloads))
                )

            # When
            result = send_telegram_from_run_dir(
                run_dir=run_dir,
                runtime=runtime,
                mode="live",
                confirm_live_send=True,
                send_message=fake_send,
            )

        # Then
        self.assertEqual(len(sent_payloads), 2)
        self.assertEqual(result.manifest["dispatch_status"], "sent")
        self.assertEqual(
            [
                json_object(attempt)["telegram_message_id"]
                for attempt in json_list(result.manifest["attempts"])
            ],
            ["1", "2"],
        )
        self.assertEqual(self.validator.validate(result.manifest, self.schema), [])

    def test_cloud_live_requires_durable_idempotency_before_api_call(self) -> None:
        # Given
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            run_dir = root / "run"
            write_run_dir(run_dir)
            runtime = cloud_runtime(self.root, write_env(root, telegram=True))
            runtime = RuntimeConfig(
                app_env=runtime.app_env,
                timezone=runtime.timezone,
                output_dir=runtime.output_dir,
                log_level=runtime.log_level,
                llm_max_retries=runtime.llm_max_retries,
                llm_timeout_seconds=runtime.llm_timeout_seconds,
                llm_daily_budget_limit=runtime.llm_daily_budget_limit,
                env={**runtime.env, "TELEGRAM_IDEMPOTENCY_STORE": "local"},
            )
            calls: list[TelegramSendCall] = []

            # When
            result = send_telegram_from_run_dir(
                run_dir=run_dir,
                runtime=runtime,
                mode="live",
                confirm_live_send=True,
                send_message=fixed_sender(TelegramApiResult(status="sent"), calls),
            )

        # Then
        self.assertEqual(calls, [])
        first_error = json_object(json_list(result.manifest["error_summary"])[0])
        self.assertEqual(first_error["category"], "durable_idempotency_required")
