from __future__ import annotations

import json
from pathlib import Path
from typing import TypeAlias


JsonValue: TypeAlias = (
    str | int | bool | None | list["JsonValue"] | dict[str, "JsonValue"]
)


def write_v3_evidence(root: Path) -> dict[str, Path]:
    payloads = {
        "phase19_window_report": _phase19_window(),
        "phase19_security_report": _phase19_security(),
        "publication_smoke_report": _publication(),
        "instagram_smoke_report": _instagram(),
        "youtube_smoke_report": _youtube(),
        "subscriber_web_summary": _subscriber_summary(),
        "subscriber_web_pilot_gate": _subscriber_pilot(),
        "subscriber_freshness_closeout": _freshness(),
        "channel_release_deployment": _channel_deployment(),
        "channel_release_acceptance": _channel_acceptance(),
    }
    return {
        name: _write_json(root / f"{name}.json", payload)
        for name, payload in payloads.items()
    }


def _write_json(path: Path, payload: dict[str, JsonValue]) -> Path:
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return path


def _phase19_window() -> dict[str, JsonValue]:
    return {
        "schema_version": "phase15h_first_window_verification.v1",
        "strict_after_window": True,
        "telegram_api_execution": False,
        "summary": {
            "overall_status": "PASS",
            "job_count": 3,
            "pass_count": 3,
            "telegram_api_call_performed_count": 0,
            "missing_scheduled_manifest_count": 0,
            "missing_durable_manifest_count": 0,
        },
    }


def _phase19_security() -> dict[str, JsonValue]:
    return {
        "schema_version": "phase15i_pre_live_security_gate.v1",
        "telegram_api_execution": False,
        "summary": {
            "overall_status": "PASS",
            "check_count": 5,
            "secret_finding_count": 0,
            "broad_live_ready": True,
        },
    }


def _publication() -> dict[str, JsonValue]:
    return {
        "schema_version": "publication_phase_a_container_smoke.v1",
        "status": "PASS",
        "external_publication_count": 0,
        "gcp_mutation_count": 0,
        "telegram_api_call_count": 0,
        "pdf_signature_valid": True,
    }


def _instagram() -> dict[str, JsonValue]:
    return {
        "schema_version": "instagram_phase_b_container_smoke.v1",
        "status": "PASS",
        "external_publication_count": 0,
        "gcp_mutation_count": 0,
        "instagram_api_call_count": 0,
        "telegram_api_call_count": 0,
    }


def _youtube() -> dict[str, JsonValue]:
    return {
        "schema_version": "youtube_phase_c_container_smoke.v1",
        "status": "PASS",
        "observed_external_target_count": 0,
        "gcp_mutation_count": 0,
        "instagram_api_call_count": 0,
        "telegram_api_call_count": 0,
        "youtube_api_call_count": 0,
    }


def _subscriber_summary() -> dict[str, JsonValue]:
    return {
        "schema_version": "subscriber_web_goal_stage_refresh.v4",
        "focused_unittest": {"status": "PASS"},
        "full_unittest": {"status": "PASS"},
        "in_process_web_core_smoke": {
            "status": "PASS",
            "gcp_mutation_count": 0,
            "external_publication_count": 0,
            "telegram_api_call_count": 0,
            "email_api_call_count": 0,
            "payment_api_call_count": 0,
        },
    }


def _subscriber_pilot() -> dict[str, JsonValue]:
    status = "RUNAPP_PILOT_PASS_CUSTOM_EDGE_PENDING"
    execution = "RUNAPP_PUBLIC_WEB_AND_APP_HOST_BROWSER_PASS_CUSTOM_EDGE_NOT_EXECUTED"
    return {
        "schema_version": "subscriber_web_stage6_pilot_rollout_gate.v1",
        "status": status,
        "pilot_execution_status": execution,
        "telegram_send_count": 0,
        "cloud_or_public_rollout": "RUNAPP_PILOT_PASS_CUSTOM_EDGE_NOT_EXECUTED",
    }


def _freshness() -> dict[str, JsonValue]:
    return {
        "schema_version": "subscriber_freshness_pilot_closeout.v1",
        "status": "CLOSED_VERIFIED",
        "postcondition_evidence": {
            "legacy_scheduler_count": 9,
            "pilot_scheduler_count": 0,
            "pilot_core_invoker_binding_count": 0,
            "pilot_environment_setting_count": 0,
            "pilot_storage_binding_count": 0,
            "pilot_prefix_object_count": 0,
            "pilot_service_account_describe_exit_code": 1,
            "core_ready": True,
        },
        "side_effect_boundaries": {
            "legacy_scheduler_mutation": False,
            "admin_alert_pubsub_mutation": False,
            "telegram_or_external_delivery": False,
            "secret_value_read_or_output": False,
            "custom_domain_or_edge_mutation": False,
        },
    }


def _channel_deployment() -> dict[str, JsonValue]:
    return {
        "schema_version": "channel_release_queue_deployment.v1",
        "date_kst": "2026-08-23",
        "project": "marketsignalnote-v2",
        "region": "asia-northeast3",
        "cloud_build": {"status": "SUCCESS"},
        "cloud_run": {
            "revision": "market-briefing-dashboard-00012-xcp",
            "traffic_percent": 100,
            "ready": True,
            "image_digest_matches": True,
            "iap_only_invoker": True,
            "actions_enabled": False,
        },
        "storage_iam": {
            "role": "roles/storage.objectCreator",
            "release_prefix_condition_exact": True,
            "audit_recovery_prefix_condition_exact": True,
            "bucket_wide_object_viewer_preserved": True,
            "new_project_role_grants": 0,
        },
        "iap_browser_qa": {
            "accessor_count": 1,
            "authenticated_dashboard_rendered": True,
            "library_release_status_visible": True,
            "manual_review_panel_visible": True,
            "review_request_submitted": False,
        },
        "side_effect_boundaries": {
            "telegram_or_external_channel_publish": False,
            "subscriber_scheduler_or_pubsub_mutation": False,
            "secret_value_read_or_output": False,
        },
    }


def _channel_acceptance() -> dict[str, JsonValue]:
    return {
        "schema_version": "channel_release_queue_production_acceptance.v1",
        "date_kst": "2026-08-23",
        "project": "marketsignalnote-v2",
        "region": "asia-northeast3",
        "cloud_run": {
            "revision": "market-briefing-dashboard-00012-xcp",
            "traffic_percent": 100,
            "iap_only_invoker": True,
        },
        "publication": {"asset_checksums_unchanged": True},
        "browser_flow": {
            "iap_authenticated": True,
            "release_states": ["NEEDS_REVIEW", "APPROVED", "REVIEW_RESET"],
            "final_state": "REVIEW_RESET",
            "external_publish_action_submitted": False,
        },
        "gcs_records": {
            "release_record_count": 3,
            "release_checksum_count": 1,
            "audit_record_count": 3,
            "audit_status": "accepted",
            "audit_recovery_record_count": 0,
        },
        "side_effect_boundaries": {
            "telegram_or_external_channel_publish": False,
            "scheduler_count_before": 9,
            "scheduler_count_after": 9,
            "goal_related_pubsub_topic_count": 0,
            "secret_value_read_or_output": False,
        },
    }
