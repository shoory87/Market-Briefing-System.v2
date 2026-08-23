from __future__ import annotations

import json
import re
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .dashboard_dry_run import BRIEFING_TYPES
from .dashboard_models import DashboardRun
from .dashboard_repository import DashboardArtifactStore


_MODEL_CONFIG = ConfigDict(extra="ignore", frozen=True)
_SAFE_SEGMENT_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,255}")
_BriefingPart = Annotated[str, Field(min_length=1, max_length=4096)]


class _AnalystTake(BaseModel):
    model_config = _MODEL_CONFIG

    core_judgment: str = Field(min_length=1, max_length=2000)


class _StructuredBriefing(BaseModel):
    model_config = _MODEL_CONFIG

    one_line: str = Field(min_length=1, max_length=2000)
    analyst_take: _AnalystTake


class _FinalBriefing(BaseModel):
    model_config = _MODEL_CONFIG

    title: str = Field(min_length=1, max_length=200)
    parts: tuple[_BriefingPart, ...] = Field(min_length=1, max_length=4)
    facts_locked: bool


class _RepairManifest(BaseModel):
    model_config = _MODEL_CONFIG

    status: Literal["started", "completed", "not_ready", "failed"]
    attempt_count: int = Field(ge=1, le=1)


class DashboardRepairState(StrEnum):
    NOT_APPLIED = "not_applied"
    APPLIED = "applied"
    ORIGINAL_UNAVAILABLE = "original_unavailable"


class DashboardContentError(ValueError):
    pass


class DashboardBriefingContent(BaseModel):
    model_config = ConfigDict(frozen=True)

    generated_one_line: str | None
    generated_core_judgment: str | None
    repaired_one_line: str | None
    repaired_core_judgment: str | None
    repair_state: DashboardRepairState
    final_title: str
    final_parts: tuple[str, ...]
    facts_locked: bool


class DashboardContentRepository:
    def __init__(self, store: DashboardArtifactStore, root_prefix: str) -> None:
        self._store = store
        self._root_prefix = root_prefix.rstrip("/")

    def load(self, run: DashboardRun) -> DashboardBriefingContent:
        _validate_run_path(run)
        prefix = (
            f"{self._root_prefix}/{run.date_kst.isoformat()}/"
            f"{run.briefing_type}/{run.namespace}/"
        )
        keys = {
            key.rsplit("/", maxsplit=1)[-1]: key
            for key in self._store.list_keys(prefix)
        }
        structured_key = keys.get("structured_briefing.json")
        final_key = keys.get("final_briefing.json")
        if structured_key is None or final_key is None:
            raise DashboardContentError("briefing_content_unavailable")
        try:
            structured = _StructuredBriefing.model_validate_json(
                self._store.read_text(structured_key)
            )
            final = _FinalBriefing.model_validate_json(
                self._store.read_text(final_key)
            )
            comparison = _comparison_content(
                store=self._store,
                keys=keys,
                current=structured,
            )
        except (json.JSONDecodeError, ValidationError) as exc:
            raise DashboardContentError("briefing_content_invalid") from exc
        return DashboardBriefingContent(
            generated_one_line=comparison[0],
            generated_core_judgment=_without_repeated_lead(
                comparison[1],
                comparison[0],
            ),
            repaired_one_line=comparison[2],
            repaired_core_judgment=_without_repeated_lead(
                comparison[3],
                comparison[2],
            ),
            repair_state=comparison[4],
            final_title=final.title,
            final_parts=final.parts,
            facts_locked=final.facts_locked,
        )


def _comparison_content(
    *,
    store: DashboardArtifactStore,
    keys: dict[str, str],
    current: _StructuredBriefing,
) -> tuple[str | None, str | None, str | None, str | None, DashboardRepairState]:
    manifest_key = keys.get("regular_repair_manifest.json")
    initial_key = keys.get("structured_briefing.initial.json")
    if manifest_key is None:
        if initial_key is not None:
            raise DashboardContentError("briefing_content_invalid")
        return (
            current.one_line,
            current.analyst_take.core_judgment,
            None,
            None,
            DashboardRepairState.NOT_APPLIED,
        )
    _RepairManifest.model_validate_json(store.read_text(manifest_key))
    if initial_key is None:
        return (
            None,
            None,
            current.one_line,
            current.analyst_take.core_judgment,
            DashboardRepairState.ORIGINAL_UNAVAILABLE,
        )
    initial = _StructuredBriefing.model_validate_json(store.read_text(initial_key))
    return (
        initial.one_line,
        initial.analyst_take.core_judgment,
        current.one_line,
        current.analyst_take.core_judgment,
        DashboardRepairState.APPLIED,
    )


def _validate_run_path(run: DashboardRun) -> None:
    if (
        run.briefing_type not in BRIEFING_TYPES
        or _SAFE_SEGMENT_PATTERN.fullmatch(run.namespace) is None
    ):
        raise DashboardContentError("invalid_dashboard_artifact_segment")


def _without_repeated_lead(core: str | None, lead: str | None) -> str | None:
    if core is None or lead is None:
        return core
    normalized_core = core.strip()
    normalized_lead = lead.strip()
    if not normalized_lead or not normalized_core.startswith(normalized_lead):
        return core
    remainder = normalized_core[len(normalized_lead) :].lstrip()
    return remainder or None
