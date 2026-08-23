from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from .phase10_sample_dry_run import PHASE10_BRIEFING_TYPES
from .phase15bb_closeout import (
    Phase15BBCloseoutError,
    assert_phase15bb_closeout_pass,
)
from .phase15bc_contract import PHASE15BC_REPORT_SCHEMA_VERSION


@dataclass(frozen=True, slots=True)
class Phase15BDEvidence:
    campaign: dict[str, Any]
    closeout: dict[str, Any]
    closeout_report_path: Path
    security: dict[str, Any]
    campaign_date: date
    closeout_date: date
    security_date: date
    rollout_date: date


def build_phase15bd_checks(evidence: Phase15BDEvidence) -> list[dict[str, Any]]:
    return [
        _campaign_check(evidence),
        _closeout_check(evidence),
        _security_check(evidence),
    ]


def _campaign_check(evidence: Phase15BDEvidence) -> dict[str, Any]:
    payload = evidence.campaign
    summary = payload.get("summary", {})
    results = payload.get("results", [])
    briefing_types = payload.get("briefing_types", [])
    expected_types = set(PHASE10_BRIEFING_TYPES)
    actual_types = {
        str(item.get("briefing_type", ""))
        for item in results
        if isinstance(item, dict)
    } if isinstance(results, list) else set()
    contract_valid = (
        payload.get("schema_version") == PHASE15BC_REPORT_SCHEMA_VERSION
        and payload.get("phase") == "phase15bc_nine_briefing_campaign"
        and isinstance(summary, dict)
        and isinstance(results, list)
    )
    embedded_closeout = payload.get("phase15bb_closeout")
    provenance_fields = (
        "schema_version",
        "phase",
        "date_kst",
        "status",
        "issue_codes",
        "safe_job_count",
        "gcp_mutation_performed",
        "telegram_api_execution",
    )
    provenance_valid = (
        isinstance(embedded_closeout, dict)
        and all(
            embedded_closeout.get(field) == evidence.closeout.get(field)
            for field in provenance_fields
        )
    )
    campaign_pass = (
        contract_valid
        and provenance_valid
        and summary.get("overall_status") == "PASS"
        and summary.get("coverage_complete") is True
        and summary.get("status_counts") == {"PASS": 9, "NEEDS_REVIEW": 0, "FAIL": 0}
        and payload.get("briefing_count") == 9
        and payload.get("completed_batch_ids") == ["batch-1", "batch-2", "batch-3"]
        and isinstance(briefing_types, list)
        and len(briefing_types) == len(expected_types)
        and {str(item) for item in briefing_types} == expected_types
        and len(results) == len(expected_types)
        and len(actual_types) == len(results)
        and actual_types == expected_types
        and summary.get("required_artifacts_complete_count") == 9
        and summary.get("final_safety_failure_count") == 0
        and summary.get("telegram_schema_failure_count") == 0
        and summary.get("telegram_api_call_performed_count") == 0
        and all(
            isinstance(item, dict)
            and item.get("status") == "PASS"
            and item.get("required_artifacts_complete") is True
            and not item.get("final_safety_issue_codes")
            and item.get("telegram_manifest_schema_valid") is True
            and item.get("telegram_api_call_performed") is False
            for item in results
        )
    )
    issues = []
    status = "PASS"
    if not contract_valid:
        status = "FAIL"
        issues.append(_issue("phase15bc_contract_invalid"))
    elif not provenance_valid:
        status = "NEEDS_REVIEW"
        issues.append(_issue("phase15bc_closeout_provenance_missing"))
    elif not campaign_pass:
        status = "NEEDS_REVIEW"
        issues.append(_issue("phase15bc_campaign_not_pass"))
    if evidence.campaign_date > evidence.rollout_date:
        status = "FAIL"
        issues.append(_issue("phase15bc_evidence_after_rollout_date"))
    return {"name": "phase15bc_campaign", "status": status, "issues": issues}


def _closeout_check(evidence: Phase15BDEvidence) -> dict[str, Any]:
    issues = []
    try:
        assert_phase15bb_closeout_pass(
            evidence.closeout_report_path,
            minimum_date_kst=evidence.campaign_date.isoformat(),
        )
    except Phase15BBCloseoutError:
        issues.append(_issue("phase15bb_closeout_not_pass"))
    if evidence.closeout_date > evidence.rollout_date:
        issues.append(_issue("phase15bb_evidence_after_rollout_date"))
    return {
        "name": "phase15bb_runtime_closeout",
        "status": "PASS" if not issues else "FAIL",
        "issues": issues,
    }


def _security_check(evidence: Phase15BDEvidence) -> dict[str, Any]:
    payload = evidence.security
    summary = payload.get("summary", {})
    contract_valid = (
        payload.get("schema_version") == "phase15i_pre_live_security_gate.v1"
        and payload.get("phase") == "phase15i_pre_live_security_gate"
        and isinstance(summary, dict)
        and payload.get("gcp_execution") is False
        and payload.get("telegram_api_execution") is False
    )
    issues = []
    status = "PASS"
    if not contract_valid:
        status = "FAIL"
        issues.append(_issue("phase15i_contract_invalid"))
    elif summary.get("secret_finding_count") != 0:
        status = "FAIL"
        issues.append(_issue("secret_finding_present"))
    elif summary.get("overall_status") != "PASS" or summary.get("broad_live_ready") is not True:
        status = "NEEDS_REVIEW"
        issues.append(_issue("phase15i_security_gate_not_pass"))
    if evidence.security_date < evidence.closeout_date:
        status = "NEEDS_REVIEW" if status == "PASS" else status
        issues.append(_issue("stale_pre_live_security_evidence"))
    if evidence.security_date > evidence.rollout_date:
        status = "FAIL"
        issues.append(_issue("phase15i_evidence_after_rollout_date"))
    return {"name": "phase15i_pre_live_security", "status": status, "issues": issues}


def _issue(code: str) -> dict[str, str]:
    return {"code": code}
