from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from types import MappingProxyType
from typing import Final

from pydantic import JsonValue

from .schema_validation_types import ValidationIssue, ValidationNode

TypeCheck = Callable[[JsonValue], bool]


def matches_type(data: JsonValue, expected: JsonValue) -> bool:
    if not isinstance(expected, str):
        return True
    check = _TYPE_CHECKS.get(expected)
    return True if check is None else check(data)


def scalar_issues(data: JsonValue, node: ValidationNode) -> list[ValidationIssue]:
    if isinstance(data, str):
        return _string_issues(data, node)
    if isinstance(data, int) and not isinstance(data, bool):
        return _integer_issues(data, node)
    return []


def _string_issues(data: str, node: ValidationNode) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    min_length = node.schema.get("minLength")
    max_length = node.schema.get("maxLength")
    if isinstance(min_length, int) and len(data) < min_length:
        issues.append(ValidationIssue(node.path, f"minLength {min_length}"))
    if isinstance(max_length, int) and len(data) > max_length:
        issues.append(ValidationIssue(node.path, f"maxLength {max_length}"))
    pattern = node.schema.get("pattern")
    if isinstance(pattern, str) and re.search(pattern, data) is None:
        issues.append(ValidationIssue(node.path, f"pattern {pattern}"))
    return issues


def _integer_issues(data: int, node: ValidationNode) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    minimum = node.schema.get("minimum")
    maximum = node.schema.get("maximum")
    if isinstance(minimum, (int, float)) and data < minimum:
        issues.append(ValidationIssue(node.path, f"minimum {minimum}"))
    if isinstance(maximum, (int, float)) and data > maximum:
        issues.append(ValidationIssue(node.path, f"maximum {maximum}"))
    return issues


def _is_object(value: JsonValue) -> bool:
    return isinstance(value, dict)


def _is_array(value: JsonValue) -> bool:
    return isinstance(value, list)


def _is_string(value: JsonValue) -> bool:
    return isinstance(value, str)


def _is_integer(value: JsonValue) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value: JsonValue) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _is_boolean(value: JsonValue) -> bool:
    return isinstance(value, bool)


def _is_null(value: JsonValue) -> bool:
    return value is None


_TYPE_CHECKS: Final[Mapping[str, TypeCheck]] = MappingProxyType(
    {
        "object": _is_object,
        "array": _is_array,
        "string": _is_string,
        "integer": _is_integer,
        "number": _is_number,
        "boolean": _is_boolean,
        "null": _is_null,
    }
)
