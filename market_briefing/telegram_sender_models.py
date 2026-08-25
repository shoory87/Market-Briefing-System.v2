from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum, unique
from pathlib import Path
from typing import Final, TypedDict

from pydantic import SecretStr

from .durable_idempotency import DurableIdempotencyStore
from .durable_idempotency_receipt import IdempotencyWriteReceipt
from .errors import MarketBriefingError
from .json_types import JsonObject

TELEGRAM_SEND_MANIFEST_SCHEMA_VERSION: Final = "telegram_send_manifest.v1"
SEND_MODES: Final = frozenset(("preview", "dry_run", "live"))
TERMINAL_SENT_STATUSES: Final = frozenset(("sent", "partial_sent"))
REGULAR_BRIEFING_TYPES: Final = frozenset(
    (
        "morning_briefing",
        "morning_intraday_briefing",
        "afternoon_briefing",
        "afternoon_intraday_briefing",
        "closing_briefing",
        "weekend_news_briefing",
        "weekly_strategy_report",
        "monthly_strategy_report",
    )
)
AFTER_HOURS_BRIEFING: Final = "after_hours_briefing"
BRIEFING_TIMES: Final = {
    "morning_briefing": ("08:00", "07:50"),
    "morning_intraday_briefing": ("10:40", "10:30"),
    "afternoon_briefing": ("12:30", "12:20"),
    "afternoon_intraday_briefing": ("14:20", "14:10"),
    "closing_briefing": ("16:20", "16:10"),
    "weekend_news_briefing": ("07:40", "07:30"),
    "weekly_strategy_report": ("20:00", "19:50"),
    "monthly_strategy_report": ("20:00", "19:50"),
    "after_hours_briefing": ("20:30", "20:20"),
}


class PayloadPart(TypedDict):
    part_index: int
    source_final_part_index: int
    text: str
    char_count: int


class AttemptRecord(TypedDict):
    part_index: int
    attempt_index: int
    status: str
    telegram_message_id: str | None
    error_category: str | None
    retry_after_seconds: int | None


class TelegramSenderError(MarketBriefingError):
    """Raised when Telegram delivery cannot prepare a manifest."""


@unique
class OriginalPartCertainty(StrEnum):
    SENT = "SENT"
    RETRYABLE_DEFINITE_FAILURE = "RETRYABLE_DEFINITE_FAILURE"
    TERMINAL_DEFINITE_FAILURE = "TERMINAL_DEFINITE_FAILURE"
    UNKNOWN = "UNKNOWN"
    PROVEN_UNATTEMPTED = "PROVEN_UNATTEMPTED"


@dataclass(frozen=True, slots=True)
class OriginalPartEvidence:
    part_index: int
    certainty: OriginalPartCertainty
    telegram_message_id: int | None = None
    retry_after_seconds: int | None = None


@dataclass(frozen=True, slots=True)
class OriginalSendContext:
    started_at_utc: datetime
    idempotency_key: str
    payloads: tuple[bytes, ...]
    bot_token: SecretStr
    chat_id: SecretStr
    message_thread_id: SecretStr | None
    outcomes: tuple[OriginalPartEvidence, ...]


@dataclass(frozen=True, slots=True)
class TelegramSendResult:
    manifest: JsonObject
    manifest_path: Path
    original_send_started_at_utc: datetime | None = None
    origin_context: OriginalSendContext | None = None
    idempotency_store: DurableIdempotencyStore | None = None
    idempotency_write: IdempotencyWriteReceipt | None = None


@dataclass(frozen=True, slots=True)
class TelegramApiResult:
    status: str
    message_id: str | None = None
    error_category: str | None = None
    error_message: str | None = None
    retry_after_seconds: int | None = None
    certainty: OriginalPartCertainty | None = None


TelegramSendMessage = Callable[[str, str, JsonObject, int], TelegramApiResult]
