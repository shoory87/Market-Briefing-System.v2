from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from .config import RuntimeConfig
from .durable_idempotency import (
    DurableIdempotencyStore,
    build_idempotency_record,
    resolve_durable_idempotency_store,
)
from .json_types import JsonObject
from .jsonio import write_json_file
from .telegram_sender_artifacts import (
    attempt_values,
    final_parts,
    idempotency_key,
    load_artifact,
    matching_terminal_manifest,
    object_values,
    payload_part_values,
    payload_parts,
    requires_durable_idempotency,
    string_values,
)
from .telegram_sender_delivery import (
    errors_from_attempts,
    notes,
    origin_binding_record,
    original_send_context,
    send_live_parts,
    status_from_attempts,
)
from .telegram_sender_models import (
    AFTER_HOURS_BRIEFING,
    BRIEFING_TIMES,
    REGULAR_BRIEFING_TYPES,
    SEND_MODES,
    TELEGRAM_SEND_MANIFEST_SCHEMA_VERSION,
    TERMINAL_SENT_STATUSES,
    OriginalPartCertainty,
    OriginalPartEvidence,
    OriginalSendContext,
    TelegramApiResult,
    TelegramSenderError,
    TelegramSendMessage,
    TelegramSendResult,
)
from .telegram_sender_policy import delivery_policy, dispatch_readiness
from .telegram_sender_transport import telegram_error_category, telegram_send_message
from .time_utils import now_kst


def send_telegram_from_run_dir(
    *,
    run_dir: Path,
    runtime: RuntimeConfig,
    mode: str = "dry_run",
    confirm_live_send: bool = False,
    send_message: TelegramSendMessage | None = None,
    idempotency_store: DurableIdempotencyStore | None = None,
    now_utc: Callable[[], datetime] | None = None,
) -> TelegramSendResult:
    if mode not in SEND_MODES:
        raise TelegramSenderError(f"Unsupported Telegram send mode: {mode}")
    final = load_artifact(run_dir, "final_briefing.json")
    structured = load_artifact(run_dir, "structured_briefing.json")
    quality = load_artifact(run_dir, "quality_review.json")
    analyst = load_artifact(run_dir, "analyst_review.json")
    briefing_type = str(
        final.get("briefing_type") or quality.get("briefing_type") or ""
    )
    as_of_kst = str(final.get("as_of_kst", ""))
    parts = final_parts(final)
    payload = payload_parts(parts)
    key = idempotency_key(
        briefing_type=briefing_type,
        as_of_kst=as_of_kst,
        parts=parts,
        chat_id=runtime.value("TELEGRAM_CHAT_ID"),
    )
    manifest_path = run_dir / "telegram_send_manifest.json"
    existing = matching_terminal_manifest(manifest_path, key)
    if existing is not None:
        return TelegramSendResult(
            manifest=existing,
            manifest_path=manifest_path,
            idempotency_store=idempotency_store,
        )
    policy = delivery_policy(
        briefing_type=briefing_type,
        as_of_kst=as_of_kst,
        final_briefing=final,
        structured_briefing=structured,
        quality_review=quality,
        analyst_review=analyst,
    )
    resolved_store = idempotency_store
    store_error: dict[str, str] | None = None
    if mode == "live" and resolved_store is None:
        resolved_store, store_error = resolve_durable_idempotency_store(
            runtime,
            require_durable=requires_durable_idempotency(runtime),
        )
    decision, status, errors = dispatch_readiness(
        mode=mode,
        confirm_live_send=confirm_live_send,
        runtime=runtime,
        run_dir=run_dir,
        idempotency_key=key,
        final_briefing=final,
        structured_briefing=structured,
        quality_review=quality,
        analyst_review=analyst,
        parts=parts,
        idempotency_store_error=store_error,
    )
    attempts = []
    started_at_utc: datetime | None = None
    api_call_performed = False
    if mode == "live" and decision == "ready_to_send":
        if resolved_store is not None:
            claim = resolved_store.claim(
                key,
                build_idempotency_record(
                    key=key,
                    manifest=None,
                    status="pending",
                    run_dir=run_dir,
                    briefing_type=briefing_type,
                    as_of_kst=as_of_kst,
                ),
            )
            if not claim.claimed:
                decision = "blocked_by_policy"
                status = "blocked"
                errors.append(
                    {
                        "category": claim.error_category or "duplicate_send",
                        "message": claim.error_message
                        or "Durable idempotency claim was rejected.",
                    }
                )
        if decision == "ready_to_send":
            api_call_performed = True
            attempts, started_at_utc = send_live_parts(
                runtime=runtime,
                parts=payload,
                send_message=send_message or telegram_send_message,
                now_utc=now_utc or _utc_now,
            )
            status = status_from_attempts(attempts)
            errors.extend(errors_from_attempts(attempts))
    input_artifacts: JsonObject = {
        "final_briefing": "final_briefing.json",
        "structured_briefing": "structured_briefing.json",
        "quality_review": "quality_review.json",
        "analyst_review": "analyst_review.json",
        "telegram_preview": "telegram_preview.txt",
    }
    payload_manifest: JsonObject = {
        "parse_mode": "none",
        "disable_web_page_preview": True,
        "bot_token_env": "TELEGRAM_BOT_TOKEN",
        "chat_id_env": "TELEGRAM_CHAT_ID",
        "message_thread_id_env": "TELEGRAM_MESSAGE_THREAD_ID",
        "parts": payload_part_values(payload),
    }
    manifest: JsonObject = {
        "schema_version": TELEGRAM_SEND_MANIFEST_SCHEMA_VERSION,
        "created_at_kst": format_now_kst(runtime),
        "briefing_type": briefing_type,
        "as_of_kst": as_of_kst,
        "run_dir": str(run_dir),
        "send_mode": mode,
        "dispatch_decision": decision,
        "dispatch_status": status,
        "idempotency_key": key,
        "api_call_performed": api_call_performed,
        "live_send_confirmed": mode == "live"
        and api_call_performed
        and status == "sent",
        "delivery_policy": policy,
        "input_artifacts": input_artifacts,
        "payload": payload_manifest,
        "attempts": attempt_values(attempts),
        "error_summary": object_values(errors),
        "notes": string_values(notes(mode=mode, decision=decision, status=status)),
    }
    write_json_file(manifest_path, manifest)
    context = original_send_context(
        runtime=runtime,
        key=key,
        parts=payload,
        attempts=attempts,
        started_at_utc=started_at_utc,
    )
    write_receipt = None
    if mode == "live" and resolved_store is not None and api_call_performed:
        terminal_record = build_idempotency_record(
            key=key,
            manifest=manifest,
            status=status,
            run_dir=run_dir,
            briefing_type=briefing_type,
            as_of_kst=as_of_kst,
        )
        if context is not None:
            terminal_record.update(origin_binding_record(context))
        candidate = resolved_store.update(key, terminal_record)
        if candidate is not None:
            write_receipt = candidate
    return TelegramSendResult(
        manifest=manifest,
        manifest_path=manifest_path,
        original_send_started_at_utc=started_at_utc,
        origin_context=context,
        idempotency_store=resolved_store,
        idempotency_write=write_receipt,
    )


def format_now_kst(runtime: RuntimeConfig) -> str:
    return now_kst(runtime.timezone).strftime("%Y-%m-%d %H:%M")


def _utc_now() -> datetime:
    return datetime.now(UTC)


_status_from_attempts = status_from_attempts
_telegram_error_category = telegram_error_category


__all__ = [
    "AFTER_HOURS_BRIEFING",
    "BRIEFING_TIMES",
    "REGULAR_BRIEFING_TYPES",
    "SEND_MODES",
    "TELEGRAM_SEND_MANIFEST_SCHEMA_VERSION",
    "TERMINAL_SENT_STATUSES",
    "OriginalPartCertainty",
    "OriginalPartEvidence",
    "OriginalSendContext",
    "TelegramApiResult",
    "TelegramSendMessage",
    "TelegramSendResult",
    "TelegramSenderError",
    "send_telegram_from_run_dir",
    "telegram_send_message",
]
