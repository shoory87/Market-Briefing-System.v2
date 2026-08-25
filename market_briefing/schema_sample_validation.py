from __future__ import annotations

from collections.abc import Callable, Mapping
from pathlib import Path
from types import MappingProxyType
from typing import Final

from .automation import load_automation_schedule
from .errors import MarketBriefingError
from .json_schema_validator import JsonSchemaValidator
from .market_calendar import load_market_calendar
from .master_context import load_master_context_config
from .routing import load_model_routing
from .schema_registry import SchemaRegistry
from .schema_sample_index import (
    CONFIG_SAMPLES,
    EXPECTED_SAMPLE_SCHEMA_INDEX,
    INCIDENT_CATALOG_LABEL,
    INCIDENT_CATALOG_SCHEMA,
    SCHEMA_NAMES,
    ConfigSample,
    ConfigSampleKind,
)
from .source_dataset_mapping import load_source_dataset_mapping
from .source_registry import load_source_registry

ConfigValidator = Callable[[Path], None]


def validate_expected_samples(project_root: Path) -> dict[str, list[str]]:
    registry = SchemaRegistry(project_root / "schemas")
    validator = JsonSchemaValidator(registry)
    report: dict[str, list[str]] = {}
    for schema_name in SCHEMA_NAMES:
        issues = validator.validate_schema_file(schema_name)
        report[f"schemas/{schema_name}"] = [issue.format() for issue in issues]
    samples_dir = project_root / "samples" / "expected"
    for sample_name, schema_name in EXPECTED_SAMPLE_SCHEMA_INDEX:
        issues = validator.validate_file(samples_dir / sample_name, schema_name)
        report[f"samples/expected/{sample_name}"] = [issue.format() for issue in issues]
    for sample in CONFIG_SAMPLES:
        report[sample.label] = _config_issues(project_root, sample)
    incident_issues = validator.validate_file(
        project_root / INCIDENT_CATALOG_LABEL,
        INCIDENT_CATALOG_SCHEMA,
    )
    report[INCIDENT_CATALOG_LABEL] = [issue.format() for issue in incident_issues]
    return report


def _config_issues(project_root: Path, sample: ConfigSample) -> list[str]:
    try:
        _CONFIG_VALIDATORS[sample.kind](project_root / sample.label)
    except MarketBriefingError as exc:
        return [str(exc)]
    return []


def _validate_model_routing(path: Path) -> None:
    _ = load_model_routing(path)


def _validate_source_registry(path: Path) -> None:
    _ = load_source_registry(path)


def _validate_source_dataset_mapping(path: Path) -> None:
    _ = load_source_dataset_mapping(path)


def _validate_automation_schedule(path: Path) -> None:
    _ = load_automation_schedule(path)


def _validate_market_calendar(path: Path) -> None:
    _ = load_market_calendar(path)


def _validate_master_context(path: Path) -> None:
    _ = load_master_context_config(path)


_CONFIG_VALIDATORS: Final[Mapping[ConfigSampleKind, ConfigValidator]] = (
    MappingProxyType(
        {
            ConfigSampleKind.MODEL_ROUTING: _validate_model_routing,
            ConfigSampleKind.SOURCE_REGISTRY: _validate_source_registry,
            ConfigSampleKind.SOURCE_DATASET_MAPPING: _validate_source_dataset_mapping,
            ConfigSampleKind.AUTOMATION_SCHEDULE: _validate_automation_schedule,
            ConfigSampleKind.MARKET_CALENDAR: _validate_market_calendar,
            ConfigSampleKind.MASTER_CONTEXT: _validate_master_context,
        }
    )
)
