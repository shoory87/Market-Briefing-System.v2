from __future__ import annotations

import json
from typing import Any

from .llm.payload import compact_llm_payload
from .professional_quality import PROFESSIONAL_QUALITY_THRESHOLD


_TELEGRAM_REVIEW_PART_LIMIT = 1200


def build_analyst_review_prompt(
    *,
    structured_briefing: dict[str, Any],
    evidence_pack: dict[str, Any],
    quality_review: dict[str, Any],
) -> str:
    briefing_type = str(structured_briefing.get("briefing_type", ""))
    limits = _review_compaction_limits(briefing_type)
    compacted_structured = compact_llm_payload(
        _structured_review_subset(structured_briefing),
        max_list_items=limits["structured_list_items"],
        max_string_length=limits["structured_string_length"],
        max_depth=limits["depth"],
    )
    compacted_structured["telegram"] = _telegram_review_subset(structured_briefing)
    rules = [
        "Do not change or invent facts, numbers, source_refs, or data_refs.",
        "Score against EVALUATION_RUBRIC.md on a 100-point scale.",
        f"Pass threshold is {PROFESSIONAL_QUALITY_THRESHOLD}.",
        "If weak, return targeted rewrite instructions for analyst_take, narrative_blocks, telegram.parts, risk_notes, or judgment_refs.",
        "Focus on market character, liquidity quality, turnover, ETF/program flow, scenario balance, and template-like phrasing.",
        "Treat needs_confirmation as discovery context, not confirmed fact.",
        "Do not reward text that exposes raw labels such as 확인 필요, 데이터 없음, 자료 없음.",
        "Never recommend subscriber-facing rewrites that say 확인 필요 or 추가 확인 중; translate uncertainty into market-verification language.",
        "If verified_facts has no numeric_values, do not penalize missing specific numbers or request new numbers.",
        "Report Telegram truncation only when telegram.content_contains_truncation_marker is true.",
        "A prompt_excerpt_omitted marker is transport metadata, not briefing truncation.",
    ]
    if briefing_type == "after_hours_briefing":
        rules.extend(
            [
                "A source-backed no-trigger verdict is a valid outcome and must not be penalized for omitting trigger-only fields.",
                "When conditional_trigger is null, do not require send-message density because the correct delivery decision is do_not_send.",
                "Do not request liquidity direction, numerical thresholds, or NXT reaction claims that are absent from verified_facts.",
            ]
        )
    payload = {
        "task": "Review whether this briefing reads like professional analyst work.",
        "rules": rules,
        "structured_briefing": compacted_structured,
        "evidence_pack": compact_llm_payload(
            _evidence_review_subset(evidence_pack),
            max_list_items=limits["evidence_list_items"],
            max_string_length=limits["string_length"],
            max_depth=limits["depth"],
        ),
        "first_pass_quality_review": compact_llm_payload(
            quality_review,
            max_list_items=limits["quality_list_items"],
            max_string_length=limits["string_length"],
            max_depth=limits["depth"],
        ),
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def _review_compaction_limits(briefing_type: str) -> dict[str, int]:
    if briefing_type in {"weekly_strategy_report", "monthly_strategy_report"}:
        return {
            "structured_list_items": 4,
            "evidence_list_items": 4,
            "quality_list_items": 4,
            "string_length": 260,
            "structured_string_length": 320,
            "depth": 4,
        }
    return {
        "structured_list_items": 5,
        "evidence_list_items": 6,
        "quality_list_items": 5,
        "string_length": 350,
        "structured_string_length": 450,
        "depth": 5,
    }


def _structured_review_subset(
    structured_briefing: dict[str, Any],
) -> dict[str, Any]:
    return {
        "briefing_type": structured_briefing.get("briefing_type"),
        "title": structured_briefing.get("title"),
        "one_line": structured_briefing.get("one_line"),
        "market_character": structured_briefing.get("market_character"),
        "analyst_take": structured_briefing.get("analyst_take", {}),
        "narrative_blocks": structured_briefing.get("narrative_blocks", []),
        "summary_bullets": structured_briefing.get("summary_bullets", []),
        "risk_notes": structured_briefing.get("risk_notes", []),
        "judgment_refs": structured_briefing.get("judgment_refs", []),
    }


def _telegram_review_subset(
    structured_briefing: dict[str, Any],
) -> dict[str, Any]:
    telegram = structured_briefing.get("telegram")
    if not isinstance(telegram, dict):
        return {
            "max_parts": 0,
            "part_count": 0,
            "parts": [],
            "content_contains_truncation_marker": False,
        }
    raw_parts = telegram.get("parts")
    parts = raw_parts if isinstance(raw_parts, list) else []
    text_parts = [part for part in parts if isinstance(part, str)]
    excerpts = [
        part
        if len(part) <= _TELEGRAM_REVIEW_PART_LIMIT
        else part[:_TELEGRAM_REVIEW_PART_LIMIT].rstrip()
        + " [prompt_excerpt_omitted]"
        for part in text_parts
    ]
    return {
        "max_parts": telegram.get("max_parts"),
        "part_count": len(text_parts),
        "parts": excerpts,
        "content_contains_truncation_marker": any(
            "[truncated]" in part.lower() for part in text_parts
        ),
    }


def _evidence_review_subset(evidence_pack: dict[str, Any]) -> dict[str, Any]:
    return {
        "as_of_kst": evidence_pack.get("as_of_kst"),
        "briefing_type": evidence_pack.get("briefing_type"),
        "verified_facts": evidence_pack.get("verified_facts", []),
        "confirmed_events": evidence_pack.get("confirmed_events", []),
        "needs_confirmation": evidence_pack.get("needs_confirmation", []),
        "source_health": evidence_pack.get("source_health", {}),
    }
