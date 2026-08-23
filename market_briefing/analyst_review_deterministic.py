from __future__ import annotations

from typing import Any

from .professional_quality import evaluate_professional_quality


def deterministic_blocked_analyst_review(
    structured_briefing: dict[str, Any],
    quality_review: dict[str, Any],
) -> dict[str, Any]:
    professional = quality_review.get("professional_quality")
    dimensions = (
        professional.get("dimensions", [])
        if isinstance(professional, dict)
        else []
    )
    block_issues = [
        issue
        for issue in quality_review.get("block_issues", [])
        if isinstance(issue, dict)
    ]
    issue_codes = list(
        dict.fromkeys(str(issue.get("code", "")) for issue in block_issues)
    )
    return {
        "briefing_type": str(structured_briefing.get("briefing_type", "")),
        "reviewer_step": "deterministic_block_issues",
        "professional_quality_score": 75,
        "passed": False,
        "issue_codes": issue_codes,
        "dimension_scores": [
            {
                "code": str(item.get("code", "")),
                "score": int(item.get("score", 0)),
                "max_points": int(item.get("max_points", 0)),
                "rationale": str(item.get("rationale", "")),
            }
            for item in dimensions
            if isinstance(item, dict)
        ],
        "rewrite_instructions": [
            {
                "issue_code": str(issue.get("code", "")),
                "fields": [str(issue.get("path", "delivery_text"))],
                "instruction": str(
                    issue.get("message", "Resolve the deterministic BLOCK issue.")
                ),
                "facts_locked": True,
            }
            for issue in block_issues
        ],
        "facts_locked": True,
        "reviewer_summary": "Deterministic Quality Gate BLOCK requires repair.",
    }


def deterministic_analyst_review(
    structured_briefing: dict[str, Any],
    evidence_pack: dict[str, Any],
) -> dict[str, Any]:
    professional = evaluate_professional_quality(structured_briefing, evidence_pack)
    score = int(professional["score"])
    summary = (
        f"Professional quality score {score} passed the threshold."
        if professional["passed"]
        else f"Professional quality score {score} requires repair."
    )
    return {
        "briefing_type": str(structured_briefing.get("briefing_type", "")),
        "reviewer_step": "deterministic_professional_quality",
        "professional_quality_score": score,
        "passed": bool(professional["passed"]),
        "issue_codes": professional["issue_codes"],
        "dimension_scores": [
            {
                "code": item["code"],
                "score": item["score"],
                "max_points": item["max_points"],
                "rationale": item["rationale"],
            }
            for item in professional["dimensions"]
        ],
        "rewrite_instructions": professional["rewrite_targets"],
        "facts_locked": True,
        "reviewer_summary": summary,
    }
