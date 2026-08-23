from __future__ import annotations

from pathlib import Path
from typing import Any

from .jsonio import load_json_file
from .json_types import JsonValue
from .phase10_sample_dry_run import PHASE10_BRIEFING_TYPES
from .phase15bc_child_reports import combine_child_result, failed_child_reports
from .phase15bc_contract import PHASE15BC_BATCHES, PHASE15BC_REPORT_SCHEMA_VERSION
from .phase15bc_rendering import render_markdown


def load_saved_batch_reports(report_dir: Path) -> list[dict[str, Any]]:
    reports = []
    for batch_id, _ in PHASE15BC_BATCHES:
        batch_dir = report_dir / "batches" / batch_id
        provider_path = batch_dir / "provider_report.json"
        telegram_path = batch_dir / "telegram_report.json"
        if not provider_path.exists() or not telegram_path.exists():
            continue
        reports.append(
            build_batch_report(
                batch_id=batch_id,
                provider_report=load_json_file(provider_path),
                telegram_report=load_json_file(telegram_path),
            )
        )
    return reports


def build_batch_report(
    *,
    batch_id: str,
    provider_report: dict[str, Any],
    telegram_report: dict[str, Any],
) -> dict[str, Any]:
    raw_telegram_items = telegram_report.get("results", [])
    telegram_items = (
        [item for item in raw_telegram_items if isinstance(item, dict)]
        if isinstance(raw_telegram_items, list)
        else []
    )
    telegram_by_type = {
        str(item.get("briefing_type", "")): item
        for item in telegram_items
    }
    raw_provider_items = provider_report.get("results", [])
    provider_items = (
        [item for item in raw_provider_items if isinstance(item, dict)]
        if isinstance(raw_provider_items, list)
        else []
    )
    provider_types = {str(item.get("briefing_type", "")) for item in provider_items}
    provider_summary_status = _summary_status(provider_report)
    telegram_summary_status = _summary_status(telegram_report)
    summary = telegram_report.get("summary", {})
    summary_api_count = (
        summary.get("api_call_performed_count") if isinstance(summary, dict) else None
    )
    provider_statuses = {str(item.get("status", "")) for item in provider_items}
    telegram_statuses = {str(item.get("status", "")) for item in telegram_items}
    batch_hard_gate_failed = (
        not _results_structure_valid(raw_provider_items)
        or not _results_structure_valid(raw_telegram_items)
        or len(telegram_by_type) != len(telegram_items)
        or len(provider_types) != len(provider_items)
        or provider_summary_status is None
        or telegram_summary_status is None
        or (provider_summary_status == "FAIL" and "FAIL" not in provider_statuses)
        or (telegram_summary_status == "FAIL" and "FAIL" not in telegram_statuses)
        or type(summary_api_count) is not int
        or summary_api_count != 0
    )
    batch_needs_review = (
        provider_summary_status == "NEEDS_REVIEW"
        and not provider_statuses.intersection({"NEEDS_REVIEW", "FAIL"})
    ) or (
        telegram_summary_status == "NEEDS_REVIEW"
        and not telegram_statuses.intersection({"NEEDS_REVIEW", "FAIL"})
    )
    results = []
    for provider in provider_items:
        briefing_type = str(provider.get("briefing_type", ""))
        telegram = telegram_by_type.get(briefing_type, {})
        results.append(
            combine_child_result(
                provider=provider,
                telegram=telegram,
                batch_hard_gate_failed=batch_hard_gate_failed,
                batch_needs_review=batch_needs_review,
            )
        )
    for telegram in telegram_items:
        briefing_type = str(telegram.get("briefing_type", ""))
        if briefing_type not in provider_types:
            results.append(
                combine_child_result(
                    provider={"briefing_type": briefing_type, "status": "FAIL"},
                    telegram=telegram,
                    batch_hard_gate_failed=True,
                    batch_needs_review=False,
                )
            )
    return {"batch_id": batch_id, "results": results}


def _summary_status(report: dict[str, Any]) -> str | None:
    summary = report.get("summary")
    if not isinstance(summary, dict):
        return None
    status = summary.get("overall_status")
    if not isinstance(status, str):
        return None
    return status if status in {"PASS", "NEEDS_REVIEW", "FAIL"} else None


def _results_structure_valid(items: JsonValue) -> bool:
    return isinstance(items, list) and all(isinstance(item, dict) for item in items)


def build_campaign_report(
    *,
    date_kst: str,
    input_dir: Path,
    output_dir: Path,
    report_dir: Path,
    batch_reports: list[dict[str, Any]],
) -> dict[str, Any]:
    results = [result for item in batch_reports for result in item["results"]]
    completed_batch_ids = [str(item["batch_id"]) for item in batch_reports]
    briefing_types = [str(item.get("briefing_type", "")) for item in results]
    missing_briefing_types = sorted(set(PHASE10_BRIEFING_TYPES) - set(briefing_types))
    duplicate_briefing_types = sorted(
        {briefing_type for briefing_type in briefing_types if briefing_types.count(briefing_type) > 1}
    )
    coverage_complete = (
        len(briefing_types) == len(PHASE10_BRIEFING_TYPES)
        and not missing_briefing_types
        and not duplicate_briefing_types
    )
    status_counts = {
        status: sum(1 for item in results if item.get("status") == status)
        for status in ("PASS", "NEEDS_REVIEW", "FAIL")
    }
    if len(completed_batch_ids) < len(PHASE15BC_BATCHES):
        overall_status = "IN_PROGRESS"
    elif not coverage_complete:
        overall_status = "FAIL"
    elif status_counts["FAIL"]:
        overall_status = "FAIL"
    elif status_counts["NEEDS_REVIEW"]:
        overall_status = "NEEDS_REVIEW"
    else:
        overall_status = "PASS"
    return {
        "schema_version": PHASE15BC_REPORT_SCHEMA_VERSION,
        "phase": "phase15bc_nine_briefing_campaign",
        "date_kst": date_kst,
        "input_dir": str(input_dir),
        "output_dir": str(output_dir),
        "report_dir": str(report_dir),
        "completed_batch_ids": completed_batch_ids,
        "briefing_count": len(results),
        "briefing_types": briefing_types,
        "summary": {
            "overall_status": overall_status,
            "status_counts": status_counts,
            "coverage_complete": coverage_complete,
            "missing_briefing_types": missing_briefing_types,
            "duplicate_briefing_types": duplicate_briefing_types,
            "llm_limit_summary": _aggregate_llm_limits(results),
            "required_artifacts_complete_count": sum(
                1 for item in results if item.get("required_artifacts_complete") is True
            ),
            "phase12_required_count": sum(
                1 for item in results if item.get("phase12_required") is True
            ),
            "final_safety_failure_count": sum(
                1 for item in results if item.get("final_safety_issue_codes")
            ),
            "telegram_schema_failure_count": sum(
                1 for item in results if item.get("telegram_manifest_schema_valid") is not True
            ),
            "telegram_api_call_performed_count": sum(
                1 for item in results if item.get("telegram_api_call_performed") is True
            ),
        },
        "results": results,
    }


def _aggregate_llm_limits(results: list[dict[str, Any]]) -> dict[str, int]:
    summary: dict[str, int] = {}
    for result in results:
        values = result.get("llm_limit_summary", {})
        if not isinstance(values, dict):
            continue
        for key, value in values.items():
            if isinstance(value, int):
                summary[str(key)] = summary.get(str(key), 0) + value
    return summary
