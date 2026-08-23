from __future__ import annotations

from pathlib import Path
from typing import Any

from .errors import MarketBriefingError
from .jsonio import load_json_file, write_json_file


PHASE15L_REPORT_SCHEMA_VERSION = "phase15l_provider_rerun_plan.v1"
PHASE15L_DEFAULT_OUTPUT_DIR = Path("outputs") / "phase15l_provider_rerun_plan"
PHASE15L_STAGE = "phase15l_provider_limit_aware_rerun_plan"


class Phase15LProviderRerunPlanError(MarketBriefingError):
    """Raised when Phase 15L provider rerun planning cannot be prepared."""


def generate_phase15l_provider_rerun_plan(
    *,
    phase15h_report_path: Path,
    output_dir: Path,
    project_id: str,
    region: str = "asia-northeast3",
) -> dict[str, Any]:
    phase15h_report = load_json_file(phase15h_report_path)
    date_kst = str(phase15h_report.get("date_kst", ""))
    if not date_kst:
        raise Phase15LProviderRerunPlanError("Phase 15H report is missing date_kst.")

    phase15g_report = _load_phase15g_report(phase15h_report, phase15h_report_path)
    job_name_by_type = _job_name_by_briefing_type(phase15g_report)
    blocked_jobs = _provider_blocked_jobs(phase15h_report)
    rerun_jobs = [
        _rerun_job_spec(
            job=result,
            cloud_run_job_name=job_name_by_type.get(
                str(result.get("briefing_type", "")),
                _default_cloud_run_job_name(str(result.get("briefing_type", ""))),
            ),
            project_id=project_id,
            region=region,
        )
        for result in blocked_jobs
    ]
    rerun_jobs = sorted(rerun_jobs, key=_rerun_order_key)

    summary = {
        "overall_status": "NEEDS_OPERATOR_ACTION" if rerun_jobs else "PASS",
        "provider_blocked_count": len(blocked_jobs),
        "rerun_job_count": len(rerun_jobs),
        "telegram_api_execution": False,
        "gcp_execution": False,
        "broad_live_telegram_closed": True,
        "recommended_first_job": rerun_jobs[0]["briefing_type"] if rerun_jobs else "",
    }
    report_dir = output_dir / date_kst
    report = {
        "schema_version": PHASE15L_REPORT_SCHEMA_VERSION,
        "phase": PHASE15L_STAGE,
        "date_kst": date_kst,
        "phase15h_report": str(phase15h_report_path),
        "network_execution": False,
        "gcp_execution": False,
        "telegram_api_execution": False,
        "summary": summary,
        "rerun_policy": {
            "execute_one_job_at_a_time": True,
            "stop_after_each_run_and_fetch_manifest": True,
            "do_not_enable_telegram_live": True,
            "do_not_run_gemini_primary_jobs_until_quota_reset": True,
            "after_hours_first_reason": (
                "after_hours_briefing uses GitHub Models as primary; it can validate the "
                "Phase 15K template false-positive fix before retrying Gemini-primary jobs."
            ),
        },
        "rerun_jobs": rerun_jobs,
        "artifacts": {
            "report_json": str(report_dir / "phase15l_provider_rerun_plan.json"),
            "report_md": str(report_dir / "phase15l_provider_rerun_plan.md"),
            "rerun_script": str(report_dir / "gcloud_13_provider_limit_aware_rerun.dry_run.ps1"),
        },
    }
    _write_artifacts(report_dir=report_dir, report=report)
    return report


def _load_phase15g_report(
    phase15h_report: dict[str, Any],
    phase15h_report_path: Path,
) -> dict[str, Any]:
    value = str(phase15h_report.get("phase15g_report", "")).strip()
    if not value:
        return {}
    path = Path(value)
    if not path.is_absolute():
        path = phase15h_report_path.parent / path
        if not path.exists():
            path = Path(value)
    if not path.exists():
        return {}
    data = load_json_file(path)
    return data if isinstance(data, dict) else {}


def _job_name_by_briefing_type(phase15g_report: dict[str, Any]) -> dict[str, str]:
    jobs = phase15g_report.get("due_jobs", [])
    if not isinstance(jobs, list):
        return {}
    result: dict[str, str] = {}
    for job in jobs:
        if not isinstance(job, dict):
            continue
        briefing_type = str(job.get("briefing_type", "")).strip()
        cloud_run_job_name = str(job.get("cloud_run_job_name", "")).strip()
        if briefing_type and cloud_run_job_name:
            result[briefing_type] = cloud_run_job_name
    return result


def _provider_blocked_jobs(phase15h_report: dict[str, Any]) -> list[dict[str, Any]]:
    results = phase15h_report.get("job_results", [])
    if not isinstance(results, list):
        return []
    blocked: list[dict[str, Any]] = []
    for result in results:
        if not isinstance(result, dict):
            continue
        categories = result.get("provider_limit_categories", [])
        if isinstance(categories, list) and categories:
            blocked.append(result)
    return blocked


def _rerun_job_spec(
    *,
    job: dict[str, Any],
    cloud_run_job_name: str,
    project_id: str,
    region: str,
) -> dict[str, Any]:
    briefing_type = str(job.get("briefing_type", ""))
    categories = [
        str(category)
        for category in job.get("provider_limit_categories", [])
        if str(category).strip()
    ]
    strategy = _rerun_strategy(briefing_type, categories)
    command = (
        f"gcloud run jobs execute {cloud_run_job_name} "
        f"--region {region} --project {project_id} --wait"
    )
    return {
        "briefing_type": briefing_type,
        "cloud_run_job_name": cloud_run_job_name,
        "provider_limit_categories": categories,
        "recommended_order": strategy["order"],
        "rerun_group": strategy["group"],
        "ready_to_run_now": strategy["ready_to_run_now"],
        "wait_condition": strategy["wait_condition"],
        "reason": strategy["reason"],
        "command": command,
    }


def _rerun_strategy(briefing_type: str, categories: list[str]) -> dict[str, Any]:
    if briefing_type == "after_hours_briefing":
        return {
            "order": 1,
            "group": "github_primary_after_hours_smoke",
            "ready_to_run_now": "quota_dependent",
            "wait_condition": "Prefer after Gemini reset or when GitHub Models is responsive.",
            "reason": (
                "Run after_hours first because the primary route is GitHub Models and "
                "Phase 15K hardened template_like_output false-positive handling."
            ),
        }
    if "quota_exhausted" in categories:
        return {
            "order": 2,
            "group": "gemini_primary_after_quota_reset",
            "ready_to_run_now": False,
            "wait_condition": "Run only after Gemini free-tier quota reset or capacity upgrade.",
            "reason": "This job hit Gemini free-tier quota_exhausted and should not be retried in a batch.",
        }
    return {
        "order": 3,
        "group": "manual_review",
        "ready_to_run_now": False,
        "wait_condition": "Inspect latest llm_trace and Cloud Run logs first.",
        "reason": "Provider limit category is not enough to safely rerun automatically.",
    }


def _rerun_order_key(job: dict[str, Any]) -> tuple[int, str]:
    return (int(job.get("recommended_order", 99)), str(job.get("briefing_type", "")))


def _default_cloud_run_job_name(briefing_type: str) -> str:
    return "market-briefing-" + briefing_type.replace("_", "-")


def _write_artifacts(*, report_dir: Path, report: dict[str, Any]) -> None:
    report_dir.mkdir(parents=True, exist_ok=True)
    write_json_file(report_dir / "phase15l_provider_rerun_plan.json", report)
    (report_dir / "phase15l_provider_rerun_plan.md").write_text(
        _render_markdown(report),
        encoding="utf-8",
    )
    (report_dir / "gcloud_13_provider_limit_aware_rerun.dry_run.ps1").write_text(
        _render_script(report),
        encoding="utf-8",
    )


def _render_markdown(report: dict[str, Any]) -> str:
    summary = report["summary"]
    lines = [
        "# Phase 15L Provider-limit Aware Rerun Plan",
        "",
        f"- date_kst: `{report['date_kst']}`",
        f"- overall_status: **{summary['overall_status']}**",
        f"- provider_blocked_count: `{summary['provider_blocked_count']}`",
        f"- rerun_job_count: `{summary['rerun_job_count']}`",
        f"- recommended_first_job: `{summary['recommended_first_job']}`",
        f"- telegram_api_execution: `{summary['telegram_api_execution']}`",
        "",
        "## Rerun Jobs",
        "",
        "| Order | Briefing | Group | Ready | Wait Condition |",
        "|---:|---|---|---|---|",
    ]
    for job in report["rerun_jobs"]:
        lines.append(
            "| {order} | {briefing} | {group} | {ready} | {wait} |".format(
                order=job["recommended_order"],
                briefing=job["briefing_type"],
                group=job["rerun_group"],
                ready=job["ready_to_run_now"],
                wait=str(job["wait_condition"]).replace("|", "/"),
            )
        )
    lines.extend(
        [
            "",
            "## Commands",
            "",
            "Run one command at a time, then fetch manifests and run Phase 15H/15I again.",
            "",
            "```powershell",
        ]
    )
    for job in report["rerun_jobs"]:
        lines.append(f"# {job['briefing_type']} - {job['reason']}")
        lines.append(job["command"])
        lines.append("")
    lines.extend(["```", ""])
    return "\n".join(lines)


def _render_script(report: dict[str, Any]) -> str:
    lines = [
        "$ErrorActionPreference = 'Stop'",
        "# Phase 15L provider-limit aware rerun plan.",
        "# Review each command before execution. Do not run as a batch.",
        "# Telegram must remain dry_run on Cloud Run jobs.",
        "",
    ]
    for job in report["rerun_jobs"]:
        lines.extend(
            [
                f'Write-Output "=== {job["briefing_type"]} ==="',
                f'Write-Output "group: {job["rerun_group"]}"',
                f'Write-Output "wait_condition: {job["wait_condition"]}"',
                f'# {job["command"]}',
                "",
            ]
        )
    return "\n".join(lines)
