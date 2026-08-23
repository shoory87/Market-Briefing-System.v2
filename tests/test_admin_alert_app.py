from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest

from fastapi.testclient import TestClient

from market_briefing.admin_alert_app import (
    create_admin_alert_app,
    create_default_admin_alert_app,
)
from market_briefing.admin_alert_relay import (
    AdminAlertRelay,
    AdminAlertSettings,
)
from market_briefing.durable_idempotency import FileIdempotencyStore
from market_briefing.telegram_sender import TelegramApiResult

from tests.test_admin_alert_contract import _push_body


class AdminAlertAppTests(unittest.TestCase):
    def test_push_emits_safe_sent_and_duplicate_operational_events(self) -> None:
        with TemporaryDirectory() as temp_dir:
            relay = AdminAlertRelay(
                settings=AdminAlertSettings("bot", "admin", 5),
                idempotency_store=FileIdempotencyStore(Path(temp_dir)),
                send_message=lambda *_: TelegramApiResult(status="sent"),
            )
            client = TestClient(create_admin_alert_app(relay))

            with patch(
                "market_briefing.admin_alert_app."
                "emit_admin_alert_operational_event"
            ) as emit:
                first = client.post("/pubsub/monitoring", content=_push_body())
                duplicate = client.post(
                    "/pubsub/monitoring",
                    content=_push_body(),
                )

        self.assertEqual(first.status_code, 204)
        self.assertEqual(duplicate.status_code, 204)
        self.assertEqual(emit.call_count, 2)
        first_result = emit.call_args_list[0].args[0]
        duplicate_result = emit.call_args_list[1].args[0]
        self.assertEqual(first_result.status, "sent")
        self.assertEqual(duplicate_result.status, "duplicate")
        self.assertEqual(
            first_result.notification_key_digest,
            duplicate_result.notification_key_digest,
        )
        self.assertNotIn("incident-123", repr(emit.call_args_list))

    def test_healthz_is_safe_and_pubsub_success_has_empty_body(self) -> None:
        with TemporaryDirectory() as temp_dir:
            calls: list[str] = []

            def send_message(
                bot_token: str,
                chat_id: str,
                payload: dict[str, object],
                timeout_seconds: int,
            ) -> TelegramApiResult:
                del bot_token, chat_id, timeout_seconds
                calls.append(str(payload["text"]))
                return TelegramApiResult(status="sent")

            app = create_admin_alert_app(
                AdminAlertRelay(
                    settings=AdminAlertSettings("bot", "admin", 5),
                    idempotency_store=FileIdempotencyStore(Path(temp_dir)),
                    send_message=send_message,
                )
            )
            client = TestClient(app)

            health = client.get("/healthz")
            response = client.post(
                "/pubsub/monitoring",
                content=_push_body(),
                headers={"content-type": "application/json"},
            )

            self.assertEqual(health.json(), {"status": "ok"})
            self.assertEqual(response.status_code, 204)
            self.assertEqual(response.content, b"")
            self.assertEqual(len(calls), 1)

    def test_invalid_payload_is_acked_without_echo_or_api_call(self) -> None:
        with TemporaryDirectory() as temp_dir:
            calls: list[str] = []

            def send_message(
                bot_token: str,
                chat_id: str,
                payload: dict[str, object],
                timeout_seconds: int,
            ) -> TelegramApiResult:
                del bot_token, chat_id, payload, timeout_seconds
                calls.append("called")
                return TelegramApiResult(status="sent")

            app = create_admin_alert_app(
                AdminAlertRelay(
                    settings=AdminAlertSettings("bot", "admin", 5),
                    idempotency_store=FileIdempotencyStore(Path(temp_dir)),
                    send_message=send_message,
                )
            )
            response = TestClient(app).post(
                "/pubsub/monitoring",
                content=b'{"message":{"data":"raw-secret-value"}}',
                headers={"content-type": "application/json"},
            )

            self.assertEqual(response.status_code, 204)
            self.assertEqual(response.content, b"")
            self.assertEqual(calls, [])
            self.assertNotIn(b"raw-secret-value", response.content)

    def test_telegram_failure_returns_empty_503_for_pubsub_retry(self) -> None:
        with TemporaryDirectory() as temp_dir:
            def send_message(
                bot_token: str,
                chat_id: str,
                payload: dict[str, object],
                timeout_seconds: int,
            ) -> TelegramApiResult:
                del bot_token, chat_id, payload, timeout_seconds
                return TelegramApiResult(
                    status="failed",
                    error_category="network_error",
                    error_message="raw provider response",
                )

            app = create_admin_alert_app(
                AdminAlertRelay(
                    settings=AdminAlertSettings("bot", "admin", 5),
                    idempotency_store=FileIdempotencyStore(Path(temp_dir)),
                    send_message=send_message,
                )
            )
            response = TestClient(app).post(
                "/pubsub/monitoring",
                content=_push_body(),
                headers={"content-type": "application/json"},
            )

            self.assertEqual(response.status_code, 503)
            self.assertEqual(response.content, b"")
            self.assertNotIn(b"raw provider response", response.content)

    def test_oversized_payload_is_acked_without_parsing_or_retry_loop(self) -> None:
        with TemporaryDirectory() as temp_dir:
            app = create_admin_alert_app(
                AdminAlertRelay(
                    settings=AdminAlertSettings("bot", "admin", 5),
                    idempotency_store=FileIdempotencyStore(Path(temp_dir)),
                    send_message=lambda *_: TelegramApiResult(status="sent"),
                )
            )

            response = TestClient(app).post(
                "/pubsub/monitoring",
                content=b"x" * 65537,
            )

            self.assertEqual(response.status_code, 204)
            self.assertEqual(response.content, b"")

    def test_default_app_rejects_nonpositive_timeout_without_secret_echo(self) -> None:
        env = {
            "TELEGRAM_BOT_TOKEN": "bot-secret",
            "TELEGRAM_ADMIN_CHAT_ID": "admin-secret",
            "ADMIN_ALERT_IDEMPOTENCY_GCS_BUCKET": "artifact-bucket",
            "ADMIN_ALERT_TIMEOUT_SECONDS": "0",
        }

        with patch.dict("os.environ", env, clear=True):
            with self.assertRaises(RuntimeError) as raised:
                create_default_admin_alert_app()

        self.assertNotIn("bot-secret", str(raised.exception))
        self.assertNotIn("admin-secret", str(raised.exception))

    def test_default_app_uses_retention_covered_admin_idempotency_prefix(self) -> None:
        env = {
            "TELEGRAM_BOT_TOKEN": "bot",
            "TELEGRAM_ADMIN_CHAT_ID": "admin",
            "ADMIN_ALERT_IDEMPOTENCY_GCS_BUCKET": "artifact-bucket",
        }

        with patch.dict("os.environ", env, clear=True):
            with patch(
                "market_briefing.admin_alert_app.GcsIdempotencyStore"
            ) as store:
                create_default_admin_alert_app()

        self.assertEqual(
            store.call_args.kwargs["prefix"],
            "telegram_idempotency/admin_alert",
        )


if __name__ == "__main__":
    unittest.main()
