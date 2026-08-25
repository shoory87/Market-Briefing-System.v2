from __future__ import annotations

import json
import socket
import ssl
from collections.abc import Callable
from concurrent.futures import CancelledError
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum
from typing import ClassVar, Final, Literal, NewType

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from pydantic_core import PydanticCustomError
from typing_extensions import override

from .telegram_recovery_identities import TelegramMessageId

Seconds = NewType("Seconds", int)
_MAX_RETRY_AFTER_SECONDS: Final = 86_400
_STRICT_MODEL: Final = ConfigDict(extra="forbid", frozen=True, strict=True)
_EXTENSIBLE_MODEL: Final = ConfigDict(extra="allow", frozen=True, strict=True)


class SendCertainty(StrEnum):
    SENT = "SENT"
    DEFINITELY_NOT_SENT = "DEFINITELY_NOT_SENT"
    UNKNOWN = "UNKNOWN"


class HttpFailureKind(StrEnum):
    TIMEOUT = "timeout"
    CANCELLED = "cancelled"
    CONNECTION = "connection"
    TLS = "tls"
    DNS = "dns"
    TRUNCATED = "truncated"


@dataclass(frozen=True, slots=True)
class TelegramSendCommand:
    bot_token: str = field(repr=False)
    chat_id: str = field(repr=False)
    text: str = field(repr=False)
    timeout: Seconds
    message_thread_id: str | None = field(default=None, repr=False)


@dataclass(frozen=True, slots=True)
class TelegramHttpRequest:
    method: Literal["POST"]
    url: str = field(repr=False)
    body: bytes = field(repr=False)
    timeout: Seconds
    follow_redirects: Literal[False]
    retries: Literal[0]


@dataclass(frozen=True, slots=True)
class TelegramHttpResponse:
    status_code: int
    body: bytes


@dataclass(frozen=True, slots=True)
class TelegramRecoveryTransportResult:
    certainty: SendCertainty
    retryable: bool
    telegram_message_id: TelegramMessageId | None
    not_before: datetime | None
    classification_code: str


@dataclass(frozen=True, slots=True)
class RecoveryHttpFailure(Exception):
    kind: HttpFailureKind

    @override
    def __str__(self) -> str:
        return f"telegram_http_{self.kind.value}"


@dataclass(frozen=True, slots=True)
class RecoveryTransportConsumedError(RuntimeError):
    @override
    def __str__(self) -> str:
        return "telegram_recovery_transport_already_consumed"


class _SuccessResult(BaseModel):
    model_config: ClassVar[ConfigDict] = _EXTENSIBLE_MODEL

    message_id: int = Field(strict=True, gt=0)


class _SuccessEnvelope(BaseModel):
    model_config: ClassVar[ConfigDict] = _STRICT_MODEL

    ok: bool
    result: _SuccessResult

    @field_validator("ok")
    @classmethod
    def _require_true(cls, value: bool) -> bool:
        if value:
            return value
        raise PydanticCustomError("literal_error", "Input should be true")


class _ErrorParameters(BaseModel):
    model_config: ClassVar[ConfigDict] = _EXTENSIBLE_MODEL


class _RetryParameters(BaseModel):
    model_config: ClassVar[ConfigDict] = _EXTENSIBLE_MODEL

    retry_after: int = Field(strict=True, ge=1, le=_MAX_RETRY_AFTER_SECONDS)


class _ErrorEnvelope(BaseModel):
    model_config: ClassVar[ConfigDict] = _STRICT_MODEL

    ok: bool
    error_code: int = Field(strict=True, ge=400, le=499)
    description: str = Field(min_length=1)
    parameters: _ErrorParameters | None = None

    @field_validator("ok")
    @classmethod
    def _require_false(cls, value: bool) -> bool:
        if not value:
            return value
        raise PydanticCustomError("literal_error", "Input should be false")


RecoveryHttpSend = Callable[[TelegramHttpRequest], TelegramHttpResponse]
UtcClock = Callable[[], datetime]


class OneShotTelegramRecoveryTransport:
    """Own exactly one authorized Telegram request invocation."""

    __slots__: ClassVar[tuple[str, ...]] = ("_clock", "_http_send", "_used")

    def __init__(self, http_send: RecoveryHttpSend, clock: UtcClock) -> None:
        self._http_send: RecoveryHttpSend = http_send
        self._clock: UtcClock = clock
        self._used: bool = False

    def send(self, command: TelegramSendCommand) -> TelegramRecoveryTransportResult:
        if self._used:
            raise RecoveryTransportConsumedError
        self._used = True
        payload = {
            "chat_id": command.chat_id,
            "text": command.text,
            "disable_web_page_preview": True,
        }
        if command.message_thread_id is not None:
            payload["message_thread_id"] = command.message_thread_id
        request = TelegramHttpRequest(
            method="POST",
            url=f"https://api.telegram.org/bot{command.bot_token}/sendMessage",
            body=json.dumps(
                payload, ensure_ascii=False, separators=(",", ":")
            ).encode(),
            timeout=command.timeout,
            follow_redirects=False,
            retries=0,
        )
        try:
            response = self._http_send(request)
        except (
            RecoveryHttpFailure,
            CancelledError,
            TimeoutError,
            ConnectionError,
            ssl.SSLError,
            socket.gaierror,
        ):
            return _unknown("transport_failure")
        return self._classify(response)

    def _classify(
        self, response: TelegramHttpResponse
    ) -> TelegramRecoveryTransportResult:
        if 200 <= response.status_code <= 299:
            try:
                envelope = _SuccessEnvelope.model_validate_json(response.body)
            except ValidationError:
                return _unknown("invalid_success_response")
            return TelegramRecoveryTransportResult(
                certainty=SendCertainty.SENT,
                retryable=False,
                telegram_message_id=TelegramMessageId(envelope.result.message_id),
                not_before=None,
                classification_code="sent",
            )
        if not 400 <= response.status_code <= 499:
            return _unknown("ambiguous_http_status")
        try:
            error = _ErrorEnvelope.model_validate_json(response.body)
        except ValidationError:
            return _unknown("invalid_error_response")
        if error.error_code != response.status_code:
            return _unknown("http_envelope_status_mismatch")
        if response.status_code != 429:
            return _definite_terminal("telegram_4xx")
        if error.parameters is None:
            return _definite_terminal("telegram_429_invalid_retry_after")
        try:
            retry = _RetryParameters.model_validate(error.parameters.model_dump())
        except ValidationError:
            return _definite_terminal("telegram_429_invalid_retry_after")
        return TelegramRecoveryTransportResult(
            certainty=SendCertainty.DEFINITELY_NOT_SENT,
            retryable=True,
            telegram_message_id=None,
            not_before=self._clock() + timedelta(seconds=retry.retry_after),
            classification_code="telegram_429_retryable",
        )


def _unknown(code: str) -> TelegramRecoveryTransportResult:
    return TelegramRecoveryTransportResult(
        certainty=SendCertainty.UNKNOWN,
        retryable=False,
        telegram_message_id=None,
        not_before=None,
        classification_code=code,
    )


def _definite_terminal(code: str) -> TelegramRecoveryTransportResult:
    return TelegramRecoveryTransportResult(
        certainty=SendCertainty.DEFINITELY_NOT_SENT,
        retryable=False,
        telegram_message_id=None,
        not_before=None,
        classification_code=code,
    )
