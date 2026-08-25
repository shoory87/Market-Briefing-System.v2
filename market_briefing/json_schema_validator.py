from __future__ import annotations

from pathlib import Path
from typing import final

from pydantic import JsonValue

from .json_types import JsonObject
from .schema_registry import SchemaRegistry
from .schema_validation_array import array_issues
from .schema_validation_object import object_issues
from .schema_validation_types import ValidationIssue, ValidationNode
from .schema_validation_values import matches_type, scalar_issues


@final
class JsonSchemaValidator:
    def __init__(self, registry: SchemaRegistry):
        self.registry: SchemaRegistry = registry

    def validate_schema_file(self, schema_name: str) -> list[ValidationIssue]:
        schema = self.registry.load(schema_name)
        issues: list[ValidationIssue] = []
        for key in (
            "$schema",
            "$id",
            "title",
            "type",
            "required",
            "additionalProperties",
        ):
            if key not in schema:
                issues.append(ValidationIssue("$", f"schema missing {key}"))
        return issues

    def validate_file(
        self,
        data_path: Path,
        schema_name: str,
    ) -> list[ValidationIssue]:
        data = self.registry.load_data(data_path)
        schema = self.registry.load(schema_name)
        return self.validate(data, schema, "$", schema)

    def validate(
        self,
        data: JsonValue,
        schema: JsonObject,
        path: str = "$",
        root_schema: JsonObject | None = None,
    ) -> list[ValidationIssue]:
        return self.validate_nested(
            data,
            ValidationNode(schema, path, root_schema or schema),
        )

    def validate_nested(
        self,
        data: JsonValue,
        node: ValidationNode,
    ) -> list[ValidationIssue]:
        raw_ref = node.schema.get("$ref")
        if raw_ref is not None:
            ref = str(raw_ref)
            resolved = self.registry.resolve_ref(ref, node.root_schema)
            root = resolved if not ref.startswith("#/") else node.root_schema
            return self.validate_nested(
                data,
                ValidationNode(resolved, node.path, root),
            )
        issues = _composition_issues(data, node, self)
        expected_type = node.schema.get("type")
        if expected_type is not None:
            allowed = (
                expected_type if isinstance(expected_type, list) else [expected_type]
            )
            if not any(matches_type(data, item) for item in allowed):
                return [
                    ValidationIssue(
                        node.path,
                        "expected type " + "|".join(str(item) for item in allowed),
                    )
                ]
        enum_values = node.schema.get("enum")
        if isinstance(enum_values, list) and data not in enum_values:
            issues.append(ValidationIssue(node.path, f"expected one of {enum_values}"))
        if "const" in node.schema and data != node.schema["const"]:
            issues.append(
                ValidationIssue(
                    node.path,
                    f"expected const {node.schema['const']}",
                )
            )
        issues.extend(scalar_issues(data, node))
        if isinstance(data, list):
            issues.extend(array_issues(data, node, self))
        if isinstance(data, dict):
            issues.extend(object_issues(data, node, self))
        return issues


def _composition_issues(
    data: JsonValue,
    node: ValidationNode,
    validator: JsonSchemaValidator,
) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    one_of = node.schema.get("oneOf")
    if isinstance(one_of, list):
        matches = sum(
            isinstance(subschema, dict)
            and not validator.validate_nested(
                data,
                ValidationNode(subschema, node.path, node.root_schema),
            )
            for subschema in one_of
        )
        if matches != 1:
            issues.append(
                ValidationIssue(node.path, f"oneOf matched {matches} schemas")
            )
    any_of = node.schema.get("anyOf")
    if isinstance(any_of, list) and not any(
        isinstance(subschema, dict)
        and not validator.validate_nested(
            data,
            ValidationNode(subschema, node.path, node.root_schema),
        )
        for subschema in any_of
    ):
        issues.append(ValidationIssue(node.path, "anyOf matched no schemas"))
    all_of = node.schema.get("allOf")
    if isinstance(all_of, list):
        for index, subschema in enumerate(all_of):
            if isinstance(subschema, dict):
                issues.extend(
                    validator.validate_nested(
                        data,
                        ValidationNode(
                            subschema,
                            f"{node.path}.allOf[{index}]",
                            node.root_schema,
                        ),
                    )
                )
    conditional = node.schema.get("if")
    if isinstance(conditional, dict):
        branch_name = (
            "then"
            if not validator.validate_nested(
                data,
                ValidationNode(conditional, node.path, node.root_schema),
            )
            else "else"
        )
        branch = node.schema.get(branch_name)
        if isinstance(branch, dict):
            issues.extend(
                validator.validate_nested(
                    data,
                    ValidationNode(branch, node.path, node.root_schema),
                )
            )
    return issues
