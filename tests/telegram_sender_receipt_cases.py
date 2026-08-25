from __future__ import annotations

import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory

from market_briefing.durable_idempotency import FileIdempotencyStore
from market_briefing.json_types import JsonValue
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


class TelegramSenderReceiptTests(TelegramSenderTestCase):
    def test_matching_terminal_rerun_preserves_manifest_and_idempotency_bytes(
        self,
    ) -> None:
        for terminal_status in ("sent", "partial_sent"):
            for same_run in (True, False):
                with self.subTest(terminal_status=terminal_status, same_run=same_run):
                    self._assert_terminal_rerun(terminal_status, same_run)

    def _assert_terminal_rerun(self, terminal_status: str, same_run: bool) -> None:
        # Given
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            first_run = root / "run-1"
            second_run = first_run if same_run else root / "run-2"
            parts = ["part one", "part two"]
            write_run_dir(first_run, parts=parts)
            if not same_run:
                write_run_dir(second_run, parts=parts)
            runtime = cloud_runtime(self.root, write_env(root, telegram=True))
            store = FileIdempotencyStore(root / "idempotency")
            first_calls: list[tuple[JsonValue, ...]] = []

            def first_send(*args: JsonValue) -> TelegramApiResult:
                first_calls.append(args)
                if terminal_status == "partial_sent" and len(first_calls) == 2:
                    return TelegramApiResult(
                        status="failed",
                        error_category="telegram_api_error",
                    )
                return TelegramApiResult(
                    status="sent",
                    message_id=str(len(first_calls)),
                )

            first = send_telegram_from_run_dir(
                run_dir=first_run,
                runtime=runtime,
                mode="live",
                confirm_live_send=True,
                send_message=first_send,
                idempotency_store=store,
            )
            manifest_before = first.manifest_path.read_bytes()
            record_path = next((root / "idempotency").glob("*.json"))
            record_before = record_path.read_bytes()
            rerun_calls: list[TelegramSendCall] = []

            # When
            _ = send_telegram_from_run_dir(
                run_dir=second_run,
                runtime=runtime,
                mode="live",
                confirm_live_send=True,
                send_message=fixed_sender(
                    TelegramApiResult(status="sent"), rerun_calls
                ),
                idempotency_store=store,
            )

            # Then
            manifest_after = first.manifest_path.read_bytes()
            record_after = record_path.read_bytes()
            self.assertEqual(first.manifest["dispatch_status"], terminal_status)
            self.assertEqual(rerun_calls, [])
            self.assertEqual(record_before, record_after)
            self.assertEqual(len(hashlib.sha256(manifest_before).hexdigest()), 64)
            self.assertEqual(len(hashlib.sha256(record_before).hexdigest()), 64)
            self.assertEqual(manifest_before, manifest_after)
