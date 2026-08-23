from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from market_briefing.phase11_live_llm_dry_run import REQUIRED_ARTIFACTS
from market_briefing.phase10_sample_dry_run import PHASE10_BRIEFING_TYPES


PHASE15BC_BATCH_1 = (
    "morning_briefing",
    "morning_intraday_briefing",
    "after_hours_briefing",
)


def write_inputs(
    input_dir: Path,
    *,
    collector_mode: str = "live",
    network_execution: str = "executed",
) -> None:
    for briefing_type in PHASE10_BRIEFING_TYPES:
        path = input_dir / briefing_type / "briefing_input.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "fixture_id": f"preflight_{briefing_type}",
            "input_stage": "phase7_collection_promoted_input",
            "as_of_kst": "2026-07-20 10:30",
            "briefing_type": briefing_type,
            "timezone": "Asia/Seoul",
            "delivery_schedule": {},
            "raw_data": {"events": [{"source_id": "fixture_source"}]},
            "analysis_input": {},
            "expected_evidence_pack": {},
            "source_health": {"fixture_source": {"status": "collected"}},
            "collection_manifest_path": "collection_manifest.json",
            "collection_summary": {
                "collector_mode": collector_mode,
                "network_execution": network_execution,
                "source_count": 1,
                "status_counts": {"collected": 1},
            },
        }
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def write_closeout_report(
    path: Path,
    *,
    date_kst: str = "2026-07-21",
    status: str = "PASS",
) -> None:
    payload = {
        "schema_version": "phase15bb_closeout_report.v1",
        "phase": "phase15bb_closeout",
        "date_kst": date_kst,
        "status": status,
        "issue_codes": [] if status == "PASS" else ["closeout_failed"],
        "safe_job_count": 9 if status == "PASS" else 0,
        "gcp_mutation_performed": False,
        "telegram_api_execution": False,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def provider_report(briefing_types: tuple[str, ...]) -> dict[str, Any]:
    return {
        "summary": {
            "overall_status": "PASS",
            "status_counts": {"PASS": len(briefing_types), "NEEDS_REVIEW": 0, "FAIL": 0},
            "llm_limit_summary": {},
        },
        "results": [
            {
                "briefing_type": briefing_type,
                "status": "PASS",
                "success": True,
                "quality_score": 95,
                "quality_review_professional_score": 92,
                "analyst_review_score": 93,
                "professional_quality_score": 93,
                "phase12_required": False,
                "source_gap_codes": [],
                "final_safety_issue_codes": [],
                "required_artifacts": {name: True for name in REQUIRED_ARTIFACTS},
                "llm_limit_summary": {},
            }
            for briefing_type in briefing_types
        ],
    }


def telegram_report(briefing_types: tuple[str, ...]) -> dict[str, Any]:
    return {
        "summary": {
            "overall_status": "PASS",
            "status_counts": {"PASS": len(briefing_types), "NEEDS_REVIEW": 0, "FAIL": 0},
            "api_call_performed_count": 0,
        },
        "results": [
            {
                "briefing_type": briefing_type,
                "status": "PASS",
                "send_mode": "dry_run",
                "dispatch_decision": (
                    "do_not_send" if briefing_type == "after_hours_briefing" else "ready_to_send"
                ),
                "dispatch_status": "skipped",
                "api_call_performed": False,
                "secret_value_exposed": False,
                "manifest_schema_valid": True,
                "policy_match": True,
            }
            for briefing_type in briefing_types
        ],
    }
