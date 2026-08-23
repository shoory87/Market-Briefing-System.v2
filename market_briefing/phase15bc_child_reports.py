from __future__ import annotations

from .errors import MarketBriefingError
from .json_types import JsonObject
from .phase11_live_llm_dry_run import REQUIRED_ARTIFACTS


def combine_child_result(
    *,
    provider: JsonObject,
    telegram: JsonObject,
    batch_hard_gate_failed: bool,
    batch_needs_review: bool,
) -> JsonObject:
    provider_status = str(provider.get("status", "FAIL"))
    telegram_status = str(telegram.get("status", "FAIL"))
    required_artifacts = provider.get("required_artifacts", {})
    required_artifacts_complete = (
        isinstance(required_artifacts, dict)
        and bool(required_artifacts)
        and all(required_artifacts.get(name) is True for name in REQUIRED_ARTIFACTS)
        and all(value is True for value in required_artifacts.values())
    )
    scores_present = all(
        type(score) is int
        for score in (
            provider.get("quality_score"),
            provider.get("quality_review_professional_score"),
            provider.get("analyst_review_score"),
        )
    )
    hard_gate_failed = (
        batch_hard_gate_failed
        or bool(provider.get("final_safety_issue_codes"))
        or not required_artifacts_complete
        or not scores_present
        or provider_status not in {"PASS", "NEEDS_REVIEW", "FAIL"}
        or telegram_status not in {"PASS", "NEEDS_REVIEW", "FAIL"}
        or telegram.get("send_mode") != "dry_run"
        or telegram.get("policy_match") is not True
        or telegram.get("secret_value_exposed") is not False
        or telegram.get("api_call_performed") is not False
        or telegram.get("manifest_schema_valid") is not True
    )
    if telegram.get("api_call_performed") is True or hard_gate_failed:
        status = "FAIL"
    elif "FAIL" in {provider_status, telegram_status}:
        status = "FAIL"
    elif (
        batch_needs_review
        or "NEEDS_REVIEW" in {provider_status, telegram_status}
        or _score_below_threshold(provider)
    ):
        status = "NEEDS_REVIEW"
    else:
        status = "PASS"
    return {
        "briefing_type": provider.get("briefing_type"),
        "status": status,
        "provider_status": provider_status,
        "telegram_status": telegram_status,
        "quality_score": provider.get("quality_score"),
        "professional_quality_score": provider.get("quality_review_professional_score"),
        "analyst_review_score": provider.get("analyst_review_score"),
        "phase12_required": provider.get("phase12_required", False),
        "source_gap_codes": provider.get("source_gap_codes", []),
        "final_safety_issue_codes": provider.get("final_safety_issue_codes", []),
        "required_artifacts_complete": required_artifacts_complete,
        "dispatch_decision": telegram.get("dispatch_decision"),
        "dispatch_status": telegram.get("dispatch_status"),
        "telegram_send_mode": telegram.get("send_mode"),
        "telegram_policy_match": telegram.get("policy_match"),
        "telegram_secret_value_exposed": telegram.get("secret_value_exposed"),
        "telegram_api_call_performed": telegram.get("api_call_performed", False),
        "telegram_manifest_schema_valid": telegram.get("manifest_schema_valid", False),
        "llm_limit_summary": provider.get("llm_limit_summary", {}),
        "error_type": provider.get("error_type") or telegram.get("error_type"),
        "error_message": provider.get("error_message") or telegram.get("error_message"),
    }


def failed_child_reports(
    *,
    briefing_types: tuple[str, ...],
    error: MarketBriefingError,
) -> tuple[JsonObject, JsonObject]:
    error_type = error.__class__.__name__
    error_message = str(error)
    provider_results = [
        {
            "briefing_type": briefing_type,
            "status": "FAIL",
            "success": False,
            "error_type": error_type,
            "error_message": error_message,
            "required_artifacts": {},
        }
        for briefing_type in briefing_types
    ]
    telegram_results = [
        {
            "briefing_type": briefing_type,
            "status": "FAIL",
            "api_call_performed": False,
            "manifest_schema_valid": False,
            "error_type": "provider_batch_failed",
            "error_message": error_message,
        }
        for briefing_type in briefing_types
    ]
    return (
        {"summary": {"overall_status": "FAIL"}, "results": provider_results},
        {
            "summary": {"overall_status": "FAIL", "api_call_performed_count": 0},
            "results": telegram_results,
        },
    )


def _score_below_threshold(provider: JsonObject) -> bool:
    thresholds = (
        (provider.get("quality_score"), 85),
        (provider.get("quality_review_professional_score"), 88),
        (provider.get("analyst_review_score"), 88),
    )
    return any(isinstance(score, int) and score < minimum for score, minimum in thresholds)
