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
from .phase13_telegram_dry_run import generate_phase13_telegram_dry_run_report
from .phase13_live_smoke import generate_phase13_live_smoke_report
from .phase14_deployment_dry_run import generate_phase14_deployment_dry_run_report
from .phase14b_deployment_hardening import generate_phase14b_deployment_hardening_report
from .cli_handlers_sources import _parse_briefing_types


def phase13_telegram_dry_run_command(args: argparse.Namespace) -> int:
    project_root = find_project_root(Path.cwd())
    runtime = RuntimeConfig.load(
        project_root,
        env_file=resolve_project_path(project_root, args.env_file),
    )
    input_dir = resolve_project_path(project_root, args.input_dir)
    output_dir = resolve_project_path(project_root, args.output_dir)
    briefing_types = _parse_briefing_types(args.briefing_types)
    report = generate_phase13_telegram_dry_run_report(
        project_root=project_root,
        input_dir=input_dir,
        output_dir=output_dir,
        runtime=runtime,
        briefing_types=briefing_types,
    )
    report_dir = Path(str(report["report_dir"]))
    summary = report["summary"]
    print(f"phase13_report_json: {report_dir / 'phase13_telegram_dry_run_report.json'}")
    print(f"phase13_report_md: {report_dir / 'phase13_telegram_dry_run_report.md'}")
    print(f"overall_status: {summary['overall_status']}")
    print(f"status_counts: {summary['status_counts']}")
    print(f"success_count: {summary['success_count']}/{report['briefing_count']}")
    print(f"dispatch_decision_counts: {summary['dispatch_decision_counts']}")
    print(f"api_call_performed_count: {summary['api_call_performed_count']}")
    print(f"operator_review_required_count: {summary['operator_review_required_count']}")
    return 0 if summary["status_counts"]["FAIL"] == 0 else 1


def phase13_live_smoke_command(args: argparse.Namespace) -> int:
    project_root = find_project_root(Path.cwd())
    runtime = RuntimeConfig.load(
        project_root,
        env_file=resolve_project_path(project_root, args.env_file),
    )
    source_run_dir = (
        resolve_project_path(project_root, args.source_run_dir)
        if args.source_run_dir.strip()
        else None
    )
    briefing_type = args.briefing_type.strip() or None
    report = generate_phase13_live_smoke_report(
        project_root=project_root,
        input_report_path=resolve_project_path(project_root, args.phase13_report),
        output_dir=resolve_project_path(project_root, args.output_dir),
        runtime=runtime,
        source_run_dir=source_run_dir,
        briefing_type=briefing_type,
        confirm_live_send=args.confirm_live_send,
    )
    report_dir = Path(str(report["report_dir"]))
    summary = report["summary"]
    print(f"phase13d_report_json: {report_dir / 'phase13_live_smoke_report.json'}")
    print(f"phase13d_report_md: {report_dir / 'phase13_live_smoke_report.md'}")
    print(f"overall_status: {summary['overall_status']}")
    print(f"briefing_type: {report['briefing_type']}")
    print(f"dispatch_decision: {summary['dispatch_decision']}")
    print(f"dispatch_status: {summary['dispatch_status']}")
    print(f"api_call_performed: {summary['api_call_performed']}")
    print(f"attempt_count: {summary['attempt_count']}")
    if summary["overall_status"] != "PASS":
        errors = report.get("result", {}).get("error_summary", [])
        if errors:
            print(f"error_summary: {errors}")
    return 0 if summary["overall_status"] == "PASS" else 1


def phase14_deployment_dry_run_command(args: argparse.Namespace) -> int:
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
    report = generate_phase14_deployment_dry_run_report(
        schedule=schedule,
        date_kst=date_kst,
        output_dir=output_dir,
        runtime=runtime,
        market_calendar=calendar,
        briefing_type=args.briefing_type,
        due_only=args.due_only,
        llm_mode=args.llm_mode,
        collector_mode=args.collector_mode,
        telegram_mode=args.telegram_mode,
        schedule_path=schedule_path,
    )
    report_dir = Path(str(report["report_dir"]))
    summary = report["summary"]
    print(f"phase14_report_json: {report_dir / 'phase14_deployment_dry_run_report.json'}")
    print(f"phase14_report_md: {report_dir / 'phase14_deployment_dry_run_report.md'}")
    print(f"cloud_run_jobs: {report_dir / 'cloud_run_jobs.dry_run.json'}")
    print(f"cloud_scheduler_jobs: {report_dir / 'cloud_scheduler_jobs.dry_run.json'}")
    print(f"automation_plan: {report_dir / 'automation' / 'automation_plan.json'}")
    print(f"overall_status: {summary['overall_status']}")
    print(f"job_count: {summary['job_count']}")
    print(f"due_job_count: {summary['due_job_count']}")
    print(f"cloud_run_job_count: {summary['cloud_run_job_count']}")
    print(f"scheduler_job_count: {summary['scheduler_job_count']}")
    print(f"deployment_ready: {summary['deployment_ready']}")
    print(f"missing_deployment_keys: {summary['missing_deployment_keys']}")
    return 0 if summary["overall_status"] != "FAIL" else 1


def phase14b_deployment_hardening_command(args: argparse.Namespace) -> int:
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
    report = generate_phase14b_deployment_hardening_report(
        project_root=project_root,
        schedule=schedule,
        date_kst=date_kst,
        output_dir=output_dir,
        runtime=runtime,
        market_calendar=calendar,
        briefing_type=args.briefing_type,
        due_only=args.due_only,
        llm_mode=args.llm_mode,
        collector_mode=args.collector_mode,
        telegram_mode=args.telegram_mode,
        schedule_path=schedule_path,
    )
    report_dir = Path(str(report["report_dir"]))
    summary = report["summary"]
    print(f"phase14b_report_json: {report_dir / 'phase14b_deployment_hardening_report.json'}")
    print(f"phase14b_report_md: {report_dir / 'phase14b_deployment_hardening_report.md'}")
    print(f"container_build_plan: {report_dir / 'container_build_plan.dry_run.json'}")
    print(f"cloud_run_jobs: {report_dir / 'cloud_run_jobs.hardened.dry_run.json'}")
    print(f"cloud_scheduler_jobs: {report_dir / 'cloud_scheduler_jobs.hardened.dry_run.json'}")
    print(f"gcloud_commands: {report_dir / 'gcloud_commands.dry_run.ps1'}")
    print(f"overall_status: {summary['overall_status']}")
    print(f"command_plan_ready: {summary['command_plan_ready']}")
    print(f"job_count: {summary['job_count']}")
    print(f"cloud_run_job_count: {summary['cloud_run_job_count']}")
    print(f"scheduler_job_count: {summary['scheduler_job_count']}")
    print(f"missing_required: {summary['missing_required']}")
    return 0 if summary["overall_status"] != "FAIL" else 1
