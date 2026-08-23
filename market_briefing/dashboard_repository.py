from __future__ import annotations

from dataclasses import dataclass
from datetime import date
import json
from typing import Protocol

from pydantic import ValidationError

from .dashboard_models import DashboardArtifactError, DashboardRun, parse_dashboard_run


_DASHBOARD_ARTIFACTS = frozenset(
    {
        "scheduled_job_run_manifest.json",
        "quality_review.json",
        "analyst_review.json",
        "telegram_send_manifest.json",
        "durable_output_manifest.json",
    }
)


class DashboardArtifactStore(Protocol):
    def list_keys(self, prefix: str) -> tuple[str, ...]: ...

    def read_text(self, key: str) -> str: ...


@dataclass(frozen=True, slots=True)
class DashboardLoadIssue:
    namespace: str
    code: str


@dataclass(frozen=True, slots=True)
class DashboardSnapshot:
    date_kst: date
    runs: tuple[DashboardRun, ...]
    issues: tuple[DashboardLoadIssue, ...]


class DashboardRunRepository:
    def __init__(self, store: DashboardArtifactStore, root_prefix: str) -> None:
        self._store = store
        self._root_prefix = root_prefix

    def load_date(self, date_kst: date) -> DashboardSnapshot:
        date_prefix = f"{self._root_prefix.rstrip('/')}/{date_kst.isoformat()}/"
        grouped = _group_keys(self._store.list_keys(date_prefix), date_prefix)
        runs: list[DashboardRun] = []
        issues: list[DashboardLoadIssue] = []
        for namespace, keys in grouped.items():
            artifacts, load_issue = self._load_artifacts(namespace, keys)
            if load_issue is not None:
                issues.append(load_issue)
                continue
            try:
                runs.append(parse_dashboard_run(namespace, artifacts))
            except (DashboardArtifactError, ValidationError):
                issues.append(
                    DashboardLoadIssue(
                        namespace=namespace,
                        code="invalid_artifact_contract",
                    )
                )
        runs.sort(
            key=lambda run: run.updated_at.timestamp() if run.updated_at else 0.0,
            reverse=True,
        )
        return DashboardSnapshot(
            date_kst=date_kst,
            runs=tuple(runs),
            issues=tuple(issues),
        )

    def _load_artifacts(
        self,
        namespace: str,
        keys: tuple[str, ...],
    ) -> tuple[dict[str, object], DashboardLoadIssue | None]:
        artifacts: dict[str, object] = {}
        for key in keys:
            filename = key.rsplit("/", maxsplit=1)[-1]
            try:
                payload = json.loads(self._store.read_text(key))
            except (json.JSONDecodeError, OSError, KeyError):
                return {}, DashboardLoadIssue(
                    namespace=namespace,
                    code="invalid_artifact_json",
                )
            if not isinstance(payload, dict):
                return {}, DashboardLoadIssue(
                    namespace=namespace,
                    code="invalid_artifact_json",
                )
            artifacts[filename] = payload
        return artifacts, None


def _group_keys(
    keys: tuple[str, ...],
    date_prefix: str,
) -> dict[str, tuple[str, ...]]:
    grouped: dict[str, list[str]] = {}
    for key in keys:
        relative = key.removeprefix(date_prefix)
        parts = relative.split("/")
        if len(parts) != 3 or parts[2] not in _DASHBOARD_ARTIFACTS:
            continue
        namespace = parts[1]
        grouped.setdefault(namespace, []).append(key)
    return {namespace: tuple(group) for namespace, group in grouped.items()}
