from __future__ import annotations

from typing import Any

from market_briefing.errors import MarketBriefingError
from market_briefing.quality_gate import (
    BUY_SELL_PATTERNS,
    PRICE_TARGET_PATTERNS,
    RAW_DATA_GAP_LABELS,
    RAW_NEEDS_CONFIRMATION_LABELS,
)


class TelegramRenderError(MarketBriefingError):
    """Raised when Telegram preview rendering is unsafe."""


def render_telegram_preview(structured_briefing: dict[str, Any]) -> str:
    telegram = structured_briefing.get("telegram", {})
    if not isinstance(telegram, dict):
        raise TelegramRenderError("structured_briefing.telegram must be an object")

    max_parts = telegram.get("max_parts")
    parts = telegram.get("parts")
    if not isinstance(max_parts, int):
        raise TelegramRenderError("telegram.max_parts must be an integer")
    if not isinstance(parts, list) or not all(isinstance(part, str) for part in parts):
        raise TelegramRenderError("telegram.parts must be an array of strings")
    if len(parts) > max_parts:
        raise TelegramRenderError("telegram.parts exceeds telegram.max_parts")

    rendered = "\n\n---\n\n".join(part.strip() for part in parts).strip() + "\n"
    _assert_safe_subscriber_text(rendered)
    return rendered


def render_final_telegram_preview(final_briefing: dict[str, Any]) -> str:
    max_parts = final_briefing.get("max_parts")
    parts = final_briefing.get("parts")
    if not isinstance(max_parts, int):
        raise TelegramRenderError("final_briefing.max_parts must be an integer")
    if not isinstance(parts, list) or not all(isinstance(part, str) for part in parts):
        raise TelegramRenderError("final_briefing.parts must be an array of strings")
    if len(parts) > max_parts:
        raise TelegramRenderError("final_briefing.parts exceeds final_briefing.max_parts")

    rendered = "\n\n---\n\n".join(part.strip() for part in parts).strip() + "\n"
    _assert_safe_subscriber_text(rendered)
    return rendered


def _assert_safe_subscriber_text(text: str) -> None:
    forbidden_groups = (
        RAW_NEEDS_CONFIRMATION_LABELS,
        RAW_DATA_GAP_LABELS,
        BUY_SELL_PATTERNS,
        PRICE_TARGET_PATTERNS,
    )
    for group in forbidden_groups:
        for phrase in group:
            if phrase in text:
                raise TelegramRenderError(f"Forbidden subscriber-facing phrase: {phrase}")
