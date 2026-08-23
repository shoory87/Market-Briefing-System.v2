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
from .phase15aa_live_approval_checklist import generate_phase15aa_live_approval_checklist
from .phase15ab_limited_scheduled_dry_run import generate_phase15ab_limited_scheduled_dry_run_plan
from .phase15ad_live_canary_plan import (
    generate_phase15ad_live_canary_plan,
    generate_phase15ad_live_canary_verification_report,
)
from .cli_handlers_sources import _parse_path_list


def phase15aa_live_approval_checklist_command(args: argparse.Namespace) -> int:
    project_root = find_project_root(Path.cwd())
    report = generate_phase15aa_live_approval_checklist(
        phase15h_report_paths=[
            resolve_project_path(project_root, path)
            for path in _parse_path_list(args.phase15h_reports)
        ],
        phase15i_report_paths=[
            resolve_project_path(project_root, path)
            for path in _parse_path_list(args.phase15i_reports)
        ],
        sample_run_dir=resolve_project_path(project_root, args.sample_run_dir),
        output_dir=resolve_project_path(project_root, args.output_dir),
        date_kst=args.date_kst,
    )
    report_dir = Path(str(report["artifacts"]["report_json"])).parent
    summary = report["summary"]
    print(f"phase15aa_report_json: {report_dir / 'phase15aa_live_approval_checklist.json'}")
    print(f"phase15aa_report_md: {report_dir / 'phase15aa_live_approval_checklist.md'}")
    print(f"precheck_script: {report_dir / 'gcloud_14_broad_live_precheck.dry_run.ps1'}")
    print(f"overall_status: {summary['overall_status']}")
    print(f"evidence_ready: {summary['evidence_ready']}")
    print(f"operator_approval_required: {summary['operator_approval_required']}")
    print(f"live_transition_allowed_by_this_report: {summary['live_transition_allowed_by_this_report']}")
    print(f"telegram_api_execution: {report['telegram_api_execution']}")
    return 0 if summary["overall_status"] != "FAIL" else 1


def phase15ab_limited_scheduled_dry_run_command(args: argparse.Namespace) -> int:
    project_root = find_project_root(Path.cwd())
    runtime = RuntimeConfig.load(
        project_root,
        env_file=resolve_project_path(project_root, args.env_file),
    )
    schedule_path = args.schedule
    schedule = load_automation_schedule(resolve_project_path(project_root, schedule_path))
    calendar = load_market_calendar(resolve_project_path(project_root, args.calendar))
    date_kst = args.date_kst or default_date_kst(schedule.timezone)
    report = generate_phase15ab_limited_scheduled_dry_run_plan(
        schedule=schedule,
        date_kst=date_kst,
        output_dir=resolve_project_path(project_root, args.output_dir),
        runtime=runtime,
        market_calendar=calendar,
        target_briefing_types=tuple(_parse_path_list(args.target_briefing_types)),
        schedule_path=schedule_path,
        durable_output_bucket=args.durable_output_bucket,
        llm_run_call_budget=args.llm_run_call_budget,
        restore_llm_run_call_budget=args.restore_llm_run_call_budget,
    )
    report_dir = Path(str(report["artifacts"]["report_json"])).parent
    summary = report["summary"]
    print(f"phase15ab_report_json: {report_dir / 'phase15ab_limited_scheduled_dry_run_batch.json'}")
    print(f"phase15ab_report_md: {report_dir / 'phase15ab_limited_scheduled_dry_run_batch.md'}")
    print(f"precheck_script: {report_dir / 'gcloud_15ab_precheck.dry_run.ps1'}")
    print(f"isolate_targets_script: {report_dir / 'gcloud_15ab_isolate_targets.operator_run.ps1'}")
    print(f"monitoring_script: {report_dir / 'gcloud_15ab_monitoring.dry_run.ps1'}")
    print(f"manifest_fetch_script: {report_dir / 'gcloud_15ab_manifest_fetch.dry_run.ps1'}")
    print(f"restore_script: {report_dir / 'gcloud_15ab_restore.operator_run.ps1'}")
    print(f"overall_status: {summary['overall_status']}")
    print(f"target_job_count: {summary['target_job_count']}")
    print(f"target_briefing_types: {', '.join(summary['target_briefing_types'])}")
    print(f"estimated_max_provider_calls: {summary['estimated_max_provider_calls']}")
    print(f"telegram_api_execution: {report['telegram_api_execution']}")
    print(f"broad_live_telegram_closed: {summary['broad_live_telegram_closed']}")
    return 0 if summary["overall_status"] != "FAIL" else 1


def phase15ad_live_canary_plan_command(args: argparse.Namespace) -> int:
    project_root = find_project_root(Path.cwd())
    runtime = RuntimeConfig.load(
        project_root,
        env_file=resolve_project_path(project_root, args.env_file),
    )
    schedule_path = args.schedule
    schedule = load_automation_schedule(resolve_project_path(project_root, schedule_path))
    calendar = load_market_calendar(resolve_project_path(project_root, args.calendar))
    date_kst = args.date_kst or default_date_kst(schedule.timezone)
    report = generate_phase15ad_live_canary_plan(
        schedule=schedule,
        date_kst=date_kst,
        output_dir=resolve_project_path(project_root, args.output_dir),
        runtime=runtime,
        market_calendar=calendar,
        target_briefing_type=args.target_briefing_type,
        phase15h_report_path=resolve_project_path(project_root, args.phase15h_report),
        phase15i_report_path=resolve_project_path(project_root, args.phase15i_report),
        schedule_path=schedule_path,
        durable_output_bucket=args.durable_output_bucket,
        llm_run_call_budget=args.llm_run_call_budget,
        restore_llm_run_call_budget=args.restore_llm_run_call_budget,
    )
    report_dir = Path(str(report["artifacts"]["report_json"])).parent
    summary = report["summary"]
    print(f"phase15ad_report_json: {report_dir / 'phase15ad_live_canary_plan.json'}")
    print(f"phase15ad_report_md: {report_dir / 'phase15ad_live_canary_plan.md'}")
    print(f"precheck_script: {report_dir / 'gcloud_15ad_live_canary_precheck.dry_run.ps1'}")
    print(f"execute_script: {report_dir / 'gcloud_15ad_execute_live_canary.operator_run.ps1'}")
    print(f"monitoring_script: {report_dir / 'gcloud_15ad_post_canary_monitoring.dry_run.ps1'}")
    print(f"manifest_fetch_script: {report_dir / 'gcloud_15ad_fetch_canary_manifests.dry_run.ps1'}")
    print(f"overall_status: {summary['overall_status']}")
    print(f"evidence_ready: {summary['evidence_ready']}")
    print(f"target_briefing_type: {summary['target_briefing_type']}")
    print(f"target_send_time_kst: {summary['target_send_time_kst']}")
    print(f"operator_approval_required: {summary['operator_approval_required']}")
    print(f"telegram_api_execution: {report['telegram_api_execution']}")
    print(f"broad_live_telegram_closed: {summary['broad_live_telegram_closed']}")
    return 0 if summary["overall_status"] != "FAIL" else 1


def phase15ad_live_canary_verification_command(args: argparse.Namespace) -> int:
    project_root = find_project_root(Path.cwd())
    report = generate_phase15ad_live_canary_verification_report(
        phase15ad_report_path=resolve_project_path(project_root, args.phase15ad_report),
        manifest_dir=resolve_project_path(project_root, args.manifest_dir),
        output_dir=resolve_project_path(project_root, args.output_dir),
        strict_after_canary=args.strict_after_canary,
    )
    report_dir = Path(str(report["artifacts"]["report_json"])).parent
    summary = report["summary"]
    print(
        "phase15ad_verification_report_json: "
        f"{report_dir / 'phase15ad_live_canary_verification_report.json'}"
    )
    print(
        "phase15ad_verification_report_md: "
        f"{report_dir / 'phase15ad_live_canary_verification_report.md'}"
    )
    print(f"overall_status: {summary['overall_status']}")
    print(f"target_briefing_type: {summary['target_briefing_type']}")
    print(f"telegram_api_call_performed_count: {summary['telegram_api_call_performed_count']}")
    print(f"live_send_confirmed: {summary['live_send_confirmed']}")
    print(f"sent_attempt_count: {summary['sent_attempt_count']}")
    print(f"broad_live_telegram_closed: {summary['broad_live_telegram_closed']}")
    print(f"verification_calls_telegram_api: {report['telegram_api_execution']}")
    return 0 if summary["overall_status"] != "FAIL" else 1
