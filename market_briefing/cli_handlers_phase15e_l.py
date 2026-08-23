from __future__ import annotations

import argparse
from pathlib import Path
from .automation import (
    default_date_kst,
    load_automation_schedule,
)
from .config import RuntimeConfig
from .market_calendar import load_market_calendar
from .paths import (
    find_project_root,
    resolve_project_path,
)
from .phase15e_scheduler_resume import generate_phase15e_scheduler_resume_plan
from .phase15g_first_window_monitoring import generate_phase15g_first_window_monitoring_plan
from .phase15h_first_window_verification import generate_phase15h_first_window_verification_report
from .phase15i_pre_live_security_gate import generate_phase15i_pre_live_security_gate_report
from .phase15l_provider_rerun_plan import generate_phase15l_provider_rerun_plan


def phase15e_scheduler_resume_plan_command(args: argparse.Namespace) -> int:
    project_root = find_project_root(Path.cwd())
    runtime = RuntimeConfig.load(
        project_root,
        env_file=resolve_project_path(project_root, args.env_file),
    )
    schedule_path = args.schedule
    schedule = load_automation_schedule(resolve_project_path(project_root, schedule_path))
    calendar = load_market_calendar(resolve_project_path(project_root, args.calendar))
    output_dir = resolve_project_path(project_root, args.output_dir)
    date_kst = args.date_kst or default_date_kst(schedule.timezone)
    report = generate_phase15e_scheduler_resume_plan(
        schedule=schedule,
        date_kst=date_kst,
        output_dir=output_dir,
        runtime=runtime,
        market_calendar=calendar,
        briefing_type=args.briefing_type,
        resume_policy=args.resume_policy,
        schedule_path=schedule_path,
    )
    report_dir = Path(str(report["artifacts"]["report_json"])).parent
    summary = report["summary"]
    print(f"phase15e_report_json: {report_dir / 'phase15e_scheduler_resume_plan.json'}")
    print(f"phase15e_report_md: {report_dir / 'phase15e_scheduler_resume_plan.md'}")
    print(f"status_script: {report_dir / 'gcloud_07_scheduler_status.dry_run.ps1'}")
    print(f"resume_script: {report_dir / 'gcloud_08_resume_schedulers.dry_run.ps1'}")
    print(f"pause_script: {report_dir / 'gcloud_09_pause_schedulers.dry_run.ps1'}")
    print(f"monitoring_script: {report_dir / 'gcloud_10_first_window_monitoring.dry_run.ps1'}")
    print(f"overall_status: {summary['overall_status']}")
    print(f"resume_policy: {summary['resume_policy']}")
    print(f"scheduler_job_count: {summary['scheduler_job_count']}")
    print(f"gcp_execution: {report['gcp_execution']}")
    print(f"telegram_api_execution: {report['telegram_api_execution']}")
    print(f"broad_live_telegram_closed: {summary['broad_live_telegram_closed']}")
    return 0 if summary["overall_status"] != "FAIL" else 1


def phase15g_first_window_monitoring_plan_command(args: argparse.Namespace) -> int:
    project_root = find_project_root(Path.cwd())
    runtime = RuntimeConfig.load(
        project_root,
        env_file=resolve_project_path(project_root, args.env_file),
    )
    schedule_path = args.schedule
    schedule = load_automation_schedule(resolve_project_path(project_root, schedule_path))
    calendar = load_market_calendar(resolve_project_path(project_root, args.calendar))
    output_dir = resolve_project_path(project_root, args.output_dir)
    date_kst = args.date_kst or default_date_kst(schedule.timezone)
    report = generate_phase15g_first_window_monitoring_plan(
        schedule=schedule,
        date_kst=date_kst,
        output_dir=output_dir,
        runtime=runtime,
        market_calendar=calendar,
        schedule_path=schedule_path,
        durable_output_bucket=args.durable_output_bucket,
    )
    report_dir = Path(str(report["artifacts"]["report_json"])).parent
    summary = report["summary"]
    print(f"phase15g_report_json: {report_dir / 'phase15g_first_window_monitoring_plan.json'}")
    print(f"phase15g_report_md: {report_dir / 'phase15g_first_window_monitoring_plan.md'}")
    print(f"monitoring_script: {report_dir / 'gcloud_11_first_window_targeted_monitoring.dry_run.ps1'}")
    print(f"manifest_fetch_script: {report_dir / 'gcloud_12_first_window_gcs_manifest_fetch.dry_run.ps1'}")
    print(f"overall_status: {summary['overall_status']}")
    print(f"due_job_count: {summary['due_job_count']}")
    print(f"due_briefing_types: {', '.join(summary['due_briefing_types'])}")
    print(f"gcp_execution: {report['gcp_execution']}")
    print(f"telegram_api_execution: {report['telegram_api_execution']}")
    print(f"broad_live_telegram_closed: {summary['broad_live_telegram_closed']}")
    return 0 if summary["overall_status"] != "FAIL" else 1


def phase15h_first_window_verification_command(args: argparse.Namespace) -> int:
    project_root = find_project_root(Path.cwd())
    report = generate_phase15h_first_window_verification_report(
        phase15g_report_path=resolve_project_path(project_root, args.phase15g_report),
        manifest_dir=resolve_project_path(project_root, args.manifest_dir),
        output_dir=resolve_project_path(project_root, args.output_dir),
        strict_after_window=args.strict_after_window,
    )
    report_dir = Path(str(report["artifacts"]["report_json"])).parent
    summary = report["summary"]
    print(f"phase15h_report_json: {report_dir / 'phase15h_first_window_verification_report.json'}")
    print(f"phase15h_report_md: {report_dir / 'phase15h_first_window_verification_report.md'}")
    print(f"overall_status: {summary['overall_status']}")
    print(f"job_count: {summary['job_count']}")
    print(f"status_counts: {summary['status_counts']}")
    print(f"telegram_api_call_performed_count: {summary['telegram_api_call_performed_count']}")
    print(f"missing_scheduled_manifest_count: {summary['missing_scheduled_manifest_count']}")
    print(f"missing_durable_manifest_count: {summary['missing_durable_manifest_count']}")
    print(f"provider_limit_blocked_count: {summary.get('provider_limit_blocked_count', 0)}")
    print(f"strict_after_window: {report['strict_after_window']}")
    return 0 if summary["overall_status"] != "FAIL" else 1


def phase15i_pre_live_security_gate_command(args: argparse.Namespace) -> int:
    project_root = find_project_root(Path.cwd())
    report = generate_phase15i_pre_live_security_gate_report(
        project_root=project_root,
        phase15h_report_path=resolve_project_path(project_root, args.phase15h_report),
        output_dir=resolve_project_path(project_root, args.output_dir),
        date_kst=args.date_kst,
    )
    report_dir = Path(str(report["artifacts"]["report_json"])).parent
    summary = report["summary"]
    print(f"phase15i_report_json: {report_dir / 'phase15i_pre_live_security_gate_report.json'}")
    print(f"phase15i_report_md: {report_dir / 'phase15i_pre_live_security_gate_report.md'}")
    print(f"overall_status: {summary['overall_status']}")
    print(f"status_counts: {summary['status_counts']}")
    print(f"secret_finding_count: {summary['secret_finding_count']}")
    print(f"broad_live_ready: {summary['broad_live_ready']}")
    print(f"gcp_execution: {report['gcp_execution']}")
    print(f"telegram_api_execution: {report['telegram_api_execution']}")
    return 0 if summary["overall_status"] != "FAIL" else 1


def phase15l_provider_rerun_plan_command(args: argparse.Namespace) -> int:
    project_root = find_project_root(Path.cwd())
    runtime = RuntimeConfig.load(
        project_root,
        env_file=resolve_project_path(project_root, args.env_file),
    )
    project_id = args.project_id.strip() or runtime.value("GCP_PROJECT_ID").strip()
    region = args.region.strip() or runtime.value("GCP_REGION", "asia-northeast3").strip()
    region = region or "asia-northeast3"
    report = generate_phase15l_provider_rerun_plan(
        phase15h_report_path=resolve_project_path(project_root, args.phase15h_report),
        output_dir=resolve_project_path(project_root, args.output_dir),
        project_id=project_id or "${GCP_PROJECT_ID}",
        region=region,
    )
    report_dir = Path(str(report["artifacts"]["report_json"])).parent
    summary = report["summary"]
    print(f"phase15l_report_json: {report_dir / 'phase15l_provider_rerun_plan.json'}")
    print(f"phase15l_report_md: {report_dir / 'phase15l_provider_rerun_plan.md'}")
    print(f"rerun_script: {report_dir / 'gcloud_13_provider_limit_aware_rerun.dry_run.ps1'}")
    print(f"overall_status: {summary['overall_status']}")
    print(f"provider_blocked_count: {summary['provider_blocked_count']}")
    print(f"rerun_job_count: {summary['rerun_job_count']}")
    print(f"recommended_first_job: {summary['recommended_first_job']}")
    print(f"telegram_api_execution: {report['telegram_api_execution']}")
    return 0
