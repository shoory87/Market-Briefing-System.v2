from __future__ import annotations

from pathlib import Path
from typing import Any

from .automation import AutomationSchedule, build_automation_plan
from .config import RuntimeConfig
from .errors import MarketBriefingError
from .jsonio import write_json_file
from .market_calendar import MarketCalendar


PHASE14B_REPORT_SCHEMA_VERSION = "phase14b_deployment_hardening_report.v1"
PHASE14B_DEFAULT_OUTPUT_DIR = Path("outputs") / "phase14b_deployment_hardening"
PHASE14B_STAGE = "phase14b_container_deployment_command_hardening"
DEFAULT_ARTIFACT_REPOSITORY = "market-briefing"
DEFAULT_IMAGE_NAME = "market-briefing-system-v2"
DEFAULT_IMAGE_TAG = "latest"
DEFAULT_RUN_SERVICE_ACCOUNT_ID = "market-briefing-run"
DEFAULT_SCHEDULER_SERVICE_ACCOUNT_ID = "market-briefing-scheduler"
APPROVED_GEMINI_MODEL_IDS = {
    "MODEL_GEMINI_FLASH": "gemini-3.5-flash",
    "MODEL_GEMINI_LITE": "gemini-3.1-flash-lite",
}
MODEL_ENV_DEFAULTS = {
    "MODEL_GPT_STRATEGIST": "openai/gpt-4.1",
    "MODEL_GPT_MINI": "openai/gpt-4.1-mini",
    **APPROVED_GEMINI_MODEL_IDS,
}
REQUIRED_APIS = [
    "run.googleapis.com",
    "cloudscheduler.googleapis.com",
    "artifactregistry.googleapis.com",
    "cloudbuild.googleapis.com",
    "secretmanager.googleapis.com",
    "iamcredentials.googleapis.com",
]
LLM_SECRET_ENV_NAMES = [
    "GITHUB_MODELS_TOKEN",
    "GEMINI_API_KEY",
]
COLLECTOR_SECRET_ENV_NAMES = [
    "DART_API_KEY",
    "NAVER_CLIENT_ID",
    "NAVER_CLIENT_SECRET",
    "KRX_API_KEY",
    "FRED_API_KEY",
    "BLS_API_KEY",
    "ALPHA_VANTAGE_API_KEY",
    "ECOS_API_KEY",
    "KIS_APP_KEY",
    "KIS_APP_SECRET",
    "DATA_GO_KR_SERVICE_KEY",
]
TELEGRAM_SECRET_ENV_NAMES = [
    "TELEGRAM_BOT_TOKEN",
    "TELEGRAM_CHAT_ID",
]
TELEGRAM_MODES = {"preview", "dry_run", "live"}


class Phase14BDeploymentHardeningError(MarketBriefingError):
    """Raised when Phase 14B deployment hardening configuration is invalid."""


def generate_phase14b_deployment_hardening_report(
    *,
    project_root: Path,
    schedule: AutomationSchedule,
    date_kst: str,
    output_dir: Path,
    runtime: RuntimeConfig,
    market_calendar: MarketCalendar | None = None,
    briefing_type: str | None = None,
    due_only: bool = False,
    llm_mode: str = "live",
    collector_mode: str = "live",
    telegram_mode: str = "dry_run",
    schedule_path: str | None = None,
) -> dict[str, Any]:
    if telegram_mode not in TELEGRAM_MODES:
        raise Phase14BDeploymentHardeningError("telegram_mode must be preview, dry_run, or live")

    config = _deployment_config(runtime)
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
    cloud_run_jobs = [
        _cloud_run_job_spec(
            job=job,
            config=config,
            schedule_path=schedule_path or "configs/automation_schedule.example.json",
            llm_mode=llm_mode,
            collector_mode=collector_mode,
            telegram_mode=telegram_mode,
        )
        for job in automation_plan["jobs"]
    ]
    scheduler_jobs = [_scheduler_job_spec(job=job, config=config) for job in cloud_run_jobs]
    setup_plan = _setup_plan(
        config=config,
        secret_env_names=_secret_env_names(
            llm_mode=llm_mode,
            collector_mode=collector_mode,
            telegram_mode=telegram_mode,
        ),
    )
    build_plan = _container_build_plan(project_root=project_root, config=config)
    readiness = _readiness(
        project_root=project_root,
        runtime=runtime,
        config=config,
        telegram_mode=telegram_mode,
    )
    summary = _summary(
        automation_plan=automation_plan,
        cloud_run_jobs=cloud_run_jobs,
        scheduler_jobs=scheduler_jobs,
        readiness=readiness,
    )
    report_dir = output_dir / date_kst
    artifacts = {
        "report_json": str(report_dir / "phase14b_deployment_hardening_report.json"),
        "report_md": str(report_dir / "phase14b_deployment_hardening_report.md"),
        "container_build_plan": str(report_dir / "container_build_plan.dry_run.json"),
        "cloud_run_jobs": str(report_dir / "cloud_run_jobs.hardened.dry_run.json"),
        "cloud_scheduler_jobs": str(report_dir / "cloud_scheduler_jobs.hardened.dry_run.json"),
        "gcloud_commands": str(report_dir / "gcloud_commands.dry_run.ps1"),
        "gcloud_setup": str(report_dir / "gcloud_01_setup.dry_run.ps1"),
        "gcloud_secrets": str(report_dir / "gcloud_02_secrets_and_access.dry_run.ps1"),
        "gcloud_secret_checks": str(report_dir / "gcloud_03_secret_version_checks.dry_run.ps1"),
        "gcloud_build": str(report_dir / "gcloud_04_build_image.dry_run.ps1"),
        "gcloud_deploy_jobs": str(report_dir / "gcloud_05_deploy_cloud_run_jobs.dry_run.ps1"),
        "gcloud_scheduler": str(report_dir / "gcloud_06_create_scheduler_jobs.dry_run.ps1"),
    }
    report = {
        "schema_version": PHASE14B_REPORT_SCHEMA_VERSION,
        "phase": PHASE14B_STAGE,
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
        "readiness": readiness,
        "resolved_config": config,
        "setup_plan": setup_plan,
        "container_build_plan": build_plan,
        "cloud_run_jobs": cloud_run_jobs,
        "cloud_scheduler_jobs": scheduler_jobs,
        "recommended_env_updates": _recommended_env_updates(runtime=runtime, config=config),
        "artifacts": artifacts,
        "acceptance_policy": {
            "pass": "Commands are generated from concrete GCP metadata without executing GCP, Telegram, or LLM calls.",
            "needs_review": "Commands are generated but project metadata or container files are incomplete.",
            "fail": "No deployment command set can be generated.",
        },
        "references": {
            "cloud_run_jobs": "https://docs.cloud.google.com/run/docs/create-jobs",
            "cloud_run_scheduled_jobs": "https://docs.cloud.google.com/run/docs/execute/jobs-on-schedule",
            "cloud_scheduler_http_auth": "https://docs.cloud.google.com/scheduler/docs/http-target-auth",
            "cloud_build_artifact_registry": "https://docs.cloud.google.com/build/docs/build-push-docker-image",
            "artifact_registry_push_pull": "https://docs.cloud.google.com/artifact-registry/docs/docker/pushing-and-pulling",
            "iam_service_accounts": "https://docs.cloud.google.com/iam/docs/service-accounts-create",
        },
    }
    _write_artifacts(
        report_dir=report_dir,
        report=report,
        build_plan=build_plan,
        cloud_run_jobs=cloud_run_jobs,
        scheduler_jobs=scheduler_jobs,
        setup_plan=setup_plan,
    )
    return report


def _deployment_config(runtime: RuntimeConfig) -> dict[str, str]:
    project_id = runtime.value("GCP_PROJECT_ID").strip()
    region = runtime.value("GCP_REGION", "asia-northeast3").strip() or "asia-northeast3"
    scheduler_region = runtime.value("CLOUD_SCHEDULER_REGION", region).strip() or region
    artifact_repo = (
        runtime.value("ARTIFACT_REPOSITORY").strip()
        or runtime.value("CLOUD_RUN_ARTIFACT_REPOSITORY").strip()
        or DEFAULT_ARTIFACT_REPOSITORY
    )
    image_name = runtime.value("CLOUD_RUN_IMAGE_NAME").strip() or DEFAULT_IMAGE_NAME
    image_tag = runtime.value("CLOUD_RUN_IMAGE_TAG").strip() or DEFAULT_IMAGE_TAG
    derived_image = (
        f"{region}-docker.pkg.dev/{project_id}/{artifact_repo}/{image_name}:{image_tag}"
        if project_id
        else "${CLOUD_RUN_IMAGE}"
    )
    image = runtime.value("CLOUD_RUN_IMAGE").strip() or derived_image
    run_sa = runtime.value("CLOUD_RUN_SERVICE_ACCOUNT").strip() or _service_account_email(
        DEFAULT_RUN_SERVICE_ACCOUNT_ID,
        project_id,
    )
    scheduler_sa = runtime.value("CLOUD_SCHEDULER_SERVICE_ACCOUNT").strip() or _service_account_email(
        DEFAULT_SCHEDULER_SERVICE_ACCOUNT_ID,
        project_id,
    )
    cloud_output_dir = runtime.value("CLOUD_RUN_OUTPUT_DIR", "/workspace/outputs").strip() or "/workspace/outputs"
    idempotency_store = runtime.value("TELEGRAM_IDEMPOTENCY_STORE", "local").strip() or "local"
    idempotency_gcs_bucket = (
        runtime.value("TELEGRAM_IDEMPOTENCY_GCS_BUCKET").strip()
        or runtime.value("GCS_BUCKET").strip()
    )
    idempotency_gcs_prefix = (
        runtime.value("TELEGRAM_IDEMPOTENCY_GCS_PREFIX", "telegram_idempotency").strip()
        or "telegram_idempotency"
    )
    durable_output_store = runtime.value("DURABLE_OUTPUT_STORE", "local").strip() or "local"
    durable_output_gcs_bucket = (
        runtime.value("DURABLE_OUTPUT_GCS_BUCKET").strip()
        or runtime.value("GCS_BUCKET").strip()
    )
    durable_output_gcs_prefix = (
        runtime.value("DURABLE_OUTPUT_GCS_PREFIX", "scheduled_outputs").strip()
        or "scheduled_outputs"
    )
    model_env = {
        name: runtime.value(name, default).strip() or default
        for name, default in MODEL_ENV_DEFAULTS.items()
    }
    sec_user_agent = (
        runtime.value("SEC_USER_AGENT").strip()
        or "market-briefing-system-v2 contact@example.com"
    )
    llm_run_call_budget = _non_negative_env_value(
        runtime.value("CLOUD_RUN_LLM_RUN_CALL_BUDGET", "2").strip() or "2",
        "CLOUD_RUN_LLM_RUN_CALL_BUDGET",
    )
    return {
        "project_id": project_id or "${GCP_PROJECT_ID}",
        "region": region,
        "scheduler_region": scheduler_region,
        "artifact_repository": artifact_repo,
        "image_name": image_name,
        "image_tag": image_tag,
        "cloud_run_image": image,
        "cloud_run_service_account_id": DEFAULT_RUN_SERVICE_ACCOUNT_ID,
        "cloud_scheduler_service_account_id": DEFAULT_SCHEDULER_SERVICE_ACCOUNT_ID,
        "cloud_run_service_account": run_sa,
        "cloud_scheduler_service_account": scheduler_sa,
        "cloud_run_output_dir": cloud_output_dir,
        "cloud_run_tasks": runtime.value("CLOUD_RUN_TASKS", "1").strip() or "1",
        "cloud_run_max_retries": runtime.value("CLOUD_RUN_MAX_RETRIES", "0").strip() or "0",
        "cloud_run_task_timeout": runtime.value("CLOUD_RUN_TASK_TIMEOUT", "3600s").strip() or "3600s",
        "cloud_run_cpu": runtime.value("CLOUD_RUN_CPU", "1").strip() or "1",
        "cloud_run_memory": runtime.value("CLOUD_RUN_MEMORY", "1Gi").strip() or "1Gi",
        "telegram_idempotency_store": idempotency_store,
        "telegram_idempotency_gcs_bucket": idempotency_gcs_bucket,
        "telegram_idempotency_gcs_prefix": idempotency_gcs_prefix,
        "durable_output_store": durable_output_store,
        "durable_output_gcs_bucket": durable_output_gcs_bucket,
        "durable_output_gcs_prefix": durable_output_gcs_prefix,
        "llm_run_call_budget": llm_run_call_budget,
        "sec_user_agent": sec_user_agent,
        "telegram_message_thread_id": runtime.value("TELEGRAM_MESSAGE_THREAD_ID").strip(),
        **model_env,
    }


def _service_account_email(account_id: str, project_id: str) -> str:
    if not project_id:
        return f"{account_id}@${{GCP_PROJECT_ID}}.iam.gserviceaccount.com"
    return f"{account_id}@{project_id}.iam.gserviceaccount.com"


def _non_negative_env_value(value: str, key: str) -> str:
    try:
        parsed = int(value)
    except ValueError as exc:
        raise Phase14BDeploymentHardeningError(f"{key} must be an integer") from exc
    if parsed < 0:
        raise Phase14BDeploymentHardeningError(f"{key} must be a non-negative integer")
    return str(parsed)


def _setup_plan(*, config: dict[str, str], secret_env_names: list[str]) -> dict[str, Any]:
    project = config["project_id"]
    region = config["region"]
    repo = config["artifact_repository"]
    run_sa = config["cloud_run_service_account"]
    scheduler_sa = config["cloud_scheduler_service_account"]
    cloud_build_runtime_sa = (
        f'$projectNumber = gcloud projects describe "{project}" '
        f'--format "value(projectNumber)" --project "{project}"; '
        f'$cloudBuildRuntimeSa = "$projectNumber-compute@developer.gserviceaccount.com"'
    )
    commands = [
        _cmd("set_project", f'gcloud config set project "{project}"'),
        _cmd("enable_apis", f'gcloud services enable {" ".join(REQUIRED_APIS)} --project "{project}"'),
        _cmd("resolve_cloud_build_runtime_service_account", cloud_build_runtime_sa),
        _cmd(
            "create_artifact_repository",
            (
                f'$existing = gcloud artifacts repositories list '
                f'--location "{region}" --filter "name:{repo}" '
                f'--format "value(name)" --project "{project}"; '
                f'if (-not $existing) {{ gcloud artifacts repositories create "{repo}" '
                f'--repository-format "docker" --location "{region}" '
                f'--description "Market briefing Docker images" --project "{project}" }} '
                f'else {{ Write-Output "Artifact Registry repository already exists: {repo}" }}'
            ),
        ),
        _cmd(
            "create_cloud_run_service_account",
            (
                f'$existing = gcloud iam service-accounts list '
                f'--filter "email={run_sa}" --format "value(email)" --project "{project}"; '
                f'if (-not $existing) {{ gcloud iam service-accounts create "{config["cloud_run_service_account_id"]}" '
                f'--display-name "Market Briefing Cloud Run Runtime" --project "{project}" }} '
                f'else {{ Write-Output "Service account already exists: {run_sa}" }}'
            ),
        ),
        _cmd(
            "create_scheduler_service_account",
            (
                f'$existing = gcloud iam service-accounts list '
                f'--filter "email={scheduler_sa}" --format "value(email)" --project "{project}"; '
                f'if (-not $existing) {{ gcloud iam service-accounts create "{config["cloud_scheduler_service_account_id"]}" '
                f'--display-name "Market Briefing Scheduler Invoker" --project "{project}" }} '
                f'else {{ Write-Output "Service account already exists: {scheduler_sa}" }}'
            ),
        ),
        _cmd(
            "grant_cloud_build_artifact_registry_writer",
            (
                f'gcloud projects add-iam-policy-binding "{project}" '
                f'--member "serviceAccount:$cloudBuildRuntimeSa" '
                f'--role "roles/artifactregistry.writer" --project "{project}"'
            ),
        ),
        _cmd(
            "grant_cloud_build_log_writer",
            (
                f'gcloud projects add-iam-policy-binding "{project}" '
                f'--member "serviceAccount:$cloudBuildRuntimeSa" '
                f'--role "roles/logging.logWriter" --project "{project}"'
            ),
        ),
        _cmd(
            "grant_cloud_build_storage_object_viewer",
            (
                f'gcloud projects add-iam-policy-binding "{project}" '
                f'--member "serviceAccount:$cloudBuildRuntimeSa" '
                f'--role "roles/storage.objectViewer" --project "{project}"'
            ),
        ),
    ]
    secret_commands: list[dict[str, str]] = []
    for name in secret_env_names:
        secret_commands.extend(
            [
                _cmd(
                    f"create_secret_{name}",
                    (
                        f'$existing = gcloud secrets list '
                        f'--filter "name:{name}" --format "value(name)" --project "{project}"; '
                        f'if (-not $existing) {{ gcloud secrets create "{name}" '
                        f'--replication-policy "automatic" --project "{project}" }} '
                        f'else {{ Write-Output "Secret already exists: {name}" }}'
                    ),
                ),
                _cmd(
                    f"grant_secret_accessor_{name}",
                    (
                        f'gcloud secrets add-iam-policy-binding "{name}" '
                        f'--member "serviceAccount:{run_sa}" '
                        f'--role "roles/secretmanager.secretAccessor" --project "{project}"'
                    ),
                ),
            ]
        )
    secret_version_check_commands = [
        _cmd(
            f"check_secret_version_{name}",
            (
                f'if (-not (gcloud secrets versions list "{name}" '
                f'--filter "state=ENABLED" --format "value(name)" '
                f'--limit 1 --project "{project}")) '
                f'{{ throw "Missing enabled Secret Manager version: {name}" }}'
            ),
        )
        for name in secret_env_names
    ]
    return {
        "required_apis": REQUIRED_APIS,
        "commands": commands,
        "secret_commands": secret_commands,
        "secret_version_check_commands": secret_version_check_commands,
        "notes": [
            "Commands are generated for review only and are not executed by this CLI.",
            "Create secret versions in Console or with gcloud secrets versions add before deploy; do not write secret values to repo files.",
            "If a repository, service account, or secret already exists, use describe/list first instead of recreating blindly.",
        ],
    }


def _container_build_plan(*, project_root: Path, config: dict[str, str]) -> dict[str, Any]:
    image = config["cloud_run_image"]
    project = config["project_id"]
    return {
        "dockerfile": str(project_root / "Dockerfile"),
        "dockerignore": str(project_root / ".dockerignore"),
        "image": image,
        "build_command": f'gcloud builds submit --tag "{image}" . --project "{project}"',
        "local_smoke_command": "python -m market_briefing --help",
        "container_entrypoint": ["python", "-m", "market_briefing"],
        "network_execution": False,
        "gcp_execution": False,
    }


def _cloud_run_job_spec(
    *,
    job: dict[str, Any],
    config: dict[str, str],
    schedule_path: str,
    llm_mode: str,
    collector_mode: str,
    telegram_mode: str,
) -> dict[str, Any]:
    briefing_type = str(job["briefing_type"])
    job_name = str(job["cloud_run_job_name"])
    args = [
        "scheduled-briefing-job",
        "--briefing-type",
        briefing_type,
        "--schedule",
        schedule_path,
        "--output-dir",
        config["cloud_run_output_dir"],
        "--due-only",
    ]
    secret_env_names = _secret_env_names(
        llm_mode=llm_mode,
        collector_mode=collector_mode,
        telegram_mode=telegram_mode,
    )
    plain_env = {
        "APP_ENV": "cloud",
        "TIMEZONE": "Asia/Seoul",
        "OUTPUT_DIR": config["cloud_run_output_dir"],
        "LOG_LEVEL": "INFO",
        "COLLECTOR_TIMEOUT_SECONDS": "20",
        "COLLECTOR_MODE": str(job["execution_policy"]["collector_mode"]),
        "LLM_MODE": str(job["execution_policy"]["llm_mode"]),
        "TELEGRAM_MODE": telegram_mode,
        "SEC_USER_AGENT": config["sec_user_agent"],
        "LLM_MAX_RETRIES": "0",
        "LLM_RUN_CALL_BUDGET": config["llm_run_call_budget"],
        "REQUIRE_DURABLE_TELEGRAM_IDEMPOTENCY": "true",
        "TELEGRAM_IDEMPOTENCY_STORE": config["telegram_idempotency_store"],
    }
    for name in MODEL_ENV_DEFAULTS:
        plain_env[name] = config[name]
    if config["telegram_idempotency_gcs_bucket"]:
        plain_env["TELEGRAM_IDEMPOTENCY_GCS_BUCKET"] = config["telegram_idempotency_gcs_bucket"]
        plain_env["TELEGRAM_IDEMPOTENCY_GCS_PREFIX"] = config["telegram_idempotency_gcs_prefix"]
    if config["durable_output_gcs_bucket"]:
        plain_env["DURABLE_OUTPUT_STORE"] = config["durable_output_store"]
        plain_env["DURABLE_OUTPUT_GCS_BUCKET"] = config["durable_output_gcs_bucket"]
        plain_env["DURABLE_OUTPUT_GCS_PREFIX"] = config["durable_output_gcs_prefix"]
    if telegram_mode == "live" and config["telegram_message_thread_id"]:
        plain_env["TELEGRAM_MESSAGE_THREAD_ID"] = config["telegram_message_thread_id"]
    deploy_command = _cloud_run_deploy_command(
        job_name=job_name,
        config=config,
        args=args,
        plain_env=plain_env,
        secret_env_names=secret_env_names,
    )
    return {
        "briefing_type": briefing_type,
        "job_name": job_name,
        "project_id": config["project_id"],
        "region": config["region"],
        "image": config["cloud_run_image"],
        "service_account": config["cloud_run_service_account"],
        "entrypoint": ["python", "-m", "market_briefing"],
        "args": args,
        "plain_env": plain_env,
        "env_secret_names": secret_env_names,
        "telegram_mode": telegram_mode,
        "schedule_label": job["schedule_label"],
        "send_time_kst": job["send_time_kst"],
        "calendar_gate_required": True,
        "network_execution": False,
        "gcp_execution": False,
        "deploy_command": deploy_command,
        "grant_scheduler_invoker_command": (
            f'gcloud run jobs add-iam-policy-binding "{job_name}" '
            f'--region "{config["region"]}" '
            f'--member "serviceAccount:{config["cloud_scheduler_service_account"]}" '
            f'--role "roles/run.invoker" --project "{config["project_id"]}"'
        ),
    }


def _scheduler_job_spec(*, job: dict[str, Any], config: dict[str, str]) -> dict[str, Any]:
    scheduler_name = f"scheduler-{job['job_name']}"
    uri = (
        "https://run.googleapis.com/v2/projects/"
        f"{config['project_id']}/locations/{config['region']}/jobs/{job['job_name']}:run"
    )
    command = (
        f'$existing = gcloud scheduler jobs list '
        f'--location "{config["scheduler_region"]}" '
        f'--filter "name:{scheduler_name}" --format "value(name)" '
        f'--project "{config["project_id"]}"; '
        f'if (-not $existing) {{ gcloud scheduler jobs create http "{scheduler_name}" '
        f'--location "{config["scheduler_region"]}" '
        f'--schedule "{_cron_expression(str(job["send_time_kst"]), str(job["schedule_label"]))}" '
        f'--time-zone "Asia/Seoul" --uri "{uri}" --http-method "POST" '
        f'--oauth-service-account-email "{config["cloud_scheduler_service_account"]}" '
        f'--project "{config["project_id"]}" }} '
        f'else {{ Write-Output "Scheduler job already exists: {scheduler_name}" }}'
    )
    return {
        "briefing_type": job["briefing_type"],
        "scheduler_job_name": scheduler_name,
        "schedule": _cron_expression(str(job["send_time_kst"]), str(job["schedule_label"])),
        "time_zone": "Asia/Seoul",
        "region": config["scheduler_region"],
        "target_type": "cloud_run_job_run_api",
        "target_uri": uri,
        "http_method": "POST",
        "oauth_service_account_email": config["cloud_scheduler_service_account"],
        "calendar_gate_required": True,
        "network_execution": False,
        "gcp_execution": False,
        "create_command": command,
    }


def _cloud_run_deploy_command(
    *,
    job_name: str,
    config: dict[str, str],
    args: list[str],
    plain_env: dict[str, str],
    secret_env_names: list[str],
) -> str:
    args_text = ",".join(args)
    env_text = ",".join(f"{key}={value}" for key, value in plain_env.items())
    secret_text = ",".join(f"{name}={name}:latest" for name in secret_env_names)
    return (
        f'gcloud run jobs deploy "{job_name}" '
        f'--image "{config["cloud_run_image"]}" '
        f'--region "{config["region"]}" '
        f'--service-account "{config["cloud_run_service_account"]}" '
        f'--tasks "{config["cloud_run_tasks"]}" '
        f'--max-retries "{config["cloud_run_max_retries"]}" '
        f'--task-timeout "{config["cloud_run_task_timeout"]}" '
        f'--cpu "{config["cloud_run_cpu"]}" '
        f'--memory "{config["cloud_run_memory"]}" '
        f'--set-env-vars "{env_text}" '
        f'--set-secrets "{secret_text}" '
        f'--args "{args_text}" '
        f'--project "{config["project_id"]}"'
    )


def _secret_env_names(*, llm_mode: str, collector_mode: str, telegram_mode: str) -> list[str]:
    names: list[str] = []
    if llm_mode == "live":
        names.extend(LLM_SECRET_ENV_NAMES)
    if collector_mode == "live":
        names.extend(COLLECTOR_SECRET_ENV_NAMES)
    names.extend(TELEGRAM_SECRET_ENV_NAMES)
    return names


def _cron_expression(send_time_kst: str, schedule_label: str) -> str:
    hour, minute = send_time_kst.split(":", 1)
    day_field = "1-5" if schedule_label == "business_day" else "*"
    return f"{int(minute)} {int(hour)} * * {day_field}"


def _readiness(
    *,
    project_root: Path,
    runtime: RuntimeConfig,
    config: dict[str, str],
    telegram_mode: str,
) -> dict[str, Any]:
    files = {
        "dockerfile": (project_root / "Dockerfile").exists(),
        "dockerignore": (project_root / ".dockerignore").exists(),
        "pyproject": (project_root / "pyproject.toml").exists(),
    }
    env_status = {
        "GCP_PROJECT_ID": "present" if runtime.value("GCP_PROJECT_ID").strip() else "missing",
        "CLOUD_RUN_IMAGE": "present" if runtime.value("CLOUD_RUN_IMAGE").strip() else "derived",
        "CLOUD_RUN_SERVICE_ACCOUNT": (
            "present" if runtime.value("CLOUD_RUN_SERVICE_ACCOUNT").strip() else "derived"
        ),
        "CLOUD_SCHEDULER_SERVICE_ACCOUNT": (
            "present" if runtime.value("CLOUD_SCHEDULER_SERVICE_ACCOUNT").strip() else "derived"
        ),
    }
    missing_required = [key for key, value in env_status.items() if value == "missing"]
    durable_storage = _cloud_run_durable_storage_readiness(config)
    gemini_models = _gemini_model_readiness(config)
    live_idempotency_ready = telegram_mode != "live"
    if telegram_mode == "live":
        live_idempotency_ready = False
    return {
        "container_files": files,
        "env_status": env_status,
        "missing_required": missing_required,
        "cloud_run_durable_storage_ready": durable_storage["ready"],
        "cloud_run_durable_storage_issues": durable_storage["issues"],
        "gemini_models_ready": gemini_models["ready"],
        "gemini_model_issues": gemini_models["issues"],
        "resolved_image": config["cloud_run_image"],
        "resolved_cloud_run_service_account": config["cloud_run_service_account"],
        "resolved_cloud_scheduler_service_account": config["cloud_scheduler_service_account"],
        "command_plan_ready": (
            all(files.values()) and not missing_required and gemini_models["ready"]
        ),
        "live_idempotency_ready": live_idempotency_ready,
        "gcp_execution": False,
        "notes": [
            "Derived service-account emails still require actual gcloud service-account creation.",
            "Derived image URI still requires Artifact Registry repository creation and image build/push.",
            "Broad scheduled Telegram live delivery remains closed until operator approval and first-window monitoring.",
        ],
    }


def _gemini_model_readiness(config: dict[str, str]) -> dict[str, Any]:
    issues = [
        f"{name} must resolve to {approved_model_id}"
        for name, approved_model_id in APPROVED_GEMINI_MODEL_IDS.items()
        if config.get(name) != approved_model_id
    ]
    return {"ready": not issues, "issues": issues}


def _cloud_run_durable_storage_readiness(config: dict[str, str]) -> dict[str, Any]:
    issues: list[str] = []
    if config["telegram_idempotency_store"] != "gcs":
        issues.append("TELEGRAM_IDEMPOTENCY_STORE must be gcs for Cloud Run scheduled dry-runs.")
    if not config["telegram_idempotency_gcs_bucket"]:
        issues.append("TELEGRAM_IDEMPOTENCY_GCS_BUCKET or GCS_BUCKET is required.")
    if config["durable_output_store"] != "gcs":
        issues.append("DURABLE_OUTPUT_STORE must be gcs for Cloud Run scheduled dry-runs.")
    if not config["durable_output_gcs_bucket"]:
        issues.append("DURABLE_OUTPUT_GCS_BUCKET or GCS_BUCKET is required.")
    return {"ready": not issues, "issues": issues}


def _summary(
    *,
    automation_plan: dict[str, Any],
    cloud_run_jobs: list[dict[str, Any]],
    scheduler_jobs: list[dict[str, Any]],
    readiness: dict[str, Any],
) -> dict[str, Any]:
    if not automation_plan["job_count"] or not all(readiness["container_files"].values()):
        overall = "FAIL"
    elif (
        not readiness["command_plan_ready"]
        or not readiness["live_idempotency_ready"]
        or not readiness["cloud_run_durable_storage_ready"]
    ):
        overall = "NEEDS_REVIEW"
    else:
        overall = "PASS"
    return {
        "overall_status": overall,
        "job_count": automation_plan["job_count"],
        "due_job_count": automation_plan["due_job_count"],
        "cloud_run_job_count": len(cloud_run_jobs),
        "scheduler_job_count": len(scheduler_jobs),
        "command_plan_ready": readiness["command_plan_ready"],
        "live_idempotency_ready": readiness["live_idempotency_ready"],
        "cloud_run_durable_storage_ready": readiness["cloud_run_durable_storage_ready"],
        "cloud_run_durable_storage_issues": readiness["cloud_run_durable_storage_issues"],
        "missing_required": readiness["missing_required"],
        "network_execution": False,
        "gcp_execution": False,
        "telegram_api_execution": False,
    }


def _recommended_env_updates(*, runtime: RuntimeConfig, config: dict[str, str]) -> list[str]:
    candidates = {
        "GCP_PROJECT_ID": config["project_id"],
        "GCP_REGION": config["region"],
        "CLOUD_SCHEDULER_REGION": config["scheduler_region"],
        "ARTIFACT_REPOSITORY": config["artifact_repository"],
        "CLOUD_RUN_IMAGE": config["cloud_run_image"],
        "CLOUD_RUN_SERVICE_ACCOUNT": config["cloud_run_service_account"],
        "CLOUD_SCHEDULER_SERVICE_ACCOUNT": config["cloud_scheduler_service_account"],
        "CLOUD_RUN_OUTPUT_DIR": config["cloud_run_output_dir"],
        "CLOUD_RUN_TASK_TIMEOUT": config["cloud_run_task_timeout"],
        "CLOUD_RUN_MAX_RETRIES": config["cloud_run_max_retries"],
    }
    return [
        f"Add-Content -Path .env -Value '{key}={value}'"
        for key, value in candidates.items()
        if not runtime.value(key).strip() and "${" not in value
    ]


def _write_artifacts(
    *,
    report_dir: Path,
    report: dict[str, Any],
    build_plan: dict[str, Any],
    cloud_run_jobs: list[dict[str, Any]],
    scheduler_jobs: list[dict[str, Any]],
    setup_plan: dict[str, Any],
) -> None:
    write_json_file(report_dir / "phase14b_deployment_hardening_report.json", report)
    write_json_file(report_dir / "container_build_plan.dry_run.json", build_plan)
    write_json_file(report_dir / "cloud_run_jobs.hardened.dry_run.json", {"jobs": cloud_run_jobs})
    write_json_file(report_dir / "cloud_scheduler_jobs.hardened.dry_run.json", {"jobs": scheduler_jobs})
    sections = _gcloud_command_sections(
        setup_plan=setup_plan,
        build_plan=build_plan,
        cloud_run_jobs=cloud_run_jobs,
        scheduler_jobs=scheduler_jobs,
    )
    (report_dir / "gcloud_commands.dry_run.ps1").write_text(
        _render_gcloud_commands(sections),
        encoding="utf-8",
    )
    for filename, section_name in [
        ("gcloud_01_setup.dry_run.ps1", "setup"),
        ("gcloud_02_secrets_and_access.dry_run.ps1", "secrets_and_access"),
        ("gcloud_03_secret_version_checks.dry_run.ps1", "secret_version_checks"),
        ("gcloud_04_build_image.dry_run.ps1", "build_image"),
        ("gcloud_05_deploy_cloud_run_jobs.dry_run.ps1", "deploy_cloud_run_jobs"),
        ("gcloud_06_create_scheduler_jobs.dry_run.ps1", "create_scheduler_jobs"),
    ]:
        (report_dir / filename).write_text(
            _render_gcloud_stage_script(section_name, sections[section_name]),
            encoding="utf-8",
        )
    (report_dir / "phase14b_deployment_hardening_report.md").write_text(
        _render_markdown(report),
        encoding="utf-8",
    )


def _gcloud_command_sections(
    *,
    setup_plan: dict[str, Any],
    build_plan: dict[str, Any],
    cloud_run_jobs: list[dict[str, Any]],
    scheduler_jobs: list[dict[str, Any]],
) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {
        "setup": [],
        "secrets_and_access": [],
        "secret_version_checks": [],
        "build_image": [build_plan["build_command"]],
        "deploy_cloud_run_jobs": [],
        "create_scheduler_jobs": [],
    }
    for command in setup_plan["commands"]:
        sections["setup"].append(command["command"])
    for command in setup_plan["secret_commands"]:
        sections["secrets_and_access"].append(command["command"])
    for command in setup_plan["secret_version_check_commands"]:
        sections["secret_version_checks"].append(command["command"])
    for job in cloud_run_jobs:
        sections["deploy_cloud_run_jobs"].append(job["deploy_command"])
        sections["deploy_cloud_run_jobs"].append(job["grant_scheduler_invoker_command"])
    for job in scheduler_jobs:
        sections["create_scheduler_jobs"].append(job["create_command"])
    return sections


def _render_gcloud_commands(sections: dict[str, list[str]]) -> str:
    lines = [
        "# Phase 14B gcloud command dry-run",
        "# Review before running. This file is generated; the Phase 14B CLI did not execute these commands.",
        "$ErrorActionPreference = 'Stop'",
    ]
    for section_name, commands in [
        ("Setup", sections["setup"]),
        ("Secret resources and runtime access", sections["secrets_and_access"]),
        ("Secret version checks", sections["secret_version_checks"]),
        ("Build and push container image", sections["build_image"]),
        ("Deploy Cloud Run jobs", sections["deploy_cloud_run_jobs"]),
        ("Create Cloud Scheduler jobs", sections["create_scheduler_jobs"]),
    ]:
        lines.extend(["", f"# {section_name}"])
        lines.extend(commands)
    return "\n".join(lines) + "\n"


def _render_gcloud_stage_script(section_name: str, commands: list[str]) -> str:
    lines = [
        f"# Phase 14C staged gcloud script: {section_name}",
        "# Review before running. This file is generated; the Phase 14B CLI did not execute these commands.",
        "$ErrorActionPreference = 'Stop'",
        "",
    ]
    lines.extend(commands)
    return "\n".join(lines) + "\n"


def _render_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Phase 14B Container / Deployment Command Hardening",
        "",
        f"- date_kst: `{report['date_kst']}`",
        f"- overall_status: **{report['summary']['overall_status']}**",
        f"- command_plan_ready: `{report['summary']['command_plan_ready']}`",
        f"- cloud_run_durable_storage_ready: `{report['summary']['cloud_run_durable_storage_ready']}`",
        f"- job_count: `{report['summary']['job_count']}`",
        f"- cloud_run_job_count: `{report['summary']['cloud_run_job_count']}`",
        f"- scheduler_job_count: `{report['summary']['scheduler_job_count']}`",
        f"- gcp_execution: `{report['gcp_execution']}`",
        f"- telegram_api_execution: `{report['telegram_api_execution']}`",
        "",
        "## Resolved Config",
        "",
        f"- project_id: `{report['resolved_config']['project_id']}`",
        f"- region: `{report['resolved_config']['region']}`",
        f"- image: `{report['resolved_config']['cloud_run_image']}`",
        f"- cloud_run_service_account: `{report['resolved_config']['cloud_run_service_account']}`",
        f"- cloud_scheduler_service_account: `{report['resolved_config']['cloud_scheduler_service_account']}`",
        "",
    ]
    durable_issues = report["summary"].get("cloud_run_durable_storage_issues", [])
    if durable_issues:
        lines.extend(["## Durable Storage Issues", ""])
        for issue in durable_issues:
            lines.append(f"- {issue}")
        lines.append("")
    lines.extend(
        [
            "## Cloud Run Jobs",
            "",
            "| Briefing | Job | Args Prefix |",
            "|---|---|---|",
        ]
    )
    for job in report["cloud_run_jobs"]:
        lines.append(
            f"| {job['briefing_type']} | {job['job_name']} | `{','.join(job['args'][:5])}` |"
        )
    lines.extend(["", "## Artifacts", ""])
    for key, value in report["artifacts"].items():
        lines.append(f"- {key}: `{value}`")
    if report["recommended_env_updates"]:
        lines.extend(["", "## Recommended .env Updates", ""])
        for command in report["recommended_env_updates"]:
            lines.append(f"- `{command}`")
    return "\n".join(lines) + "\n"


def _cmd(name: str, command: str) -> dict[str, str]:
    return {"name": name, "command": command}
