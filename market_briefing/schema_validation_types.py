from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from pydantic import JsonValue

from .errors import MarketBriefingError
from .json_types import JsonObject


class SchemaValidationError(MarketBriefingError):
    """Raised when JSON data fails schema validation."""


@dataclass(frozen=True, slots=True)
class ValidationIssue:
    path: str
    message: str

    def format(self) -> str:
        return f"{self.path}: {self.message}"


@dataclass(frozen=True, slots=True)
class ValidationNode:
    schema: JsonObject
    path: str
    root_schema: JsonObject


class NestedSchemaValidator(Protocol):
    def validate_nested(
        self,
        data: JsonValue,
        node: ValidationNode,
    ) -> list[ValidationIssue]: ...


def raise_if_issues(issues: list[ValidationIssue], label: str) -> None:
    if issues:
        detail = "\n".join(issue.format() for issue in issues[:20])
        raise SchemaValidationError(f"{label} validation failed:\n{detail}")
