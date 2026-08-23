from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path
from typing import Any, Final, Literal, TypedDict

from .errors import MarketBriefingError
from .jsonio import load_json_file, write_json_file
from .phase17_observability_specs import (
    alert_policy_specs,
    metric_specs,
    recommended_lifecycle,
)


SCHEMA_VERSION: Final = "phase17_closeout_report.v1"
DEFAULT_OUTPUT_DIR: Final = Path("outputs") / "phase17_observability_closeout"


class Phase17CloseoutError(MarketBriefingError):
    """Raised when Phase 17 closeout input cannot be validated."""


class Phase17CloseoutReport(TypedDict):
    schema_version: str
    phase: str
    date_kst: str
    status: Literal["PASS", "NEEDS_REVIEW", "FAIL"]
    project_id: str
    bucket_name: str
    snapshot_path: str
    metric_count: int
    alert_policy_count: int
    enabled_alert_policy_count: int
    notification_channel_bound_count: int
    lifecycle_matches_recommendation: bool
    issues: list[str]
    gcp_mutation_performed: bool
    telegram_api_call_performed: bool


def verify_phase17_observability_closeout(
    *,
    snapshot_path: Path,
    project_id: str,
    bucket_name: str,
    date_kst: str,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
) -> Phase17CloseoutReport:
    _validate_date(date_kst)
    snapshot = load_json_file(snapshot_path)
    metrics = _string_set(snapshot.get("log_metric_names"))
    expected_metrics = {item["name"] for item in metric_specs()}
    policies = _policy_map(snapshot.get("alert_policies"))
    expected_policies = {
        str(item["displayName"]) for item in alert_policy_specs()
    }
    matched_policies = [
        policies[name] for name in expected_policies if name in policies
    ]
    lifecycle_matches = snapshot.get("lifecycle") == recommended_lifecycle()
    issues = _collect_issues(
        snapshot=snapshot,
        project_id=project_id,
        bucket_name=bucket_name,
        metrics=metrics,
        expected_metrics=expected_metrics,
        policies=policies,
        expected_policies=expected_policies,
        lifecycle_matches=lifecycle_matches,
    )
    status = _status(issues)
    report: Phase17CloseoutReport = {
        "schema_version": SCHEMA_VERSION,
        "phase": "phase17_observability_and_retention_closeout",
        "date_kst": date_kst,
        "status": status,
        "project_id": project_id,
        "bucket_name": bucket_name,
        "snapshot_path": str(snapshot_path.resolve()),
        "metric_count": len(expected_metrics.intersection(metrics)),
        "alert_policy_count": len(expected_policies.intersection(policies)),
        "enabled_alert_policy_count": sum(
            bool(item.get("enabled")) for item in matched_policies
        ),
        "notification_channel_bound_count": sum(
            _channel_count(item) > 0 for item in matched_policies
        ),
        "lifecycle_matches_recommendation": lifecycle_matches,
        "issues": issues,
        "gcp_mutation_performed": False,
        "telegram_api_call_performed": False,
    }
    report_dir = (output_dir / date_kst).resolve()
    report_dir.mkdir(parents=True, exist_ok=True)
    write_json_file(report_dir / "phase17_closeout_report.json", report)
    (report_dir / "phase17_closeout_report.md").write_text(
        _markdown(report),
        encoding="utf-8",
    )
    return report


def _collect_issues(
    *,
    snapshot: dict[str, Any],
    project_id: str,
    bucket_name: str,
    metrics: set[str],
    expected_metrics: set[str],
    policies: dict[str, dict[str, Any]],
    expected_policies: set[str],
    lifecycle_matches: bool,
) -> list[str]:
    issues: list[str] = []
    if snapshot.get("project_id") != project_id:
        issues.append("project_mismatch")
    if snapshot.get("bucket_name") != bucket_name:
        issues.append("bucket_mismatch")
    if snapshot.get("gcp_mutation_performed") is not False:
        issues.append("unsafe_gcp_mutation_flag")
    if snapshot.get("telegram_api_call_performed") is not False:
        issues.append("unsafe_telegram_api_flag")
    if not expected_metrics.issubset(metrics):
        issues.append("log_metric_coverage_incomplete")
    if not expected_policies.issubset(policies):
        issues.append("alert_policy_coverage_incomplete")
    matched = [policies[name] for name in expected_policies if name in policies]
    if any(item.get("enabled") is not True for item in matched):
        issues.append("alert_policy_not_enabled")
    if len(matched) != len(expected_policies) or any(
        _channel_count(item) < 1 for item in matched
    ):
        issues.append("notification_channel_binding_incomplete")
    if not lifecycle_matches:
        issues.append("lifecycle_policy_mismatch")
    return issues


def _status(
    issues: list[str],
) -> Literal["PASS", "NEEDS_REVIEW", "FAIL"]:
    fatal = {
        "project_mismatch",
        "bucket_mismatch",
        "unsafe_gcp_mutation_flag",
        "unsafe_telegram_api_flag",
    }
    if fatal.intersection(issues):
        return "FAIL"
    return "NEEDS_REVIEW" if issues else "PASS"


def _string_set(value: Any) -> set[str]:
    if not isinstance(value, list):
        return set()
    return {item for item in value if isinstance(item, str)}


def _policy_map(value: Any) -> dict[str, dict[str, Any]]:
    if not isinstance(value, list):
        return {}
    policies: dict[str, dict[str, Any]] = {}
    for item in value:
        if not isinstance(item, dict):
            continue
        name = item.get("display_name")
        if isinstance(name, str):
            policies[name] = item
    return policies


def _channel_count(policy: dict[str, Any]) -> int:
    value = policy.get("notification_channel_count")
    return value if isinstance(value, int) and value >= 0 else 0


def _validate_date(date_kst: str) -> None:
    try:
        date.fromisoformat(date_kst)
    except ValueError as exc:
        raise Phase17CloseoutError("date_kst must be YYYY-MM-DD.") from exc


def _markdown(report: Phase17CloseoutReport) -> str:
    issues = ", ".join(report["issues"]) if report["issues"] else "none"
    return "\n".join(
        [
            "# Phase 17 Observability Closeout",
            "",
            f"- status: `{report['status']}`",
            f"- metrics: `{report['metric_count']}/5`",
            f"- alert policies: `{report['alert_policy_count']}/5`",
            (
                "- notification channels bound: "
                f"`{report['notification_channel_bound_count']}/5`"
            ),
            (
                "- lifecycle matches recommendation: "
                f"`{str(report['lifecycle_matches_recommendation']).lower()}`"
            ),
            f"- issues: `{issues}`",
            "- GCP mutation performed by verifier: `false`",
            "- Telegram API called by verifier: `false`",
            "",
        ]
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Verify Phase 17 from a read-only GCP runtime snapshot."
    )
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--project-id", required=True)
    parser.add_argument("--bucket-name", required=True)
    parser.add_argument("--date-kst", required=True)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    args = parser.parse_args(argv)
    report = verify_phase17_observability_closeout(
        snapshot_path=args.snapshot,
        project_id=args.project_id,
        bucket_name=args.bucket_name,
        date_kst=args.date_kst,
        output_dir=args.output_dir,
    )
    print(f"status: {report['status']}")
    print(f"issues: {report['issues']}")
    print("gcp_mutation_performed: False")
    print("telegram_api_call_performed: False")
    return 0 if report["status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
