from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .config import RuntimeConfig
from .fixture import FixtureInput
from .routing import ModelRouting


def build_run_metadata(
    *,
    project_root: Path,
    fixture: FixtureInput,
    runtime: RuntimeConfig,
    routing: ModelRouting,
    run_dir: Path,
    created_at_utc: datetime | None = None,
) -> dict[str, Any]:
    created_at = created_at_utc or datetime.now(UTC)
    missing_secrets = runtime.missing_required_secrets()
    status = "dry_run_ready" if missing_secrets else "ready"

    return {
        "run_id": f"{fixture.briefing_type}-{created_at.strftime('%Y%m%dT%H%M%SZ')}",
        "status": status,
        "created_at_utc": created_at.isoformat().replace("+00:00", "Z"),
        "project_root": str(project_root),
        "output_dir": str(run_dir),
        "fixture": {
            "path": str(fixture.path),
            "fixture_id": fixture.fixture_id,
            "briefing_type": fixture.briefing_type,
            "as_of_kst": fixture.as_of_kst,
            "timezone": fixture.timezone,
            "delivery_schedule": fixture.delivery_schedule,
        },
        "runtime": runtime.public_dict(),
        "model_routing": {
            "path": str(routing.path),
            "schema_version": routing.schema_version,
            "resolved_route": routing.resolve_route(fixture.briefing_type, runtime),
        },
        "pr_scope": {
            "schema_validation": "not_in_pr_001",
            "evidence_pack_generation": "not_in_pr_001",
            "llm_call": "not_in_pr_001",
            "telegram_rendering": "not_in_pr_001",
        },
        "warnings": _warnings(missing_secrets),
    }


def _warnings(missing_secrets: list[str]) -> list[str]:
    if not missing_secrets:
        return []
    return [
        "Missing LLM secrets: "
        + ", ".join(missing_secrets)
        + ". PR-001 does not call LLM APIs, so this run remains dry-run ready."
    ]
