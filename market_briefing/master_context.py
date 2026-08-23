from __future__ import annotations

from pathlib import Path
from typing import Any

from .fixture import FixtureInput
from .jsonio import load_json_file


DEFAULT_MASTER_CONTEXT_CONFIG = "configs/master_context.example.json"


def load_master_context_config(path: Path) -> dict[str, Any]:
    return load_json_file(path)


def build_master_context(
    *,
    project_root: Path,
    fixture: FixtureInput,
    config_path: Path | None = None,
) -> dict[str, Any]:
    config = load_master_context_config(
        config_path or project_root / DEFAULT_MASTER_CONTEXT_CONFIG
    )
    profiles = config.get("briefing_profiles", {})
    profile = profiles.get(fixture.briefing_type, {}) if isinstance(profiles, dict) else {}
    return {
        "schema_version": str(config.get("schema_version", "master_context.v1")),
        "as_of_kst": fixture.as_of_kst,
        "briefing_type": fixture.briefing_type,
        "language": str(config.get("language", "ko-KR")),
        "timezone": str(config.get("timezone", "Asia/Seoul")),
        "project_principles": _string_list(config.get("project_principles", [])),
        "source_policy": _object(config.get("source_policy", {})),
        "analyst_style": _object(config.get("analyst_style", {})),
        "forbidden_outputs": _string_list(config.get("forbidden_outputs", [])),
        "final_writer_rules": _object(config.get("final_writer_rules", {})),
        "briefing_profile": profile if isinstance(profile, dict) else {},
    }


def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item) for item in value if str(item).strip()]


def _object(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}
