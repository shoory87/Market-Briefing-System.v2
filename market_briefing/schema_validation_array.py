from __future__ import annotations

from pydantic import JsonValue

from .schema_validation_types import (
    NestedSchemaValidator,
    ValidationIssue,
    ValidationNode,
)


def array_issues(
    data: list[JsonValue],
    node: ValidationNode,
    validator: NestedSchemaValidator,
) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    min_items = node.schema.get("minItems")
    max_items = node.schema.get("maxItems")
    if isinstance(min_items, int) and len(data) < min_items:
        issues.append(ValidationIssue(node.path, f"minItems {min_items}"))
    if isinstance(max_items, int) and len(data) > max_items:
        issues.append(ValidationIssue(node.path, f"maxItems {max_items}"))
    if node.schema.get("uniqueItems") is True:
        _append_uniqueness_issue(data, node.path, issues)
    unique_by = node.schema.get("x-uniqueBy")
    if isinstance(unique_by, list):
        issues.extend(_unique_field_issues(data, unique_by, node.path))
    remaining_start, prefix_issues = _validate_prefix_items(data, node, validator)
    issues.extend(prefix_issues)
    item_schema = node.schema.get("items")
    if item_schema is False and len(data) > remaining_start:
        issues.append(ValidationIssue(node.path, "additional array item"))
    elif isinstance(item_schema, dict):
        for index, item in enumerate(data[remaining_start:], remaining_start):
            issues.extend(
                validator.validate_nested(
                    item,
                    ValidationNode(
                        item_schema,
                        f"{node.path}[{index}]",
                        node.root_schema,
                    ),
                )
            )
    return issues


def _append_uniqueness_issue(
    data: list[JsonValue],
    path: str,
    issues: list[ValidationIssue],
) -> None:
    seen: set[str] = set()
    for item in data:
        marker = repr(item)
        if marker in seen:
            issues.append(ValidationIssue(path, "uniqueItems"))
            return
        seen.add(marker)


def _unique_field_issues(
    data: list[JsonValue],
    fields: list[JsonValue],
    path: str,
) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    for field in fields:
        if not isinstance(field, str):
            continue
        seen_values: set[str] = set()
        for item in data:
            if not isinstance(item, dict) or field not in item:
                continue
            marker = repr(item[field])
            if marker in seen_values:
                issues.append(ValidationIssue(path, f"duplicate value for {field}"))
                break
            seen_values.add(marker)
    return issues


def _validate_prefix_items(
    data: list[JsonValue],
    node: ValidationNode,
    validator: NestedSchemaValidator,
) -> tuple[int, list[ValidationIssue]]:
    prefix_items = node.schema.get("prefixItems")
    if not isinstance(prefix_items, list):
        return 0, []
    issues: list[ValidationIssue] = []
    for index, item_schema in enumerate(prefix_items):
        if index >= len(data):
            break
        if isinstance(item_schema, dict):
            issues.extend(
                validator.validate_nested(
                    data[index],
                    ValidationNode(
                        item_schema,
                        f"{node.path}[{index}]",
                        node.root_schema,
                    ),
                )
            )
    return len(prefix_items), issues
