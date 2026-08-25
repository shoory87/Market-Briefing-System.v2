from __future__ import annotations

from concurrent.futures import CancelledError
from datetime import datetime, timedelta, timezone
from itertools import chain
import socket
import ssl
import unittest

from market_briefing.telegram_recovery_identities import TelegramMessageId
from market_briefing.telegram_recovery_transport import (
    HttpFailureKind,
    OneShotTelegramRecoveryTransport,
    RecoveryHttpFailure,
    RecoveryTransportConsumedError,
    Seconds,
    SendCertainty,
    TelegramHttpRequest,
    TelegramHttpResponse,
    TelegramRecoveryTransportResult,
    TelegramSendCommand,
)


NOW = datetime(2026, 8, 23, 12, 30, tzinfo=timezone.utc)
TOKEN = "123456:super-secret-token"
RAW_ERROR = "private upstream body"
COMMAND = TelegramSendCommand(
    bot_token=TOKEN,
    chat_id="-100123",
    text="recovery part",
    timeout=Seconds(7),
    message_thread_id="42",
)


def _response(status: int, body: str) -> TelegramHttpResponse:
    return TelegramHttpResponse(status, body.encode())


def _run(
    response: TelegramHttpResponse,
) -> tuple[TelegramRecoveryTransportResult, list[TelegramHttpRequest]]:
    calls: list[TelegramHttpRequest] = []
    transport = OneShotTelegramRecoveryTransport(
        lambda request: calls.append(request) or response,
        lambda: NOW,
    )
    return transport.send(COMMAND), calls


class TelegramRecoveryTransportTests(unittest.TestCase):
    def test_sent_when_http_success_has_strict_positive_message_id(self) -> None:
        # Given
        for status in range(200, 300):
            with self.subTest(status=status):
                response = _response(
                    status,
                    '{"ok":true,"result":{"message_id":202,"date":1,"chat":{}}}',
                )

                # When
                result, calls = _run(response)

                # Then
                self.assertEqual(result.certainty, SendCertainty.SENT)
                self.assertFalse(result.retryable)
                self.assertEqual(result.telegram_message_id, TelegramMessageId(202))
                self.assertIsNone(result.not_before)
                self.assertEqual(len(calls), 1)

    def test_request_disables_redirects_and_retries(self) -> None:
        # Given
        response = _response(200, '{"ok":true,"result":{"message_id":202}}')

        # When
        _, calls = _run(response)

        # Then
        self.assertEqual(
            calls,
            [
                TelegramHttpRequest(
                    method="POST",
                    url=f"https://api.telegram.org/bot{TOKEN}/sendMessage",
                    body=(
                        b'{"chat_id":"-100123","text":"recovery part",'
                        b'"disable_web_page_preview":true,"message_thread_id":"42"}'
                    ),
                    timeout=Seconds(7),
                    follow_redirects=False,
                    retries=0,
                )
            ],
        )

    def test_unknown_when_ok_discriminator_is_numeric(self) -> None:
        # Given
        cases = (
            _response(200, '{"ok":1,"result":{"message_id":202}}'),
            _response(400, '{"ok":0,"error_code":400,"description":"rejected"}'),
            _response(
                429,
                '{"ok":0,"error_code":429,"description":"rate limited",'
                + '"parameters":{"retry_after":60}}',
            ),
        )

        for response in cases:
            with self.subTest(status=response.status_code, body=response.body):
                # When
                result, calls = _run(response)

                # Then
                self.assertEqual(result.certainty, SendCertainty.UNKNOWN)
                self.assertFalse(result.retryable)
                self.assertIsNone(result.not_before)
                self.assertEqual(len(calls), 1)

    def test_unknown_when_success_message_id_is_not_strictly_positive_integer(
        self,
    ) -> None:
        # Given
        invalid_results = (
            '{"message_id":true}',
            '{"message_id":false}',
            '{"message_id":0}',
            '{"message_id":-1}',
            '{"message_id":"202"}',
            "{}",
        )

        for result_body in invalid_results:
            with self.subTest(result_body=result_body):
                # When
                result, calls = _run(
                    _response(200, f'{{"ok":true,"result":{result_body}}}')
                )

                # Then
                self.assertEqual(result.certainty, SendCertainty.UNKNOWN)
                self.assertFalse(result.retryable)
                self.assertEqual(len(calls), 1)

    def test_definitely_not_sent_when_valid_error_matches_http_4xx(self) -> None:
        # Given
        for status in (candidate for candidate in range(400, 500) if candidate != 429):
            with self.subTest(status=status):
                body = f'{{"ok":false,"error_code":{status},"description":"rejected"}}'

                # When
                result, calls = _run(_response(status, body))

                # Then
                self.assertEqual(result.certainty, SendCertainty.DEFINITELY_NOT_SENT)
                self.assertFalse(result.retryable)
                self.assertIsNone(result.not_before)
                self.assertEqual(len(calls), 1)

    def test_retryable_429_sets_not_before_from_injected_clock(self) -> None:
        # Given
        for delay in (1, 60, 86400):
            with self.subTest(delay=delay):
                response = _response(
                    429,
                    '{"ok":false,"error_code":429,"description":"rate limited",'
                    + f'"parameters":{{"retry_after":{delay}}}}}',
                )

                # When
                result, calls = _run(response)

                # Then
                self.assertEqual(result.certainty, SendCertainty.DEFINITELY_NOT_SENT)
                self.assertTrue(result.retryable)
                self.assertEqual(result.not_before, NOW + timedelta(seconds=delay))
                self.assertEqual(len(calls), 1)

    def test_429_with_invalid_or_missing_delay_is_terminal(self) -> None:
        # Given
        parameter_fragments = (
            "",
            ',"parameters":{}',
            ',"parameters":{"retry_after":0}',
            ',"parameters":{"retry_after":-1}',
            ',"parameters":{"retry_after":86401}',
            ',"parameters":{"retry_after":true}',
            ',"parameters":{"retry_after":"60"}',
        )

        for fragment in parameter_fragments:
            with self.subTest(fragment=fragment):
                body = f'{{"ok":false,"error_code":429,"description":"rate limited"{fragment}}}'

                # When
                result, calls = _run(_response(429, body))

                # Then
                self.assertEqual(result.certainty, SendCertainty.DEFINITELY_NOT_SENT)
                self.assertFalse(result.retryable)
                self.assertIsNone(result.not_before)
                self.assertEqual(len(calls), 1)

    def test_unknown_for_redirect_server_or_status_envelope_mismatch(self) -> None:
        # Given
        ambiguous_statuses = (
            _response(status, '{"ok":true,"result":{"message_id":202}}')
            for status in chain(range(300, 400), range(500, 600))
        )
        cases = (
            *ambiguous_statuses,
            _response(200, '{"ok":false,"error_code":400,"description":"failed"}'),
            _response(400, '{"ok":true,"result":{"message_id":202}}'),
            _response(401, '{"ok":false,"error_code":400,"description":"failed"}'),
        )

        for response in cases:
            with self.subTest(status=response.status_code, body=response.body):
                # When
                result, calls = _run(response)

                # Then
                self.assertEqual(result.certainty, SendCertainty.UNKNOWN)
                self.assertFalse(result.retryable)
                self.assertEqual(len(calls), 1)

    def test_unknown_for_malformed_truncated_or_contradictory_envelope(self) -> None:
        # Given
        cases = (
            _response(200, ""),
            _response(200, "{"),
            _response(200, "[]"),
            _response(200, '{"ok":true,"result":{"message_id":202},"error_code":400}'),
            _response(400, '{"ok":false,"error_code":400}'),
            _response(
                400, '{"ok":false,"error_code":400,"description":"x","result":{}}'
            ),
            _response(400, f'{{"ok":false,"error_code":400,"description":"{TOKEN}"}}x'),
            TelegramHttpResponse(200, b'{"ok":true,"result":{"message_id":202}}\xff'),
        )

        for response in cases:
            with self.subTest(status=response.status_code, body=response.body):
                # When
                result, calls = _run(response)

                # Then
                self.assertEqual(result.certainty, SendCertainty.UNKNOWN)
                self.assertEqual(len(calls), 1)
                self.assertNotIn(TOKEN, repr(result))

    def test_network_and_cancellation_failures_are_unknown_and_redacted(self) -> None:
        # Given
        failures = (
            RecoveryHttpFailure(HttpFailureKind.TIMEOUT),
            RecoveryHttpFailure(HttpFailureKind.CANCELLED),
            RecoveryHttpFailure(HttpFailureKind.CONNECTION),
            RecoveryHttpFailure(HttpFailureKind.TLS),
            RecoveryHttpFailure(HttpFailureKind.DNS),
            RecoveryHttpFailure(HttpFailureKind.TRUNCATED),
            CancelledError(RAW_ERROR),
            TimeoutError(RAW_ERROR),
            ConnectionError(RAW_ERROR),
            ssl.SSLError(RAW_ERROR),
            socket.gaierror(RAW_ERROR),
        )

        for failure in failures:
            with self.subTest(failure=type(failure).__name__):
                calls: list[TelegramHttpRequest] = []

                def fail(request: TelegramHttpRequest) -> TelegramHttpResponse:
                    calls.append(request)
                    raise failure

                transport = OneShotTelegramRecoveryTransport(fail, lambda: NOW)

                # When
                result = transport.send(COMMAND)

                # Then
                self.assertEqual(result.certainty, SendCertainty.UNKNOWN)
                self.assertFalse(result.retryable)
                self.assertEqual(len(calls), 1)
                self.assertNotIn(TOKEN, repr(result))
                self.assertNotIn(RAW_ERROR, repr(result))

    def test_timeout_after_remote_success_consumes_single_authority(self) -> None:
        # Given
        remote_message_ids: list[int] = []
        calls: list[TelegramHttpRequest] = []

        def timeout_after_success(request: TelegramHttpRequest) -> TelegramHttpResponse:
            calls.append(request)
            remote_message_ids.append(202)
            raise TimeoutError(RAW_ERROR)

        transport = OneShotTelegramRecoveryTransport(timeout_after_success, lambda: NOW)

        # When
        result = transport.send(COMMAND)

        # Then
        self.assertEqual(result.certainty, SendCertainty.UNKNOWN)
        self.assertEqual(remote_message_ids, [202])
        self.assertEqual(len(calls), 1)
        with self.assertRaises(RecoveryTransportConsumedError) as raised:
            _ = transport.send(COMMAND)
        self.assertEqual(len(calls), 1)
        self.assertNotIn(TOKEN, str(raised.exception))
        self.assertNotIn(RAW_ERROR, str(raised.exception))
