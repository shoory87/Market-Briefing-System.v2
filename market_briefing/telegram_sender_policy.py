from __future__ import annotations

from pathlib import Path

from .config import RuntimeConfig
from .json_types import JsonObject
from .telegram_sender_artifacts import (
    dict_value,
    int_value,
    is_duplicate_send,
    time_from_as_of,
)
from .telegram_sender_blocking_policy import (
    blocking_errors,
    nonempty_list,
    structured_max_parts,
)
from .telegram_sender_models import AFTER_HOURS_BRIEFING, BRIEFING_TIMES


def dispatch_readiness(
    *,
    mode: str,
    confirm_live_send: bool,
    runtime: RuntimeConfig,
    run_dir: Path,
    idempotency_key: str,
    final_briefing: JsonObject,
    structured_briefing: JsonObject,
    quality_review: JsonObject,
    analyst_review: JsonObject,
    parts: list[str],
    idempotency_store_error: dict[str, str] | None = None,
) -> tuple[str, str, list[JsonObject]]:
    if mode == "preview":
        return "skipped_preview", "skipped", []
    errors = blocking_errors(
        final_briefing=final_briefing,
        structured_briefing=structured_briefing,
        quality_review=quality_review,
        analyst_review=analyst_review,
        parts=parts,
    )
    if is_after_hours(final_briefing, quality_review):
        after_hours = after_hours_errors(
            structured_briefing=structured_briefing,
            quality_review=quality_review,
        )
        if after_hours:
            return "do_not_send", "skipped", after_hours
        if quality_review.get("delivery_decision") == "do_not_send":
            return "do_not_send", "skipped", []
    if errors:
        category = errors[0]["category"]
        decision = (
            "repair_required"
            if category == "quality_not_ready"
            else "blocked_by_safety"
        )
        if category in {"invalid_payload", "duplicate_send"}:
            decision = "blocked_by_policy"
        return decision, "blocked", errors
    if is_duplicate_send(run_dir, idempotency_key):
        return (
            "blocked_by_policy",
            "blocked",
            [
                {
                    "category": "duplicate_send",
                    "message": "Existing manifest has the same idempotency_key with sent or partial_sent status.",
                }
            ],
        )
    if mode == "live":
        if not confirm_live_send:
            return (
                "blocked_by_policy",
                "blocked",
                [
                    {
                        "category": "operator_cancelled",
                        "message": "live mode requires explicit --confirm-live-send.",
                    }
                ],
            )
        if (
            not runtime.value("TELEGRAM_BOT_TOKEN").strip()
            or not runtime.value("TELEGRAM_CHAT_ID").strip()
        ):
            return (
                "blocked_by_policy",
                "blocked",
                [
                    {
                        "category": "missing_secret",
                        "message": "live mode requires Telegram credentials.",
                    }
                ],
            )
        if idempotency_store_error:
            store_error: JsonObject = {
                "category": idempotency_store_error["category"],
                "message": idempotency_store_error["message"],
            }
            return "blocked_by_policy", "blocked", [store_error]
    return "ready_to_send", "ready", []


def after_hours_errors(
    *, structured_briefing: JsonObject, quality_review: JsonObject
) -> list[JsonObject]:
    if not after_hours_trigger_present(structured_briefing):
        return [
            {
                "category": "quality_not_ready",
                "message": "after_hours trigger is not present.",
            }
        ]
    quality_score = int_value(quality_review.get("quality_score"))
    if quality_score is not None and quality_score < 85:
        return [
            {
                "category": "quality_not_ready",
                "message": "after_hours quality_score is below 85.",
            }
        ]
    professional = dict_value(quality_review.get("professional_quality"))
    score = int_value(professional.get("score"))
    if score is not None and score < 88:
        return [
            {
                "category": "quality_not_ready",
                "message": "after_hours professional score is below 88.",
            }
        ]
    if nonempty_list(professional.get("issue_codes")):
        return [
            {
                "category": "quality_not_ready",
                "message": "after_hours issue_codes is not empty.",
            }
        ]
    return []


def delivery_policy(
    *,
    briefing_type: str,
    as_of_kst: str,
    final_briefing: JsonObject,
    structured_briefing: JsonObject,
    quality_review: JsonObject,
    analyst_review: JsonObject,
) -> JsonObject:
    send_time, cutoff_time = BRIEFING_TIMES.get(briefing_type, ("", ""))
    schedule_type = (
        "non_regular" if briefing_type == AFTER_HOURS_BRIEFING else "regular"
    )
    return {
        "schedule_type": schedule_type,
        "delivery_mode": "conditional_send"
        if schedule_type == "non_regular"
        else "fixed_send",
        "send_time_kst": send_time,
        "data_cutoff_kst": cutoff_time or time_from_as_of(as_of_kst),
        "quality_gate_decision": str(quality_review.get("delivery_decision", "")),
        "quality_score": int_value(quality_review.get("quality_score")) or 0,
        "professional_quality_score": int_value(
            analyst_review.get("professional_quality_score")
        )
        or 0,
        "trigger_required": briefing_type == AFTER_HOURS_BRIEFING,
        "trigger_present": True
        if briefing_type != AFTER_HOURS_BRIEFING
        else after_hours_trigger_present(structured_briefing),
        "max_parts": structured_max_parts(structured_briefing)
        or int_value(final_briefing.get("max_parts"))
        or 1,
    }


def is_after_hours(final: JsonObject, quality: JsonObject) -> bool:
    return (
        final.get("briefing_type") == AFTER_HOURS_BRIEFING
        or quality.get("briefing_type") == AFTER_HOURS_BRIEFING
    )


def after_hours_trigger_present(structured: JsonObject) -> bool:
    trigger = dict_value(structured.get("analyst_take")).get("after_hours_trigger")
    if isinstance(trigger, bool):
        return trigger
    if isinstance(trigger, str):
        return bool(trigger.strip())
    return nonempty_list(structured.get("conditional_triggers"))
