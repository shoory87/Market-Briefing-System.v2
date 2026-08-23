from __future__ import annotations

from pathlib import Path
from typing import Any

from .automation import AutomationSchedule, build_automation_plan
from .config import RuntimeConfig
from .errors import MarketBriefingError
from .jsonio import load_json_file, write_json_file
from .market_calendar import MarketCalendar


PHASE15AD_REPORT_SCHEMA_VERSION = "phase15ad_live_canary_plan.v1"
PHASE15AD_VERIFICATION_SCHEMA_VERSION = "phase15ad_live_canary_verification.v1"
PHASE15AD_DEFAULT_OUTPUT_DIR = Path("outputs") / "phase15ad_live_canary_plan"
PHASE15AD_STAGE = "phase15ad_limited_telegram_live_canary_plan"
PHASE15AD_VERIFICATION_STAGE = "phase15ad_limited_telegram_live_canary_verification"
PHASE15AD_DEFAULT_TARGET_BRIEFING = "morning_intraday_briefing"
PHASE15AD_DEFAULT_PHASE15H_REPORT = Path(
    "outputs/phase15ac_afternoon_provider_rerun_plan/2026-06-19/"
    "phase15h_first_window_verification_report.json"
)
PHASE15AD_DEFAULT_PHASE15I_REPORT = Path(
    "outputs/phase15ac_afternoon_provider_rerun_plan/2026-06-19/"
    "phase15i_pre_live_security_gate_report.json"
)


class Phase15ADLiveCanaryPlanError(MarketBriefingError):
    """Raised when Phase 15AD live canary planning cannot be prepared."""


class Phase15ADLiveCanaryVerificationError(MarketBriefingError):
    """Raised when Phase 15AD live canary verification cannot be prepared."""


def generate_phase15ad_live_canary_plan(
    *,
    schedule: AutomationSchedule,
    date_kst: str,
    output_dir: Path,
    runtime: RuntimeConfig,
    market_calendar: MarketCalendar | None = None,
    target_briefing_type: str = PHASE15AD_DEFAULT_TARGET_BRIEFING,
    phase15h_report_path: Path = PHASE15AD_DEFAULT_PHASE15H_REPORT,
    phase15i_report_path: Path = PHASE15AD_DEFAULT_PHASE15I_REPORT,
    schedule_path: str | None = None,
    durable_output_bucket: str | None = None,
    llm_run_call_budget: int = 8,
    restore_llm_run_call_budget: int = 2,
) -> dict[str, Any]:
    if llm_run_call_budget < 0 or restore_llm_run_call_budget < 0:
        raise Phase15ADLiveCanaryPlanError("LLM run call budgets must be non-negative.")

    target_job = _resolve_target_job(
        schedule=schedule,
        date_kst=date_kst,
        output_dir=output_dir,
        market_calendar=market_calendar,
        target_briefing_type=target_briefing_type,
        schedule_path=schedule_path,
    )
    config = _runtime_config(runtime, durable_output_bucket=durable_output_bucket)
    target = _target_job_spec(job=target_job, config=config, date_kst=date_kst)
    phase15h_report = _load_report(phase15h_report_path)
    phase15i_report = _load_report(phase15i_report_path)
    checks = [
        _runtime_metadata_check(config),
        _phase15h_evidence_check(phase15h_report_path, phase15h_report),
        _phase15i_security_check(phase15i_report_path, phase15i_report),
        _target_due_check(target),
        _live_boundary_check(),
    ]
    summary = _summary(checks=checks, target=target, llm_run_call_budget=llm_run_call_budget)
    command_sections = _command_sections(
        config=config,
        target=target,
        date_kst=date_kst,
        schedule_path=schedule_path or "configs/automation_schedule.example.json",
        llm_run_call_budget=llm_run_call_budget,
        restore_llm_run_call_budget=restore_llm_run_call_budget,
    )
    report_dir = output_dir / date_kst
    report = {
        "schema_version": PHASE15AD_REPORT_SCHEMA_VERSION,
        "phase": PHASE15AD_STAGE,
        "date_kst": date_kst,
        "network_execution": False,
        "gcp_execution": False,
        "telegram_api_execution": False,
        "summary": summary,
        "inputs": {
            "phase15h_report": str(phase15h_report_path),
            "phase15i_report": str(phase15i_report_path),
            "schedule_path": schedule_path,
        },
        "resolved_config": config,
        "target": target,
        "checks": checks,
        "llm_call_budget_policy": {
            "live_canary_llm_run_call_budget": llm_run_call_budget,
            "restore_llm_run_call_budget": restore_llm_run_call_budget,
            "estimated_max_provider_calls": llm_run_call_budget,
            "budget_scope": "single Cloud Run Job execution",
            "budget_is_limit_not_target": True,
        },
        "operator_approval_policy": {
            "operator_approval_required": True,
            "this_cli_executes_gcp": False,
            "this_cli_executes_telegram_api": False,
            "live_canary_allowed_by_this_report": False,
            "live_send_requires_operator_script": True,
            "broad_scheduled_telegram_live": "closed",
            "scheduler_mutation": "forbidden",
            "default_cloud_run_telegram_mode": "must_remain_dry_run",
        },
        "command_sections": command_sections,
        "acceptance_policy": {
            "pass_after_operator_run": (
                "Exactly one target briefing is sent live, durable and scheduled "
                "manifests are stored, Telegram idempotency is recorded, and no "
                "non-target briefing runs live."
            ),
            "needs_review": (
                "Evidence is incomplete, the target is not due, provider limits block "
                "completion, or Telegram idempotency prevents the canary send."
            ),
            "fail": (
                "A broad Scheduler/live change occurs, a non-target live send is "
                "observed, a secret leaks into artifacts, or final text violates the "
                "briefing contract."
            ),
        },
        "artifacts": {
            "report_json": str(report_dir / "phase15ad_live_canary_plan.json"),
            "report_md": str(report_dir / "phase15ad_live_canary_plan.md"),
            "precheck_script": str(report_dir / "gcloud_15ad_live_canary_precheck.dry_run.ps1"),
            "execute_script": str(
                report_dir / "gcloud_15ad_execute_live_canary.operator_run.ps1"
            ),
            "monitoring_script": str(
                report_dir / "gcloud_15ad_post_canary_monitoring.dry_run.ps1"
            ),
            "manifest_fetch_script": str(
                report_dir / "gcloud_15ad_fetch_canary_manifests.dry_run.ps1"
            ),
        },
        "next_verification_commands": [
            (
                "powershell -ExecutionPolicy Bypass -File "
                f'"{report_dir / "gcloud_15ad_post_canary_monitoring.dry_run.ps1"}"'
            ),
            (
                "powershell -ExecutionPolicy Bypass -File "
                f'"{report_dir / "gcloud_15ad_fetch_canary_manifests.dry_run.ps1"}"'
            ),
            (
                "python -m market_briefing phase15ad-live-canary-verification "
                f'--phase15ad-report "{report_dir / "phase15ad_live_canary_plan.json"}" '
                f'--manifest-dir "{report_dir / "downloaded_manifests"}" '
                "--output-dir outputs\\phase15ad_live_canary_plan "
                "--strict-after-canary"
            ),
        ],
    }
    _write_artifacts(report_dir=report_dir, report=report)
    return report


def generate_phase15ad_live_canary_verification_report(
    *,
    phase15ad_report_path: Path,
    manifest_dir: Path,
    output_dir: Path,
    strict_after_canary: bool = False,
) -> dict[str, Any]:
    phase15ad_report = load_json_file(phase15ad_report_path)
    date_kst = str(phase15ad_report.get("date_kst", "")).strip()
    if not date_kst:
        raise Phase15ADLiveCanaryVerificationError("Phase 15AD report is missing date_kst.")
    target = phase15ad_report.get("target", {})
    if not isinstance(target, dict):
        raise Phase15ADLiveCanaryVerificationError("Phase 15AD report target must be an object.")
    target_briefing_type = str(target.get("briefing_type", "")).strip()
    if not target_briefing_type:
        raise Phase15ADLiveCanaryVerificationError("Phase 15AD report target is missing briefing_type.")

    manifests = _load_downloaded_manifests(manifest_dir)
    result = _verify_live_canary_target(
        target=target,
        manifests=manifests,
        manifest_dir=manifest_dir,
        strict_after_canary=strict_after_canary,
    )
    summary = _verification_summary(result)
    report_dir = output_dir / date_kst
    report = {
        "schema_version": PHASE15AD_VERIFICATION_SCHEMA_VERSION,
        "phase": PHASE15AD_VERIFICATION_STAGE,
        "date_kst": date_kst,
        "phase15ad_report": str(phase15ad_report_path),
        "manifest_dir": str(manifest_dir),
        "network_execution": False,
        "gcp_execution": False,
        "telegram_api_execution": False,
        "strict_after_canary": strict_after_canary,
        "summary": summary,
        "target_result": result,
        "acceptance_policy": {
            "pass": (
                "The single target briefing has completed scheduled and durable manifests, "
                "Telegram send_mode=live, api_call_performed=true, live_send_confirmed=true, "
                "dispatch_status=sent, and no non-target manifest is evaluated."
            ),
            "needs_review": (
                "The canary has not produced artifacts yet, was partial/blocked, or needs "
                "operator review before broader live decisions."
            ),
            "fail": (
                "The target job failed, required live-send proof is absent after the canary, "
                "or the manifest contradicts the one-briefing live canary boundary."
            ),
        },
        "safety_policy": {
            "broad_scheduled_telegram_live": "closed",
            "verification_calls_telegram_api": False,
            "expected_target_telegram_mode": "live",
            "expected_target_api_call_performed": True,
            "default_cloud_run_telegram_mode": "must_remain_dry_run",
        },
        "artifacts": {
            "report_json": str(report_dir / "phase15ad_live_canary_verification_report.json"),
            "report_md": str(report_dir / "phase15ad_live_canary_verification_report.md"),
        },
    }
    _write_verification_artifacts(report_dir=report_dir, report=report)
    return report


def _resolve_target_job(
    *,
    schedule: AutomationSchedule,
    date_kst: str,
    output_dir: Path,
    market_calendar: MarketCalendar | None,
    target_briefing_type: str,
    schedule_path: str | None,
) -> dict[str, Any]:
    target = target_briefing_type.strip()
    if not target:
        raise Phase15ADLiveCanaryPlanError("target_briefing_type is required.")
    plan = build_automation_plan(
        schedule=schedule,
        date_kst=date_kst,
        output_dir=output_dir,
        briefing_type=target,
        market_calendar=market_calendar,
        due_only=False,
        llm_mode="live",
        collector_mode="live",
        schedule_path=schedule_path,
    )
    jobs = [job for job in plan["jobs"] if job.get("briefing_type") == target]
    if len(jobs) != 1:
        raise Phase15ADLiveCanaryPlanError(
            f"Expected exactly one target job for {target}, found {len(jobs)}."
        )
    return jobs[0]


def _load_downloaded_manifests(manifest_dir: Path) -> list[dict[str, Any]]:
    if not manifest_dir.exists():
        return []
    manifests: list[dict[str, Any]] = []
    for path in sorted(manifest_dir.rglob("*.json")):
        try:
            data = load_json_file(path)
        except Exception as exc:
            manifests.append(
                {
                    "schema_version": "invalid_json",
                    "_local_path": str(path),
                    "errors": [{"category": "invalid_json", "message": str(exc)}],
                }
            )
            continue
        data["_local_path"] = str(path)
        manifests.append(data)
    return manifests


def _verify_live_canary_target(
    *,
    target: dict[str, Any],
    manifests: list[dict[str, Any]],
    manifest_dir: Path,
    strict_after_canary: bool,
) -> dict[str, Any]:
    briefing_type = str(target.get("briefing_type", ""))
    scheduled = _latest_manifest(
        [
            manifest
            for manifest in manifests
            if manifest.get("schema_version") == "scheduled_briefing_job_run.v1"
            and str(manifest.get("briefing_type", "")) == briefing_type
        ],
        fields=("completed_at_utc", "started_at_utc", "_local_path"),
    )
    durable_candidates = [
        manifest
        for manifest in manifests
        if manifest.get("schema_version") == "durable_output_manifest.v1"
        and str(manifest.get("briefing_type", "")) == briefing_type
    ]
    durable = _matching_durable_manifest(scheduled=scheduled, candidates=durable_candidates)
    telegram_candidates = [
        manifest
        for manifest in manifests
        if manifest.get("schema_version") == "telegram_send_manifest.v1"
        and str(manifest.get("briefing_type", "")) == briefing_type
    ]
    telegram = _matching_telegram_manifest(
        scheduled=scheduled,
        durable=durable,
        candidates=telegram_candidates,
    )

    issues: list[dict[str, str]] = []
    missing_severity = "fail" if strict_after_canary else "needs_review"
    if scheduled is None:
        issues.append(
            {
                "severity": missing_severity,
                "category": "missing_scheduled_manifest",
                "message": f"No scheduled_job_run_manifest.json found for {briefing_type}.",
            }
        )
    if durable is None:
        issues.append(
            {
                "severity": missing_severity,
                "category": "missing_durable_manifest",
                "message": f"No durable_output_manifest.json found for {briefing_type}.",
            }
        )
    if telegram is None:
        issues.append(
            {
                "severity": missing_severity,
                "category": "missing_telegram_send_manifest",
                "message": f"No telegram_send_manifest.json found for {briefing_type}.",
            }
        )
    if telegram is None and telegram_candidates:
        expected_namespace = _expected_manifest_namespace(scheduled=scheduled, durable=durable)
        issues.append(
            {
                "severity": "fail" if strict_after_canary else "needs_review",
                "category": "telegram_manifest_namespace_mismatch",
                "message": (
                    "Telegram send manifest candidates exist, but none match "
                    f"the scheduled/durable execution namespace {expected_namespace or '<empty>'}."
                ),
            }
        )

    scheduled_status = str(scheduled.get("status", "")) if scheduled else ""
    scheduled_telegram_mode = str(scheduled.get("telegram_mode", "")) if scheduled else ""
    send_step = _send_step(scheduled) if scheduled else None
    send_step_status = str(send_step.get("status", "")) if send_step else ""
    send_step_decision = str(send_step.get("dispatch_decision", "")) if send_step else ""
    send_step_api_call = bool(send_step.get("api_call_performed")) if send_step else None
    durable_status = str(durable.get("status", "")) if durable else ""
    telegram_send_mode = str(telegram.get("send_mode", "")) if telegram else ""
    telegram_dispatch_decision = str(telegram.get("dispatch_decision", "")) if telegram else ""
    telegram_dispatch_status = str(telegram.get("dispatch_status", "")) if telegram else ""
    telegram_api_call = bool(telegram.get("api_call_performed")) if telegram else None
    live_send_confirmed = bool(telegram.get("live_send_confirmed")) if telegram else None
    attempts = telegram.get("attempts", []) if telegram else []
    sent_attempt_count = _sent_attempt_count(attempts)

    if scheduled:
        if scheduled_status != "completed":
            issues.append(
                {
                    "severity": "fail" if strict_after_canary else "needs_review",
                    "category": "scheduled_job_not_completed",
                    "message": f"scheduled_job_run_manifest.status is {scheduled_status or '<empty>'}.",
                }
            )
        if scheduled_telegram_mode != "live":
            issues.append(
                {
                    "severity": "fail",
                    "category": "scheduled_telegram_mode_not_live",
                    "message": f"Expected scheduled telegram_mode=live, got {scheduled_telegram_mode or '<empty>'}.",
                }
            )
        if send_step is None:
            issues.append(
                {
                    "severity": "fail" if strict_after_canary else "needs_review",
                    "category": "missing_send_telegram_step",
                    "message": "send_telegram step is not present in scheduled_job_run_manifest.",
                }
            )
        else:
            if send_step_decision != "ready_to_send":
                issues.append(
                    {
                        "severity": "fail",
                        "category": "scheduled_dispatch_not_ready_to_send",
                        "message": f"dispatch_decision is {send_step_decision or '<empty>'}.",
                    }
                )
            if send_step_status != "sent":
                issues.append(
                    {
                        "severity": "fail" if strict_after_canary else "needs_review",
                        "category": "scheduled_send_status_not_sent",
                        "message": f"send_telegram step status is {send_step_status or '<empty>'}.",
                    }
                )
            if send_step_api_call is not True:
                issues.append(
                    {
                        "severity": "fail",
                        "category": "scheduled_api_call_not_performed",
                        "message": "send_telegram step did not record api_call_performed=true.",
                    }
                )
    if durable and durable_status != "completed":
        issues.append(
            {
                "severity": "fail",
                "category": "durable_output_not_completed",
                "message": f"durable_output_manifest.status is {durable_status or '<empty>'}.",
            }
        )
    if telegram:
        if telegram_send_mode != "live":
            issues.append(
                {
                    "severity": "fail",
                    "category": "telegram_send_mode_not_live",
                    "message": f"Expected send_mode=live, got {telegram_send_mode or '<empty>'}.",
                }
            )
        if telegram_dispatch_decision != "ready_to_send":
            issues.append(
                {
                    "severity": "fail",
                    "category": "telegram_dispatch_not_ready_to_send",
                    "message": f"dispatch_decision is {telegram_dispatch_decision or '<empty>'}.",
                }
            )
        if telegram_dispatch_status != "sent":
            issues.append(
                {
                    "severity": "fail" if strict_after_canary else "needs_review",
                    "category": "telegram_dispatch_status_not_sent",
                    "message": f"dispatch_status is {telegram_dispatch_status or '<empty>'}.",
                }
            )
        if telegram_api_call is not True:
            issues.append(
                {
                    "severity": "fail",
                    "category": "telegram_api_call_not_performed",
                    "message": "telegram_send_manifest.api_call_performed is not true.",
                }
            )
        if live_send_confirmed is not True:
            issues.append(
                {
                    "severity": "fail",
                    "category": "live_send_not_confirmed",
                    "message": "telegram_send_manifest.live_send_confirmed is not true.",
                }
            )
        if sent_attempt_count <= 0:
            issues.append(
                {
                    "severity": "fail" if strict_after_canary else "needs_review",
                    "category": "no_sent_attempt_recorded",
                    "message": "telegram_send_manifest.attempts has no sent attempt.",
                }
            )

    return {
        "briefing_type": briefing_type,
        "send_time_kst": str(target.get("send_time_kst", "")),
        "expected_telegram_mode": "live",
        "expected_api_call_performed": True,
        "status": _status_from_issues(issues),
        "scheduled_manifest_found": scheduled is not None,
        "durable_manifest_found": durable is not None,
        "telegram_manifest_found": telegram is not None,
        "scheduled_status": scheduled_status,
        "scheduled_telegram_mode": scheduled_telegram_mode,
        "scheduled_send_status": send_step_status,
        "scheduled_dispatch_decision": send_step_decision,
        "scheduled_api_call_performed": send_step_api_call,
        "durable_output_status": durable_status,
        "telegram_send_mode": telegram_send_mode,
        "telegram_dispatch_decision": telegram_dispatch_decision,
        "telegram_dispatch_status": telegram_dispatch_status,
        "telegram_api_call_performed": telegram_api_call,
        "live_send_confirmed": live_send_confirmed,
        "sent_attempt_count": sent_attempt_count,
        "telegram_candidate_count": len(telegram_candidates),
        "expected_manifest_namespace": _expected_manifest_namespace(
            scheduled=scheduled,
            durable=durable,
        ),
        "scheduled_manifest_path": str(scheduled.get("_local_path", "")) if scheduled else "",
        "durable_manifest_path": str(durable.get("_local_path", "")) if durable else "",
        "telegram_manifest_path": str(telegram.get("_local_path", "")) if telegram else "",
        "manifest_dir": str(manifest_dir),
        "strict_after_canary": strict_after_canary,
        "issues": issues,
    }


def _latest_manifest(
    candidates: list[dict[str, Any]],
    *,
    fields: tuple[str, ...],
) -> dict[str, Any] | None:
    if not candidates:
        return None
    return sorted(
        candidates,
        key=lambda manifest: tuple(str(manifest.get(field, "")) for field in fields),
    )[-1]


def _matching_durable_manifest(
    *,
    scheduled: dict[str, Any] | None,
    candidates: list[dict[str, Any]],
) -> dict[str, Any] | None:
    if not candidates:
        return None
    namespace = str(scheduled.get("durable_output_namespace", "")) if scheduled else ""
    if namespace:
        matched = [
            manifest
            for manifest in candidates
            if str(manifest.get("namespace", "")) == namespace
        ]
        if matched:
            return _latest_manifest(matched, fields=("namespace", "_local_path"))
    return _latest_manifest(candidates, fields=("as_of_kst", "namespace", "_local_path"))


def _matching_telegram_manifest(
    *,
    scheduled: dict[str, Any] | None,
    durable: dict[str, Any] | None,
    candidates: list[dict[str, Any]],
) -> dict[str, Any] | None:
    if not candidates:
        return None
    namespace = _expected_manifest_namespace(scheduled=scheduled, durable=durable)
    if namespace:
        matched = [
            manifest
            for manifest in candidates
            if _manifest_local_path_matches_namespace(manifest, namespace)
        ]
        if matched:
            return _latest_manifest(matched, fields=("created_at_kst", "_local_path"))
        return None
    return _latest_manifest(candidates, fields=("as_of_kst", "created_at_kst", "_local_path"))


def _expected_manifest_namespace(
    *,
    scheduled: dict[str, Any] | None,
    durable: dict[str, Any] | None,
) -> str:
    if durable:
        namespace = str(durable.get("namespace", "")).strip()
        if namespace:
            return namespace
    if scheduled:
        return str(scheduled.get("durable_output_namespace", "")).strip()
    return ""


def _manifest_local_path_matches_namespace(manifest: dict[str, Any], namespace: str) -> bool:
    local_path = str(manifest.get("_local_path", ""))
    if not local_path:
        return False
    normalized_path = local_path.replace("\\", "/")
    normalized_namespace = namespace.strip("/")
    flattened_namespace = normalized_namespace.replace("/", "_")
    normalized_with_boundaries = "/" + normalized_path.strip("/") + "/"
    flattened_with_boundaries = "_" + local_path.replace("\\", "_").strip("_") + "_"
    return (
        f"/{normalized_namespace}/" in normalized_with_boundaries
        or f"_{flattened_namespace}_" in flattened_with_boundaries
    )


def _send_step(scheduled: dict[str, Any] | None) -> dict[str, Any] | None:
    if not scheduled:
        return None
    steps = scheduled.get("steps", [])
    if not isinstance(steps, list):
        return None
    for step in steps:
        if isinstance(step, dict) and step.get("name") == "send_telegram":
            return step
    return None


def _sent_attempt_count(attempts: Any) -> int:
    if not isinstance(attempts, list):
        return 0
    return sum(
        1
        for attempt in attempts
        if isinstance(attempt, dict) and str(attempt.get("status", "")) == "sent"
    )


def _status_from_issues(issues: list[dict[str, str]]) -> str:
    if any(issue.get("severity") == "fail" for issue in issues):
        return "FAIL"
    if issues:
        return "NEEDS_REVIEW"
    return "PASS"


def _verification_summary(result: dict[str, Any]) -> dict[str, Any]:
    status = str(result["status"])
    return {
        "overall_status": status,
        "target_briefing_type": result["briefing_type"],
        "telegram_api_call_performed_count": 1
        if result.get("telegram_api_call_performed") is True
        else 0,
        "live_send_confirmed": result.get("live_send_confirmed") is True,
        "sent_attempt_count": int(result.get("sent_attempt_count", 0) or 0),
        "scheduled_manifest_found": bool(result.get("scheduled_manifest_found")),
        "durable_manifest_found": bool(result.get("durable_manifest_found")),
        "telegram_manifest_found": bool(result.get("telegram_manifest_found")),
        "issue_count": len(result.get("issues", [])),
        "fail_issue_count": sum(
            1 for issue in result.get("issues", []) if issue.get("severity") == "fail"
        ),
        "needs_review_issue_count": sum(
            1 for issue in result.get("issues", []) if issue.get("severity") == "needs_review"
        ),
        "broad_live_telegram_closed": True,
    }


def _runtime_config(
    runtime: RuntimeConfig,
    *,
    durable_output_bucket: str | None = None,
) -> dict[str, str]:
    project_id = runtime.value("GCP_PROJECT_ID").strip()
    region = runtime.value("GCP_REGION", "asia-northeast3").strip() or "asia-northeast3"
    scheduler_region = runtime.value("CLOUD_SCHEDULER_REGION", region).strip() or region
    durable_bucket = (durable_output_bucket or "").strip() or (
        runtime.value("DURABLE_OUTPUT_GCS_BUCKET").strip()
        or runtime.value("GCS_BUCKET").strip()
        or runtime.value("TELEGRAM_IDEMPOTENCY_GCS_BUCKET").strip()
    )
    durable_prefix = (
        runtime.value("DURABLE_OUTPUT_GCS_PREFIX", "scheduled_outputs").strip()
        or "scheduled_outputs"
    )
    return {
        "project_id": project_id or "${GCP_PROJECT_ID}",
        "region": region,
        "scheduler_region": scheduler_region,
        "durable_output_bucket": durable_bucket,
        "durable_output_prefix": durable_prefix,
    }


def _target_job_spec(
    *,
    job: dict[str, Any],
    config: dict[str, str],
    date_kst: str,
) -> dict[str, Any]:
    briefing_type = str(job["briefing_type"])
    cloud_run_job_name = str(job["cloud_run_job_name"])
    scheduler_job_name = f"scheduler-{cloud_run_job_name}"
    gcs_prefix = ""
    if config["durable_output_bucket"]:
        gcs_prefix = (
            f'gs://{config["durable_output_bucket"]}/'
            f'{config["durable_output_prefix"]}/{date_kst}/{briefing_type}/'
        )
    return {
        "briefing_type": briefing_type,
        "cloud_run_job_name": cloud_run_job_name,
        "scheduler_job_name": scheduler_job_name,
        "send_time_kst": job["send_time_kst"],
        "cutoff_time_kst": job["cutoff_time_kst"],
        "as_of_kst": job["as_of_kst"],
        "schedule_due": bool(job["schedule_due"]),
        "schedule_label": job["schedule_label"],
        "expected_default_telegram_mode": "dry_run",
        "live_canary_telegram_mode": "live",
        "requires_confirm_live_send": True,
        "expected_api_call_performed_after_operator_run": True,
        "expected_durable_files": [
            "scheduled_job_run_manifest.json",
            "durable_output_manifest.json",
            "telegram_send_manifest.json",
        ],
        "gcs_prefix": gcs_prefix,
    }


def _load_report(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"_missing": True, "_local_path": str(path), "summary": {}}
    report = load_json_file(path)
    report["_local_path"] = str(path)
    return report


def _runtime_metadata_check(config: dict[str, str]) -> dict[str, Any]:
    issues: list[dict[str, str]] = []
    if not config["project_id"] or config["project_id"] == "${GCP_PROJECT_ID}":
        issues.append({"category": "missing_project_id", "message": "GCP_PROJECT_ID"})
    if not config["durable_output_bucket"]:
        issues.append(
            {"category": "missing_durable_output_bucket", "message": "DURABLE_OUTPUT_GCS_BUCKET"}
        )
    return {
        "name": "runtime_metadata_ready",
        "status": "PASS" if not issues else "FAIL",
        "issues": issues,
    }


def _phase15h_evidence_check(path: Path, report: dict[str, Any]) -> dict[str, Any]:
    issues: list[dict[str, str]] = []
    summary = report.get("summary", {}) if isinstance(report.get("summary"), dict) else {}
    if report.get("_missing"):
        issues.append({"category": "missing_phase15h_report", "message": str(path)})
    if summary.get("overall_status") != "PASS":
        issues.append(
            {
                "category": "phase15h_not_pass",
                "message": f"overall_status={summary.get('overall_status')}",
            }
        )
    telegram_calls = int(summary.get("telegram_api_call_performed_count", 0) or 0)
    provider_blocks = int(summary.get("provider_limit_blocked_count", 0) or 0)
    if telegram_calls:
        issues.append({"category": "unexpected_previous_telegram_api_call", "message": str(telegram_calls)})
    if provider_blocks:
        issues.append({"category": "provider_limit_blocked", "message": str(provider_blocks)})
    return {
        "name": "phase15h_strict_pass_evidence",
        "status": "PASS" if not issues else "NEEDS_REVIEW",
        "phase15h_report": str(path),
        "telegram_api_call_performed_count": telegram_calls,
        "provider_limit_blocked_count": provider_blocks,
        "issues": issues,
    }


def _phase15i_security_check(path: Path, report: dict[str, Any]) -> dict[str, Any]:
    issues: list[dict[str, str]] = []
    summary = report.get("summary", {}) if isinstance(report.get("summary"), dict) else {}
    if report.get("_missing"):
        issues.append({"category": "missing_phase15i_report", "message": str(path)})
    if summary.get("overall_status") != "PASS":
        issues.append(
            {
                "category": "phase15i_not_pass",
                "message": f"overall_status={summary.get('overall_status')}",
            }
        )
    secret_findings = int(summary.get("secret_finding_count", 0) or 0)
    if secret_findings:
        issues.append({"category": "secret_findings_present", "message": str(secret_findings)})
    if summary.get("broad_live_ready") is not True:
        issues.append(
            {
                "category": "broad_live_not_ready",
                "message": f"broad_live_ready={summary.get('broad_live_ready')}",
            }
        )
    return {
        "name": "phase15i_security_gate_evidence",
        "status": "PASS" if not issues else "NEEDS_REVIEW",
        "phase15i_report": str(path),
        "secret_finding_count": secret_findings,
        "broad_live_ready": summary.get("broad_live_ready"),
        "issues": issues,
    }


def _target_due_check(target: dict[str, Any]) -> dict[str, Any]:
    issues = []
    if not target["schedule_due"]:
        issues.append(
            {
                "category": "target_not_due_on_date",
                "message": target["briefing_type"],
            }
        )
    return {
        "name": "single_target_due",
        "status": "PASS" if not issues else "NEEDS_REVIEW",
        "briefing_type": target["briefing_type"],
        "send_time_kst": target["send_time_kst"],
        "schedule_due": target["schedule_due"],
        "issues": issues,
    }


def _live_boundary_check() -> dict[str, Any]:
    return {
        "name": "live_transition_boundary",
        "status": "PASS",
        "broad_scheduled_telegram_live": "closed",
        "this_cli_enables_live": False,
        "operator_script_required": True,
        "default_cloud_run_telegram_mode": "dry_run",
        "issues": [],
    }


def _summary(
    *,
    checks: list[dict[str, Any]],
    target: dict[str, Any],
    llm_run_call_budget: int,
) -> dict[str, Any]:
    statuses = [check["status"] for check in checks]
    evidence_ready = all(status == "PASS" for status in statuses)
    if "FAIL" in statuses:
        overall_status = "FAIL"
    elif evidence_ready:
        overall_status = "NEEDS_OPERATOR_APPROVAL"
    else:
        overall_status = "NEEDS_REVIEW"
    return {
        "overall_status": overall_status,
        "evidence_ready": evidence_ready,
        "target_briefing_type": target["briefing_type"],
        "target_send_time_kst": target["send_time_kst"],
        "target_schedule_due": target["schedule_due"],
        "operator_approval_required": True,
        "live_canary_allowed_by_this_report": False,
        "telegram_api_execution": False,
        "gcp_execution": False,
        "broad_live_telegram_closed": True,
        "scheduler_mutation_required": False,
        "llm_run_call_budget": llm_run_call_budget,
        "estimated_max_provider_calls": llm_run_call_budget,
        "check_count": len(checks),
        "pass_count": sum(1 for check in checks if check["status"] == "PASS"),
        "needs_review_count": sum(1 for check in checks if check["status"] == "NEEDS_REVIEW"),
        "fail_count": sum(1 for check in checks if check["status"] == "FAIL"),
    }


def _command_sections(
    *,
    config: dict[str, str],
    target: dict[str, Any],
    date_kst: str,
    schedule_path: str,
    llm_run_call_budget: int,
    restore_llm_run_call_budget: int,
) -> dict[str, list[str]]:
    precheck = [
        f'Write-Output "=== Phase 15AD precheck: {target["briefing_type"]} ==="',
        _cloud_run_env_guard_command(
            job_name=target["cloud_run_job_name"],
            config=config,
            expected_budget=str(restore_llm_run_call_budget),
        ),
        _cloud_run_telegram_secret_guard_command(
            job_name=target["cloud_run_job_name"],
            config=config,
        ),
        _scheduler_describe_command(target=target, config=config),
        _secret_version_check_command(secret_name="TELEGRAM_BOT_TOKEN", config=config),
        _secret_version_check_command(secret_name="TELEGRAM_CHAT_ID", config=config),
        _gcs_list_command(target=target, config=config),
    ]
    execute = [
        "# Operator-reviewed live canary script.",
        "# This executes exactly one Cloud Run Job with Telegram live mode.",
        "# Do not run this file without explicit operator approval.",
        *_live_canary_cutoff_guard_commands(target=target, date_kst=date_kst),
        _live_canary_execute_command(
            target=target,
            config=config,
            date_kst=date_kst,
            schedule_path=schedule_path,
            llm_run_call_budget=llm_run_call_budget,
        ),
    ]
    monitoring = [
        f'Write-Output "=== Phase 15AD post-canary monitoring: {target["briefing_type"]} ==="',
        (
            f'gcloud run jobs executions list --job "{target["cloud_run_job_name"]}" '
            f'--region "{config["region"]}" --project "{config["project_id"]}" '
            '--limit 10 --format "table(name.basename(),createTime,completionTime)"'
        ),
        (
            'gcloud logging read '
            f'\'resource.type="cloud_run_job" AND resource.labels.job_name="{target["cloud_run_job_name"]}"\' '
            f'--limit 80 --format "table(timestamp,severity,textPayload)" '
            f'--project "{config["project_id"]}"'
        ),
        _gcs_list_command(target=target, config=config),
        _cloud_run_env_guard_command(
            job_name=target["cloud_run_job_name"],
            config=config,
            expected_budget=str(restore_llm_run_call_budget),
        ),
        _cloud_run_telegram_secret_guard_command(
            job_name=target["cloud_run_job_name"],
            config=config,
        ),
    ]
    fetch = [
        "$ErrorActionPreference = 'Stop'",
        f'$OutRoot = Join-Path (Get-Location) "outputs\\phase15ad_live_canary_plan\\{date_kst}\\downloaded_manifests"',
        "New-Item -ItemType Directory -Force -Path $OutRoot | Out-Null",
        f'Write-Output "=== Fetch canary manifests: {target["briefing_type"]} ==="',
        (
            f'$objects = Invoke-OptionalGcloudStorageLs -Url "{target["gcs_prefix"]}**" '
            f'-Project "{config["project_id"]}" -Label "{target["briefing_type"]}"'
        ),
        "$manifests = $objects | Where-Object { $_ -match 'scheduled_job_run_manifest\\.json$|durable_output_manifest\\.json$|telegram_send_manifest\\.json$|llm_trace.*\\.json$' }",
        "foreach ($object in $manifests) {",
        "  $safeName = ($object -replace '^gs://', '' -replace '[/:\\\\]', '_')",
        f'  gcloud storage cp $object (Join-Path $OutRoot $safeName) --project "{config["project_id"]}"',
        "}",
    ]
    return {
        "precheck": precheck,
        "execute_live_canary": execute,
        "post_canary_monitoring": monitoring,
        "manifest_fetch": fetch,
    }


def _cloud_run_env_guard_command(
    *,
    job_name: str,
    config: dict[str, str],
    expected_budget: str,
) -> str:
    budget_check = ""
    if expected_budget:
        budget_check = (
            f'if ($env["LLM_RUN_CALL_BUDGET"] -ne "{expected_budget}") '
            f'{{ throw "{job_name}: LLM_RUN_CALL_BUDGET must be {expected_budget}" }}; '
        )
    return (
        f'$job = gcloud run jobs describe "{job_name}" '
        f'--region "{config["region"]}" --project "{config["project_id"]}" '
        f'--format json | ConvertFrom-Json; '
        "$env = @{}; "
        '$job.spec.template.spec.template.spec.containers[0].env | ForEach-Object { $env[$_.name] = $_.value }; '
        f'if ($env["TELEGRAM_MODE"] -ne "dry_run") {{ throw "{job_name}: default TELEGRAM_MODE must stay dry_run" }}; '
        f'if ($env["DURABLE_OUTPUT_STORE"] -ne "gcs") {{ throw "{job_name}: DURABLE_OUTPUT_STORE must be gcs" }}; '
        f'if ($env["TELEGRAM_IDEMPOTENCY_STORE"] -ne "gcs") {{ throw "{job_name}: TELEGRAM_IDEMPOTENCY_STORE must be gcs" }}; '
        f"{budget_check}"
        f'Write-Output "{job_name}: env guard passed"'
    )


def _cloud_run_telegram_secret_guard_command(
    *,
    job_name: str,
    config: dict[str, str],
) -> str:
    return (
        f'$job = gcloud run jobs describe "{job_name}" '
        f'--region "{config["region"]}" --project "{config["project_id"]}" '
        f'--format json | ConvertFrom-Json; '
        "$env = @{}; "
        '$job.spec.template.spec.template.spec.containers[0].env | ForEach-Object { $env[$_.name] = $_ }; '
        '$bot = $env["TELEGRAM_BOT_TOKEN"]; '
        '$chat = $env["TELEGRAM_CHAT_ID"]; '
        'if (-not $bot.valueFrom.secretKeyRef.name) '
        f'{{ throw "{job_name}: TELEGRAM_BOT_TOKEN must be bound from Secret Manager" }}; '
        'if (-not $chat.valueFrom.secretKeyRef.name) '
        f'{{ throw "{job_name}: TELEGRAM_CHAT_ID must be bound from Secret Manager" }}; '
        'if ($bot.valueFrom.secretKeyRef.name -ne "TELEGRAM_BOT_TOKEN") '
        f'{{ throw "{job_name}: TELEGRAM_BOT_TOKEN secret binding has unexpected name" }}; '
        'if ($chat.valueFrom.secretKeyRef.name -ne "TELEGRAM_CHAT_ID") '
        f'{{ throw "{job_name}: TELEGRAM_CHAT_ID secret binding has unexpected name" }}; '
        f'Write-Output "{job_name}: Telegram secret binding guard passed"'
    )


def _scheduler_describe_command(*, target: dict[str, Any], config: dict[str, str]) -> str:
    return (
        f'gcloud scheduler jobs describe "{target["scheduler_job_name"]}" '
        f'--location "{config["scheduler_region"]}" --project "{config["project_id"]}" '
        '--format "yaml(name,state,schedule,timeZone,lastAttemptTime)"'
    )


def _secret_version_check_command(*, secret_name: str, config: dict[str, str]) -> str:
    return (
        f'gcloud secrets versions list "{secret_name}" --project "{config["project_id"]}" '
        '--filter "state=ENABLED" --limit 1 --format "value(name)"'
    )


def _gcs_list_command(*, target: dict[str, Any], config: dict[str, str]) -> str:
    if not target["gcs_prefix"]:
        return 'Write-Output "No durable output bucket configured."'
    return (
        f'Invoke-OptionalGcloudStorageLs -Url "{target["gcs_prefix"]}**" '
        f'-Project "{config["project_id"]}" -Label "{target["briefing_type"]}"'
    )


def _live_canary_cutoff_guard_commands(*, target: dict[str, Any], date_kst: str) -> list[str]:
    cutoff_kst = f'{date_kst} {target["cutoff_time_kst"]}'
    send_kst = f'{date_kst} {target["send_time_kst"]}'
    return [
        f'$TargetCutoffKst = [datetime]::ParseExact("{cutoff_kst}", "yyyy-MM-dd HH:mm", [System.Globalization.CultureInfo]::InvariantCulture)',
        'try {',
        '  $KstZone = [System.TimeZoneInfo]::FindSystemTimeZoneById("Korea Standard Time")',
        "  $NowKst = [System.TimeZoneInfo]::ConvertTimeFromUtc((Get-Date).ToUniversalTime(), $KstZone)",
        '} catch {',
        "  $NowKst = (Get-Date).ToUniversalTime().AddHours(9)",
        '}',
        (
            'if ($NowKst -lt $TargetCutoffKst) '
            f'{{ throw "Phase 15AD canary blocked before data cutoff {cutoff_kst} KST. '
            f'Wait until the {send_kst} KST target window." }}'
        ),
        f'Write-Output "Phase 15AD cutoff guard passed for {cutoff_kst} KST"',
    ]


def _live_canary_execute_command(
    *,
    target: dict[str, Any],
    config: dict[str, str],
    date_kst: str,
    schedule_path: str,
    llm_run_call_budget: int,
) -> str:
    args = ",".join(
        [
            "scheduled-briefing-job",
            "--briefing-type",
            target["briefing_type"],
            "--date-kst",
            date_kst,
            "--schedule",
            schedule_path,
            "--output-dir",
            "/workspace/outputs",
            "--due-only",
            "--telegram-mode",
            "live",
            "--confirm-live-send",
        ]
    )
    env_vars = ",".join(
        [
            "TELEGRAM_MODE=live",
            f"LLM_RUN_CALL_BUDGET={llm_run_call_budget}",
            "DURABLE_OUTPUT_STORE=gcs",
            "TELEGRAM_IDEMPOTENCY_STORE=gcs",
        ]
    )
    return (
        f'gcloud run jobs execute "{target["cloud_run_job_name"]}" '
        f'--region "{config["region"]}" --project "{config["project_id"]}" --wait '
        f'--args "{args}" '
        f'--update-env-vars "{env_vars}"'
    )


def _write_artifacts(*, report_dir: Path, report: dict[str, Any]) -> None:
    report_dir.mkdir(parents=True, exist_ok=True)
    write_json_file(report_dir / "phase15ad_live_canary_plan.json", report)
    (report_dir / "phase15ad_live_canary_plan.md").write_text(
        _render_markdown(report),
        encoding="utf-8",
    )
    script_names = {
        "precheck": "gcloud_15ad_live_canary_precheck.dry_run.ps1",
        "execute_live_canary": "gcloud_15ad_execute_live_canary.operator_run.ps1",
        "post_canary_monitoring": "gcloud_15ad_post_canary_monitoring.dry_run.ps1",
        "manifest_fetch": "gcloud_15ad_fetch_canary_manifests.dry_run.ps1",
    }
    for key, filename in script_names.items():
        (report_dir / filename).write_text(
            _render_script(title=key, commands=report["command_sections"][key]),
            encoding="utf-8",
        )


def _write_verification_artifacts(*, report_dir: Path, report: dict[str, Any]) -> None:
    report_dir.mkdir(parents=True, exist_ok=True)
    write_json_file(report_dir / "phase15ad_live_canary_verification_report.json", report)
    (report_dir / "phase15ad_live_canary_verification_report.md").write_text(
        _render_verification_markdown(report),
        encoding="utf-8",
    )


def _render_script(*, title: str, commands: list[str]) -> str:
    lines = [
        f"# Phase 15AD limited Telegram live canary: {title}",
        "# Generated by the CLI. Review before running.",
        "# The CLI did not execute this script.",
        "$ErrorActionPreference = 'Stop'",
        "",
        "function Invoke-OptionalGcloudStorageLs {",
        "  param([string]$Url, [string]$Project, [string]$Label)",
        "  $oldPreference = $ErrorActionPreference",
        "  $ErrorActionPreference = 'Continue'",
        "  try {",
        "    $output = & gcloud storage ls $Url --project $Project 2>$null",
        "    if ($LASTEXITCODE -ne 0) {",
        "      Write-Host \"No GCS artifacts yet for ${Label}: $Url\"",
        "      $global:LASTEXITCODE = 0",
        "      return @()",
        "    }",
        "    return $output",
        "  } finally {",
        "    $ErrorActionPreference = $oldPreference",
        "  }",
        "}",
        "",
    ]
    lines.extend(commands)
    return "\n".join(lines) + "\n"


def _render_markdown(report: dict[str, Any]) -> str:
    summary = report["summary"]
    target = report["target"]
    lines = [
        "# Phase 15AD Limited Telegram Live Canary Plan",
        "",
        f"- date_kst: `{report['date_kst']}`",
        f"- overall_status: **{summary['overall_status']}**",
        f"- evidence_ready: `{summary['evidence_ready']}`",
        f"- target_briefing_type: `{summary['target_briefing_type']}`",
        f"- target_send_time_kst: `{summary['target_send_time_kst']}`",
        f"- operator_approval_required: `{summary['operator_approval_required']}`",
        f"- live_canary_allowed_by_this_report: `{summary['live_canary_allowed_by_this_report']}`",
        f"- telegram_api_execution_by_cli: `{report['telegram_api_execution']}`",
        f"- gcp_execution_by_cli: `{report['gcp_execution']}`",
        "",
        "## Target",
        "",
        "| Briefing | Send KST | Due | Cloud Run Job | Default Telegram | Canary Telegram | GCS Prefix |",
        "|---|---:|---|---|---|---|---|",
        (
            f"| {target['briefing_type']} | {target['send_time_kst']} | "
            f"{target['schedule_due']} | {target['cloud_run_job_name']} | "
            f"{target['expected_default_telegram_mode']} | "
            f"{target['live_canary_telegram_mode']} | `{target['gcs_prefix']}` |"
        ),
        "",
        "## Checks",
        "",
        "| Check | Status | Notes |",
        "|---|---|---|",
    ]
    for check in report["checks"]:
        lines.append(f"| {check['name']} | {check['status']} | {_check_notes(check)} |")
    lines.extend(
        [
            "",
            "## Operator Sequence",
            "",
            "1. Run the precheck script and confirm the default Cloud Run Job remains `TELEGRAM_MODE=dry_run`.",
            "2. Review the operator-run script line by line.",
            "3. Execute only that one script after explicit operator approval.",
            "4. Run the post-canary monitoring and manifest-fetch scripts.",
            "5. Run `phase15ad-live-canary-verification --strict-after-canary` against the fetched manifests.",
            "6. Keep broad Scheduler Telegram live closed until a separate approval step.",
            "",
            "## Safety",
            "",
            "- This CLI does not execute GCP commands.",
            "- This CLI does not call Telegram.",
            "- The live command targets one Cloud Run Job execution only.",
            "- Cloud Scheduler defaults must remain dry-run.",
            "- Subscriber-facing text must come from `final_briefing.parts`.",
            "",
            "## Artifacts",
            "",
        ]
    )
    for key, value in report["artifacts"].items():
        lines.append(f"- {key}: `{value}`")
    lines.extend(["", "## Next Verification Commands", ""])
    for command in report["next_verification_commands"]:
        lines.append(f"- `{command}`")
    return "\n".join(lines) + "\n"


def _check_notes(check: dict[str, Any]) -> str:
    issues = check.get("issues", [])
    if isinstance(issues, list) and issues:
        return "; ".join(
            f"{issue.get('category', 'issue')}:{issue.get('message', '')}"
            for issue in issues
            if isinstance(issue, dict)
        ).replace("|", "/")
    if check["name"] == "single_target_due":
        return f"due={check.get('schedule_due')} send={check.get('send_time_kst', '')}"
    return "ok"


def _render_verification_markdown(report: dict[str, Any]) -> str:
    summary = report["summary"]
    result = report["target_result"]
    lines = [
        "# Phase 15AD Limited Telegram Live Canary Verification",
        "",
        f"- date_kst: `{report['date_kst']}`",
        f"- overall_status: **{summary['overall_status']}**",
        f"- target_briefing_type: `{summary['target_briefing_type']}`",
        f"- telegram_api_call_performed_count: `{summary['telegram_api_call_performed_count']}`",
        f"- live_send_confirmed: `{summary['live_send_confirmed']}`",
        f"- sent_attempt_count: `{summary['sent_attempt_count']}`",
        f"- verification_calls_telegram_api: `{report['telegram_api_execution']}`",
        f"- broad_live_telegram_closed: `{summary['broad_live_telegram_closed']}`",
        "",
        "## Target Result",
        "",
        "| Field | Value |",
        "|---|---|",
        f"| scheduled_manifest_found | `{result['scheduled_manifest_found']}` |",
        f"| durable_manifest_found | `{result['durable_manifest_found']}` |",
        f"| telegram_manifest_found | `{result['telegram_manifest_found']}` |",
        f"| scheduled_status | `{result['scheduled_status']}` |",
        f"| scheduled_telegram_mode | `{result['scheduled_telegram_mode']}` |",
        f"| scheduled_send_status | `{result['scheduled_send_status']}` |",
        f"| scheduled_api_call_performed | `{result['scheduled_api_call_performed']}` |",
        f"| durable_output_status | `{result['durable_output_status']}` |",
        f"| telegram_send_mode | `{result['telegram_send_mode']}` |",
        f"| telegram_dispatch_status | `{result['telegram_dispatch_status']}` |",
        f"| telegram_api_call_performed | `{result['telegram_api_call_performed']}` |",
        f"| live_send_confirmed | `{result['live_send_confirmed']}` |",
        "",
        "## Issues",
        "",
    ]
    issues = result.get("issues", [])
    if not issues:
        lines.append("- none")
    else:
        for issue in issues:
            lines.append(
                f"- `{issue.get('severity')}` `{issue.get('category')}`: {issue.get('message')}"
            )
    lines.extend(
        [
            "",
            "## Safety",
            "",
            "- This verifier does not call Telegram.",
            "- Telegram API call count here is observed from manifests only.",
            "- A successful canary does not enable broad scheduled Telegram live.",
            "",
        ]
    )
    return "\n".join(lines)
