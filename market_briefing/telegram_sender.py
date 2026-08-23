from __future__ import annotations

import hashlib
import json
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from .config import RuntimeConfig
from .durable_idempotency import (
    DurableIdempotencyStore,
    build_idempotency_record,
    resolve_durable_idempotency_store,
)
from .errors import MarketBriefingError
from .jsonio import load_json_file, write_json_file
from .renderer.telegram import TelegramRenderError, render_final_telegram_preview
from .time_utils import now_kst


TELEGRAM_SEND_MANIFEST_SCHEMA_VERSION = "telegram_send_manifest.v1"
SEND_MODES = {"preview", "dry_run", "live"}
TERMINAL_SENT_STATUSES = {"sent", "partial_sent"}
REGULAR_BRIEFING_TYPES = {
    "morning_briefing",
    "morning_intraday_briefing",
    "afternoon_briefing",
    "afternoon_intraday_briefing",
    "closing_briefing",
    "weekend_news_briefing",
    "weekly_strategy_report",
    "monthly_strategy_report",
}
AFTER_HOURS_BRIEFING = "after_hours_briefing"
BRIEFING_TIMES = {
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


class TelegramSenderError(MarketBriefingError):
    """Raised when Telegram delivery cannot prepare a manifest."""


@dataclass(frozen=True)
class TelegramSendResult:
    manifest: dict[str, Any]
    manifest_path: Path


@dataclass(frozen=True)
class TelegramApiResult:
    status: str
    message_id: str | None = None
    error_category: str | None = None
    error_message: str | None = None
    retry_after_seconds: int | None = None


TelegramSendMessage = Callable[[str, str, dict[str, Any], int], TelegramApiResult]


def send_telegram_from_run_dir(
    *,
    run_dir: Path,
    runtime: RuntimeConfig,
    mode: str = "dry_run",
    confirm_live_send: bool = False,
    send_message: TelegramSendMessage | None = None,
    idempotency_store: DurableIdempotencyStore | None = None,
) -> TelegramSendResult:
    if mode not in SEND_MODES:
        raise TelegramSenderError(f"Unsupported Telegram send mode: {mode}")

    final_briefing = _load_artifact(run_dir, "final_briefing.json")
    structured_briefing = _load_artifact(run_dir, "structured_briefing.json")
    quality_review = _load_artifact(run_dir, "quality_review.json")
    analyst_review = _load_artifact(run_dir, "analyst_review.json")

    briefing_type = str(final_briefing.get("briefing_type") or quality_review.get("briefing_type") or "")
    as_of_kst = str(final_briefing.get("as_of_kst", ""))
    parts = _final_parts(final_briefing)
    payload_parts = _payload_parts(parts)
    idempotency_key = _idempotency_key(
        briefing_type=briefing_type,
        as_of_kst=as_of_kst,
        parts=parts,
        chat_id=runtime.value("TELEGRAM_CHAT_ID"),
    )
    delivery_policy = _delivery_policy(
        briefing_type=briefing_type,
        as_of_kst=as_of_kst,
        final_briefing=final_briefing,
        structured_briefing=structured_briefing,
        quality_review=quality_review,
        analyst_review=analyst_review,
    )
    require_durable_idempotency = _requires_durable_idempotency(runtime)
    resolved_store = idempotency_store
    idempotency_store_error: dict[str, str] | None = None
    if mode == "live" and resolved_store is None:
        resolved_store, idempotency_store_error = resolve_durable_idempotency_store(
            runtime,
            require_durable=require_durable_idempotency,
        )

    decision, status, errors = _dispatch_readiness(
        mode=mode,
        confirm_live_send=confirm_live_send,
        runtime=runtime,
        run_dir=run_dir,
        idempotency_key=idempotency_key,
        final_briefing=final_briefing,
        structured_briefing=structured_briefing,
        quality_review=quality_review,
        analyst_review=analyst_review,
        parts=parts,
        idempotency_store_error=idempotency_store_error,
    )

    attempts: list[dict[str, Any]] = []
    api_call_performed = False
    if mode == "live" and decision == "ready_to_send":
        claim = None
        if resolved_store is not None:
            pending_record = build_idempotency_record(
                key=idempotency_key,
                manifest=None,
                status="pending",
                run_dir=run_dir,
                briefing_type=briefing_type,
                as_of_kst=as_of_kst,
            )
            claim = resolved_store.claim(idempotency_key, pending_record)
            if not claim.claimed:
                decision = "blocked_by_policy"
                status = "blocked"
                errors.append(
                    {
                        "category": claim.error_category or "duplicate_send",
                        "message": claim.error_message or "Durable idempotency claim was rejected.",
                    }
                )
        if decision == "ready_to_send":
            api_call_performed = True
            attempts = _send_live_parts(
                runtime=runtime,
                parts=payload_parts,
                send_message=send_message or telegram_send_message,
            )
            status = _status_from_attempts(attempts)
            errors.extend(_errors_from_attempts(attempts))

    manifest = {
        "schema_version": TELEGRAM_SEND_MANIFEST_SCHEMA_VERSION,
        "created_at_kst": _now_kst(runtime),
        "briefing_type": briefing_type,
        "as_of_kst": as_of_kst,
        "run_dir": str(run_dir),
        "send_mode": mode,
        "dispatch_decision": decision,
        "dispatch_status": status,
        "idempotency_key": idempotency_key,
        "api_call_performed": api_call_performed,
        "live_send_confirmed": mode == "live" and api_call_performed and status == "sent",
        "delivery_policy": delivery_policy,
        "input_artifacts": {
            "final_briefing": "final_briefing.json",
            "structured_briefing": "structured_briefing.json",
            "quality_review": "quality_review.json",
            "analyst_review": "analyst_review.json",
            "telegram_preview": "telegram_preview.txt",
        },
        "payload": {
            "parse_mode": "none",
            "disable_web_page_preview": True,
            "bot_token_env": "TELEGRAM_BOT_TOKEN",
            "chat_id_env": "TELEGRAM_CHAT_ID",
            "message_thread_id_env": "TELEGRAM_MESSAGE_THREAD_ID",
            "parts": payload_parts,
        },
        "attempts": attempts,
        "error_summary": errors,
        "notes": _notes(mode=mode, decision=decision, status=status),
    }

    manifest_path = run_dir / "telegram_send_manifest.json"
    write_json_file(manifest_path, manifest)
    if mode == "live" and resolved_store is not None and api_call_performed:
        resolved_store.update(
            idempotency_key,
            build_idempotency_record(
                key=idempotency_key,
                manifest=manifest,
                status=status,
                run_dir=run_dir,
                briefing_type=briefing_type,
                as_of_kst=as_of_kst,
            ),
        )
    return TelegramSendResult(manifest=manifest, manifest_path=manifest_path)


def telegram_send_message(
    bot_token: str,
    chat_id: str,
    payload: dict[str, Any],
    timeout_seconds: int,
) -> TelegramApiResult:
    url = "https://api.telegram.org/bot" + urllib.parse.quote(bot_token, safe="") + "/sendMessage"
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
            body = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        category, retry_after = _telegram_error_category(exc.code, body)
        return TelegramApiResult(
            status="failed",
            error_category=category,
            error_message=f"Telegram HTTP {exc.code}: {body[:300]}",
            retry_after_seconds=retry_after,
        )
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return TelegramApiResult(
            status="failed",
            error_category="network_error",
            error_message=str(exc),
        )

    try:
        parsed = json.loads(body)
    except json.JSONDecodeError:
        return TelegramApiResult(
            status="failed",
            error_category="telegram_api_error",
            error_message="Telegram response was not valid JSON",
        )
    if not isinstance(parsed, dict) or parsed.get("ok") is not True:
        return TelegramApiResult(
            status="failed",
            error_category="telegram_api_error",
            error_message=str(parsed)[:300],
        )
    result = parsed.get("result", {})
    message_id = result.get("message_id") if isinstance(result, dict) else None
    return TelegramApiResult(
        status="sent",
        message_id=str(message_id) if message_id is not None else None,
    )


def _load_artifact(run_dir: Path, name: str) -> dict[str, Any]:
    path = run_dir / name
    if not path.exists():
        raise TelegramSenderError(f"Missing required Telegram input artifact: {path}")
    return load_json_file(path)


def _dispatch_readiness(
    *,
    mode: str,
    confirm_live_send: bool,
    runtime: RuntimeConfig,
    run_dir: Path,
    idempotency_key: str,
    final_briefing: dict[str, Any],
    structured_briefing: dict[str, Any],
    quality_review: dict[str, Any],
    analyst_review: dict[str, Any],
    parts: list[str],
    idempotency_store_error: dict[str, str] | None = None,
) -> tuple[str, str, list[dict[str, str]]]:
    if mode == "preview":
        return "skipped_preview", "skipped", []

    errors = _blocking_errors(
        final_briefing=final_briefing,
        structured_briefing=structured_briefing,
        quality_review=quality_review,
        analyst_review=analyst_review,
        parts=parts,
    )
    if _is_after_hours(final_briefing, quality_review):
        after_hours_errors = _after_hours_errors(
            structured_briefing=structured_briefing,
            quality_review=quality_review,
        )
        if after_hours_errors:
            return "do_not_send", "skipped", after_hours_errors
        if str(quality_review.get("delivery_decision", "")) == "do_not_send":
            return "do_not_send", "skipped", []

    if errors:
        category = errors[0]["category"]
        decision = "repair_required" if category == "quality_not_ready" else "blocked_by_safety"
        if category in {"invalid_payload", "duplicate_send"}:
            decision = "blocked_by_policy"
        return decision, "blocked", errors

    if _is_duplicate_send(run_dir, idempotency_key):
        return "blocked_by_policy", "blocked", [
            {
                "category": "duplicate_send",
                "message": "Existing manifest has the same idempotency_key with sent or partial_sent status.",
            }
        ]

    if mode == "live":
        if not confirm_live_send:
            return "blocked_by_policy", "blocked", [
                {
                    "category": "operator_cancelled",
                    "message": "live mode requires explicit --confirm-live-send.",
                }
            ]
        if not runtime.value("TELEGRAM_BOT_TOKEN").strip() or not runtime.value("TELEGRAM_CHAT_ID").strip():
            return "blocked_by_policy", "blocked", [
                {
                    "category": "missing_secret",
                    "message": "live mode requires TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID.",
                }
            ]
        if idempotency_store_error:
            return "blocked_by_policy", "blocked", [idempotency_store_error]
    return "ready_to_send", "ready", []


def _blocking_errors(
    *,
    final_briefing: dict[str, Any],
    structured_briefing: dict[str, Any],
    quality_review: dict[str, Any],
    analyst_review: dict[str, Any],
    parts: list[str],
) -> list[dict[str, str]]:
    errors: list[dict[str, str]] = []
    if not parts:
        errors.append({"category": "invalid_payload", "message": "final_briefing.parts is empty."})
    if any(not part.strip() for part in parts):
        errors.append({"category": "invalid_payload", "message": "final_briefing.parts contains an empty part."})
    if final_briefing.get("facts_locked") is not True:
        errors.append({"category": "quality_not_ready", "message": "final_briefing.facts_locked must be true."})

    final_max = final_briefing.get("max_parts")
    if isinstance(final_max, int) and len(parts) > final_max:
        errors.append({"category": "quality_not_ready", "message": "final_briefing.parts exceeds final_briefing.max_parts."})
    structured_max = _structured_max_parts(structured_briefing)
    if structured_max is not None and len(parts) > structured_max:
        errors.append({"category": "quality_not_ready", "message": "final_briefing.parts exceeds structured_briefing.telegram.max_parts."})

    try:
        render_final_telegram_preview(final_briefing)
    except TelegramRenderError as exc:
        category = "quality_not_ready" if "exceeds" in str(exc) else "invalid_payload"
        errors.append({"category": category, "message": str(exc)})

    block_issues = _issues(quality_review.get("block_issues"))
    if block_issues:
        errors.append({"category": "quality_not_ready", "message": "quality_review has unresolved BLOCK issues."})

    delivery_decision = str(quality_review.get("delivery_decision", ""))
    if delivery_decision == "repair_then_send":
        errors.append({"category": "quality_not_ready", "message": "quality_review.delivery_decision is repair_then_send."})
    elif delivery_decision in {"hold", "do_not_send"}:
        errors.append({"category": "quality_not_ready", "message": f"quality_review.delivery_decision is {delivery_decision}."})

    quality_score = _int_value(quality_review.get("quality_score"))
    professional_score = _int_value(_dict_value(quality_review.get("professional_quality")).get("score"))
    professional_issue_codes = _dict_value(quality_review.get("professional_quality")).get("issue_codes", [])
    if quality_score is not None and quality_score < 85:
        errors.append({"category": "quality_not_ready", "message": "quality_score is below 85."})
    if professional_score is not None and professional_score < 88:
        errors.append({"category": "quality_not_ready", "message": "professional_quality.score is below 88."})
    if isinstance(professional_issue_codes, list) and professional_issue_codes:
        errors.append({"category": "quality_not_ready", "message": "professional_quality.issue_codes is not empty."})

    analyst_score = _int_value(analyst_review.get("professional_quality_score"))
    if analyst_review.get("passed") is not True:
        errors.append(
            {
                "category": "quality_not_ready",
                "message": "analyst_review.passed is false.",
            }
        )
    if analyst_score is not None and analyst_score < 88:
        errors.append({"category": "quality_not_ready", "message": "analyst_review.professional_quality_score is below 88."})
    analyst_issue_codes = analyst_review.get("issue_codes", [])
    if isinstance(analyst_issue_codes, list) and analyst_issue_codes:
        errors.append({"category": "quality_not_ready", "message": "analyst_review.issue_codes is not empty."})
    if analyst_review.get("facts_locked") is False:
        errors.append({"category": "quality_not_ready", "message": "analyst_review.facts_locked is false."})
    return errors


def _after_hours_errors(
    *,
    structured_briefing: dict[str, Any],
    quality_review: dict[str, Any],
) -> list[dict[str, str]]:
    if not _after_hours_trigger_present(structured_briefing):
        return [{"category": "quality_not_ready", "message": "after_hours trigger is not present."}]
    if _int_value(quality_review.get("quality_score")) is not None and int(quality_review["quality_score"]) < 85:
        return [{"category": "quality_not_ready", "message": "after_hours quality_score is below 85."}]
    professional = _dict_value(quality_review.get("professional_quality"))
    if _int_value(professional.get("score")) is not None and int(professional["score"]) < 88:
        return [{"category": "quality_not_ready", "message": "after_hours professional_quality.score is below 88."}]
    if professional.get("issue_codes"):
        return [{"category": "quality_not_ready", "message": "after_hours professional_quality.issue_codes is not empty."}]
    return []


def _send_live_parts(
    *,
    runtime: RuntimeConfig,
    parts: list[dict[str, Any]],
    send_message: TelegramSendMessage,
) -> list[dict[str, Any]]:
    bot_token = runtime.value("TELEGRAM_BOT_TOKEN")
    chat_id = runtime.value("TELEGRAM_CHAT_ID")
    thread_id = runtime.value("TELEGRAM_MESSAGE_THREAD_ID")
    attempts: list[dict[str, Any]] = []
    for part in parts:
        telegram_payload: dict[str, Any] = {
            "chat_id": chat_id,
            "text": part["text"],
            "disable_web_page_preview": True,
        }
        if thread_id.strip():
            telegram_payload["message_thread_id"] = thread_id.strip()
        result = send_message(
            bot_token,
            chat_id,
            telegram_payload,
            runtime.llm_timeout_seconds,
        )
        attempts.append(_attempt_record(part["part_index"], 1, result))
        if result.status != "sent" and result.error_category in {"telegram_rate_limited", "network_error"}:
            retry_result = send_message(
                bot_token,
                chat_id,
                telegram_payload,
                runtime.llm_timeout_seconds,
            )
            attempts.append(_attempt_record(part["part_index"], 2, retry_result))
    return attempts


def _delivery_policy(
    *,
    briefing_type: str,
    as_of_kst: str,
    final_briefing: dict[str, Any],
    structured_briefing: dict[str, Any],
    quality_review: dict[str, Any],
    analyst_review: dict[str, Any],
) -> dict[str, Any]:
    send_time, cutoff_time = BRIEFING_TIMES.get(briefing_type, ("", ""))
    schedule_type = "non_regular" if briefing_type == AFTER_HOURS_BRIEFING else "regular"
    return {
        "schedule_type": schedule_type,
        "delivery_mode": "conditional_send" if schedule_type == "non_regular" else "fixed_send",
        "send_time_kst": send_time,
        "data_cutoff_kst": cutoff_time or _time_from_as_of(as_of_kst),
        "quality_gate_decision": str(quality_review.get("delivery_decision", "")),
        "quality_score": _int_value(quality_review.get("quality_score")) or 0,
        "professional_quality_score": _int_value(
            analyst_review.get("professional_quality_score")
        )
        or 0,
        "trigger_required": briefing_type == AFTER_HOURS_BRIEFING,
        "trigger_present": True if briefing_type != AFTER_HOURS_BRIEFING else _after_hours_trigger_present(structured_briefing),
        "max_parts": _structured_max_parts(structured_briefing) or _int_value(final_briefing.get("max_parts")) or 1,
    }


def _final_parts(final_briefing: dict[str, Any]) -> list[str]:
    parts = final_briefing.get("parts")
    if not isinstance(parts, list):
        return []
    return [part for part in parts if isinstance(part, str)]


def _payload_parts(parts: list[str]) -> list[dict[str, Any]]:
    return [
        {
            "part_index": index,
            "source_final_part_index": index,
            "text": part.strip(),
            "char_count": len(part.strip()),
        }
        for index, part in enumerate(parts, start=1)
    ]


def _idempotency_key(
    *,
    briefing_type: str,
    as_of_kst: str,
    parts: list[str],
    chat_id: str,
) -> str:
    final_hash = hashlib.sha256("\n---\n".join(parts).encode("utf-8")).hexdigest()[:16]
    chat_hash = hashlib.sha256(chat_id.encode("utf-8")).hexdigest()[:12] if chat_id else "chat_missing"
    return ":".join([briefing_type or "unknown", as_of_kst or "unknown_as_of", final_hash, chat_hash])


def _requires_durable_idempotency(runtime: RuntimeConfig) -> bool:
    return runtime.app_env == "cloud" or _truthy(runtime.value("REQUIRE_DURABLE_TELEGRAM_IDEMPOTENCY"))


def _is_duplicate_send(run_dir: Path, idempotency_key: str) -> bool:
    manifest_path = run_dir / "telegram_send_manifest.json"
    if not manifest_path.exists():
        return False
    try:
        existing = load_json_file(manifest_path)
    except MarketBriefingError:
        return False
    return (
        existing.get("idempotency_key") == idempotency_key
        and existing.get("dispatch_status") in TERMINAL_SENT_STATUSES
    )


def _status_from_attempts(attempts: list[dict[str, Any]]) -> str:
    if not attempts:
        return "failed"
    final_attempts = _final_attempts_by_part(attempts)
    sent_count = sum(1 for attempt in final_attempts.values() if attempt.get("status") == "sent")
    if sent_count == len(final_attempts):
        return "sent"
    if sent_count:
        return "partial_sent"
    return "failed"


def _errors_from_attempts(attempts: list[dict[str, Any]]) -> list[dict[str, str]]:
    errors: list[dict[str, str]] = []
    for attempt in _final_attempts_by_part(attempts).values():
        if attempt.get("status") == "sent":
            continue
        category = str(attempt.get("error_category") or "telegram_api_error")
        errors.append(
            {
                "category": category,
                "message": f"Telegram part {attempt.get('part_index')} failed.",
            }
        )
    return errors


def _attempt_record(part_index: int, attempt_index: int, result: TelegramApiResult) -> dict[str, Any]:
    return {
        "part_index": part_index,
        "attempt_index": attempt_index,
        "status": "sent" if result.status == "sent" else "failed",
        "telegram_message_id": result.message_id,
        "error_category": result.error_category,
        "retry_after_seconds": result.retry_after_seconds,
    }


def _final_attempts_by_part(attempts: list[dict[str, Any]]) -> dict[int, dict[str, Any]]:
    final: dict[int, dict[str, Any]] = {}
    for attempt in attempts:
        part_index = attempt.get("part_index")
        if not isinstance(part_index, int):
            continue
        existing = final.get(part_index)
        if existing is None or int(attempt.get("attempt_index", 0)) >= int(existing.get("attempt_index", 0)):
            final[part_index] = attempt
    return final


def _telegram_error_category(status_code: int, body: str) -> tuple[str, int | None]:
    retry_after = None
    try:
        parsed = json.loads(body)
        parameters = parsed.get("parameters", {}) if isinstance(parsed, dict) else {}
        if isinstance(parameters, dict) and isinstance(parameters.get("retry_after"), int):
            retry_after = parameters["retry_after"]
    except json.JSONDecodeError:
        pass
    if status_code == 429:
        return "telegram_rate_limited", retry_after
    if 400 <= status_code < 500:
        return "telegram_api_error", retry_after
    if status_code >= 500:
        return "telegram_api_error", retry_after
    return "telegram_api_error", retry_after


def _notes(*, mode: str, decision: str, status: str) -> list[str]:
    notes = ["payload text is copied from final_briefing.parts without rewriting."]
    if mode in {"preview", "dry_run"}:
        notes.append(f"{mode} mode does not call Telegram API.")
    if decision != "ready_to_send":
        notes.append(f"dispatch_decision={decision}; no live message was sent.")
    if status in {"sent", "partial_sent"}:
        notes.append("Telegram API call was performed in live mode.")
    return notes


def _is_after_hours(final_briefing: dict[str, Any], quality_review: dict[str, Any]) -> bool:
    return (
        str(final_briefing.get("briefing_type", "")) == AFTER_HOURS_BRIEFING
        or str(quality_review.get("briefing_type", "")) == AFTER_HOURS_BRIEFING
    )


def _after_hours_trigger_present(structured_briefing: dict[str, Any]) -> bool:
    analyst_take = _dict_value(structured_briefing.get("analyst_take"))
    trigger = analyst_take.get("after_hours_trigger")
    if isinstance(trigger, bool):
        return trigger
    if isinstance(trigger, str):
        return bool(trigger.strip())
    triggers = structured_briefing.get("conditional_triggers")
    if isinstance(triggers, list):
        return bool(triggers)
    return False


def _structured_max_parts(structured_briefing: dict[str, Any]) -> int | None:
    telegram = structured_briefing.get("telegram")
    if not isinstance(telegram, dict):
        return None
    value = telegram.get("max_parts")
    return value if isinstance(value, int) else None


def _issues(value: Any) -> list[dict[str, Any]]:
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def _dict_value(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _int_value(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _time_from_as_of(as_of_kst: str) -> str:
    if " " in as_of_kst:
        return as_of_kst.rsplit(" ", 1)[-1]
    return ""


def _now_kst(runtime: RuntimeConfig) -> str:
    return now_kst(runtime.timezone).strftime("%Y-%m-%d %H:%M")


def _truthy(value: str) -> bool:
    return value.strip().lower() in {"1", "true", "yes", "y", "on"}
