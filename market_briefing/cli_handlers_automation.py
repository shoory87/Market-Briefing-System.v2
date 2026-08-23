from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any
from .automation import (
    default_date_kst,
    load_automation_schedule,
    write_automation_plan,
)
from .collection_promotion import promote_collection_run
from .config import RuntimeConfig
from .errors import MarketBriefingError
from .fixture import load_fixture
from .jsonio import write_json_file
from .market_calendar import load_market_calendar
from .paths import (
    build_run_dir,
    find_project_root,
    resolve_project_path,
)
from .routing import load_model_routing
from .scheduled_job import run_scheduled_briefing_job
from .source_dataset_mapping import load_source_dataset_mapping
from .source_registry import load_source_registry
from .evidence_pack import (
    compare_expected_evidence_pack,
    generate_evidence_pack,
)


def _scheduled_cutoff_as_of_kst(
    *,
    schedule: Any,
    briefing_type: str,
    timezone: str,
) -> str:
    job = schedule.jobs_for_briefing(briefing_type)[0]
    return f"{default_date_kst(timezone)} {job['cutoff_time_kst']}"


def promote_collection_command(args: argparse.Namespace) -> int:
    project_root = find_project_root(Path.cwd())
    schedule = load_automation_schedule(resolve_project_path(project_root, args.schedule))
    dataset_mapping = load_source_dataset_mapping(
        resolve_project_path(project_root, args.dataset_mapping)
    )
    collection_dir = resolve_project_path(project_root, args.collection_dir)
    output_path = (
        resolve_project_path(project_root, args.output)
        if args.output
        else None
    )
    result = promote_collection_run(
        run_dir=collection_dir,
        schedule=schedule,
        output_path=output_path,
        dataset_mapping=dataset_mapping,
    )
    print(f"briefing_input: {result.input_path}")
    print(f"briefing_type: {result.briefing_input['briefing_type']}")
    print(f"as_of_kst: {result.briefing_input['as_of_kst']}")
    print(f"input_stage: {result.briefing_input['input_stage']}")
    print(f"status_counts: {result.briefing_input['collection_summary']['status_counts']}")
    return 0


def automation_plan_command(args: argparse.Namespace) -> int:
    project_root = find_project_root(Path.cwd())
    runtime = RuntimeConfig.load(project_root)
    schedule = load_automation_schedule(resolve_project_path(project_root, args.schedule))
    market_calendar = load_market_calendar(resolve_project_path(project_root, args.calendar))
    output_dir = (
        resolve_project_path(project_root, args.output_dir)
        if args.output_dir
        else runtime.output_dir
    )
    date_kst = args.date_kst or default_date_kst(schedule.timezone)

    result = write_automation_plan(
        schedule=schedule,
        date_kst=date_kst,
        output_dir=output_dir,
        briefing_type=args.briefing_type,
        market_calendar=market_calendar,
        due_only=args.due_only,
        llm_mode=args.llm_mode,
        collector_mode=args.collector_mode,
        schedule_path=args.schedule,
    )
    print(f"automation_plan: {result.plan_path}")
    print(f"date_kst: {result.plan['date_kst']}")
    print(f"llm_mode: {result.plan['llm_mode']}")
    print(f"collector_mode: {result.plan['collector_mode']}")
    print(f"job_count: {result.plan['job_count']}")
    print(f"due_job_count: {result.plan['due_job_count']}")
    print(f"status_summary: {result.plan['status_summary']}")
    print("jobs: " + ", ".join(job["briefing_type"] for job in result.plan["jobs"]))
    return 0


def scheduled_briefing_job_command(args: argparse.Namespace) -> int:
    project_root = find_project_root(Path.cwd())
    runtime = RuntimeConfig.load(
        project_root,
        env_file=resolve_project_path(project_root, args.env_file),
    )
    output_dir = (
        resolve_project_path(project_root, args.output_dir)
        if args.output_dir
        else runtime.output_dir
    )
    manifest = run_scheduled_briefing_job(
        project_root=project_root,
        schedule=load_automation_schedule(resolve_project_path(project_root, args.schedule)),
        market_calendar=load_market_calendar(resolve_project_path(project_root, args.calendar)),
        registry=load_source_registry(resolve_project_path(project_root, args.registry)),
        dataset_mapping=load_source_dataset_mapping(
            resolve_project_path(project_root, args.dataset_mapping)
        ),
        routing=load_model_routing(resolve_project_path(project_root, args.routing)),
        runtime=runtime,
        briefing_type=args.briefing_type,
        date_kst=args.date_kst,
        output_dir=output_dir,
        collector_mode=args.collector_mode or runtime.value("COLLECTOR_MODE", "planned"),
        llm_mode=args.llm_mode or runtime.value("LLM_MODE", "sample"),
        telegram_mode=args.telegram_mode or runtime.value("TELEGRAM_MODE", "dry_run"),
        due_only=args.due_only,
        confirm_live_send=args.confirm_live_send,
    )
    print(f"scheduled_job_manifest: {Path(str(manifest['run_dir'])) / 'scheduled_job_run_manifest.json'}")
    print(f"briefing_type: {manifest['briefing_type']}")
    print(f"date_kst: {manifest['date_kst']}")
    print(f"as_of_kst: {manifest['as_of_kst']}")
    print(f"status: {manifest['status']}")
    print(f"schedule_due: {manifest['schedule_due']}")
    print(f"step_count: {len(manifest['steps'])}")
    return 0 if manifest["status"] in {"completed", "skipped", "skipped_not_due"} else 1


def build_evidence_command(args: argparse.Namespace) -> int:
    project_root = find_project_root(Path.cwd())
    runtime = RuntimeConfig.load(project_root)
    fixture = load_fixture(resolve_project_path(project_root, args.input))
    output_dir = (
        resolve_project_path(project_root, args.output_dir)
        if args.output_dir
        else runtime.output_dir
    )
    run_dir = build_run_dir(output_dir, fixture.as_of_kst, fixture.briefing_type)

    evidence_pack = generate_evidence_pack(fixture)
    comparison = compare_expected_evidence_pack(
        evidence_pack,
        fixture.data.get("expected_evidence_pack", {}),
    )

    write_json_file(run_dir / "evidence_pack.json", evidence_pack)
    write_json_file(run_dir / "evidence_pack_comparison.json", comparison.as_dict())

    print(f"evidence_pack: {run_dir / 'evidence_pack.json'}")
    print(f"expected_match: {comparison.matches}")

    if args.require_match and not comparison.matches:
        raise MarketBriefingError("Generated evidence pack does not match expected fixture")

    return 0
