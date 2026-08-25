from __future__ import annotations

from .json_types import JsonObject, JsonValue
from .renderer.telegram import TelegramRenderError, render_final_telegram_preview
from .telegram_sender_artifacts import dict_value, int_value


def blocking_errors(
    *,
    final_briefing: JsonObject,
    structured_briefing: JsonObject,
    quality_review: JsonObject,
    analyst_review: JsonObject,
    parts: list[str],
) -> list[JsonObject]:
    errors: list[JsonObject] = []
    if not parts:
        errors.append(
            {"category": "invalid_payload", "message": "final_briefing.parts is empty."}
        )
    if any(not part.strip() for part in parts):
        errors.append(
            {
                "category": "invalid_payload",
                "message": "final_briefing.parts contains an empty part.",
            }
        )
    if final_briefing.get("facts_locked") is not True:
        errors.append(
            {
                "category": "quality_not_ready",
                "message": "final_briefing.facts_locked must be true.",
            }
        )
    final_max = int_value(final_briefing.get("max_parts"))
    if final_max is not None and len(parts) > final_max:
        errors.append(
            {
                "category": "quality_not_ready",
                "message": "final_briefing.parts exceeds final_briefing.max_parts.",
            }
        )
    structured_max = structured_max_parts(structured_briefing)
    if structured_max is not None and len(parts) > structured_max:
        errors.append(
            {
                "category": "quality_not_ready",
                "message": "final_briefing.parts exceeds structured max_parts.",
            }
        )
    try:
        _ = render_final_telegram_preview(final_briefing)
    except TelegramRenderError as exc:
        category = "quality_not_ready" if "exceeds" in str(exc) else "invalid_payload"
        errors.append({"category": category, "message": str(exc)})
    if issues(quality_review.get("block_issues")):
        errors.append(
            {
                "category": "quality_not_ready",
                "message": "quality_review has unresolved BLOCK issues.",
            }
        )
    decision = quality_review.get("delivery_decision")
    if decision == "repair_then_send":
        errors.append(
            {
                "category": "quality_not_ready",
                "message": "quality_review.delivery_decision is repair_then_send.",
            }
        )
    if decision in {"hold", "do_not_send"}:
        errors.append(
            {
                "category": "quality_not_ready",
                "message": f"quality_review.delivery_decision is {decision}.",
            }
        )
    quality_score = int_value(quality_review.get("quality_score"))
    professional = dict_value(quality_review.get("professional_quality"))
    professional_score = int_value(professional.get("score"))
    if quality_score is not None and quality_score < 85:
        errors.append(
            {"category": "quality_not_ready", "message": "quality_score is below 85."}
        )
    if professional_score is not None and professional_score < 88:
        errors.append(
            {
                "category": "quality_not_ready",
                "message": "professional_quality.score is below 88.",
            }
        )
    if issues(professional.get("issue_codes")) or nonempty_list(
        professional.get("issue_codes")
    ):
        errors.append(
            {
                "category": "quality_not_ready",
                "message": "professional_quality.issue_codes is not empty.",
            }
        )
    analyst_score = int_value(analyst_review.get("professional_quality_score"))
    if analyst_review.get("passed") is not True:
        errors.append(
            {
                "category": "quality_not_ready",
                "message": "analyst_review.passed is false.",
            }
        )
    if analyst_score is not None and analyst_score < 88:
        errors.append(
            {
                "category": "quality_not_ready",
                "message": "analyst_review.professional_quality_score is below 88.",
            }
        )
    if nonempty_list(analyst_review.get("issue_codes")):
        errors.append(
            {
                "category": "quality_not_ready",
                "message": "analyst_review.issue_codes is not empty.",
            }
        )
    if analyst_review.get("facts_locked") is False:
        errors.append(
            {
                "category": "quality_not_ready",
                "message": "analyst_review.facts_locked is false.",
            }
        )
    return errors


def structured_max_parts(structured: JsonObject) -> int | None:
    return int_value(dict_value(structured.get("telegram")).get("max_parts"))


def issues(value: JsonValue) -> list[JsonObject]:
    return (
        [item for item in value if isinstance(item, dict)]
        if isinstance(value, list)
        else []
    )


def nonempty_list(value: JsonValue) -> bool:
    return isinstance(value, list) and bool(value)
