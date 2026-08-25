from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Final, final

import httpx
from pydantic import SecretStr

from .dashboard_telegram_recovery_config import RecoveryRuntimeConfig
from .telegram_recovery_identity_inputs import RequestOption
from .telegram_recovery_target_capture import (
    RecoveryTargetCapture,
    RecoveryTargetCaptureError,
)
from .telegram_recovery_transport import (
    HttpFailureKind,
    OneShotTelegramRecoveryTransport,
    RecoveryHttpFailure,
    TelegramHttpRequest,
    TelegramHttpResponse,
    UtcClock,
)

_BOT_PATTERN: Final = re.compile(r"[A-Za-z0-9:_-]{1,512}", re.ASCII)
_CHAT_PATTERN: Final = re.compile(r"-?[1-9][0-9]{0,19}", re.ASCII)
_THREAD_PATTERN: Final = re.compile(r"[A-Za-z0-9_-]{1,64}", re.ASCII)
_OPTIONS: Final = (RequestOption(name="disable_web_page_preview", value=True),)


@final
class EnvironmentRecoveryTargetResolver:
    """Resolve the current Telegram target only at preview/confirmation time."""

    def __init__(
        self,
        environment: Mapping[str, str],
        config: RecoveryRuntimeConfig,
    ) -> None:
        self._environment = environment
        self._config = config

    def resolve(self) -> RecoveryTargetCapture:
        try:
            bot_token = self._environment[self._config.bot_token_source]
            chat_id = self._environment[self._config.chat_id_source]
            thread = self._resolve_thread()
        except KeyError as exc:
            raise RecoveryTargetCaptureError("target_source_unavailable") from exc
        if _BOT_PATTERN.fullmatch(bot_token) is None:
            raise RecoveryTargetCaptureError("bot_token_source_invalid")
        if _CHAT_PATTERN.fullmatch(chat_id) is None:
            raise RecoveryTargetCaptureError("chat_id_source_invalid")
        return RecoveryTargetCapture(
            bot_token=SecretStr(bot_token),
            chat_id=SecretStr(chat_id),
            message_thread_id=None if thread is None else SecretStr(thread),
            request_method="POST",
            request_options=_OPTIONS,
            timeout=self._config.timeout,
        )

    def _resolve_thread(self) -> str | None:
        source = self._config.thread_id_source
        if source is None:
            return None
        raw = self._environment[source]
        normalized = raw.strip()
        if not normalized:
            return None
        if (
            raw != normalized
            or normalized == "0"
            or _THREAD_PATTERN.fullmatch(normalized) is None
        ):
            raise RecoveryTargetCaptureError("thread_id_source_invalid")
        return normalized


@final
class HttpxRecoveryTransportFactory:
    """Create isolated one-shot Telegram transports with no retry or redirect."""

    def __init__(self, clock: UtcClock) -> None:
        self._clock = clock

    def create(self) -> OneShotTelegramRecoveryTransport:
        return OneShotTelegramRecoveryTransport(self._send, self._clock)

    @staticmethod
    def _send(request: TelegramHttpRequest) -> TelegramHttpResponse:
        try:
            with httpx.Client(
                follow_redirects=request.follow_redirects,
                timeout=float(request.timeout),
                transport=httpx.HTTPTransport(retries=request.retries),
                trust_env=False,
            ) as client:
                response = client.request(
                    request.method,
                    request.url,
                    content=request.body,
                    headers={"Content-Type": "application/json"},
                )
        except httpx.TimeoutException as exc:
            raise RecoveryHttpFailure(HttpFailureKind.TIMEOUT) from exc
        except httpx.ConnectError as exc:
            raise RecoveryHttpFailure(HttpFailureKind.CONNECTION) from exc
        except httpx.HTTPError as exc:
            raise RecoveryHttpFailure(HttpFailureKind.TRUNCATED) from exc
        return TelegramHttpResponse(response.status_code, response.content)
