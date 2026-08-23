from __future__ import annotations

from pathlib import Path
from typing import Any

from .analysis import generate_analysis_output
from .closing_liquidity_grounding import ground_closing_liquidity_direction
from .config import RuntimeConfig
from .evidence_pack import compare_expected_evidence_pack, generate_evidence_pack
from .event_clustering import build_event_clusters
from .errors import MarketBriefingError
from .fixture import load_fixture
from .jsonio import write_json_file
from .llm.router import LlmRouter
from .master_context import build_master_context
from .paths import build_run_dir
from .pipeline_artifacts import generate_reviewed_artifacts
from .repair_artifacts import (
    InitialRepairArtifacts,
    capture_initial_repair_artifacts,
    write_initial_repair_artifacts,
)
from .regular_repair import (
    generate_regular_analysis_repair,
    regular_repair_required,
)
from .routing import ModelRouting
from .schema_validation import JsonSchemaValidator, SchemaRegistry, raise_if_issues


def run_briefing_pipeline(
    *,
    project_root: Path,
    fixture_path: Path,
    runtime: RuntimeConfig,
    routing: ModelRouting,
    output_dir: Path,
    llm_mode: str = "auto",
    require_evidence_match: bool = False,
    llm_cooldowns: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    fixture = load_fixture(fixture_path)
    run_dir = build_run_dir(output_dir, fixture.as_of_kst, fixture.briefing_type)
    registry = SchemaRegistry(project_root / "schemas")
    validator = JsonSchemaValidator(registry)

    evidence_pack = generate_evidence_pack(fixture)
    comparison = compare_expected_evidence_pack(
        evidence_pack,
        fixture.data.get("expected_evidence_pack", {}),
    )
    if require_evidence_match and not comparison.matches:
        raise MarketBriefingError("Generated evidence pack does not match expected fixture")
    raise_if_issues(
        validator.validate(evidence_pack, registry.load("evidence-pack.schema.json")),
        "evidence_pack",
    )
    master_context = build_master_context(project_root=project_root, fixture=fixture)
    event_clusters = build_event_clusters(fixture=fixture, evidence_pack=evidence_pack)
    raise_if_issues(
        validator.validate(event_clusters, registry.load("event-clusters.schema.json")),
        "event_clusters",
    )

    llm_router = LlmRouter(runtime, routing, cooldowns=llm_cooldowns)
    initial_analyst_review: dict[str, Any] | None = None
    initial_repair_artifacts: InitialRepairArtifacts | None = None
    repair_manifest: dict[str, Any] | None = None
    repair_attempted = False
    repair_succeeded = False
    try:
        analysis_output = generate_analysis_output(
            project_root=project_root,
            fixture=fixture,
            evidence_pack=evidence_pack,
            llm_mode=llm_mode,
            llm_router=llm_router,
        )
        if llm_mode == "live" and fixture.briefing_type == "closing_briefing":
            grounded_analysis = ground_closing_liquidity_direction(
                analysis_output,
                evidence_pack,
            )
            if grounded_analysis is not None:
                analysis_output = grounded_analysis
        raise_if_issues(
            validator.validate(analysis_output, registry.load("analysis-output.schema.json")),
            "analysis_output",
        )

        artifacts = generate_reviewed_artifacts(
            fixture=fixture,
            evidence_pack=evidence_pack,
            master_context=master_context,
            event_clusters=event_clusters,
            analysis_output=analysis_output,
            llm_mode=llm_mode,
            llm_router=llm_router,
            validator=validator,
            registry=registry,
        )

        if regular_repair_required(
            briefing_type=fixture.briefing_type,
            llm_mode=llm_mode,
            quality_review=artifacts.quality_review,
            analyst_review=artifacts.analyst_review,
        ):
            repair_attempted = True
            initial_analyst_review = artifacts.analyst_review
            initial_repair_artifacts = capture_initial_repair_artifacts(
                analysis_output,
                artifacts,
            )
            repair_manifest = _repair_manifest_started(
                briefing_type=fixture.briefing_type,
                analyst_review=initial_analyst_review,
            )
            analysis_output = generate_regular_analysis_repair(
                briefing_type=fixture.briefing_type,
                analysis_output=analysis_output,
                structured_briefing=artifacts.structured_briefing,
                evidence_pack=evidence_pack,
                quality_review=artifacts.quality_review,
                analyst_review=initial_analyst_review,
                llm_router=llm_router,
            )
            raise_if_issues(
                validator.validate(
                    analysis_output,
                    registry.load("analysis-output.schema.json"),
                ),
                "repaired_analysis_output",
            )
            artifacts = generate_reviewed_artifacts(
                fixture=fixture,
                evidence_pack=evidence_pack,
                master_context=master_context,
                event_clusters=event_clusters,
                analysis_output=analysis_output,
                llm_mode=llm_mode,
                llm_router=llm_router,
                validator=validator,
                registry=registry,
            )
            repair_succeeded = not regular_repair_required(
                briefing_type=fixture.briefing_type,
                llm_mode=llm_mode,
                quality_review=artifacts.quality_review,
                analyst_review=artifacts.analyst_review,
            )
            repair_manifest.update(
                {
                    "status": "completed" if repair_succeeded else "not_ready",
                    "final_professional_quality_score": artifacts.analyst_review.get(
                        "professional_quality_score"
                    ),
                    "final_issue_codes": artifacts.analyst_review.get("issue_codes", []),
                }
            )

        write_json_file(run_dir / "master_context.json", master_context)
        write_json_file(run_dir / "evidence_pack.json", evidence_pack)
        write_json_file(run_dir / "evidence_pack_comparison.json", comparison.as_dict())
        write_json_file(run_dir / "event_clusters.json", event_clusters)
        write_json_file(run_dir / "analysis_output.json", analysis_output)
        write_json_file(run_dir / "structured_briefing.json", artifacts.structured_briefing)
        write_json_file(run_dir / "analyst_memo.json", artifacts.analyst_memo)
        write_json_file(run_dir / "final_briefing.json", artifacts.final_briefing)
        write_json_file(run_dir / "quality_review.json", artifacts.quality_review)
        write_json_file(run_dir / "analyst_review.json", artifacts.analyst_review)
        if initial_repair_artifacts is not None:
            write_initial_repair_artifacts(run_dir, initial_repair_artifacts)
        if repair_manifest is not None:
            write_json_file(run_dir / "regular_repair_manifest.json", repair_manifest)
        write_json_file(run_dir / "llm_trace.json", {"calls": getattr(llm_router, "trace", [])})
        (run_dir / "telegram_preview.txt").write_text(
            artifacts.telegram_preview,
            encoding="utf-8",
        )
    except Exception as exc:  # noqa: BROAD_EXCEPT_OK
        if repair_manifest is not None:
            repair_manifest.update(
                {
                    "status": "failed",
                    "error_type": exc.__class__.__name__,
                }
            )
            write_json_file(run_dir / "regular_repair_manifest.json", repair_manifest)
        if initial_repair_artifacts is not None:
            write_initial_repair_artifacts(run_dir, initial_repair_artifacts)
        write_json_file(run_dir / "llm_trace.json", {"calls": getattr(llm_router, "trace", [])})
        raise

    return {
        "run_dir": str(run_dir),
        "briefing_type": fixture.briefing_type,
        "evidence_match": comparison.matches,
        "quality_score": artifacts.quality_review["quality_score"],
        "professional_quality_score": artifacts.analyst_review[
            "professional_quality_score"
        ],
        "quality_status": artifacts.quality_review["status"],
        "delivery_decision": artifacts.quality_review["delivery_decision"],
        "telegram_parts": len(artifacts.final_briefing["parts"]),
        "llm_mode": llm_mode,
        "llm_call_count": len(getattr(llm_router, "trace", [])),
        "repair_attempted": repair_attempted,
        "repair_succeeded": repair_succeeded,
    }


def _repair_manifest_started(
    *,
    briefing_type: str,
    analyst_review: dict[str, Any],
) -> dict[str, Any]:
    return {
        "schema_version": "regular_briefing_repair.v1",
        "briefing_type": briefing_type,
        "status": "started",
        "attempt_count": 1,
        "route_step": "review",
        "facts_locked": True,
        "initial_professional_quality_score": analyst_review.get(
            "professional_quality_score"
        ),
        "initial_issue_codes": analyst_review.get("issue_codes", []),
    }


def run_morning_intraday_pipeline(
    *,
    project_root: Path,
    fixture_path: Path,
    runtime: RuntimeConfig,
    routing: ModelRouting,
    output_dir: Path,
    llm_mode: str = "auto",
    require_evidence_match: bool = False,
) -> dict[str, Any]:
    return run_briefing_pipeline(
        project_root=project_root,
        fixture_path=fixture_path,
        runtime=runtime,
        routing=routing,
        output_dir=output_dir,
        llm_mode=llm_mode,
        require_evidence_match=require_evidence_match,
    )
