from __future__ import annotations

import argparse
from dataclasses import replace
from pathlib import Path
from .config import RuntimeConfig
from .errors import MarketBriefingError
from .market_calendar import load_market_calendar
from .paths import (
    find_project_root,
    resolve_project_path,
)
from .phase15ag_provider_capacity_decision import generate_phase15ag_provider_capacity_decision
from .phase15az_fix_pack_deployment import (
    Phase15AZDeploymentRequest,
    generate_phase15az_fix_pack_deployment_plan,
)
from .phase15ba_scheduled_closing import (
    Phase15BAScheduledClosingRequest,
    generate_phase15ba_scheduled_closing_plan,
)
from .phase15ba_verification import (
    Phase15BAVerificationRequest,
    generate_phase15ba_verification_report,
)
from .phase15bc_campaign import generate_phase15bc_campaign_report
from .routing import load_model_routing


def phase15bc_nine_briefing_campaign_command(args: argparse.Namespace) -> int:
    if args.llm_run_call_budget <= 0:
        raise MarketBriefingError("Phase 15BC requires --llm-run-call-budget >= 1")
    if args.inter_briefing_delay_seconds < 0:
        raise MarketBriefingError(
            "Phase 15BC requires --inter-briefing-delay-seconds >= 0"
        )
    project_root = find_project_root(Path.cwd())
    if args.batch == "aggregate":
        runtime = None
        routing = None
    else:
        loaded_runtime = RuntimeConfig.load(
            project_root,
            env_file=resolve_project_path(project_root, args.env_file),
        )
        runtime = replace(
            loaded_runtime,
            llm_max_retries=args.llm_max_retries,
            llm_run_call_budget=args.llm_run_call_budget,
        )
        routing = load_model_routing(resolve_project_path(project_root, args.routing))
    report = generate_phase15bc_campaign_report(
        project_root=project_root,
        input_dir=resolve_project_path(project_root, args.input_dir),
        output_dir=resolve_project_path(project_root, args.output_dir),
        runtime=runtime,
        routing=routing,
        phase10_report_path=resolve_project_path(project_root, args.phase10_report),
        phase15bb_closeout_report_path=(
            resolve_project_path(project_root, args.phase15bb_closeout_report)
            if args.phase15bb_closeout_report
            else None
        ),
        batch=args.batch,
        inter_briefing_delay_seconds=args.inter_briefing_delay_seconds,
        retry_failed_only=args.retry_failed_only,
    )
    report_dir = Path(str(report["report_dir"]))
    summary = report["summary"]
    print(
        "phase15bc_report_json: "
        f"{report_dir / 'phase15bc_nine_briefing_campaign_report.json'}"
    )
    print(
        "phase15bc_report_md: "
        f"{report_dir / 'phase15bc_nine_briefing_campaign_report.md'}"
    )
    print(f"overall_status: {summary['overall_status']}")
    print(f"completed_batches: {len(report['completed_batch_ids'])}/3")
    print(f"briefing_count: {report['briefing_count']}/9")
    print(
        "telegram_api_call_performed_count: "
        f"{summary['telegram_api_call_performed_count']}"
    )
    return 1 if summary["overall_status"] == "FAIL" else 0


def phase15ag_provider_capacity_decision_command(args: argparse.Namespace) -> int:
    project_root = find_project_root(Path.cwd())
    report = generate_phase15ag_provider_capacity_decision(
        date_kst=args.date_kst,
        morning_phase15h_report_path=resolve_project_path(
            project_root,
            args.morning_phase15h_report,
        ),
        morning_phase15i_report_path=resolve_project_path(
            project_root,
            args.morning_phase15i_report,
        ),
        afternoon_phase15h_report_path=resolve_project_path(
            project_root,
            args.afternoon_phase15h_report,
        ),
        afternoon_phase15i_report_path=resolve_project_path(
            project_root,
            args.afternoon_phase15i_report,
        ),
        output_dir=resolve_project_path(project_root, args.output_dir),
        target_llm_timeout_seconds=args.target_llm_timeout_seconds,
        restore_llm_timeout_seconds=args.restore_llm_timeout_seconds,
    )
    report_dir = Path(str(report["artifacts"]["report_json"])).parent
    summary = report["summary"]
    decision = report["decision"]
    timeout = report["timeout_policy"]
    print(f"phase15ag_report_json: {report_dir / 'phase15ag_provider_capacity_decision.json'}")
    print(f"phase15ag_report_md: {report_dir / 'phase15ag_provider_capacity_decision.md'}")
    print(f"overall_status: {summary['overall_status']}")
    print(f"evidence_ready: {summary['evidence_ready']}")
    print(f"next_allowed_step: {decision['next_allowed_step']}")
    print(f"target_llm_timeout_seconds: {timeout['target_llm_timeout_seconds']}")
    print(f"restore_llm_timeout_seconds: {timeout['restore_llm_timeout_seconds']}")
    print(f"gcp_execution: {report['gcp_execution']}")
    print(f"telegram_api_execution: {report['telegram_api_execution']}")
    print(f"broad_live_allowed_by_this_report: {decision['broad_live_allowed_by_this_report']}")
    return 0 if summary["overall_status"] != "FAIL" else 1


def phase15az_fix_pack_deployment_plan_command(args: argparse.Namespace) -> int:
    project_root = find_project_root(Path.cwd())
    report = generate_phase15az_fix_pack_deployment_plan(
        Phase15AZDeploymentRequest(
            date_kst=args.date_kst,
            output_dir=resolve_project_path(project_root, args.output_dir),
            project_id=args.project_id,
            region=args.region,
            repository=args.repository,
            image_name=args.image_name,
            current_image_tag=args.current_image_tag,
            target_image_tag=args.target_image_tag,
            runtime_profile=args.runtime_profile,
            closing_smoke_budget=args.closing_smoke_budget,
        )
    )
    report_dir = Path(str(report["artifacts"]["report_json"])).parent
    summary = report["summary"]
    print(f"phase15az_report_json: {report_dir / 'phase15az_fix_pack_deployment_plan.json'}")
    print(f"phase15az_report_md: {report_dir / 'phase15az_fix_pack_deployment_plan.md'}")
    print(f"overall_status: {summary['overall_status']}")
    print(f"job_count: {summary['job_count']}")
    print(f"operator_approval_required: {summary['operator_approval_required']}")
    print(f"gcp_execution: {report['gcp_execution']}")
    print(f"telegram_api_execution: {report['telegram_api_execution']}")
    print(f"broad_live_telegram_closed: {summary['broad_live_telegram_closed']}")
    return 0


def phase15ba_scheduled_closing_plan_command(args: argparse.Namespace) -> int:
    project_root = find_project_root(Path.cwd())
    report = generate_phase15ba_scheduled_closing_plan(
        Phase15BAScheduledClosingRequest(
            date_kst=args.date_kst,
            output_dir=resolve_project_path(project_root, args.output_dir),
            project_id=args.project_id,
            region=args.region,
            durable_output_bucket=args.durable_output_bucket,
            expected_image=args.expected_image,
            live_budget=args.live_budget,
            restore_budget=args.restore_budget,
        ),
        load_market_calendar(resolve_project_path(project_root, args.calendar)),
    )
    report_dir = Path(str(report["artifacts"]["report_json"])).parent
    summary = report["summary"]
    print(f"phase15ba_report_json: {report_dir / 'phase15ba_scheduled_closing_plan.json'}")
    print(f"phase15ba_report_md: {report_dir / 'phase15ba_scheduled_closing_plan.md'}")
    print(f"overall_status: {summary['overall_status']}")
    print(f"target_count: {summary['target_count']}")
    print(f"gcp_execution: {report['gcp_execution']}")
    print(f"telegram_api_execution: {report['telegram_api_execution']}")
    print(f"windows_task_registration_performed: {report['windows_task_registration_performed']}")
    return 0


def phase15ba_scheduled_closing_verification_command(args: argparse.Namespace) -> int:
    project_root = find_project_root(Path.cwd())
    report = generate_phase15ba_verification_report(
        Phase15BAVerificationRequest(
            plan_path=resolve_project_path(project_root, args.phase15ba_report),
            manifest_dir=resolve_project_path(project_root, args.manifest_dir),
            output_dir=resolve_project_path(project_root, args.output_dir),
            strict_after_window=args.strict_after_window,
        )
    )
    report_dir = (
        resolve_project_path(project_root, args.output_dir) / str(report["date_kst"])
    )
    summary = report["summary"]
    print(
        "phase15ba_verification_report_json: "
        f"{report_dir / 'phase15ba_scheduled_closing_verification_report.json'}"
    )
    print(f"overall_status: {summary['overall_status']}")
    print(f"quality_score: {summary['quality_score']}")
    print(f"professional_quality_score: {summary['professional_quality_score']}")
    print(f"analyst_review_score: {summary['analyst_review_score']}")
    print(f"llm_call_count: {summary['llm_call_count']}")
    print(f"telegram_api_call_performed: {summary['telegram_api_call_performed']}")
    return 0 if summary["overall_status"] != "FAIL" else 1
