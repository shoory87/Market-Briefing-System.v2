from __future__ import annotations

from pathlib import Path
from typing import Any

from .automation import AutomationSchedule, build_automation_plan
from .config import RuntimeConfig
from .errors import MarketBriefingError
from .jsonio import write_json_file
from .market_calendar import MarketCalendar


PHASE14_REPORT_SCHEMA_VERSION = "phase14_deployment_dry_run_report.v1"
PHASE14_DEFAULT_OUTPUT_DIR = Path("outputs") / "phase14_deployment_dry_run"
PHASE14_STAGE = "phase14_scheduler_cloud_run_dry_run"
TELEGRAM_MODES = {"preview", "dry_run", "live"}


class Phase14DeploymentDryRunError(MarketBriefingError):
    """Raised when Phase 14 deployment dry-run configuration is invalid."""


def generate_phase14_deployment_dry_run_report(
    *,
    schedule: AutomationSchedule,
    date_kst: str,
    output_dir: Path,
    runtime: RuntimeConfig,
    market_calendar: MarketCalendar | None = None,
    briefing_type: str | None = None,
    due_only: bool = False,
    llm_mode: str = "sample",
    collector_mode: str = "planned",
    telegram_mode: str = "dry_run",
    schedule_path: str | None = None,
) -> dict[str, Any]:
    if telegram_mode not in TELEGRAM_MODES:
        raise Phase14DeploymentDryRunError("telegram_mode must be preview, dry_run, or live")
    automation_plan = build_automation_plan(
        schedule=schedule,
        date_kst=date_kst,
        output_dir=output_dir,
        briefing_type=briefing_type,
        market_calendar=market_calendar,
        due_only=due_only,
        llm_mode=llm_mode,
        collector_mode=collector_mode,
        schedule_path=schedule_path,
    )
    jobs = [_job_with_delivery(job, output_dir=output_dir, telegram_mode=telegram_mode) for job in automation_plan["jobs"]]
    cloud_run_jobs = [
        _cloud_run_job_spec(
            job=job,
            runtime=runtime,
            cloud_run_config=schedule.data.get("cloud_run", {}),
            telegram_mode=telegram_mode,
        )
        for job in jobs
    ]
    scheduler_jobs = [
        _scheduler_job_spec(
            job=job,
            runtime=runtime,
            scheduler_config=schedule.data.get("scheduler", {}),
            cloud_run_config=schedule.data.get("cloud_run", {}),
        )
        for job in jobs
    ]
    report_dir = output_dir / date_kst
    readiness = _deployment_readiness(
        runtime=runtime,
        telegram_mode=telegram_mode,
    )
    summary = _summary(
        automation_plan=automation_plan,
        cloud_run_jobs=cloud_run_jobs,
        scheduler_jobs=scheduler_jobs,
        readiness=readiness,
    )
    artifacts = {
        "automation_plan": str(report_dir / "automation" / "automation_plan.json"),
        "cloud_run_jobs": str(report_dir / "cloud_run_jobs.dry_run.json"),
        "cloud_scheduler_jobs": str(report_dir / "cloud_scheduler_jobs.dry_run.json"),
        "report_json": str(report_dir / "phase14_deployment_dry_run_report.json"),
        "report_md": str(report_dir / "phase14_deployment_dry_run_report.md"),
    }
    report = {
        "schema_version": PHASE14_REPORT_SCHEMA_VERSION,
        "phase": PHASE14_STAGE,
        "date_kst": date_kst,
        "timezone": schedule.timezone,
        "output_dir": str(output_dir),
        "report_dir": str(report_dir),
        "network_execution": False,
        "gcp_execution": False,
        "telegram_api_execution": False,
        "llm_mode": llm_mode,
        "collector_mode": collector_mode,
        "telegram_mode": telegram_mode,
        "due_only": due_only,
        "briefing_type": briefing_type or "",
        "summary": summary,
        "deployment_readiness": readiness,
        "artifacts": artifacts,
        "automation_plan": {**automation_plan, "jobs": jobs},
        "cloud_run_jobs": cloud_run_jobs,
        "cloud_scheduler_jobs": scheduler_jobs,
        "acceptance_policy": {
            "pass": "Dry-run artifacts are generated without GCP, Telegram, or LLM execution.",
            "needs_review": "Dry-run artifacts are generated but deployment variables or live-delivery readiness are incomplete.",
            "fail": "Required schedule/calendar configuration is invalid or no job can be planned.",
        },
        "references": {
            "cloud_run_jobs": "https://docs.cloud.google.com/run/docs/create-jobs",
            "cloud_run_execute_jobs": "https://docs.cloud.google.com/run/docs/execute/jobs",
            "cloud_run_scheduled_jobs": "https://docs.cloud.google.com/run/docs/execute/jobs-on-schedule",
            "cloud_scheduler_cron_timezone": "https://docs.cloud.google.com/scheduler/docs/configuring/cron-job-schedules",
            "cloud_scheduler_idempotency": "https://docs.cloud.google.com/scheduler/docs/overview",
        },
    }
    _write_artifacts(
        report_dir=report_dir,
        automation_plan=report["automation_plan"],
        cloud_run_jobs=cloud_run_jobs,
        scheduler_jobs=scheduler_jobs,
        report=report,
    )
    return report


def _job_with_delivery(
    job: dict[str, Any],
    *,
    output_dir: Path,
    telegram_mode: str,
) -> dict[str, Any]:
    run_dir = output_dir / str(job["as_of_kst"]).split(" ", 1)[0] / str(job["briefing_type"])
    send_command = (
        "python -m market_briefing send-telegram "
        f"--run-dir \"{run_dir}\" "
        f"--mode {telegram_mode}"
    )
    if telegram_mode == "live":
        send_command += " --confirm-live-send"
    return {
        **job,
        "execution_policy": {
            **job.get("execution_policy", {}),
            "telegram_delivery": telegram_mode,
            "cloud_run_scheduler": "phase14_dry_run_only",
        },
        "commands": [*job.get("commands", []), send_command],
        "telegram_send_command": send_command,
    }


def _cloud_run_job_spec(
    *,
    job: dict[str, Any],
    runtime: RuntimeConfig,
    cloud_run_config: dict[str, Any],
    telegram_mode: str,
) -> dict[str, Any]:
    region = _region(runtime, cloud_run_config)
    project_id = runtime.value("GCP_PROJECT_ID").strip() or "${GCP_PROJECT_ID}"
    image = runtime.value("CLOUD_RUN_IMAGE").strip() or "${CLOUD_RUN_IMAGE}"
    service_account = runtime.value("CLOUD_RUN_SERVICE_ACCOUNT").strip() or "${CLOUD_RUN_SERVICE_ACCOUNT}"
    job_name = str(job["cloud_run_job_name"])
    env_names = _cloud_run_env_names(telegram_mode)
    args = [
        "automation-plan",
        "--date-kst",
        str(job["as_of_kst"]).split(" ", 1)[0],
        "--briefing-type",
        str(job["briefing_type"]),
        "--collector-mode",
        str(job["execution_policy"]["collector_mode"]),
        "--llm-mode",
        str(job["execution_policy"]["llm_mode"]),
        "--output-dir",
        str(runtime.value("CLOUD_RUN_OUTPUT_DIR", "/workspace/outputs") or "/workspace/outputs"),
        "--due-only",
    ]
    return {
        "briefing_type": job["briefing_type"],
        "job_name": job_name,
        "project_id": project_id,
        "region": region,
        "image": image,
        "service_account": service_account,
        "entrypoint": "python -m market_briefing",
        "args": args,
        "env_secret_names": env_names,
        "local_execution_commands": job["commands"],
        "telegram_mode": telegram_mode,
        "network_execution": False,
        "gcp_execution": False,
        "gcloud_preview": _cloud_run_gcloud_preview(
            job_name=job_name,
            image=image,
            region=region,
            service_account=service_account,
            env_names=env_names,
        ),
    }


def _scheduler_job_spec(
    *,
    job: dict[str, Any],
    runtime: RuntimeConfig,
    scheduler_config: dict[str, Any],
    cloud_run_config: dict[str, Any],
) -> dict[str, Any]:
    region = _scheduler_region(runtime, scheduler_config, cloud_run_config)
    project_id = runtime.value("GCP_PROJECT_ID").strip() or "${GCP_PROJECT_ID}"
    service_account = (
        runtime.value("CLOUD_SCHEDULER_SERVICE_ACCOUNT").strip()
        or "${CLOUD_SCHEDULER_SERVICE_ACCOUNT}"
    )
    cron = _cron_expression(str(job["send_time_kst"]), str(job["schedule_label"]))
    scheduler_name = f"scheduler-{job['cloud_run_job_name']}"
    uri = (
        "https://run.googleapis.com/v2/projects/"
        f"{project_id}/locations/{_region(runtime, cloud_run_config)}/jobs/{job['cloud_run_job_name']}:run"
    )
    return {
        "briefing_type": job["briefing_type"],
        "scheduler_job_name": scheduler_name,
        "schedule": cron,
        "time_zone": str(scheduler_config.get("timezone", "Asia/Seoul")),
        "region": region,
        "target_type": "cloud_run_job_run_api",
        "target_uri": uri,
        "http_method": "POST",
        "oauth_service_account_email": service_account,
        "calendar_gate_required": True,
        "schedule_label": job["schedule_label"],
        "send_time_kst": job["send_time_kst"],
        "network_execution": False,
        "gcp_execution": False,
        "gcloud_preview": _scheduler_gcloud_preview(
            scheduler_name=scheduler_name,
            schedule=cron,
            time_zone=str(scheduler_config.get("timezone", "Asia/Seoul")),
            region=region,
            uri=uri,
            service_account=service_account,
        ),
    }


def _cloud_run_env_names(telegram_mode: str) -> list[str]:
    names = [
        "GITHUB_MODELS_TOKEN",
        "GEMINI_API_KEY",
        "DART_API_KEY",
        "NAVER_CLIENT_ID",
        "NAVER_CLIENT_SECRET",
        "FRED_API_KEY",
        "ALPHA_VANTAGE_API_KEY",
        "ECOS_API_KEY",
        "KIS_APP_KEY",
        "KIS_APP_SECRET",
        "DATA_GO_KR_SERVICE_KEY",
        "SEC_USER_AGENT",
    ]
    if telegram_mode == "live":
        names.extend(["TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "TELEGRAM_MESSAGE_THREAD_ID"])
    return names


def _deployment_readiness(*, runtime: RuntimeConfig, telegram_mode: str) -> dict[str, Any]:
    required_for_deployment = [
        "GCP_PROJECT_ID",
        "CLOUD_RUN_IMAGE",
        "CLOUD_RUN_SERVICE_ACCOUNT",
        "CLOUD_SCHEDULER_SERVICE_ACCOUNT",
    ]
    required_for_live_delivery = ["TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"] if telegram_mode == "live" else []
    statuses = {
        key: "present" if runtime.value(key).strip() else "missing"
        for key in [*required_for_deployment, *required_for_live_delivery]
    }
    missing = [key for key, value in statuses.items() if value == "missing"]
    return {
        "deployment_config_status": statuses,
        "missing_keys": missing,
        "deployment_ready": not any(key in missing for key in required_for_deployment),
        "live_delivery_ready": not any(key in missing for key in required_for_live_delivery),
        "live_delivery_requested": telegram_mode == "live",
        "broad_live_delivery_open": False,
        "notes": [
            "Phase 14 dry-run never calls GCP or Telegram APIs.",
            "Secret values are represented only by environment variable names.",
            "Cloud Scheduler can deliver more than once; Telegram idempotency remains required.",
        ],
    }


def _summary(
    *,
    automation_plan: dict[str, Any],
    cloud_run_jobs: list[dict[str, Any]],
    scheduler_jobs: list[dict[str, Any]],
    readiness: dict[str, Any],
) -> dict[str, Any]:
    if not automation_plan["job_count"]:
        overall = "FAIL"
    elif not readiness["deployment_ready"] or not readiness["live_delivery_ready"]:
        overall = "NEEDS_REVIEW"
    else:
        overall = "PASS"
    return {
        "overall_status": overall,
        "job_count": automation_plan["job_count"],
        "due_job_count": automation_plan["due_job_count"],
        "status_summary": automation_plan["status_summary"],
        "cloud_run_job_count": len(cloud_run_jobs),
        "scheduler_job_count": len(scheduler_jobs),
        "network_execution": False,
        "gcp_execution": False,
        "telegram_api_execution": False,
        "deployment_ready": readiness["deployment_ready"],
        "live_delivery_ready": readiness["live_delivery_ready"],
        "missing_deployment_keys": readiness["missing_keys"],
    }


def _write_artifacts(
    *,
    report_dir: Path,
    automation_plan: dict[str, Any],
    cloud_run_jobs: list[dict[str, Any]],
    scheduler_jobs: list[dict[str, Any]],
    report: dict[str, Any],
) -> None:
    write_json_file(report_dir / "automation" / "automation_plan.json", automation_plan)
    write_json_file(report_dir / "cloud_run_jobs.dry_run.json", {"jobs": cloud_run_jobs})
    write_json_file(report_dir / "cloud_scheduler_jobs.dry_run.json", {"jobs": scheduler_jobs})
    write_json_file(report_dir / "phase14_deployment_dry_run_report.json", report)
    (report_dir / "phase14_deployment_dry_run_report.md").write_text(
        _render_markdown(report),
        encoding="utf-8",
    )


def _cron_expression(send_time_kst: str, schedule_label: str) -> str:
    hour, minute = send_time_kst.split(":", 1)
    if schedule_label == "business_day":
        return f"{int(minute)} {int(hour)} * * 1-5"
    return f"{int(minute)} {int(hour)} * * *"


def _region(runtime: RuntimeConfig, cloud_run_config: dict[str, Any]) -> str:
    return (
        runtime.value("GCP_REGION").strip()
        or str(cloud_run_config.get("region", "")).strip()
        or "asia-northeast3"
    )


def _scheduler_region(
    runtime: RuntimeConfig,
    scheduler_config: dict[str, Any],
    cloud_run_config: dict[str, Any],
) -> str:
    return (
        runtime.value("CLOUD_SCHEDULER_REGION").strip()
        or str(scheduler_config.get("region", "")).strip()
        or _region(runtime, cloud_run_config)
    )


def _cloud_run_gcloud_preview(
    *,
    job_name: str,
    image: str,
    region: str,
    service_account: str,
    env_names: list[str],
) -> str:
    env_text = ",".join(f"{name}={name}:latest" for name in env_names)
    return (
        "gcloud run jobs deploy "
        f"{job_name} --image \"{image}\" --region \"{region}\" "
        f"--service-account \"{service_account}\" "
        f"--set-secrets \"{env_text}\""
    )


def _scheduler_gcloud_preview(
    *,
    scheduler_name: str,
    schedule: str,
    time_zone: str,
    region: str,
    uri: str,
    service_account: str,
) -> str:
    return (
        "gcloud scheduler jobs create http "
        f"{scheduler_name} --location \"{region}\" --schedule \"{schedule}\" "
        f"--time-zone \"{time_zone}\" --uri \"{uri}\" --http-method POST "
        f"--oauth-service-account-email \"{service_account}\""
    )


def _render_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Phase 14 Scheduler / Cloud Run Deployment Dry-run",
        "",
        f"- date_kst: {report['date_kst']}",
        f"- timezone: `{report['timezone']}`",
        f"- overall_status: **{report['summary']['overall_status']}**",
        f"- llm_mode: `{report['llm_mode']}`",
        f"- collector_mode: `{report['collector_mode']}`",
        f"- telegram_mode: `{report['telegram_mode']}`",
        f"- network_execution: `{report['network_execution']}`",
        f"- gcp_execution: `{report['gcp_execution']}`",
        f"- telegram_api_execution: `{report['telegram_api_execution']}`",
        "",
        "## Summary",
        "",
        f"- job_count: `{report['summary']['job_count']}`",
        f"- due_job_count: `{report['summary']['due_job_count']}`",
        f"- cloud_run_job_count: `{report['summary']['cloud_run_job_count']}`",
        f"- scheduler_job_count: `{report['summary']['scheduler_job_count']}`",
        f"- deployment_ready: `{report['summary']['deployment_ready']}`",
        f"- live_delivery_ready: `{report['summary']['live_delivery_ready']}`",
        f"- missing_deployment_keys: `{report['summary']['missing_deployment_keys']}`",
        "",
        "## Scheduler Jobs",
        "",
        "| Briefing | Cron | Timezone | Cloud Run Job | Calendar Gate |",
        "|---|---|---|---|---:|",
    ]
    cloud_run_by_type = {
        str(item["briefing_type"]): str(item["job_name"])
        for item in report["cloud_run_jobs"]
    }
    for scheduler_job in report["cloud_scheduler_jobs"]:
        briefing_type = str(scheduler_job["briefing_type"])
        lines.append(
            "| "
            + " | ".join(
                [
                    briefing_type,
                    str(scheduler_job["schedule"]),
                    str(scheduler_job["time_zone"]),
                    cloud_run_by_type.get(briefing_type, "-"),
                    "yes" if scheduler_job.get("calendar_gate_required") else "no",
                ]
            )
            + " |"
        )
    lines.extend(
        [
            "",
            "## Artifacts",
            "",
        ]
    )
    for key, value in report["artifacts"].items():
        lines.append(f"- {key}: `{value}`")
    return "\n".join(lines) + "\n"
