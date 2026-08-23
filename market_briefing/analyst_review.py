from __future__ import annotations

from typing import Any

from .analysis import _parse_json_response
from .analyst_review_deterministic import (
    deterministic_analyst_review,
    deterministic_blocked_analyst_review,
)
from .analyst_review_normalization import (
    normalize_advisory_review_false_positives,
    normalize_policy_conflicting_review,
)
from .analyst_review_prompt import build_analyst_review_prompt
from .errors import MarketBriefingError
from .llm.router import LlmRouter


class AnalystReviewError(MarketBriefingError):
    """Raised when analyst review output cannot be generated."""


SYSTEM_PROMPT = """You are a senior Korean market analyst reviewing an investment briefing. Return only one valid JSON object that follows analyst-review.schema.json. Do not invent facts, numbers, or sources."""


ANALYST_REVIEW_RESPONSE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "briefing_type": {"type": "string"},
        "reviewer_step": {"type": "string"},
        "professional_quality_score": {
            "type": "integer",
            "minimum": 0,
            "maximum": 100,
        },
        "passed": {"type": "boolean"},
        "issue_codes": {"type": "array", "items": {"type": "string"}},
        "dimension_scores": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "code": {"type": "string"},
                    "score": {"type": "integer"},
                    "max_points": {"type": "integer"},
                    "rationale": {"type": "string"},
                },
                "required": ["code", "score", "max_points", "rationale"],
            },
        },
        "rewrite_instructions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "issue_code": {"type": "string"},
                    "fields": {"type": "array", "items": {"type": "string"}},
                    "instruction": {"type": "string"},
                    "facts_locked": {"type": "boolean"},
                },
                "required": [
                    "issue_code",
                    "fields",
                    "instruction",
                    "facts_locked",
                ],
            },
        },
        "facts_locked": {"type": "boolean"},
        "reviewer_summary": {"type": "string"},
    },
    "required": [
        "briefing_type",
        "reviewer_step",
        "professional_quality_score",
        "passed",
        "issue_codes",
        "dimension_scores",
        "rewrite_instructions",
        "facts_locked",
        "reviewer_summary",
    ],
}

REVIEW_GENERATION_STEPS = ("review", "fallback", "primary")


def generate_analyst_review(
    *,
    structured_briefing: dict[str, Any],
    evidence_pack: dict[str, Any],
    quality_review: dict[str, Any],
    llm_mode: str,
    llm_router: LlmRouter | None = None,
) -> dict[str, Any]:
    if llm_mode == "sample":
        return deterministic_analyst_review(structured_briefing, evidence_pack)
    if llm_mode not in {"auto", "live"}:
        raise AnalystReviewError(f"Unsupported llm_mode={llm_mode}")
    if quality_review.get("block_issues"):
        return deterministic_blocked_analyst_review(
            structured_briefing,
            quality_review,
        )
    if llm_router is None:
        if llm_mode == "live":
            raise AnalystReviewError("llm_router is required for live analyst review")
        return deterministic_analyst_review(structured_briefing, evidence_pack)

    generated = _generate_live_analyst_review(
        llm_router=llm_router,
        briefing_type=str(structured_briefing.get("briefing_type", "")),
        prompt=build_analyst_review_prompt(
            structured_briefing=structured_briefing,
            evidence_pack=evidence_pack,
            quality_review=quality_review,
        ),
    )
    if generated is not None:
        return normalize_advisory_review_false_positives(
            generated,
            structured_briefing=structured_briefing,
            evidence_pack=evidence_pack,
            quality_review=quality_review,
        )
    if llm_mode == "auto":
        return deterministic_analyst_review(structured_briefing, evidence_pack)
    raise AnalystReviewError("No configured live LLM credential is present for analyst review")


def _generate_live_analyst_review(
    *,
    llm_router: LlmRouter,
    briefing_type: str,
    prompt: str,
) -> dict[str, Any] | None:
    errors: list[str] = []
    call_count = 0
    seen_routes: set[tuple[str, str, str]] = set()

    for step in REVIEW_GENERATION_STEPS:
        try:
            selection = llm_router.select(briefing_type, step)
        except MarketBriefingError as exc:
            errors.append(f"{step}: route unavailable ({exc})")
            continue
        route_key = (
            selection.provider,
            selection.model_id,
            selection.credential_env,
        )
        if route_key in seen_routes:
            errors.append(
                f"{step}: duplicate route skipped "
                f"({selection.provider}/{selection.model_id})"
            )
            continue
        seen_routes.add(route_key)
        if selection.credential_status != "present":
            errors.append(f"{step}: {selection.credential_env} is missing")
            continue

        call_count += 1
        try:
            response = llm_router.generate(
                briefing_type,
                prompt,
                step=step,
                artifact_stage="analyst_review",
                system_prompt=SYSTEM_PROMPT,
                response_json_schema=ANALYST_REVIEW_RESPONSE_SCHEMA,
                max_tokens=2048,
            )
            parsed = _parse_json_response(response.text)
            _assert_review_shape(parsed)
            return normalize_policy_conflicting_review(parsed)
        except MarketBriefingError as exc:
            errors.append(f"{step}: {exc}")

    if call_count == 0:
        return None
    raise AnalystReviewError(
        "LLM analyst review generation failed after review/fallback flow: "
        + " | ".join(errors[-6:])
    )


def _assert_review_shape(data: dict[str, Any]) -> None:
    required = [
        "briefing_type",
        "professional_quality_score",
        "passed",
        "issue_codes",
        "dimension_scores",
        "rewrite_instructions",
        "facts_locked",
        "reviewer_summary",
    ]
    for key in required:
        if key not in data:
            raise AnalystReviewError(f"Analyst review response missing {key}")
    score = data["professional_quality_score"]
    if not isinstance(score, int) or score < 0 or score > 100:
        raise AnalystReviewError(
            "Analyst review professional_quality_score must be 0..100"
        )
    if not isinstance(data["issue_codes"], list):
        raise AnalystReviewError("Analyst review issue_codes must be an array")
    if not isinstance(data["rewrite_instructions"], list):
        raise AnalystReviewError("Analyst review rewrite_instructions must be an array")


_normalize_advisory_review_false_positives = (
    normalize_advisory_review_false_positives
)
