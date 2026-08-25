from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from datetime import UTC, datetime

from pydantic import SecretStr

from .config import RuntimeConfig
from .json_types import JsonObject, JsonValue
from .telegram_sender_models import (
    AttemptRecord,
    OriginalPartCertainty,
    OriginalPartEvidence,
    OriginalSendContext,
    PayloadPart,
    TelegramApiResult,
    TelegramSenderError,
    TelegramSendMessage,
)


def send_live_parts(
    *,
    runtime: RuntimeConfig,
    parts: list[PayloadPart],
    send_message: TelegramSendMessage,
    now_utc: Callable[[], datetime],
) -> tuple[list[AttemptRecord], datetime]:
    bot_token = runtime.value("TELEGRAM_BOT_TOKEN")
    chat_id = runtime.value("TELEGRAM_CHAT_ID")
    thread_id = runtime.value("TELEGRAM_MESSAGE_THREAD_ID").strip()
    attempts: list[AttemptRecord] = []
    started_at: datetime | None = None
    stopped = False
    for part in parts:
        if stopped:
            attempts.append(unattempted_record(part["part_index"]))
            continue
        payload: JsonObject = {
            "chat_id": chat_id,
            "text": part["text"],
            "disable_web_page_preview": True,
        }
        if thread_id:
            payload["message_thread_id"] = thread_id
        if started_at is None:
            started_at = now_utc()
        result = send_message(bot_token, chat_id, payload, runtime.llm_timeout_seconds)
        attempts.append(attempt_record(part["part_index"], 1, result))
        stopped = result.status != "sent"
    if started_at is None:
        raise TelegramSenderError("telegram_send_started_without_parts")
    return attempts, started_at


def original_send_context(
    *,
    runtime: RuntimeConfig,
    key: str,
    parts: list[PayloadPart],
    attempts: list[AttemptRecord],
    started_at_utc: datetime | None,
) -> OriginalSendContext | None:
    if started_at_utc is None:
        return None
    thread = runtime.value("TELEGRAM_MESSAGE_THREAD_ID").strip()
    return OriginalSendContext(
        started_at_utc=started_at_utc,
        idempotency_key=key,
        payloads=tuple(part["text"].encode() for part in parts),
        bot_token=SecretStr(runtime.value("TELEGRAM_BOT_TOKEN")),
        chat_id=SecretStr(runtime.value("TELEGRAM_CHAT_ID")),
        message_thread_id=SecretStr(thread) if thread else None,
        outcomes=tuple(_part_evidence(attempt) for attempt in attempts),
    )


def origin_binding_record(context: OriginalSendContext) -> JsonObject:
    payload_digests = tuple(
        hashlib.sha256(payload).hexdigest() for payload in context.payloads
    )
    thread = (
        None
        if context.message_thread_id is None
        else context.message_thread_id.get_secret_value().strip() or None
    )
    target_digest = _canonical_digest(
        {
            "kind": "telegram_original_target.v1",
            "bot_token": context.bot_token.get_secret_value(),
            "chat_id": context.chat_id.get_secret_value(),
            "message_thread_id": thread,
            "request_method": "POST",
            "disable_web_page_preview": True,
            "part_count": len(context.payloads),
            "payload_digests": list(payload_digests),
        }
    )
    payload_digest = _canonical_digest(
        {
            "kind": "telegram_original_payloads.v1",
            "payload_digests": list(payload_digests),
        }
    )
    outcomes: list[JsonValue] = []
    for outcome in context.outcomes:
        outcome_record: JsonObject = {
            "part_index": outcome.part_index,
            "certainty": outcome.certainty.value,
            "telegram_message_id": outcome.telegram_message_id,
            "retry_after_seconds": outcome.retry_after_seconds,
        }
        outcomes.append(outcome_record)
    return {
        "origin_binding_schema_version": "telegram_origin_binding.v1",
        "original_send_started_at_utc": context.started_at_utc.astimezone(
            UTC
        ).isoformat(),
        "origin_target_digest": target_digest,
        "origin_payload_digest": payload_digest,
        "origin_outcome_digest": _canonical_digest(
            {"kind": "telegram_original_outcomes.v1", "outcomes": outcomes}
        ),
    }


def status_from_attempts(attempts: list[AttemptRecord]) -> str:
    if not attempts:
        return "failed"
    sent_count = sum(attempt["status"] == "sent" for attempt in attempts)
    if sent_count == len(attempts):
        return "sent"
    return "partial_sent" if sent_count else "failed"


def errors_from_attempts(attempts: list[AttemptRecord]) -> list[JsonObject]:
    errors: list[JsonObject] = []
    for attempt in attempts:
        if attempt["status"] in {"sent", "skipped"}:
            continue
        errors.append(
            {
                "category": attempt["error_category"] or "telegram_api_error",
                "message": f"Telegram part {attempt['part_index']} failed.",
            }
        )
    return errors


def unattempted_record(part_index: int) -> AttemptRecord:
    return AttemptRecord(
        part_index=part_index,
        attempt_index=1,
        status="skipped",
        telegram_message_id=None,
        error_category="proven_unattempted",
        retry_after_seconds=None,
    )


def attempt_record(
    part_index: int,
    attempt_index: int,
    result: TelegramApiResult,
) -> AttemptRecord:
    return AttemptRecord(
        part_index=part_index,
        attempt_index=attempt_index,
        status="sent" if result.status == "sent" else "failed",
        telegram_message_id=result.message_id,
        error_category=result.error_category,
        retry_after_seconds=result.retry_after_seconds,
    )


def notes(*, mode: str, decision: str, status: str) -> list[str]:
    values = ["payload text is copied from final_briefing.parts without rewriting."]
    if mode in {"preview", "dry_run"}:
        values.append(f"{mode} mode does not call Telegram API.")
    if decision != "ready_to_send":
        values.append(f"dispatch_decision={decision}; no live message was sent.")
    if status in {"sent", "partial_sent"}:
        values.append("Telegram API call was performed in live mode.")
    return values


def _part_evidence(attempt: AttemptRecord) -> OriginalPartEvidence:
    if attempt["status"] == "sent":
        message_id = _positive_message_id(attempt["telegram_message_id"])
        certainty = (
            OriginalPartCertainty.SENT
            if message_id is not None
            else OriginalPartCertainty.UNKNOWN
        )
        return OriginalPartEvidence(attempt["part_index"], certainty, message_id)
    if attempt["status"] == "skipped":
        return OriginalPartEvidence(
            attempt["part_index"],
            OriginalPartCertainty.PROVEN_UNATTEMPTED,
        )
    if attempt["error_category"] == "telegram_rate_limited" and _valid_retry_after(
        attempt["retry_after_seconds"]
    ):
        return OriginalPartEvidence(
            attempt["part_index"],
            OriginalPartCertainty.RETRYABLE_DEFINITE_FAILURE,
            retry_after_seconds=attempt["retry_after_seconds"],
        )
    if attempt["error_category"] == "telegram_definite_rejection":
        return OriginalPartEvidence(
            attempt["part_index"],
            OriginalPartCertainty.TERMINAL_DEFINITE_FAILURE,
        )
    return OriginalPartEvidence(attempt["part_index"], OriginalPartCertainty.UNKNOWN)


def _positive_message_id(value: str | None) -> int | None:
    if value is None or not value.isdecimal():
        return None
    parsed = int(value)
    return parsed if parsed > 0 else None


def _valid_retry_after(value: int | None) -> bool:
    return value is not None and not isinstance(value, bool) and 1 <= value <= 86_400


def _canonical_digest(value: JsonObject) -> str:
    payload = json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode()
    return hashlib.sha256(payload).hexdigest()
