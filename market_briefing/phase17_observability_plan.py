from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path
import re
from typing import Any, Final

from .errors import MarketBriefingError
from .jsonio import write_json_file
from .phase17_observability_scripts import (
    build_metric_operator_script,
    build_precheck_script,
)
from .phase17_observability_policy_scripts import (
    build_alert_policy_operator_script,
    build_closeout_read_only_script,
    build_lifecycle_operator_script,
    build_runtime_snapshot_script,
)
from .phase17_observability_specs import (
    alert_policy_specs,
    metric_specs,
    recommended_lifecycle,
)


PHASE17_SCHEMA_VERSION: Final = "phase17_observability_plan.v1"
DEFAULT_OUTPUT_DIR: Final = Path("outputs") / "phase17_observability_plan"
PROJECT_ID_PATTERN: Final = re.compile(r"^[a-z][a-z0-9-]{4,28}[a-z0-9]$")
BUCKET_PATTERN: Final = re.compile(r"^[a-z0-9][a-z0-9._-]{1,61}[a-z0-9]$")


class Phase17ObservabilityPlanError(MarketBriefingError):
    """Raised when Phase 17 observability planning input is unsafe."""


def generate_phase17_observability_plan(
    *,
    project_id: str,
    bucket_name: str,
    date_kst: str,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
) -> dict[str, Any]:
    _validate_inputs(
        project_id=project_id,
        bucket_name=bucket_name,
        date_kst=date_kst,
    )
    report_dir = (output_dir / date_kst).resolve()
    report_dir.mkdir(parents=True, exist_ok=True)
    metrics = metric_specs()
    alert_policies = alert_policy_specs()
    report = {
        "schema_version": PHASE17_SCHEMA_VERSION,
        "phase": "phase17_observability_and_retention",
        "date_kst": date_kst,
        "status": "READY_FOR_APPROVAL",
        "project_id": project_id,
        "bucket_name": bucket_name,
        "report_dir": str(report_dir),
        "gcp_mutation_performed": False,
        "operator_approval_required": True,
        "log_metrics": metrics,
        "alert_policy": {
            "status": "recommended_not_applied",
            "policy_count": len(alert_policies),
            "notification_channel_binding": "runtime_argument_required",
            "creation_command_generated": True,
        },
        "retention": {
            "status": "recommended_not_applied",
            "scheduled_outputs_days": 400,
            "telegram_idempotency_days": 400,
            "temporary_prefix_days": 30,
            "apply_command_generated": True,
        },
        "artifacts": {
            "report_json": "phase17_observability_plan.json",
            "report_md": "phase17_observability_plan.md",
            "precheck_script": "gcloud_17_observability_precheck.dry_run.ps1",
            "metric_operator_script": "gcloud_17_create_log_metrics.operator_run.ps1",
            "alert_policy_dir": "alert_policies.recommended",
            "alert_operator_script": (
                "gcloud_17_create_alert_policies.operator_run.ps1"
            ),
            "lifecycle_recommendation": "gcs_lifecycle.recommended.json",
            "lifecycle_operator_script": "gcloud_17_apply_lifecycle.operator_run.ps1",
            "runtime_snapshot_script": "gcloud_17_runtime_snapshot.dry_run.ps1",
            "closeout_script": "gcloud_17_closeout_read_only.dry_run.ps1",
            "closeout_report": "phase17_closeout_report.json",
        },
        "official_references": [
            "https://docs.cloud.google.com/logging/docs/logs-based-metrics/counter-metrics",
            "https://docs.cloud.google.com/monitoring/alerts/policies-in-api",
            "https://docs.cloud.google.com/storage/docs/managing-lifecycles",
        ],
    }
    write_json_file(report_dir / "phase17_observability_plan.json", report)
    write_json_file(
        report_dir / "gcs_lifecycle.recommended.json",
        recommended_lifecycle(),
    )
    alert_dir = report_dir / "alert_policies.recommended"
    for metric, policy in zip(metrics, alert_policies, strict=True):
        write_json_file(alert_dir / f"{metric['name']}.json", policy)
    (report_dir / "gcloud_17_observability_precheck.dry_run.ps1").write_text(
        build_precheck_script(project_id=project_id, bucket_name=bucket_name),
        encoding="utf-8",
    )
    (report_dir / "gcloud_17_create_log_metrics.operator_run.ps1").write_text(
        build_metric_operator_script(project_id=project_id, metrics=metrics),
        encoding="utf-8",
    )
    (
        report_dir / "gcloud_17_create_alert_policies.operator_run.ps1"
    ).write_text(
        build_alert_policy_operator_script(project_id=project_id),
        encoding="utf-8",
    )
    (report_dir / "gcloud_17_apply_lifecycle.operator_run.ps1").write_text(
        build_lifecycle_operator_script(
            project_id=project_id,
            bucket_name=bucket_name,
        ),
        encoding="utf-8",
    )
    snapshot_path = report_dir / "phase17_runtime_snapshot.json"
    (report_dir / "gcloud_17_runtime_snapshot.dry_run.ps1").write_text(
        build_runtime_snapshot_script(
            project_id=project_id,
            bucket_name=bucket_name,
            output_path=snapshot_path,
        ),
        encoding="utf-8",
    )
    (report_dir / "gcloud_17_closeout_read_only.dry_run.ps1").write_text(
        build_closeout_read_only_script(
            project_id=project_id,
            bucket_name=bucket_name,
            date_kst=date_kst,
        ),
        encoding="utf-8",
    )
    write_json_file(
        report_dir / "phase17_closeout_report.json",
        _closeout_placeholder(
            project_id=project_id,
            bucket_name=bucket_name,
            date_kst=date_kst,
            snapshot_path=snapshot_path,
        ),
    )
    (report_dir / "phase17_observability_plan.md").write_text(
        _markdown(report),
        encoding="utf-8",
    )
    return report


def _closeout_placeholder(
    *,
    project_id: str,
    bucket_name: str,
    date_kst: str,
    snapshot_path: Path,
) -> dict[str, Any]:
    return {
        "schema_version": "phase17_closeout_report.v1",
        "phase": "phase17_observability_and_retention_closeout",
        "date_kst": date_kst,
        "status": "NOT_RUN",
        "project_id": project_id,
        "bucket_name": bucket_name,
        "snapshot_path": str(snapshot_path.resolve()),
        "issues": ["operator_actions_not_approved_or_verified"],
        "gcp_mutation_performed": False,
        "telegram_api_call_performed": False,
    }


def _validate_inputs(*, project_id: str, bucket_name: str, date_kst: str) -> None:
    if PROJECT_ID_PATTERN.fullmatch(project_id) is None:
        raise Phase17ObservabilityPlanError("Unsafe or invalid GCP project id.")
    if BUCKET_PATTERN.fullmatch(bucket_name) is None:
        raise Phase17ObservabilityPlanError("Unsafe or invalid GCS bucket name.")
    try:
        date.fromisoformat(date_kst)
    except ValueError as exc:
        raise Phase17ObservabilityPlanError("date_kst must be YYYY-MM-DD.") from exc


def _markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Phase 17 Observability Plan",
        "",
        f"- status: `{report['status']}`",
        f"- project: `{report['project_id']}`",
        f"- bucket: `{report['bucket_name']}`",
        "- GCP mutation performed: `false`",
        "- operator approval required: `true`",
        "",
        "## Log Metrics",
        "",
    ]
    for metric in report["log_metrics"]:
        lines.append(f"- `{metric['name']}`: {metric['description']}")
    lines.extend(
        [
            "",
            (
                "Alert policies are generated without a channel value. "
                "The operator must provide an approved notification-channel resource."
            ),
            (
                "Metric, alert-policy, and lifecycle changes use separate "
                "approval-gated scripts and have not been executed."
            ),
            "",
        ]
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate the Phase 17 observability plan.")
    parser.add_argument("--project-id", required=True)
    parser.add_argument("--bucket-name", required=True)
    parser.add_argument("--date-kst", required=True)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    args = parser.parse_args(argv)
    report = generate_phase17_observability_plan(
        project_id=args.project_id,
        bucket_name=args.bucket_name,
        date_kst=args.date_kst,
        output_dir=args.output_dir,
    )
    print(f"phase17_report_dir: {report['report_dir']}")
    print(f"status: {report['status']}")
    print("gcp_mutation_performed: False")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
