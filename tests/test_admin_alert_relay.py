from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from market_briefing.admin_alert_relay import (
    AdminAlertRelay,
    AdminAlertSettings,
)
from market_briefing.durable_idempotency import (
    DurableIdempotencyError,
    FileIdempotencyStore,
    IdempotencyClaim,
)
from market_briefing.telegram_sender import TelegramApiResult

from tests.test_admin_alert_contract import _push_body


class _TelegramProbe:
    def __init__(self, result: TelegramApiResult) -> None:
        self.result = result
        self.calls: list[tuple[str, str, dict[str, object], int]] = []

    def __call__(
        self,
        bot_token: str,
        chat_id: str,
        payload: dict[str, object],
        timeout_seconds: int,
    ) -> TelegramApiResult:
        self.calls.append((bot_token, chat_id, payload, timeout_seconds))
        return self.result


class _TelegramSequenceProbe:
    def __init__(self, results: list[TelegramApiResult]) -> None:
        self.results = results
        self.call_count = 0

    def __call__(
        self,
        bot_token: str,
        chat_id: str,
        payload: dict[str, object],
        timeout_seconds: int,
    ) -> TelegramApiResult:
        del bot_token, chat_id, payload, timeout_seconds
        result = self.results[self.call_count]
        self.call_count += 1
        return result


class _UpdateFailureStore:
    def claim(
        self,
        key: str,
        record: dict[str, object],
    ) -> IdempotencyClaim:
        del key, record
        return IdempotencyClaim(claimed=True)

    def update(self, key: str, record: dict[str, object]) -> None:
        del key, record
        raise DurableIdempotencyError("raw-storage-secret")


class AdminAlertRelayTests(unittest.TestCase):
    def test_success_sends_once_and_records_safe_idempotency_metadata(self) -> None:
        with TemporaryDirectory() as temp_dir:
            store = FileIdempotencyStore(Path(temp_dir))
            probe = _TelegramProbe(
                TelegramApiResult(status="sent", message_id="42")
            )
            relay = AdminAlertRelay(
                settings=AdminAlertSettings(
                    bot_token="bot-secret",
                    admin_chat_id="admin-secret",
                    timeout_seconds=5,
                ),
                idempotency_store=store,
                send_message=probe,
            )

            result = relay.handle(_push_body())

            self.assertEqual(result.status, "sent")
            self.assertTrue(result.api_call_performed)
            self.assertEqual(len(probe.calls), 1)
            self.assertEqual(probe.calls[0][2]["chat_id"], "admin-secret")
            records = list(Path(temp_dir).glob("*.json"))
            self.assertEqual(len(records), 1)
            record_text = records[0].read_text(encoding="utf-8")
            self.assertNotIn("bot-secret", record_text)
            self.assertNotIn("admin-secret", record_text)
            self.assertNotIn("closing_briefing scheduled run failed", record_text)

    def test_duplicate_incident_state_does_not_call_telegram_again(self) -> None:
        with TemporaryDirectory() as temp_dir:
            probe = _TelegramProbe(TelegramApiResult(status="sent"))
            relay = AdminAlertRelay(
                settings=AdminAlertSettings("bot", "admin", 5),
                idempotency_store=FileIdempotencyStore(Path(temp_dir)),
                send_message=probe,
            )

            first = relay.handle(_push_body())
            duplicate = relay.handle(_push_body())

            self.assertEqual(first.status, "sent")
            self.assertEqual(duplicate.status, "duplicate")
            self.assertFalse(duplicate.api_call_performed)
            self.assertRegex(
                first.notification_key_digest or "",
                r"^[0-9a-f]{64}$",
            )
            self.assertEqual(
                duplicate.notification_key_digest,
                first.notification_key_digest,
            )
            self.assertNotIn("incident-123", repr(first))
            self.assertEqual(len(probe.calls), 1)

    def test_invalid_payload_is_ignored_without_api_call(self) -> None:
        with TemporaryDirectory() as temp_dir:
            probe = _TelegramProbe(TelegramApiResult(status="sent"))
            relay = AdminAlertRelay(
                settings=AdminAlertSettings("bot", "admin", 5),
                idempotency_store=FileIdempotencyStore(Path(temp_dir)),
                send_message=probe,
            )

            result = relay.handle(b'{"message":{"data":"invalid"}}')

            self.assertEqual(result.status, "ignored")
            self.assertEqual(result.error_category, "invalid_pubsub_payload")
            self.assertFalse(result.api_call_performed)
            self.assertEqual(probe.calls, [])

    def test_telegram_failure_returns_safe_category_only(self) -> None:
        with TemporaryDirectory() as temp_dir:
            probe = _TelegramProbe(
                TelegramApiResult(
                    status="failed",
                    error_category="telegram_api_error",
                    error_message="response_body=bot-secret",
                )
            )
            relay = AdminAlertRelay(
                settings=AdminAlertSettings("bot-secret", "admin-secret", 5),
                idempotency_store=FileIdempotencyStore(Path(temp_dir)),
                send_message=probe,
            )

            result = relay.handle(_push_body())

            self.assertEqual(result.status, "failed")
            self.assertEqual(result.error_category, "telegram_api_error")
            self.assertNotIn("bot-secret", repr(result))
            self.assertNotIn("response_body", repr(result))

    def test_idempotency_update_failure_is_safely_classified(self) -> None:
        probe = _TelegramProbe(TelegramApiResult(status="sent"))
        relay = AdminAlertRelay(
            settings=AdminAlertSettings("bot", "admin", 5),
            idempotency_store=_UpdateFailureStore(),
            send_message=probe,
        )

        result = relay.handle(_push_body())

        self.assertEqual(result.status, "failed")
        self.assertEqual(result.error_category, "idempotency_store_error")
        self.assertTrue(result.api_call_performed)
        self.assertNotIn("raw-storage-secret", repr(result))

    def test_failed_delivery_can_be_retried_once_then_deduplicated(self) -> None:
        with TemporaryDirectory() as temp_dir:
            probe = _TelegramSequenceProbe(
                [
                    TelegramApiResult(
                        status="failed",
                        error_category="network_error",
                    ),
                    TelegramApiResult(status="sent"),
                ]
            )
            relay = AdminAlertRelay(
                settings=AdminAlertSettings("bot", "admin", 5),
                idempotency_store=FileIdempotencyStore(Path(temp_dir)),
                send_message=probe,
            )

            failed = relay.handle(_push_body())
            retried = relay.handle(_push_body())
            duplicate = relay.handle(_push_body())

            self.assertEqual(failed.status, "failed")
            self.assertEqual(retried.status, "sent")
            self.assertEqual(duplicate.status, "duplicate")
            self.assertEqual(probe.call_count, 2)


if __name__ == "__main__":
    unittest.main()
