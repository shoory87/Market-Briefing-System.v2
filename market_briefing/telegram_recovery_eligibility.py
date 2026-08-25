from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal, TypeAlias
from zoneinfo import ZoneInfo

from .telegram_recovery_origin import PartReference
from .telegram_recovery_view import PartStatus, RecoveryView


@dataclass(frozen=True, slots=True)
class RecoveryEligible:
    status: Literal["ELIGIBLE"]
    suffix: tuple[PartReference, ...]
    authorized_part: PartReference

    @property
    def eligible_value(self) -> RecoveryEligible:
        return self

    @property
    def rejection_reason(self) -> None:
        return None


@dataclass(frozen=True, slots=True)
class RecoveryIneligible:
    status: Literal["INELIGIBLE"]
    reason: str

    @property
    def eligible_value(self) -> None:
        return None

    @property
    def rejection_reason(self) -> str:
        return self.reason


RecoveryEligibility: TypeAlias = RecoveryEligible | RecoveryIneligible


def evaluate_recovery_eligibility(
    view: RecoveryView,
    now: datetime,
) -> RecoveryEligibility:
    origin = view.facts.origin
    if now.utcoffset() != timedelta(0):
        return _closed("clock_not_utc")
    if origin.original_send_started_at_utc.utcoffset() != timedelta(0):
        return _closed("original_start_untrusted")
    if now < origin.original_send_started_at_utc:
        return _closed("before_original_start")
    if now >= origin.case_deadline:
        return _closed("case_deadline")
    kst = ZoneInfo("Asia/Seoul")
    if (
        now.astimezone(kst).date()
        != origin.original_send_started_at_utc.astimezone(kst).date()
    ):
        return _closed("kst_date_changed")
    if (
        view.approval is not None
        or view.lease is not None
        or view.prepared_attempt is not None
    ):
        return _closed("authority_active")
    if len(view.parts) != len(view.facts.parts):
        return _closed("part_count_mismatch")
    if any(
        derived.part.part_id != fact.part_id
        or derived.part.part_index != fact.part_index
        for fact, derived in zip(view.facts.parts, view.parts, strict=True)
    ):
        return _closed("part_identity_mismatch")
    sent_prefix = 0
    message_ids: list[int] = []
    for part in view.parts:
        sent = {
            PartStatus.SENT: True,
            PartStatus.RETRYABLE_DEFINITE_FAILURE: False,
            PartStatus.TERMINAL_DEFINITE_FAILURE: False,
            PartStatus.PROVEN_UNATTEMPTED: False,
            PartStatus.UNKNOWN: False,
        }[part.status]
        if not sent:
            break
        if sent_prefix != len(message_ids):
            return _closed("sent_after_gap")
        message_id = part.telegram_message_id
        if message_id is None or message_id <= 0:
            return _closed("message_ids_invalid")
        message_ids.append(message_id)
        sent_prefix += 1
    if sent_prefix == 0 or sent_prefix == len(view.parts):
        return _closed("sent_prefix_invalid")
    if len(message_ids) != len(set(message_ids)):
        return _closed("message_ids_invalid")
    if frozenset(message_ids) != view.telegram_message_ids:
        return _closed("message_ids_invalid")
    suffix = view.parts[sent_prefix:]
    if any(part.status is PartStatus.SENT for part in suffix):
        return _closed("sent_after_gap")
    if any(part.status is PartStatus.UNKNOWN for part in view.parts):
        return _closed("unknown_unresolved")
    current = suffix[0]
    action = {
        PartStatus.RETRYABLE_DEFINITE_FAILURE: "retryable",
        PartStatus.PROVEN_UNATTEMPTED: "unattempted",
        PartStatus.TERMINAL_DEFINITE_FAILURE: "terminal_failure",
        PartStatus.UNKNOWN: "unknown_unresolved",
        PartStatus.SENT: "sent_after_gap",
    }[current.status]
    if action not in {"retryable", "unattempted"}:
        return _closed(action)
    if action == "retryable":
        gate = view.retry_gate
        if gate is None or gate.part != current.part:
            return _closed("retry_gate_missing")
        if now < gate.not_before:
            return _closed("retry_not_before")
    if action == "unattempted" and current.attempt_id is not None:
        return _closed("unattempted_has_attempt")
    later = suffix[1:]
    if any(
        part.status is not PartStatus.PROVEN_UNATTEMPTED
        or part.attempt_id is not None
        or part.telegram_message_id is not None
        for part in later
    ):
        return _closed("later_part_not_unattempted")
    return RecoveryEligible(
        "ELIGIBLE",
        tuple(part.part for part in suffix),
        current.part,
    )


def _closed(reason: str) -> RecoveryIneligible:
    return RecoveryIneligible("INELIGIBLE", reason)
