from __future__ import annotations

import argparse
from dataclasses import replace
from pathlib import Path
from .config import RuntimeConfig
from .paths import (
    find_project_root,
    resolve_project_path,
)
from .phase10_sample_dry_run import generate_phase10_sample_dry_run_report
from .phase11_live_llm_dry_run import generate_phase11_live_llm_dry_run_report
from .routing import load_model_routing
from .eval_report import generate_eval_report
from .cli_handlers_sources import _parse_briefing_types


def eval_report_command(args: argparse.Namespace) -> int:
    project_root = find_project_root(Path.cwd())
    output_dir = resolve_project_path(project_root, args.output_dir)
    report = generate_eval_report(project_root, output_dir)
    print(f"eval_report: {output_dir / 'eval_report.json'}")
    print(f"passed: {report['passed']}/{report['case_count']}")
    print(f"failed: {report['failed']}")
    return 0 if report["failed"] == 0 else 1


def phase10_sample_dry_run_command(args: argparse.Namespace) -> int:
    project_root = find_project_root(Path.cwd())
    runtime = RuntimeConfig.load(
        project_root,
        env_file=resolve_project_path(project_root, args.env_file),
    )
    routing = load_model_routing(resolve_project_path(project_root, args.routing))
    input_dir = resolve_project_path(project_root, args.input_dir)
    output_dir = resolve_project_path(project_root, args.output_dir)
    report = generate_phase10_sample_dry_run_report(
        project_root=project_root,
        input_dir=input_dir,
        output_dir=output_dir,
        runtime=runtime,
        routing=routing,
    )
    report_dir = Path(str(report["report_dir"]))
    summary = report["summary"]
    print(f"phase10_report_json: {report_dir / 'phase10_sample_dry_run_report.json'}")
    print(f"phase10_report_md: {report_dir / 'phase10_sample_dry_run_report.md'}")
    print(f"overall_status: {summary['overall_status']}")
    print(f"status_counts: {summary['status_counts']}")
    print(f"success_count: {summary['success_count']}/{report['briefing_count']}")
    print(f"phase11_required_count: {summary['phase11_required_count']}")
    return 0 if summary["status_counts"]["FAIL"] == 0 else 1


def phase11_live_llm_dry_run_command(args: argparse.Namespace) -> int:
    project_root = find_project_root(Path.cwd())
    runtime = RuntimeConfig.load(
        project_root,
        env_file=resolve_project_path(project_root, args.env_file),
    )
    if args.llm_max_retries is not None:
        runtime = replace(runtime, llm_max_retries=args.llm_max_retries)
    routing = load_model_routing(resolve_project_path(project_root, args.routing))
    input_dir = resolve_project_path(project_root, args.input_dir)
    output_dir = resolve_project_path(project_root, args.output_dir)
    phase10_report_path = resolve_project_path(project_root, args.phase10_report)
    briefing_types = _parse_briefing_types(args.briefing_types)
    report = generate_phase11_live_llm_dry_run_report(
        project_root=project_root,
        input_dir=input_dir,
        output_dir=output_dir,
        runtime=runtime,
        routing=routing,
        phase10_report_path=phase10_report_path,
        briefing_types=briefing_types,
    )
    report_dir = Path(str(report["report_dir"]))
    summary = report["summary"]
    print(f"phase11_report_json: {report_dir / 'phase11_live_llm_dry_run_report.json'}")
    print(f"phase11_report_md: {report_dir / 'phase11_live_llm_dry_run_report.md'}")
    print(f"overall_status: {summary['overall_status']}")
    print(f"status_counts: {summary['status_counts']}")
    print(f"success_count: {summary['success_count']}/{report['briefing_count']}")
    print(f"phase12_required_count: {summary['phase12_required_count']}")
    print(f"llm_limit_summary: {summary.get('llm_limit_summary', {})}")
    return 0 if summary["status_counts"]["FAIL"] == 0 else 1
