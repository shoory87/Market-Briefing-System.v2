from __future__ import annotations

import json
from pathlib import Path
from typing import Literal, TypeAlias, assert_never

from market_briefing.final_completion_models import (
    CompletionEvidencePaths,
    FinalCompletionReportPayload,
)
from market_briefing.final_completion_report import generate_final_completion_report
from tests.final_completion_v3_test_data import write_v3_evidence

JsonValue: TypeAlias = (
    str | int | bool | None | list["JsonValue"] | dict[str, "JsonValue"]
)


def write_complete_evidence(root: Path) -> CompletionEvidencePaths:
    base = write_required_evidence(root)
    v3 = write_v3_evidence(root)
    return CompletionEvidencePaths(
        phase15bb_closeout=base.phase15bb_closeout,
        phase15bc_campaign=base.phase15bc_campaign,
        phase15bd_plan=base.phase15bd_plan,
        dashboard_build=base.dashboard_build,
        dashboard_readiness=base.dashboard_readiness,
        phase17_observability_plan=base.phase17_observability_plan,
        dashboard_deployment_report=write_json(
            root / "dashboard.json",
            _dashboard_payload(),
        ),
        phase17_closeout_report=write_json(
            root / "phase17.json",
            _phase17_payload(),
        ),
        phase17_admin_alert_closeout_report=write_json(
            root / "admin-alert.json",
            _admin_alert_payload(),
        ),
        dashboard_operations_closeout_report=write_json(
            root / "operations.json",
            _operations_payload(),
        ),
        final_regression_report=write_json(
            root / "regression.json",
            _regression_payload(),
        ),
        phase19_window_report=v3["phase19_window_report"],
        phase19_security_report=v3["phase19_security_report"],
        publication_smoke_report=v3["publication_smoke_report"],
        instagram_smoke_report=v3["instagram_smoke_report"],
        youtube_smoke_report=v3["youtube_smoke_report"],
        subscriber_web_summary=v3["subscriber_web_summary"],
        subscriber_web_pilot_gate=v3["subscriber_web_pilot_gate"],
        subscriber_freshness_closeout=v3["subscriber_freshness_closeout"],
        channel_release_deployment=v3["channel_release_deployment"],
        channel_release_acceptance=v3["channel_release_acceptance"],
    )


def write_required_evidence(
    root: Path,
    *,
    campaign_status: str = "PASS",
) -> CompletionEvidencePaths:
    return CompletionEvidencePaths(
        phase15bb_closeout=write_json(
            root / "phase15bb.json",
            {
                "status": "PASS",
                "safe_job_count": 9,
                "telegram_api_execution": False,
            },
        ),
        phase15bc_campaign=write_json(
            root / "phase15bc.json",
            {
                "briefing_count": 9,
                "summary": {
                    "overall_status": campaign_status,
                    "coverage_complete": True,
                    "telegram_api_call_performed_count": 0,
                },
            },
        ),
        phase15bd_plan=write_json(
            root / "phase15bd.json",
            {"summary": {"overall_status": "READY_FOR_OPERATOR_APPROVAL"}},
        ),
        dashboard_build=write_json(
            root / "dashboard-build.json",
            {"status": "PASS"},
        ),
        dashboard_readiness=write_json(
            root / "dashboard-readiness.json",
            {"status": "READY_FOR_OPERATOR_APPROVAL"},
        ),
        phase17_observability_plan=write_json(
            root / "phase17-plan.json",
            {"status": "READY_FOR_APPROVAL", "gcp_mutation_performed": False},
        ),
    )


def write_json(path: Path, payload: dict[str, JsonValue]) -> Path:
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return path


def read_json(path: Path) -> dict[str, JsonValue]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(payload, dict)
    return payload


def _dashboard_payload() -> dict[str, JsonValue]:
    return {
        "status": "PASS",
        "iap_enabled": True,
        "public_access": False,
        "single_admin_iap_access": True,
        "custom_oauth_configured": True,
    }


def _phase17_payload() -> dict[str, JsonValue]:
    return {
        "status": "PASS",
        "metric_count": 5,
        "alert_policy_count": 5,
        "enabled_alert_policy_count": 5,
        "notification_channel_bound_count": 5,
        "lifecycle_matches_recommendation": True,
        "issues": [],
    }


def _admin_alert_payload() -> dict[str, JsonValue]:
    return {
        "status": "PASS",
        "public_principal_count": 0,
        "alert_policy_count": 5,
        "enabled_alert_policy_count": 5,
        "notification_channel_bound_count": 5,
        "private_admin_alert_sent": True,
        "duplicate_alert_blocked": True,
        "telegram_api_call_count": 1,
    }


def _operations_payload() -> dict[str, JsonValue]:
    return {
        "status": "PASS",
        "operations_enabled": True,
        "custom_role_bound": True,
        "audit_create_only": True,
        "public_principal_count": 0,
        "iap_only_invoker": True,
        "cloud_run_job_count": 9,
        "non_core_live_count": 0,
        "two_step_confirmation_pass": True,
        "audit_log_pass": True,
        "duplicate_send_guard_pass": True,
        "authenticated_pc_mobile_qa_pass": True,
        "sample_operation_pass": True,
        "safety_restore_pass": True,
    }


def _regression_payload() -> dict[str, JsonValue]:
    return {
        "status": "PASS",
        "unittest_passed": True,
        "unittest_count": 1246,
        "sample_validation_passed": True,
        "eval_passed": True,
        "eval_case_count": 70,
        "collector_scope": "operational_credentials",
        "collector_scope_passed": True,
        "collector_operational_credentials_verified": True,
        "collector_ready_count": 21,
        "documentation_sync_passed": True,
    }


def report_with_channel_mismatch(
    root: Path,
    identity: Literal["project", "region", "revision", "traffic", "iap"],
) -> FinalCompletionReportPayload:
    evidence = write_complete_evidence(root)
    acceptance_path = evidence.channel_release_acceptance
    assert acceptance_path is not None
    acceptance = read_json(acceptance_path)
    match identity:
        case "project":
            acceptance["project"] = "different-project"
        case "region":
            acceptance["region"] = "us-central1"
        case "revision":
            acceptance["cloud_run"] = _acceptance_cloud_run("other-revision", 100, True)
        case "traffic":
            acceptance["cloud_run"] = _acceptance_cloud_run(
                "market-briefing-dashboard-00012-xcp", 50, True
            )
        case "iap":
            acceptance["cloud_run"] = _acceptance_cloud_run(
                "market-briefing-dashboard-00012-xcp", 100, False
            )
        case unreachable:
            assert_never(unreachable)
    write_json(acceptance_path, acceptance)
    return generate_final_completion_report(
        evidence=evidence,
        date_kst="2026-08-23",
        output_dir=root / "reports",
    )


def _acceptance_cloud_run(
    revision: str,
    traffic_percent: int,
    iap_only_invoker: bool,
) -> dict[str, JsonValue]:
    return {
        "revision": revision,
        "traffic_percent": traffic_percent,
        "iap_only_invoker": iap_only_invoker,
    }
