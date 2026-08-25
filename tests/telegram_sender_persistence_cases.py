from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from market_briefing.durable_idempotency import FileIdempotencyStore
from market_briefing.json_types import JsonObject, json_list, json_object
from market_briefing.jsonio import load_json_file
from market_briefing.telegram_sender import (
    TelegramApiResult,
    send_telegram_from_run_dir,
)
from tests.telegram_sender_test_support import (
    TelegramSendCall,
    TelegramSenderTestCase,
    cloud_runtime,
    fixed_sender,
    write_env,
    write_run_dir,
)


class TelegramSenderPersistenceTests(TelegramSenderTestCase):
    def test_original_send_start_is_clocked_immediately_before_first_request(
        self,
    ) -> None:
        # Given
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            run_dir = root / "run"
            write_run_dir(run_dir)
            runtime = cloud_runtime(self.root, write_env(root, telegram=True))
            store = FileIdempotencyStore(root / "idempotency")
            instant = datetime(2026, 8, 23, 9, 0, tzinfo=UTC)
            order: list[str] = []

            def clock() -> datetime:
                order.append("clock")
                return instant

            def request(
                bot_token: str,
                chat_id: str,
                payload: JsonObject,
                timeout_seconds: int,
            ) -> TelegramApiResult:
                del bot_token, chat_id, payload, timeout_seconds
                order.append("request1")
                return TelegramApiResult(status="sent", message_id="101")

            # When
            result = send_telegram_from_run_dir(
                run_dir=run_dir,
                runtime=runtime,
                mode="live",
                confirm_live_send=True,
                send_message=request,
                idempotency_store=store,
                now_utc=clock,
            )

        # Then
        self.assertEqual(order, ["clock", "request1"])
        self.assertEqual(result.original_send_started_at_utc, instant)

    def test_cloud_live_with_durable_store_sends_and_records_idempotency(self) -> None:
        # Given
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            run_dir = root / "run"
            write_run_dir(run_dir)
            runtime = cloud_runtime(self.root, write_env(root, telegram=True))
            store = FileIdempotencyStore(root / "idempotency")
            calls: list[TelegramSendCall] = []

            # When
            result = send_telegram_from_run_dir(
                run_dir=run_dir,
                runtime=runtime,
                mode="live",
                confirm_live_send=True,
                send_message=fixed_sender(TelegramApiResult(status="sent"), calls),
                idempotency_store=store,
            )
            records = list((root / "idempotency").glob("*.json"))
            record = load_json_file(records[0])

        # Then
        self.assertEqual(len(records), 1)
        self.assertEqual(len(calls), 1)
        self.assertEqual(result.manifest["dispatch_status"], "sent")
        self.assertEqual(record["dispatch_status"], "sent")
        self.assertEqual(record["idempotency_key"], result.manifest["idempotency_key"])

    def test_durable_store_blocks_duplicate_across_run_dirs_before_api_call(
        self,
    ) -> None:
        # Given
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            runtime = cloud_runtime(self.root, write_env(root, telegram=True))
            store = FileIdempotencyStore(root / "idempotency")
            first_run = root / "run-1"
            second_run = root / "run-2"
            write_run_dir(first_run)
            write_run_dir(second_run)
            first_calls: list[TelegramSendCall] = []
            first = send_telegram_from_run_dir(
                run_dir=first_run,
                runtime=runtime,
                mode="live",
                confirm_live_send=True,
                send_message=fixed_sender(
                    TelegramApiResult(status="sent"), first_calls
                ),
                idempotency_store=store,
            )
            calls: list[TelegramSendCall] = []

            # When
            second = send_telegram_from_run_dir(
                run_dir=second_run,
                runtime=runtime,
                mode="live",
                confirm_live_send=True,
                send_message=fixed_sender(TelegramApiResult(status="sent"), calls),
                idempotency_store=store,
            )

        # Then
        self.assertEqual(first.manifest["dispatch_status"], "sent")
        self.assertEqual(calls, [])
        self.assertEqual(second.manifest["dispatch_decision"], "blocked_by_policy")
        first_error = json_object(json_list(second.manifest["error_summary"])[0])
        self.assertEqual(first_error["category"], "duplicate_send")

    def test_live_stops_after_rate_limit_without_immediate_retry(self) -> None:
        # Given
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            run_dir = root / "run"
            write_run_dir(run_dir, parts=["part one", "part two", "part three"])
            runtime = cloud_runtime(self.root, write_env(root, telegram=True))
            store = FileIdempotencyStore(root / "idempotency")
            calls: list[TelegramSendCall] = []

            def fake_send(
                bot_token: str,
                chat_id: str,
                payload: JsonObject,
                timeout_seconds: int,
            ) -> TelegramApiResult:
                calls.append((bot_token, chat_id, payload, timeout_seconds))
                if len(calls) == 2:
                    return TelegramApiResult(
                        status="failed",
                        error_category="telegram_rate_limited",
                        retry_after_seconds=3,
                    )
                return TelegramApiResult(status="sent", message_id=str(len(calls)))

            # When
            result = send_telegram_from_run_dir(
                run_dir=run_dir,
                runtime=runtime,
                mode="live",
                confirm_live_send=True,
                send_message=fake_send,
                idempotency_store=store,
            )

        # Then
        self.assertEqual(len(calls), 2)
        self.assertEqual(result.manifest["dispatch_status"], "partial_sent")
        self.assertEqual(
            [
                json_object(attempt)["part_index"]
                for attempt in json_list(result.manifest["attempts"])
            ],
            [1, 2, 3],
        )
        context = result.origin_context
        if context is None:
            self.fail("live send did not retain origin context")
        self.assertEqual(
            tuple(outcome.certainty.value for outcome in context.outcomes),
            ("SENT", "RETRYABLE_DEFINITE_FAILURE", "PROVEN_UNATTEMPTED"),
        )
