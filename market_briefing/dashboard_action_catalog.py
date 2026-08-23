from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict


class IncidentAction(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    action_id: str
    trigger_codes: tuple[str, ...]
    severity: str
    title_ko: str
    cause_ko: str
    impact_ko: str
    operator_checks: tuple[str, ...]
    recovery_steps: tuple[str, ...]
    automation_policy: str
    user_approval_required: bool
    forbidden_actions: tuple[str, ...]
    applies_to: tuple[str, ...]


class _CatalogPayload(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: str
    locale: str
    actions: tuple[IncidentAction, ...]


@dataclass(frozen=True, slots=True)
class IncidentActionCatalog:
    actions: tuple[IncidentAction, ...]

    @classmethod
    def from_file(cls, path: Path) -> IncidentActionCatalog:
        payload = json.loads(path.read_text(encoding="utf-8"))
        catalog = _CatalogPayload.model_validate(payload)
        if catalog.schema_version != "incident_action_catalog.v1":
            raise ValueError("unsupported incident action catalog")
        if catalog.locale != "ko-KR":
            raise ValueError("unsupported incident action locale")
        return cls(catalog.actions)

    def for_issue_codes(self, issue_codes: tuple[str, ...]) -> tuple[IncidentAction, ...]:
        requested = set(issue_codes)
        return tuple(
            action
            for action in self.actions
            if requested.intersection(action.trigger_codes)
        )
