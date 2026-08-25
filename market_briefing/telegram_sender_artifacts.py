from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Final

from pydantic import TypeAdapter, ValidationError

from .config import RuntimeConfig
from .json_types import JsonObject, JsonValue, json_int, json_list, json_object
from .telegram_sender_models import (
    TELEGRAM_SEND_MANIFEST_SCHEMA_VERSION,
    TERMINAL_SENT_STATUSES,
    AttemptRecord,
    PayloadPart,
    TelegramSenderError,
)
from .time_utils import now_kst

_JSON_OBJECT: Final[TypeAdapter[JsonObject]] = TypeAdapter(JsonObject)


def load_artifact(run_dir: Path, name: str) -> JsonObject:
    path = run_dir / name
    if not path.exists():
        raise TelegramSenderError(f"Missing required Telegram input artifact: {path}")
    try:
        return _JSON_OBJECT.validate_json(path.read_bytes())
    except ValidationError as exc:
        raise TelegramSenderError(f"Invalid Telegram input artifact: {path}") from exc


def final_parts(final_briefing: JsonObject) -> list[str]:
    return [
        item for item in json_list(final_briefing.get("parts")) if isinstance(item, str)
    ]


def payload_parts(parts: list[str]) -> list[PayloadPart]:
    return [
        PayloadPart(
            part_index=index,
            source_final_part_index=index,
            text=part.strip(),
            char_count=len(part.strip()),
        )
        for index, part in enumerate(parts, start=1)
    ]


def payload_part_values(parts: list[PayloadPart]) -> list[JsonValue]:
    values: list[JsonValue] = []
    for part in parts:
        values.append(
            {
                "part_index": part["part_index"],
                "source_final_part_index": part["source_final_part_index"],
                "text": part["text"],
                "char_count": part["char_count"],
            }
        )
    return values


def attempt_values(attempts: list[AttemptRecord]) -> list[JsonValue]:
    values: list[JsonValue] = []
    for attempt in attempts:
        values.append(
            {
                "part_index": attempt["part_index"],
                "attempt_index": attempt["attempt_index"],
                "status": attempt["status"],
                "telegram_message_id": attempt["telegram_message_id"],
                "error_category": attempt["error_category"],
                "retry_after_seconds": attempt["retry_after_seconds"],
            }
        )
    return values


def object_values(values: list[JsonObject]) -> list[JsonValue]:
    return [value for value in values]


def string_values(values: list[str]) -> list[JsonValue]:
    return [value for value in values]


def idempotency_key(
    *,
    briefing_type: str,
    as_of_kst: str,
    parts: list[str],
    chat_id: str,
) -> str:
    final_hash = hashlib.sha256("\n---\n".join(parts).encode()).hexdigest()[:16]
    chat_hash = (
        hashlib.sha256(chat_id.encode()).hexdigest()[:12] if chat_id else "chat_missing"
    )
    return ":".join(
        (
            briefing_type or "unknown",
            as_of_kst or "unknown_as_of",
            final_hash,
            chat_hash,
        )
    )


def requires_durable_idempotency(runtime: RuntimeConfig) -> bool:
    return runtime.app_env == "cloud" or truthy(
        runtime.value("REQUIRE_DURABLE_TELEGRAM_IDEMPOTENCY")
    )


def matching_terminal_manifest(manifest_path: Path, key: str) -> JsonObject | None:
    if not manifest_path.exists():
        return None
    try:
        existing = _JSON_OBJECT.validate_json(manifest_path.read_bytes())
    except (OSError, ValidationError):
        return None
    if (
        existing.get("schema_version") == TELEGRAM_SEND_MANIFEST_SCHEMA_VERSION
        and existing.get("idempotency_key") == key
        and existing.get("dispatch_status") in TERMINAL_SENT_STATUSES
    ):
        return existing
    return None


def is_duplicate_send(run_dir: Path, key: str) -> bool:
    return (
        matching_terminal_manifest(run_dir / "telegram_send_manifest.json", key)
        is not None
    )


def now_kst_text(runtime: RuntimeConfig) -> str:
    return now_kst(runtime.timezone).strftime("%Y-%m-%d %H:%M")


def dict_value(value: JsonValue) -> JsonObject:
    return json_object(value)


def int_value(value: JsonValue) -> int | None:
    return json_int(value)


def time_from_as_of(as_of_kst: str) -> str:
    return as_of_kst.rsplit(" ", 1)[-1] if " " in as_of_kst else ""


def truthy(value: str) -> bool:
    return value.strip().lower() in {"1", "true", "yes", "y", "on"}
