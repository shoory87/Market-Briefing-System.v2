from __future__ import annotations

import argparse
from pathlib import Path
from .config import RuntimeConfig
from .errors import MarketBriefingError
from .fixture import load_fixture
from .jsonio import (
    load_json_file,
    write_json_file,
)
from .paths import (
    build_run_dir,
    find_project_root,
    resolve_project_path,
)
from .routing import load_model_routing
from .run_metadata import build_run_metadata
from .telegram_sender import send_telegram_from_run_dir
from .quality_gate import evaluate_quality
from .renderer.telegram import render_telegram_preview
from .llm.router import LlmRouter
from .pipeline import run_briefing_pipeline


def validate_command(args: argparse.Namespace) -> int:
    project_root = find_project_root(Path.cwd())
    fixture_path = resolve_project_path(project_root, args.input)
    routing_path = resolve_project_path(project_root, args.routing)
    env_file = resolve_project_path(project_root, args.env_file)

    runtime = RuntimeConfig.load(project_root, env_file=env_file)
    output_dir = (
        resolve_project_path(project_root, args.output_dir)
        if args.output_dir
        else runtime.output_dir
    )

    fixture = load_fixture(fixture_path)
    routing = load_model_routing(routing_path)
    routing.resolve_route(fixture.briefing_type, runtime)

    run_dir = build_run_dir(output_dir, fixture.as_of_kst, fixture.briefing_type)
    metadata = build_run_metadata(
        project_root=project_root,
        fixture=fixture,
        runtime=runtime,
        routing=routing,
        run_dir=run_dir,
    )

    metadata_path = run_dir / "run_metadata.json"
    if not args.no_write_metadata:
        write_json_file(metadata_path, metadata)

    missing = runtime.missing_required_secrets()
    if args.require_secrets and missing:
        raise MarketBriefingError(
            "Missing required LLM secrets: " + ", ".join(missing)
        )

    print(f"fixture: {fixture.fixture_id} ({fixture.briefing_type})")
    print(f"routing: {routing.schema_version}")
    print(f"status: {metadata['status']}")
    if missing:
        print("missing_secrets: " + ", ".join(missing))
    if not args.no_write_metadata:
        print(f"run_metadata: {metadata_path}")

    return 0


def quality_review_command(args: argparse.Namespace) -> int:
    project_root = find_project_root(Path.cwd())
    runtime = RuntimeConfig.load(project_root)
    structured = load_json_file(resolve_project_path(project_root, args.structured))
    evidence = load_json_file(resolve_project_path(project_root, args.evidence))
    output_dir = (
        resolve_project_path(project_root, args.output_dir)
        if args.output_dir
        else runtime.output_dir
    )
    as_of_kst = structured.get("datetime_kst") or evidence.get("as_of_kst", "")
    briefing_type = str(structured.get("briefing_type", "unknown"))
    run_dir = build_run_dir(output_dir, str(as_of_kst), briefing_type)

    review = evaluate_quality(structured, evidence)
    write_json_file(run_dir / "quality_review.json", review)
    print(f"quality_review: {run_dir / 'quality_review.json'}")
    print(f"status: {review['status']}")
    print(f"delivery_decision: {review['delivery_decision']}")
    print(f"professional_quality_score: {review['professional_quality']['score']}")
    return 0


def render_telegram_command(args: argparse.Namespace) -> int:
    project_root = find_project_root(Path.cwd())
    runtime = RuntimeConfig.load(project_root)
    structured = load_json_file(resolve_project_path(project_root, args.structured))
    output_dir = (
        resolve_project_path(project_root, args.output_dir)
        if args.output_dir
        else runtime.output_dir
    )
    as_of_kst = structured.get("datetime_kst", "")
    briefing_type = str(structured.get("briefing_type", "unknown"))
    run_dir = build_run_dir(output_dir, str(as_of_kst), briefing_type)

    rendered = render_telegram_preview(structured)
    run_dir.mkdir(parents=True, exist_ok=True)
    preview_path = run_dir / "telegram_preview.txt"
    preview_path.write_text(rendered, encoding="utf-8")
    print(f"telegram_preview: {preview_path}")
    return 0


def send_telegram_command(args: argparse.Namespace) -> int:
    project_root = find_project_root(Path.cwd())
    runtime = RuntimeConfig.load(
        project_root,
        env_file=resolve_project_path(project_root, args.env_file),
    )
    run_dir = resolve_project_path(project_root, args.run_dir)
    result = send_telegram_from_run_dir(
        run_dir=run_dir,
        runtime=runtime,
        mode=args.mode,
        confirm_live_send=args.confirm_live_send,
    )
    manifest = result.manifest
    print(f"telegram_send_manifest: {result.manifest_path}")
    print(f"send_mode: {manifest['send_mode']}")
    print(f"dispatch_decision: {manifest['dispatch_decision']}")
    print(f"dispatch_status: {manifest['dispatch_status']}")
    print(f"api_call_performed: {manifest['api_call_performed']}")
    if manifest["error_summary"]:
        print(f"error_summary: {manifest['error_summary']}")
    if args.mode == "live" and manifest["dispatch_status"] not in {"sent", "skipped"}:
        return 1
    return 1 if manifest["dispatch_status"] == "failed" else 0


def llm_check_command(args: argparse.Namespace) -> int:
    project_root = find_project_root(Path.cwd())
    runtime = RuntimeConfig.load(project_root)
    routing = load_model_routing(resolve_project_path(project_root, args.routing))
    router = LlmRouter(runtime, routing)
    selection = router.select(args.briefing_type, args.step)

    print(f"provider: {selection.provider}")
    print(f"model_id: {selection.model_id}")
    print(f"credential_env: {selection.credential_env}")
    print(f"credential_status: {selection.credential_status}")

    if not args.execute:
        print("execution: skipped")
        return 0

    response = router.generate(args.briefing_type, args.prompt, step=args.step)
    print(f"response_provider: {response.provider}")
    print(f"response_model: {response.model_id}")
    print(response.text)
    return 0


def run_command(args: argparse.Namespace) -> int:
    project_root = find_project_root(Path.cwd())
    runtime = RuntimeConfig.load(project_root)
    routing = load_model_routing(resolve_project_path(project_root, args.routing))
    output_dir = (
        resolve_project_path(project_root, args.output_dir)
        if args.output_dir
        else runtime.output_dir
    )
    summary = run_briefing_pipeline(
        project_root=project_root,
        fixture_path=resolve_project_path(project_root, args.input),
        runtime=runtime,
        routing=routing,
        output_dir=output_dir,
        llm_mode=args.llm_mode,
        require_evidence_match=args.require_evidence_match,
    )
    print(f"run_dir: {summary['run_dir']}")
    print(f"evidence_match: {summary['evidence_match']}")
    print(f"quality_score: {summary['quality_score']}")
    print(f"professional_quality_score: {summary['professional_quality_score']}")
    print(f"quality_status: {summary['quality_status']}")
    print(f"delivery_decision: {summary['delivery_decision']}")
    print(f"telegram_parts: {summary['telegram_parts']}")
    return 0
