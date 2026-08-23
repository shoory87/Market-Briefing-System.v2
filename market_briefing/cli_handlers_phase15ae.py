from __future__ import annotations

import argparse
from pathlib import Path
from .automation import load_automation_schedule
from .config import RuntimeConfig
from .market_calendar import load_market_calendar
from .paths import (
    find_project_root,
    resolve_project_path,
)
from .phase15ae_limited_live_rollout import (
    generate_phase15ae_limited_live_rollout_plan,
    generate_phase15ae_limited_live_rollout_verification_report,
)
from .cli_handlers_sources import _parse_briefing_types


def phase15ae_limited_live_rollout_plan_command(args: argparse.Namespace) -> int:
    project_root = find_project_root(Path.cwd())
    runtime = RuntimeConfig.load(
        project_root,
        env_file=resolve_project_path(project_root, args.env_file),
    )
    schedule_path = args.schedule
    schedule = load_automation_schedule(resolve_project_path(project_root, schedule_path))
    calendar = load_market_calendar(resolve_project_path(project_root, args.calendar))
    target_briefing_types = _parse_briefing_types(args.target_briefing_types) or ()
    report = generate_phase15ae_limited_live_rollout_plan(
        schedule=schedule,
        date_kst=args.date_kst,
        output_dir=resolve_project_path(project_root, args.output_dir),
        runtime=runtime,
        market_calendar=calendar,
        target_briefing_types=target_briefing_types,
        phase15h_report_path=resolve_project_path(project_root, args.phase15h_report),
        phase15i_report_path=resolve_project_path(project_root, args.phase15i_report),
        phase15ad_verification_report_path=resolve_project_path(
            project_root,
            args.phase15ad_verification_report,
        ),
        schedule_path=schedule_path,
        durable_output_bucket=args.durable_output_bucket,
        llm_run_call_budget=args.llm_run_call_budget,
        restore_llm_run_call_budget=args.restore_llm_run_call_budget,
        llm_timeout_seconds=args.llm_timeout_seconds,
        restore_llm_timeout_seconds=args.restore_llm_timeout_seconds,
    )
    report_dir = Path(str(report["artifacts"]["report_json"])).parent
    summary = report["summary"]
    print(f"phase15ae_report_json: {report_dir / 'phase15ae_limited_live_rollout_plan.json'}")
    print(f"phase15ae_report_md: {report_dir / 'phase15ae_limited_live_rollout_plan.md'}")
    print(f"precheck_script: {report_dir / 'gcloud_15ae_precheck.dry_run.ps1'}")
    print(
        "isolate_targets_live_script: "
        f"{report_dir / 'gcloud_15ae_isolate_targets_live.operator_run.ps1'}"
    )
    print(f"monitoring_script: {report_dir / 'gcloud_15ae_monitoring.dry_run.ps1'}")
    print(f"manifest_fetch_script: {report_dir / 'gcloud_15ae_manifest_fetch.dry_run.ps1'}")
    print(f"restore_script: {report_dir / 'gcloud_15ae_restore_dry_run.operator_run.ps1'}")
    print(f"overall_status: {summary['overall_status']}")
    print(f"evidence_ready: {summary['evidence_ready']}")
    print(f"target_job_count: {summary['target_job_count']}")
    print(f"target_briefing_types: {', '.join(summary['target_briefing_types'])}")
    print(f"estimated_max_provider_calls: {summary['estimated_max_provider_calls']}")
    print(f"operator_approval_required: {summary['operator_approval_required']}")
    print(f"telegram_api_execution: {report['telegram_api_execution']}")
    print(f"broad_live_telegram_closed: {summary['broad_live_telegram_closed']}")
    return 0 if summary["overall_status"] != "FAIL" else 1


def phase15ae_limited_live_rollout_verification_command(args: argparse.Namespace) -> int:
    project_root = find_project_root(Path.cwd())
    report = generate_phase15ae_limited_live_rollout_verification_report(
        phase15ae_report_path=resolve_project_path(project_root, args.phase15ae_report),
        manifest_dir=resolve_project_path(project_root, args.manifest_dir),
        output_dir=resolve_project_path(project_root, args.output_dir),
        strict_after_rollout=args.strict_after_rollout,
    )
    report_dir = Path(str(report["artifacts"]["report_json"])).parent
    summary = report["summary"]
    print(
        "phase15ae_verification_report_json: "
        f"{report_dir / 'phase15ae_limited_live_rollout_verification_report.json'}"
    )
    print(
        "phase15ae_verification_report_md: "
        f"{report_dir / 'phase15ae_limited_live_rollout_verification_report.md'}"
    )
    print(f"overall_status: {summary['overall_status']}")
    print(f"target_count: {summary['target_count']}")
    print(f"target_pass_count: {summary['target_pass_count']}")
    print(f"telegram_api_call_performed_count: {summary['telegram_api_call_performed_count']}")
    print(f"live_send_confirmed_count: {summary['live_send_confirmed_count']}")
    print(f"non_target_live_send_count: {summary['non_target_live_send_count']}")
    print(f"broad_live_telegram_closed: {summary['broad_live_telegram_closed']}")
    print(f"verification_calls_telegram_api: {report['telegram_api_execution']}")
    return 0 if summary["overall_status"] != "FAIL" else 1
