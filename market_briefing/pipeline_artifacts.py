from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .analyst_memo import generate_analyst_memo
from .analyst_review import generate_analyst_review
from .editorial_repair import clean_structured_editorial_content
from .final_writer import generate_final_briefing
from .fixture import FixtureInput
from .llm.router import LlmRouter
from .quality_gate import evaluate_quality
from .renderer.telegram import render_final_telegram_preview
from .schema_validation import JsonSchemaValidator, SchemaRegistry, raise_if_issues
from .structured_briefing import build_structured_briefing


@dataclass(frozen=True, slots=True)
class ReviewedBriefingArtifacts:
    structured_briefing: dict[str, Any]
    analyst_memo: dict[str, Any]
    final_briefing: dict[str, Any]
    quality_review: dict[str, Any]
    analyst_review: dict[str, Any]
    telegram_preview: str


def generate_reviewed_artifacts(
    *,
    fixture: FixtureInput,
    evidence_pack: dict[str, Any],
    master_context: dict[str, Any],
    event_clusters: dict[str, Any],
    analysis_output: dict[str, Any],
    llm_mode: str,
    llm_router: LlmRouter,
    validator: JsonSchemaValidator,
    registry: SchemaRegistry,
) -> ReviewedBriefingArtifacts:
    structured_briefing = clean_structured_editorial_content(
        build_structured_briefing(
            fixture,
            evidence_pack,
            analysis_output,
        )
    )
    _validate(
        validator,
        registry,
        structured_briefing,
        "structured-briefing.schema.json",
        "structured_briefing",
    )

    analyst_memo = generate_analyst_memo(
        master_context=master_context,
        evidence_pack=evidence_pack,
        event_clusters=event_clusters,
        structured_briefing=structured_briefing,
        llm_mode=llm_mode,
        llm_router=llm_router,
    )
    _validate(
        validator,
        registry,
        analyst_memo,
        "analyst-memo.schema.json",
        "analyst_memo",
    )

    final_briefing = generate_final_briefing(
        master_context=master_context,
        evidence_pack=evidence_pack,
        event_clusters=event_clusters,
        analyst_memo=analyst_memo,
        structured_briefing=structured_briefing,
        llm_mode=llm_mode,
        llm_router=llm_router,
    )
    _validate(
        validator,
        registry,
        final_briefing,
        "final-briefing.schema.json",
        "final_briefing",
    )

    quality_review = evaluate_quality(
        structured_briefing,
        evidence_pack,
        master_context=master_context,
        event_clusters=event_clusters,
        analyst_memo=analyst_memo,
        final_briefing=final_briefing,
        require_phase5_artifacts=True,
    )
    _validate(
        validator,
        registry,
        quality_review,
        "quality-review.schema.json",
        "quality_review",
    )

    analyst_review = generate_analyst_review(
        structured_briefing=structured_briefing,
        evidence_pack=evidence_pack,
        quality_review=quality_review,
        llm_mode=llm_mode,
        llm_router=llm_router,
    )
    _validate(
        validator,
        registry,
        analyst_review,
        "analyst-review.schema.json",
        "analyst_review",
    )

    return ReviewedBriefingArtifacts(
        structured_briefing=structured_briefing,
        analyst_memo=analyst_memo,
        final_briefing=final_briefing,
        quality_review=quality_review,
        analyst_review=analyst_review,
        telegram_preview=render_final_telegram_preview(final_briefing),
    )


def _validate(
    validator: JsonSchemaValidator,
    registry: SchemaRegistry,
    artifact: dict[str, Any],
    schema_name: str,
    label: str,
) -> None:
    raise_if_issues(
        validator.validate(artifact, registry.load(schema_name)),
        label,
    )
