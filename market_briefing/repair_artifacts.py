from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path

from .json_types import JsonObject
from .jsonio import write_json_file
from .pipeline_artifacts import ReviewedBriefingArtifacts


@dataclass(frozen=True, slots=True)
class InitialRepairArtifacts:
    analysis_output: JsonObject
    reviewed: ReviewedBriefingArtifacts


def capture_initial_repair_artifacts(
    analysis_output: JsonObject,
    reviewed: ReviewedBriefingArtifacts,
) -> InitialRepairArtifacts:
    return InitialRepairArtifacts(
        analysis_output=deepcopy(analysis_output),
        reviewed=deepcopy(reviewed),
    )


def write_initial_repair_artifacts(
    run_dir: Path,
    snapshot: InitialRepairArtifacts,
) -> None:
    write_json_file(run_dir / "analysis_output.initial.json", snapshot.analysis_output)
    write_json_file(
        run_dir / "structured_briefing.initial.json",
        snapshot.reviewed.structured_briefing,
    )
    write_json_file(
        run_dir / "analyst_memo.initial.json",
        snapshot.reviewed.analyst_memo,
    )
    write_json_file(
        run_dir / "final_briefing.initial.json",
        snapshot.reviewed.final_briefing,
    )
    write_json_file(
        run_dir / "quality_review.initial.json",
        snapshot.reviewed.quality_review,
    )
    write_json_file(
        run_dir / "analyst_review.initial.json",
        snapshot.reviewed.analyst_review,
    )
    (run_dir / "telegram_preview.initial.txt").write_text(
        snapshot.reviewed.telegram_preview,
        encoding="utf-8",
    )
