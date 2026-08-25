from __future__ import annotations

import logging
import unittest
from dataclasses import asdict, dataclass
from datetime import UTC, datetime

from market_briefing.telegram_recovery_transport import (
    OneShotTelegramRecoveryTransport,
    Seconds,
    SendCertainty,
    TelegramHttpRequest,
    TelegramHttpResponse,
    TelegramSendCommand,
)

_TOKEN = "repr-token-MARKER"
_CHAT = "repr-chat-MARKER"
_THREAD = "repr-thread-MARKER"
_TEXT = "repr-text-MARKER"
_URL = f"https://api.telegram.invalid/bot{_TOKEN}/repr-url-MARKER"
_BODY = b'repr-body-MARKER:{"text":"repr-text-MARKER"}'
_SAFE_REQUEST_REPR = (
    "TelegramHttpRequest(method='POST', timeout=7, follow_redirects=False, retries=0)"
)
_MARKERS = (_TOKEN, _CHAT, _THREAD, _TEXT, "repr-url-MARKER", "repr-body-MARKER")
_COMMAND = TelegramSendCommand(
    bot_token=_TOKEN,
    chat_id=_CHAT,
    text=_TEXT,
    timeout=Seconds(7),
    message_thread_id=_THREAD,
)
_REQUEST = TelegramHttpRequest(
    method="POST",
    url=_URL,
    body=_BODY,
    timeout=Seconds(7),
    follow_redirects=False,
    retries=0,
)


@dataclass(frozen=True, slots=True)
class _TransportValues:
    command: TelegramSendCommand
    request: TelegramHttpRequest


class TelegramRecoveryTransportRepresentationTests(unittest.TestCase):
    def test_command_repr_and_str_expose_only_safe_metadata(self) -> None:
        # Given / When
        rendered = (repr(_COMMAND), str(_COMMAND))

        # Then
        self.assertEqual(
            rendered,
            (
                "TelegramSendCommand(timeout=7)",
                "TelegramSendCommand(timeout=7)",
            ),
        )
        for marker in _MARKERS:
            self.assertNotIn(marker, " ".join(rendered))

    def test_request_repr_and_str_expose_only_safe_metadata(self) -> None:
        # Given / When
        rendered = (repr(_REQUEST), str(_REQUEST))

        # Then
        self.assertEqual(
            rendered,
            (_SAFE_REQUEST_REPR, _SAFE_REQUEST_REPR),
        )
        for marker in _MARKERS:
            self.assertNotIn(marker, " ".join(rendered))

    def test_nested_exception_log_and_container_formatting_are_safe(self) -> None:
        # Given
        values = _TransportValues(_COMMAND, _REQUEST)
        error = RuntimeError("telegram transport failed", _COMMAND, _REQUEST)
        record = logging.LogRecord(
            "transport",
            logging.ERROR,
            __file__,
            1,
            "command=%s request=%r",
            (_COMMAND, _REQUEST),
            None,
        )

        # When
        rendered = "\n".join(
            (str(error), record.getMessage(), repr(values), repr([_COMMAND, _REQUEST]))
        )

        # Then
        for marker in _MARKERS:
            self.assertNotIn(marker, rendered)

    def test_repr_configuration_preserves_value_and_serialization_behavior(
        self,
    ) -> None:
        # Given
        equal_command = TelegramSendCommand(
            _COMMAND.bot_token,
            _COMMAND.chat_id,
            _COMMAND.text,
            _COMMAND.timeout,
            _COMMAND.message_thread_id,
        )
        equal_request = TelegramHttpRequest(
            _REQUEST.method,
            _REQUEST.url,
            _REQUEST.body,
            _REQUEST.timeout,
            _REQUEST.follow_redirects,
            _REQUEST.retries,
        )

        # When / Then
        self.assertEqual(equal_command, _COMMAND)
        self.assertEqual(equal_request, _REQUEST)
        self.assertEqual(hash(equal_command), hash(_COMMAND))
        self.assertEqual(hash(equal_request), hash(_REQUEST))
        self.assertEqual(asdict(_COMMAND)["bot_token"], _TOKEN)
        self.assertEqual(asdict(_REQUEST)["url"], _URL)
        self.assertEqual(_COMMAND.message_thread_id, _THREAD)
        self.assertEqual(_REQUEST.body, _BODY)

    def test_http_failure_path_does_not_expose_request_or_command(self) -> None:
        # Given
        captured: list[TelegramHttpRequest] = []

        def fail(request: TelegramHttpRequest) -> TelegramHttpResponse:
            captured.append(request)
            raise TimeoutError(f"command={_COMMAND!r} request={request!r}")

        transport = OneShotTelegramRecoveryTransport(
            fail,
            lambda: datetime(2026, 8, 25, tzinfo=UTC),
        )

        # When
        result = transport.send(_COMMAND)

        # Then
        self.assertEqual(result.certainty, SendCertainty.UNKNOWN)
        self.assertEqual(len(captured), 1)
        self.assertEqual(captured[0].method, "POST")
        self.assertIn(_TOKEN, captured[0].url)
        self.assertIn(_TEXT.encode(), captured[0].body)
        for marker in _MARKERS:
            self.assertNotIn(marker, repr(result))
            self.assertNotIn(marker, repr(captured))


if __name__ == "__main__":
    _ = unittest.main()
