import json
from typing import ClassVar
import urllib.error
import urllib.parse
import urllib.request

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .http_urlopen import open_http_response
from .json_types import JsonObject
from .telegram_sender_models import OriginalPartCertainty, TelegramApiResult


class _TelegramResult(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        extra="allow", frozen=True, strict=True
    )

    message_id: int = Field(gt=0)


class _TelegramSuccess(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        extra="allow", frozen=True, strict=True
    )

    ok: bool
    result: _TelegramResult


def telegram_send_message(
    bot_token: str,
    chat_id: str,
    payload: JsonObject,
    timeout_seconds: int,
) -> TelegramApiResult:
    del chat_id
    url = (
        "https://api.telegram.org/bot"
        + urllib.parse.quote(bot_token, safe="")
        + "/sendMessage"
    )
    request = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with open_http_response(request, timeout=timeout_seconds) as response:
            body = response.read()
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        status_code = exc.code
        exc.close()
        category, retry_after = telegram_error_category(status_code, body)
        certainty = (
            OriginalPartCertainty.RETRYABLE_DEFINITE_FAILURE
            if category == "telegram_rate_limited"
            else OriginalPartCertainty.TERMINAL_DEFINITE_FAILURE
            if category == "telegram_definite_rejection"
            else OriginalPartCertainty.UNKNOWN
        )
        return TelegramApiResult(
            status="failed",
            error_category=category,
            error_message=f"Telegram HTTP {status_code}",
            retry_after_seconds=retry_after,
            certainty=certainty,
        )
    except (urllib.error.URLError, TimeoutError, OSError):
        return TelegramApiResult(
            status="failed",
            error_category="network_error",
            error_message="Telegram transport failed.",
            certainty=OriginalPartCertainty.UNKNOWN,
        )
    try:
        envelope = _TelegramSuccess.model_validate_json(body)
    except ValidationError:
        return TelegramApiResult(
            status="failed",
            error_category="telegram_api_error",
            error_message="Telegram response was invalid.",
            certainty=OriginalPartCertainty.UNKNOWN,
        )
    if envelope.ok is not True:
        return TelegramApiResult(
            status="failed",
            error_category="telegram_api_error",
            error_message="Telegram response was contradictory.",
            certainty=OriginalPartCertainty.UNKNOWN,
        )
    return TelegramApiResult(
        status="sent",
        message_id=str(envelope.result.message_id),
        certainty=OriginalPartCertainty.SENT,
    )


class _TelegramErrorParameters(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        extra="allow", frozen=True, strict=True
    )

    retry_after: int | None = Field(default=None, gt=0)


class _TelegramError(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        extra="allow", frozen=True, strict=True
    )

    ok: bool
    parameters: _TelegramErrorParameters | None = None


def telegram_error_category(status_code: int, body: str) -> tuple[str, int | None]:
    try:
        envelope = _TelegramError.model_validate_json(body)
    except ValidationError:
        return "telegram_api_error", None
    if envelope.ok is not False:
        return "telegram_api_error", None
    retry_after = (
        None if envelope.parameters is None else envelope.parameters.retry_after
    )
    if status_code == 429 and retry_after is not None and 1 <= retry_after <= 86_400:
        return "telegram_rate_limited", retry_after
    if 400 <= status_code < 500:
        return "telegram_definite_rejection", retry_after
    return "telegram_api_error", retry_after
