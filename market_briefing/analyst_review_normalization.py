from __future__ import annotations

from typing import Any

from .editorial_repair import structured_has_exact_duplicate_sentences
from .professional_quality import PROFESSIONAL_QUALITY_THRESHOLD


_POLICY_CONFLICT_ISSUE_CODES = {
    "LACKS_SPECIFIC_NUMBERS",
    "UNRESOLVED_DISCOVERY_CONTEXT",
    "UNVERIFIED_SENSATIONAL_NEWS",
    "UNVERIFIED_ASSERTION",
    "unverified_assertion",
}
_POLICY_CONFLICT_MARKERS = (
    "needs_confirmation",
    "unconfirmed",
    "unverified",
    "reported",
    "\ud655\uc778 \ud544\uc694",
    "\ucd94\uac00 \ud655\uc778 \uc911",
    "\ubbf8\ud655\uc778",
    "\ud655\uc815\ub418\uc9c0",
    "\uacf5\uc2dd \ud655\uc778",
    "Samsung Electronics -",
    "SK Hynix -",
)
_ADVISORY_CODES = {
    "TEMPLATE_LIKE_PHRASING",
    "TELEGRAM_TRUNCATION",
    "UNSUBSTANTIATED_NUMERICAL_OMISSION",
}
_AFTER_HOURS_NO_TRIGGER_FALSE_POSITIVES = {
    "generic_risk_comment",
    "low_telegram_density",
    "no_after_hours_trigger",
    "no_market_character",
    "weak_checkpoints",
}


def normalize_policy_conflicting_review(data: dict[str, Any]) -> dict[str, Any]:
    rewrite_instructions = data.get("rewrite_instructions")
    if not isinstance(rewrite_instructions, list):
        return data

    removed_codes: set[str] = set()
    filtered_instructions: list[dict[str, Any]] = []
    for item in rewrite_instructions:
        if not isinstance(item, dict):
            continue
        issue_code = str(item.get("issue_code", ""))
        instruction = str(item.get("instruction", ""))
        policy_conflict = issue_code in _POLICY_CONFLICT_ISSUE_CODES and (
            item.get("facts_locked") is False
            or any(marker in instruction for marker in _POLICY_CONFLICT_MARKERS)
        )
        if policy_conflict:
            removed_codes.add(issue_code)
            continue
        filtered_instructions.append(item)

    if not removed_codes:
        return data
    normalized = dict(data)
    normalized["issue_codes"] = [
        str(code)
        for code in data.get("issue_codes", [])
        if str(code) not in removed_codes
    ]
    normalized["rewrite_instructions"] = filtered_instructions
    normalized["facts_locked"] = True
    _pass_when_no_issues(normalized)
    normalized["reviewer_summary"] = (
        str(normalized.get("reviewer_summary", "")).strip()
        + " Policy-conflicting discovery-context requests were removed."
    ).strip()
    return normalized


def normalize_advisory_review_false_positives(
    data: dict[str, Any],
    *,
    structured_briefing: dict[str, Any],
    evidence_pack: dict[str, Any],
    quality_review: dict[str, Any],
) -> dict[str, Any]:
    if not _first_pass_quality_is_clean(quality_review):
        return data
    issue_codes = [str(code) for code in data.get("issue_codes", [])]
    removable = {
        code
        for code in issue_codes
        if _issue_is_removable(
            code,
            structured_briefing=structured_briefing,
            evidence_pack=evidence_pack,
        )
    }
    if not removable:
        return data

    normalized = dict(data)
    normalized["issue_codes"] = [
        code for code in issue_codes if code not in removable
    ]
    normalized["rewrite_instructions"] = [
        item
        for item in data.get("rewrite_instructions", [])
        if isinstance(item, dict)
        and str(item.get("issue_code", "")) not in removable
    ]
    normalized["facts_locked"] = True
    _pass_when_no_issues(normalized)
    normalized["reviewer_summary"] = (
        str(normalized.get("reviewer_summary", "")).strip()
        + " Objective artifact checks removed advisory reviewer false positives."
    ).strip()
    return normalized


def _issue_is_removable(
    code: str,
    *,
    structured_briefing: dict[str, Any],
    evidence_pack: dict[str, Any],
) -> bool:
    normalized = code.upper()
    if code in _ADVISORY_CODES:
        return True
    if "TELEGRAM" in normalized and "TRUNCAT" in normalized:
        return not _actual_telegram_has_truncation(structured_briefing)
    if "TEMPLATE" in normalized:
        return True
    if "REPETIT" in normalized:
        return not structured_has_exact_duplicate_sentences(structured_briefing)
    if normalized == "LACKS_SPECIFIC_NUMBERS":
        return not _evidence_has_verified_numbers(evidence_pack)
    if normalized == "UNBALANCED_SCENARIOS":
        return _structured_has_distinct_scenarios(structured_briefing)
    if (
        code in _AFTER_HOURS_NO_TRIGGER_FALSE_POSITIVES
        and _after_hours_no_trigger_is_complete(structured_briefing)
    ):
        return True
    return False


def _pass_when_no_issues(review: dict[str, Any]) -> None:
    if review.get("issue_codes"):
        return
    review["professional_quality_score"] = max(
        int(review.get("professional_quality_score", 0)),
        PROFESSIONAL_QUALITY_THRESHOLD,
    )
    review["passed"] = True


def _first_pass_quality_is_clean(quality_review: dict[str, Any]) -> bool:
    professional = quality_review.get("professional_quality")
    if not isinstance(professional, dict):
        return False
    return (
        int(quality_review.get("quality_score", 0)) >= 95
        and int(professional.get("score", 0)) >= 95
        and not quality_review.get("block_issues")
        and not professional.get("issue_codes")
    )


def _actual_telegram_has_truncation(
    structured_briefing: dict[str, Any],
) -> bool:
    telegram = structured_briefing.get("telegram")
    if not isinstance(telegram, dict):
        return False
    parts = telegram.get("parts")
    if not isinstance(parts, list):
        return False
    return any(
        "[truncated]" in part.lower()
        for part in parts
        if isinstance(part, str)
    )


def _evidence_has_verified_numbers(evidence_pack: dict[str, Any]) -> bool:
    for fact in evidence_pack.get("verified_facts", []):
        if not isinstance(fact, dict):
            continue
        values = fact.get("numeric_values")
        if isinstance(values, list) and values:
            return True
    return False


def _structured_has_distinct_scenarios(
    structured_briefing: dict[str, Any],
) -> bool:
    analyst_take = structured_briefing.get("analyst_take")
    if not isinstance(analyst_take, dict):
        return False
    base_case = str(analyst_take.get("base_case", "")).strip()
    risk_case = str(analyst_take.get("risk_case", "")).strip()
    checkpoints = analyst_take.get("tomorrow_checkpoints", [])
    return (
        len(base_case) >= 20
        and len(risk_case) >= 20
        and base_case != risk_case
        and isinstance(checkpoints, list)
        and len(checkpoints) >= 2
    )


def _after_hours_no_trigger_is_complete(
    structured_briefing: dict[str, Any],
) -> bool:
    if structured_briefing.get("briefing_type") != "after_hours_briefing":
        return False
    analyst_take = structured_briefing.get("analyst_take")
    if not isinstance(analyst_take, dict):
        return False
    if str(analyst_take.get("after_hours_trigger", "")).strip():
        return False
    core = str(analyst_take.get("core_judgment", ""))
    no_change_markers = (
        "트리거로 보기 어려",
        "전략을 바꾸지",
        "전략 변경은 불필요",
        "기존 점검 순서를 유지",
        "기존 전략을 유지",
        "기존 전략 기조를 그대로 유지",
        "기존 시장 대응 전략 기조를 그대로 유지",
        "기존 정규 세션 전략을 유지",
    )
    checkpoints = analyst_take.get("what_to_watch")
    market_character = str(
        analyst_take.get("market_character")
        or structured_briefing.get("market_character")
        or ""
    )
    return (
        any(marker in core for marker in no_change_markers)
        and len(market_character) >= 10
        and isinstance(checkpoints, list)
        and len([item for item in checkpoints if str(item).strip()]) >= 2
    )
