from __future__ import annotations

from pathlib import Path
from typing import TypeAlias

from pydantic import ValidationError

from .jsonio import load_json_file
from .schema_validation import JsonSchemaValidator, SchemaRegistry, ValidationIssue
from .telegram_recovery_envelope import TelegramRecoveryEnvelope


RecoverySchemaReport: TypeAlias = dict[str, list[str]]
_SCHEMA_NAME = "telegram-partial-recovery.schema.json"
_SAMPLE_NAME = "telegram_partial_recovery.sample.json"


def validate_telegram_recovery_contract(
    project_root: Path,
) -> RecoverySchemaReport:
    registry = SchemaRegistry(project_root / "schemas")
    validator = JsonSchemaValidator(registry)
    schema_label = f"schemas/{_SCHEMA_NAME}"
    sample_label = f"samples/expected/{_SAMPLE_NAME}"
    schema_issues = validator.validate_schema_file(_SCHEMA_NAME)
    sample_path = project_root / sample_label
    sample_issues = validator.validate_file(sample_path, _SCHEMA_NAME)
    schema = registry.load(_SCHEMA_NAME)
    properties = schema.get("properties")
    if not isinstance(properties, dict) or set(properties) != set(
        TelegramRecoveryEnvelope.model_fields
    ):
        schema_issues.append(ValidationIssue("$.properties", "model field mismatch"))
    try:
        _ = TelegramRecoveryEnvelope.model_validate(load_json_file(sample_path))
    except ValidationError as exc:
        sample_issues.append(
            ValidationIssue(
                "$", f"invalid telegram_partial_recovery.v1: {exc.error_count()}"
            )
        )
    return {
        schema_label: [issue.format() for issue in schema_issues],
        sample_label: [issue.format() for issue in sample_issues],
    }
