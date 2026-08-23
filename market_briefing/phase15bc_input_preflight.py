from __future__ import annotations

from pathlib import Path
from typing import Any

from .collection_promotion import PROMOTED_INPUT_STAGE
from .errors import MarketBriefingError
from .jsonio import load_json_file
from .phase10_sample_dry_run import PHASE10_BRIEFING_TYPES


def evaluate_phase15bc_input_preflight(*, input_dir: Path) -> dict[str, Any]:
    results = [_evaluate_one(input_dir, briefing_type) for briefing_type in PHASE10_BRIEFING_TYPES]
    structural_failures = sum(1 for item in results if item["structural_valid"] is False)
    live_source_ready_count = sum(1 for item in results if item["live_source_ready"] is True)
    if structural_failures:
        status = "FAIL"
    elif live_source_ready_count < len(PHASE10_BRIEFING_TYPES):
        status = "NEEDS_REVIEW"
    else:
        status = "PASS"
    return {
        "status": status,
        "input_dir": str(input_dir),
        "expected_input_count": len(PHASE10_BRIEFING_TYPES),
        "valid_input_count": len(PHASE10_BRIEFING_TYPES) - structural_failures,
        "live_source_ready_count": live_source_ready_count,
        "issue_count": sum(len(item["issue_codes"]) for item in results),
        "live_issue_count": sum(len(item["live_issue_codes"]) for item in results),
        "results": results,
    }


def _evaluate_one(input_dir: Path, briefing_type: str) -> dict[str, Any]:
    input_path = input_dir / briefing_type / "briefing_input.json"
    if not input_path.exists():
        return _result(
            briefing_type=briefing_type,
            input_path=input_path,
            issue_codes=["missing_input"],
        )
    try:
        payload = load_json_file(input_path)
    except MarketBriefingError:
        return _result(
            briefing_type=briefing_type,
            input_path=input_path,
            issue_codes=["invalid_json"],
        )

    issue_codes = _structural_issue_codes(payload, briefing_type)
    if issue_codes:
        return _result(
            briefing_type=briefing_type,
            input_path=input_path,
            issue_codes=issue_codes,
        )
    summary = payload.get("collection_summary", {})
    collector_mode = str(summary.get("collector_mode", "")) if isinstance(summary, dict) else ""
    network_execution = (
        str(summary.get("network_execution", "")) if isinstance(summary, dict) else ""
    )
    live_issue_codes = []
    if collector_mode != "live":
        live_issue_codes.append("collector_mode_not_live")
    if network_execution != "executed":
        live_issue_codes.append("network_not_executed")
    status_counts = summary.get("status_counts", {}) if isinstance(summary, dict) else {}
    collected_count = status_counts.get("collected", 0) if isinstance(status_counts, dict) else 0
    if collector_mode == "live" and network_execution == "executed" and collected_count <= 0:
        live_issue_codes.append("no_collected_source")
    return _result(
        briefing_type=briefing_type,
        input_path=input_path,
        issue_codes=[*issue_codes, *live_issue_codes],
        live_issue_codes=live_issue_codes,
        structural_valid=True,
        live_source_ready=not live_issue_codes,
        collector_mode=collector_mode,
        network_execution=network_execution,
    )


def _structural_issue_codes(payload: dict[str, Any], briefing_type: str) -> list[str]:
    issues = []
    if payload.get("briefing_type") != briefing_type:
        issues.append("briefing_type_mismatch")
    if payload.get("input_stage") != PROMOTED_INPUT_STAGE:
        issues.append("wrong_input_stage")
    for key in ("raw_data", "source_health", "collection_summary"):
        value = payload.get(key)
        if not isinstance(value, dict):
            issues.append(f"missing_{key}")
        elif key != "collection_summary" and not value:
            issues.append(f"empty_{key}")
    manifest_path = payload.get("collection_manifest_path")
    if not isinstance(manifest_path, str) or not manifest_path.strip():
        issues.append("missing_collection_manifest_path")
    summary = payload.get("collection_summary")
    if isinstance(summary, dict):
        source_count = summary.get("source_count")
        if type(source_count) is not int or source_count <= 0:
            issues.append("invalid_source_count")
        status_counts = summary.get("status_counts")
        if not isinstance(status_counts, dict) or not status_counts:
            issues.append("empty_status_counts")
        elif (
            any(type(count) is not int or count < 0 for count in status_counts.values())
            or type(source_count) is not int
            or sum(status_counts.values()) != source_count
        ):
            issues.append("invalid_status_counts")
    return issues


def _result(
    *,
    briefing_type: str,
    input_path: Path,
    issue_codes: list[str],
    live_issue_codes: list[str] | None = None,
    structural_valid: bool = False,
    live_source_ready: bool = False,
    collector_mode: str = "",
    network_execution: str = "",
) -> dict[str, Any]:
    return {
        "briefing_type": briefing_type,
        "input_path": str(input_path),
        "structural_valid": structural_valid,
        "live_source_ready": live_source_ready,
        "collector_mode": collector_mode,
        "network_execution": network_execution,
        "issue_codes": issue_codes,
        "live_issue_codes": live_issue_codes or [],
    }
