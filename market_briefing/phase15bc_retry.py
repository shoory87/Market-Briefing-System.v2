from __future__ import annotations

from pathlib import Path
import shutil
from typing import Any

from .jsonio import load_json_file
from .phase15bc_contract import PHASE15BC_BATCHES, Phase15BCCampaignError


def load_retry_reports(
    batch_dir: Path,
) -> tuple[dict[str, Any], dict[str, Any]]:
    provider_path = batch_dir / "provider_report.json"
    telegram_path = batch_dir / "telegram_report.json"
    if not provider_path.exists() or not telegram_path.exists():
        raise Phase15BCCampaignError(
            "Phase 15BC --retry-failed-only requires saved provider and Telegram reports"
        )
    return load_json_file(provider_path), load_json_file(telegram_path)


def failed_briefing_types(
    provider_report: dict[str, Any],
    configured_briefing_types: tuple[str, ...],
) -> tuple[str, ...]:
    retryable = {
        str(item.get("briefing_type", ""))
        for item in provider_report.get("results", [])
        if isinstance(item, dict)
        and item.get("status") in {"FAIL", "NEEDS_REVIEW"}
    }
    selected = tuple(
        briefing_type
        for briefing_type in configured_briefing_types
        if briefing_type in retryable
    )
    if not selected:
        raise Phase15BCCampaignError(
            "Phase 15BC saved batch has no non-PASS briefing to retry"
        )
    return selected


def reset_failed_type_artifacts(
    *,
    report_dir: Path,
    batch_dir: Path,
    date_kst: str,
    briefing_types: tuple[str, ...],
) -> None:
    expected_batch_dir = (report_dir / "batches" / batch_dir.name).resolve()
    if (
        batch_dir.name not in dict(PHASE15BC_BATCHES)
        or batch_dir.resolve() != expected_batch_dir
    ):
        raise Phase15BCCampaignError(
            "Phase 15BC refused to reset retry artifacts outside its batch directory"
        )
    for child_name in ("provider", "telegram"):
        date_dir = batch_dir / child_name / date_kst
        for briefing_type in briefing_types:
            target = date_dir / briefing_type
            if target.exists():
                shutil.rmtree(target)


def merge_child_reports(
    previous: dict[str, Any],
    latest: dict[str, Any],
    briefing_types: tuple[str, ...],
    *,
    telegram: bool,
) -> dict[str, Any]:
    merged_by_type = {
        str(item.get("briefing_type", "")): item
        for report in (previous, latest)
        for item in report.get("results", [])
        if isinstance(item, dict)
    }
    results = [
        merged_by_type[briefing_type]
        for briefing_type in briefing_types
        if briefing_type in merged_by_type
    ]
    status_counts = {
        status: sum(1 for item in results if item.get("status") == status)
        for status in ("PASS", "NEEDS_REVIEW", "FAIL")
    }
    if status_counts["FAIL"]:
        overall_status = "FAIL"
    elif status_counts["NEEDS_REVIEW"]:
        overall_status = "NEEDS_REVIEW"
    else:
        overall_status = "PASS"
    merged = dict(previous)
    merged.update(
        {
            key: value
            for key, value in latest.items()
            if key not in {"results", "summary"}
        }
    )
    summary = dict(previous.get("summary", {}))
    summary.update(latest.get("summary", {}))
    summary["overall_status"] = overall_status
    summary["status_counts"] = status_counts
    if telegram:
        summary["success_count"] = status_counts["PASS"]
        summary["failure_count"] = status_counts["FAIL"]
        summary["api_call_performed_count"] = sum(
            1 for item in results if item.get("api_call_performed") is True
        )
        summary["operator_review_required_count"] = sum(
            1 for item in results if item.get("operator_review_required") is True
        )
        summary["manifest_schema_failure_count"] = sum(
            1 for item in results if item.get("manifest_schema_valid") is False
        )
        summary["secret_exposure_count"] = sum(
            1 for item in results if item.get("secret_value_exposed") is True
        )
        summary["dispatch_decision_counts"] = _value_counts(
            results,
            "dispatch_decision",
        )
        summary["dispatch_status_counts"] = _value_counts(
            results,
            "dispatch_status",
        )
    else:
        summary["success_count"] = sum(
            1 for item in results if item.get("success") is True
        )
        summary["phase12_required_count"] = sum(
            1 for item in results if item.get("phase12_required") is True
        )
        summary["llm_limit_summary"] = _aggregate_result_limits(results)
    merged["summary"] = summary
    merged["results"] = results
    return merged


def _aggregate_result_limits(results: list[dict[str, Any]]) -> dict[str, int]:
    totals: dict[str, int] = {}
    for result in results:
        values = result.get("llm_limit_summary")
        if not isinstance(values, dict):
            continue
        for key, value in values.items():
            if isinstance(value, int):
                totals[str(key)] = totals.get(str(key), 0) + value
    return totals


def _value_counts(
    results: list[dict[str, Any]],
    key: str,
) -> dict[str, int]:
    counts: dict[str, int] = {}
    for result in results:
        value = str(result.get(key, "")).strip()
        if value:
            counts[value] = counts.get(value, 0) + 1
    return counts
