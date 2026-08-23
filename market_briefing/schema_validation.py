from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
from typing import Any

from .automation import load_automation_schedule
from .errors import MarketBriefingError
from .jsonio import load_json_file
from .master_context import load_master_context_config
from .market_calendar import load_market_calendar
from .routing import load_model_routing
from .source_dataset_mapping import load_source_dataset_mapping
from .source_registry import load_source_registry


class SchemaValidationError(MarketBriefingError):
    """Raised when JSON data fails schema validation."""


@dataclass(frozen=True, slots=True)
class ValidationIssue:
    path: str
    message: str

    def format(self) -> str:
        return f"{self.path}: {self.message}"


class SchemaRegistry:
    def __init__(self, schema_dir: Path):
        self.schema_dir = schema_dir
        self._schemas: dict[str, dict[str, Any]] = {}

    def load(self, schema_name: str) -> dict[str, Any]:
        if schema_name not in self._schemas:
            self._schemas[schema_name] = load_json_file(self.schema_dir / schema_name)
        return self._schemas[schema_name]

    def resolve_ref(self, ref: str, current_schema: dict[str, Any]) -> dict[str, Any]:
        if ref.startswith("#/"):
            target: Any = current_schema
            for part in ref[2:].split("/"):
                target = target[part]
            if not isinstance(target, dict):
                raise SchemaValidationError(f"Schema reference does not point to object: {ref}")
            return target

        if "#" in ref:
            file_ref, pointer = ref.split("#", 1)
        else:
            file_ref, pointer = ref, ""

        schema = self.load(file_ref)
        if pointer:
            return self.resolve_ref("#" + pointer, schema)
        return schema


class JsonSchemaValidator:
    def __init__(self, registry: SchemaRegistry):
        self.registry = registry

    def validate_schema_file(self, schema_name: str) -> list[ValidationIssue]:
        schema = self.registry.load(schema_name)
        issues: list[ValidationIssue] = []
        for key in ("$schema", "$id", "title", "type", "required", "additionalProperties"):
            if key not in schema:
                issues.append(ValidationIssue("$", f"schema missing {key}"))
        return issues

    def validate_file(self, data_path: Path, schema_name: str) -> list[ValidationIssue]:
        data = load_json_file(data_path)
        schema = self.registry.load(schema_name)
        return self.validate(data, schema, "$", schema)

    def validate(
        self,
        data: Any,
        schema: dict[str, Any],
        path: str = "$",
        root_schema: dict[str, Any] | None = None,
    ) -> list[ValidationIssue]:
        root = root_schema or schema

        if "$ref" in schema:
            resolved = self.registry.resolve_ref(str(schema["$ref"]), root)
            return self.validate(data, resolved, path, resolved if not str(schema["$ref"]).startswith("#/") else root)

        issues: list[ValidationIssue] = []
        for keyword, expected_count in (("oneOf", 1),):
            subschemas = schema.get(keyword)
            if isinstance(subschemas, list):
                matches = [
                    subschema
                    for subschema in subschemas
                    if isinstance(subschema, dict) and not self.validate(data, subschema, path, root)
                ]
                if len(matches) != expected_count:
                    issues.append(ValidationIssue(path, f"{keyword} matched {len(matches)} schemas"))

        any_of = schema.get("anyOf")
        if isinstance(any_of, list):
            if not any(
                isinstance(subschema, dict) and not self.validate(data, subschema, path, root)
                for subschema in any_of
            ):
                issues.append(ValidationIssue(path, "anyOf matched no schemas"))

        all_of = schema.get("allOf")
        if isinstance(all_of, list):
            for index, subschema in enumerate(all_of):
                if isinstance(subschema, dict):
                    issues.extend(self.validate(data, subschema, f"{path}.allOf[{index}]", root))

        conditional = schema.get("if")
        if isinstance(conditional, dict):
            branch_name = (
                "then"
                if not self.validate(data, conditional, path, root)
                else "else"
            )
            branch = schema.get(branch_name)
            if isinstance(branch, dict):
                issues.extend(self.validate(data, branch, path, root))

        expected_type = schema.get("type")
        if expected_type is not None:
            allowed = expected_type if isinstance(expected_type, list) else [expected_type]
            if not any(_matches_type(data, item) for item in allowed):
                return [
                    ValidationIssue(
                        path,
                        "expected type " + "|".join(str(item) for item in allowed),
                    )
                ]

        if "enum" in schema and data not in schema["enum"]:
            issues.append(ValidationIssue(path, f"expected one of {schema['enum']}"))
        if "const" in schema and data != schema["const"]:
            issues.append(ValidationIssue(path, f"expected const {schema['const']}"))

        if isinstance(data, str):
            min_length = schema.get("minLength")
            max_length = schema.get("maxLength")
            if isinstance(min_length, int) and len(data) < min_length:
                issues.append(ValidationIssue(path, f"minLength {min_length}"))
            if isinstance(max_length, int) and len(data) > max_length:
                issues.append(ValidationIssue(path, f"maxLength {max_length}"))
            pattern = schema.get("pattern")
            if isinstance(pattern, str) and re.search(pattern, data) is None:
                issues.append(ValidationIssue(path, f"pattern {pattern}"))

        if isinstance(data, int) and not isinstance(data, bool):
            minimum = schema.get("minimum")
            maximum = schema.get("maximum")
            if isinstance(minimum, (int, float)) and data < minimum:
                issues.append(ValidationIssue(path, f"minimum {minimum}"))
            if isinstance(maximum, (int, float)) and data > maximum:
                issues.append(ValidationIssue(path, f"maximum {maximum}"))

        if isinstance(data, list):
            min_items = schema.get("minItems")
            max_items = schema.get("maxItems")
            if isinstance(min_items, int) and len(data) < min_items:
                issues.append(ValidationIssue(path, f"minItems {min_items}"))
            if isinstance(max_items, int) and len(data) > max_items:
                issues.append(ValidationIssue(path, f"maxItems {max_items}"))
            if schema.get("uniqueItems") is True:
                seen: set[str] = set()
                for item in data:
                    marker = repr(item)
                    if marker in seen:
                        issues.append(ValidationIssue(path, "uniqueItems"))
                        break
                    seen.add(marker)
            unique_by = schema.get("x-uniqueBy")
            if isinstance(unique_by, list):
                for field in unique_by:
                    if not isinstance(field, str):
                        continue
                    seen_values: set[str] = set()
                    for item in data:
                        if not isinstance(item, dict) or field not in item:
                            continue
                        marker = repr(item[field])
                        if marker in seen_values:
                            issues.append(
                                ValidationIssue(
                                    path,
                                    f"duplicate value for {field}",
                                )
                            )
                            break
                        seen_values.add(marker)
            prefix_items = schema.get("prefixItems")
            if isinstance(prefix_items, list):
                for index, item_schema in enumerate(prefix_items):
                    if index >= len(data):
                        break
                    if isinstance(item_schema, dict):
                        issues.extend(
                            self.validate(
                                data[index],
                                item_schema,
                                f"{path}[{index}]",
                                root,
                            )
                        )
                remaining_start = len(prefix_items)
            else:
                remaining_start = 0
            item_schema = schema.get("items")
            if item_schema is False and len(data) > remaining_start:
                issues.append(ValidationIssue(path, "additional array item"))
            elif isinstance(item_schema, dict):
                for index, item in enumerate(data[remaining_start:], remaining_start):
                    issues.extend(
                        self.validate(item, item_schema, f"{path}[{index}]", root)
                    )

        if isinstance(data, dict):
            if schema.get("x-instagramPrefixMatchesIdentity") is True:
                issues.extend(_validate_instagram_prefix(data, path))
            pydantic_contract = schema.get("x-pydanticContract")
            if isinstance(pydantic_contract, str):
                issues.extend(
                    _validate_pydantic_contract(
                        data,
                        path,
                        pydantic_contract,
                    )
                )
            required = schema.get("required", [])
            if isinstance(required, list):
                for key in required:
                    if key not in data:
                        issues.append(ValidationIssue(f"{path}.{key}", "required"))

            properties = schema.get("properties", {})
            if isinstance(properties, dict):
                for key, value in data.items():
                    if key in properties and isinstance(properties[key], dict):
                        issues.extend(self.validate(value, properties[key], f"{path}.{key}", root))
                    elif schema.get("additionalProperties") is False:
                        issues.append(ValidationIssue(f"{path}.{key}", "additional property"))
                    elif isinstance(schema.get("additionalProperties"), dict):
                        issues.extend(
                            self.validate(
                                value,
                                schema["additionalProperties"],
                                f"{path}.{key}",
                                root,
                            )
                        )

        return issues


def raise_if_issues(issues: list[ValidationIssue], label: str) -> None:
    if issues:
        detail = "\n".join(issue.format() for issue in issues[:20])
        raise SchemaValidationError(f"{label} validation failed:\n{detail}")


def _matches_type(data: Any, expected: str) -> bool:
    if expected == "object":
        return isinstance(data, dict)
    if expected == "array":
        return isinstance(data, list)
    if expected == "string":
        return isinstance(data, str)
    if expected == "integer":
        return isinstance(data, int) and not isinstance(data, bool)
    if expected == "number":
        return (isinstance(data, int) or isinstance(data, float)) and not isinstance(data, bool)
    if expected == "boolean":
        return isinstance(data, bool)
    if expected == "null":
        return data is None
    return True


def _validate_instagram_prefix(
    data: dict[str, Any],
    path: str,
) -> list[ValidationIssue]:
    identity = data.get("base_identity")
    prefix = data.get("immutable_prefix")
    if not isinstance(identity, dict) or not isinstance(prefix, str):
        return []
    identity_parts = tuple(
        identity.get(field)
        for field in (
            "date_kst",
            "briefing_type",
            "namespace",
            "content_hash",
        )
    )
    if not all(isinstance(part, str) for part in identity_parts):
        return []
    marker = "/".join((*identity_parts, "instagram")) + "/"
    if prefix.startswith(marker):
        tail = prefix.removeprefix(marker)
    elif marker in prefix:
        tail = prefix.split(marker, maxsplit=1)[1]
    else:
        return [
            ValidationIssue(
                f"{path}.immutable_prefix",
                "does not match base_identity",
            )
        ]
    tail_parts = tail.split("/")
    if (
        len(tail_parts) != 2
        or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,255}", tail_parts[0])
        is None
        or re.fullmatch(r"[a-f0-9]{64}", tail_parts[1]) is None
    ):
        return [
            ValidationIssue(
                f"{path}.immutable_prefix",
                "invalid Instagram immutable prefix",
            )
        ]
    return []


def _validate_pydantic_contract(
    data: dict[str, Any],
    path: str,
    contract: str,
) -> list[ValidationIssue]:
    from .youtube_models import YouTubeManifest, YouTubePackage

    contracts = {
        "youtube_package.v1": YouTubePackage,
        "youtube_manifest.v1": YouTubeManifest,
    }
    model = contracts.get(contract)
    if model is None:
        return []
    try:
        model.model_validate(data)
    except ValueError:
        return [ValidationIssue(path, f"invalid {contract} contract")]
    return []


EXPECTED_SAMPLE_SCHEMAS = {
    "evidence_pack.sample.json": "evidence-pack.schema.json",
    "analysis_output.sample.json": "analysis-output.schema.json",
    "structured_briefing.sample.json": "structured-briefing.schema.json",
    "quality_review.sample.json": "quality-review.schema.json",
    "analyst_review.sample.json": "analyst-review.schema.json",
    "telegram_send_manifest.sample.json": "telegram-send-manifest.schema.json",
}


def validate_expected_samples(project_root: Path) -> dict[str, list[str]]:
    registry = SchemaRegistry(project_root / "schemas")
    validator = JsonSchemaValidator(registry)
    report: dict[str, list[str]] = {}

    for schema_name in [
        "evidence-pack.schema.json",
        "analysis-output.schema.json",
        "structured-briefing.schema.json",
        "quality-review.schema.json",
        "analyst-review.schema.json",
        "event-clusters.schema.json",
        "analyst-memo.schema.json",
        "final-briefing.schema.json",
        "source-ref.schema.json",
        "telegram-send-manifest.schema.json",
        "incident-action-catalog.schema.json",
        "instagram-package.schema.json",
        "instagram-manifest.schema.json",
        "youtube-package.schema.json",
        "youtube-manifest.schema.json",
    ]:
        issues = validator.validate_schema_file(schema_name)
        report[f"schemas/{schema_name}"] = [issue.format() for issue in issues]

    samples_dir = project_root / "samples" / "expected"
    for sample_name, schema_name in EXPECTED_SAMPLE_SCHEMAS.items():
        issues = validator.validate_file(samples_dir / sample_name, schema_name)
        report[f"samples/expected/{sample_name}"] = [issue.format() for issue in issues]

    config_loaders = {
        "configs/model_routing.example.json": load_model_routing,
        "configs/source_registry.example.json": load_source_registry,
        "configs/source_dataset_mapping.example.json": load_source_dataset_mapping,
        "configs/automation_schedule.example.json": load_automation_schedule,
        "configs/market_calendar.example.json": load_market_calendar,
        "configs/master_context.example.json": load_master_context_config,
    }
    for label, loader in config_loaders.items():
        report[label] = _validate_config(project_root / label, loader)

    incident_label = "configs/incident_action_catalog.example.json"
    incident_issues = validator.validate_file(
        project_root / incident_label,
        "incident-action-catalog.schema.json",
    )
    report[incident_label] = [issue.format() for issue in incident_issues]

    return report


def _validate_config(path: Path, loader: Any) -> list[str]:
    try:
        loader(path)
    except MarketBriefingError as exc:
        return [str(exc)]
    return []
