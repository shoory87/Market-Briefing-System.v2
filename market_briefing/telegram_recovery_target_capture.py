from __future__ import annotations

from typing_extensions import override
import hashlib
import json
from dataclasses import dataclass, field
from typing import ClassVar, Final, Protocol

from pydantic import BaseModel, ConfigDict, Field, SecretStr

from .json_types import JsonObject, JsonValue
from .telegram_recovery_identities import PayloadDigest, TargetFingerprint
from .telegram_recovery_identity_inputs import RequestOption
from .telegram_recovery_transport import Seconds, TelegramSendCommand


_MODEL_CONFIG: Final = ConfigDict(
    extra="forbid",
    frozen=True,
    hide_input_in_errors=True,
)
_SUPPORTED_OPTIONS: Final = (
    RequestOption(name="disable_web_page_preview", value=True),
)


class RecoveryTargetCapture(BaseModel):
    model_config: ClassVar[ConfigDict] = _MODEL_CONFIG

    bot_token: SecretStr = Field(repr=False, min_length=1)
    chat_id: SecretStr = Field(repr=False, min_length=1)
    message_thread_id: SecretStr | None = Field(default=None, repr=False)
    request_method: str = Field(min_length=1, max_length=16)
    request_options: tuple[RequestOption, ...]
    timeout: Seconds = Field(strict=True, gt=0)


class RecoveryTargetResolver(Protocol):
    def resolve(self) -> RecoveryTargetCapture: ...


@dataclass(frozen=True, slots=True)
class RecoveryPayload:
    digest: PayloadDigest
    _text: str = field(repr=False)

    def telegram_text(self) -> str:
        return self._text


@dataclass(frozen=True, slots=True)
class RecoveryTargetCaptureError(ValueError):
    code: str

    @override
    def __str__(self) -> str:
        return self.code


def capture_recovery_target(
    resolver: RecoveryTargetResolver,
) -> RecoveryTargetCapture:
    captured = resolver.resolve()
    thread = _normalized_thread(captured.message_thread_id)
    return RecoveryTargetCapture(
        bot_token=captured.bot_token,
        chat_id=captured.chat_id,
        message_thread_id=None if thread is None else SecretStr(thread),
        request_method=captured.request_method,
        request_options=captured.request_options,
        timeout=captured.timeout,
    )


def captured_target_fingerprint(
    target: RecoveryTargetCapture,
    payload_digests: tuple[PayloadDigest, ...],
) -> TargetFingerprint:
    if not payload_digests:
        raise RecoveryTargetCaptureError("payload_digests_missing")
    options: list[JsonValue] = [
        {"name": option.name, "value": option.value}
        for option in sorted(target.request_options, key=lambda item: item.name)
    ]
    value: JsonObject = {
        "kind": "telegram_wire_target.v1",
        "bot_token": target.bot_token.get_secret_value(),
        "chat_id": target.chat_id.get_secret_value(),
        "message_thread_id": _normalized_thread(target.message_thread_id),
        "request_method": target.request_method,
        "request_options": options,
        "part_count": len(payload_digests),
        "payload_digests": list(payload_digests),
    }
    encoded = json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode()
    return TargetFingerprint(hashlib.sha256(encoded).hexdigest())


def telegram_send_command(
    target: RecoveryTargetCapture,
    payload: RecoveryPayload,
) -> TelegramSendCommand:
    if target.request_method != "POST" or target.request_options != _SUPPORTED_OPTIONS:
        raise RecoveryTargetCaptureError("unsupported_wire_options")
    return TelegramSendCommand(
        bot_token=target.bot_token.get_secret_value(),
        chat_id=target.chat_id.get_secret_value(),
        text=payload.telegram_text(),
        timeout=target.timeout,
        message_thread_id=_normalized_thread(target.message_thread_id),
    )


def _normalized_thread(value: SecretStr | None) -> str | None:
    if value is None:
        return None
    normalized = value.get_secret_value().strip()
    return normalized or None
