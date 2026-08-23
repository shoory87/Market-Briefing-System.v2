from __future__ import annotations

import json
from typing import Any

from .llm.payload import compact_llm_payload
from .professional_quality import PROFESSIONAL_QUALITY_THRESHOLD


def build_regular_repair_prompt(
    *,
    briefing_type: str,
    analysis_output: dict[str, Any],
    structured_briefing: dict[str, Any],
    evidence_pack: dict[str, Any],
    quality_review: dict[str, Any],
    analyst_review: dict[str, Any],
) -> str:
    rules = [
        "Return one complete analysis-output JSON object, not a patch.",
        "Keep every fact, number, source reference, and data reference locked to the inputs.",
        "Do not add facts, numbers, sources, events, sectors, or causal claims.",
        "Change only the analysis fields needed to resolve the review issues.",
        "Treat needs_confirmation_count as context only, never as confirmed fact.",
        "Keep liquidity, turnover, ETF/theme flow, and program trade ahead of news summary.",
        "Remove meta phrasing such as based on official records or KRX official records.",
        "Do not expose raw labels such as confirmation needed, no data, or no material.",
        "Do not include buy/sell recommendations, target prices, stop losses, or portfolio weights.",
        "Set analysis_flags.template_like_output to false only when the repaired text is case-specific.",
    ]
    if briefing_type == "closing_briefing":
        rules.extend(
            [
                "Market character, core judgment, liquidity quality, and program trade view must describe one coherent flow direction.",
                "Risk case must remain conditional and must not be treated as the observed closing direction.",
            ]
        )
    block_issue_codes = {
        str(issue.get("code", ""))
        for issue in quality_review.get("block_issues", [])
        if isinstance(issue, dict)
    }
    if "unsupported_liquidity_direction" in block_issue_codes:
        rules.extend(
            [
                "Source availability records are not directional liquidity facts.",
                "Do not assert foreign, institution, program, or ETF buying, selling, inflow, outflow, concentration, support, or pressure unless verified_facts contains the matching data_ref.",
                "Translate the source gap into a professional next-session verification condition without exposing raw data-gap labels.",
            ]
        )
    payload = {
        "task": "Repair one regular briefing analysis after professional review failure.",
        "briefing_type": briefing_type,
        "facts_locked": True,
        "rules": rules,
        "review": compact_llm_payload(
            {
                "quality_delivery_decision": quality_review.get("delivery_decision"),
                "quality_block_issues": quality_review.get("block_issues", []),
                "professional_quality_score": analyst_review.get(
                    "professional_quality_score"
                ),
                "issue_codes": analyst_review.get("issue_codes", []),
                "rewrite_instructions": analyst_review.get("rewrite_instructions", []),
                "reviewer_summary": analyst_review.get("reviewer_summary", ""),
            },
            max_list_items=4,
            max_string_length=180,
            max_depth=4,
        ),
        "analysis_output": compact_llm_payload(
            analysis_output,
            max_list_items=4,
            max_string_length=160,
            max_depth=4,
        ),
        "structured_briefing": compact_llm_payload(
            _repair_structured_context(structured_briefing),
            max_list_items=3,
            max_string_length=140,
            max_depth=4,
        ),
        "evidence_pack": compact_llm_payload(
            _repair_evidence_context(evidence_pack),
            max_list_items=3,
            max_string_length=120,
            max_depth=4,
        ),
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def _repair_structured_context(
    structured_briefing: dict[str, Any],
) -> dict[str, Any]:
    return {
        "briefing_type": structured_briefing.get("briefing_type"),
        "one_line": structured_briefing.get("one_line"),
        "market_character": structured_briefing.get("market_character"),
        "risk_notes": structured_briefing.get("risk_notes", []),
        "judgment_refs": [
            _selected_fields(
                item,
                (
                    "judgment_id",
                    "path",
                    "data_refs",
                ),
            )
            for item in _object_items(structured_briefing.get("judgment_refs"))
        ],
        "source_refs": [
            _selected_fields(
                item,
                (
                    "source_id",
                    "source_tier",
                    "verification_status",
                    "title",
                    "published_at",
                ),
            )
            for item in _object_items(structured_briefing.get("source_refs"))
        ],
    }


def _repair_evidence_context(evidence_pack: dict[str, Any]) -> dict[str, Any]:
    return {
        "as_of_kst": evidence_pack.get("as_of_kst"),
        "briefing_type": evidence_pack.get("briefing_type"),
        "verified_facts": [
            _selected_fields(
                item,
                (
                    "fact_id",
                    "text",
                    "source_id",
                    "source_tier",
                    "verification_status",
                    "numeric_values",
                    "data_refs",
                ),
            )
            for item in _object_items(evidence_pack.get("verified_facts"))
        ],
        "confirmed_events": [
            _selected_fields(
                item,
                (
                    "event_id",
                    "headline",
                    "title",
                    "source_id",
                    "source_tier",
                    "verification_status",
                    "published_at",
                    "data_refs",
                ),
            )
            for item in _object_items(evidence_pack.get("confirmed_events"))
        ],
        "needs_confirmation_count": len(
            _object_items(evidence_pack.get("needs_confirmation"))
        ),
        "source_health_summary": _source_health_summary(
            evidence_pack.get("source_health")
        ),
    }


def _source_health_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        return {"source_count": 0, "status_counts": {}}
    status_counts: dict[str, int] = {}
    attention_sources: list[str] = []
    for source_id, raw_status in value.items():
        status = (
            str(raw_status.get("status", "unknown"))
            if isinstance(raw_status, dict)
            else str(raw_status or "unknown")
        )
        status_counts[status] = status_counts.get(status, 0) + 1
        if status not in {"collected", "ready", "available", "success"}:
            attention_sources.append(str(source_id))
    return {
        "source_count": len(value),
        "status_counts": status_counts,
        "attention_source_ids": attention_sources[:5],
    }


def _object_items(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]


def _selected_fields(
    item: dict[str, Any],
    fields: tuple[str, ...],
) -> dict[str, Any]:
    return {field: item[field] for field in fields if field in item}


def quality_review_ready(review: dict[str, Any]) -> bool:
    professional = review.get("professional_quality")
    professional_score = (
        professional.get("score") if isinstance(professional, dict) else None
    )
    return (
        str(review.get("delivery_decision", "")) == "send"
        and not review.get("block_issues")
        and _score(review.get("quality_score")) >= 85
        and _score(professional_score) >= PROFESSIONAL_QUALITY_THRESHOLD
        and not (
            professional.get("issue_codes")
            if isinstance(professional, dict)
            else True
        )
    )


def analyst_review_ready(review: dict[str, Any]) -> bool:
    return (
        review.get("passed") is True
        and _score(review.get("professional_quality_score"))
        >= PROFESSIONAL_QUALITY_THRESHOLD
        and not review.get("issue_codes")
        and review.get("facts_locked") is not False
    )


def _score(value: Any) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) else 0
