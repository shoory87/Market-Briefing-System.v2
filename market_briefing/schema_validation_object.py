from __future__ import annotations

from .json_types import JsonObject
from .schema_validation_contracts import (
    validate_instagram_prefix,
    validate_pydantic_contract,
)
from .schema_validation_types import (
    NestedSchemaValidator,
    ValidationIssue,
    ValidationNode,
)


def object_issues(
    data: JsonObject,
    node: ValidationNode,
    validator: NestedSchemaValidator,
) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    if node.schema.get("x-instagramPrefixMatchesIdentity") is True:
        issues.extend(validate_instagram_prefix(data, node.path))
    pydantic_contract = node.schema.get("x-pydanticContract")
    if isinstance(pydantic_contract, str):
        issues.extend(validate_pydantic_contract(data, node.path, pydantic_contract))
    required = node.schema.get("required")
    if isinstance(required, list):
        for key in required:
            if isinstance(key, str) and key not in data:
                issues.append(ValidationIssue(f"{node.path}.{key}", "required"))
    properties = node.schema.get("properties")
    property_schemas = properties if isinstance(properties, dict) else {}
    additional = node.schema.get("additionalProperties")
    for key, value in data.items():
        property_schema = property_schemas.get(key)
        if isinstance(property_schema, dict):
            issues.extend(
                validator.validate_nested(
                    value,
                    ValidationNode(
                        property_schema,
                        f"{node.path}.{key}",
                        node.root_schema,
                    ),
                )
            )
            continue
        if additional is False:
            issues.append(ValidationIssue(f"{node.path}.{key}", "additional property"))
            continue
        if isinstance(additional, dict):
            issues.extend(
                validator.validate_nested(
                    value,
                    ValidationNode(
                        additional,
                        f"{node.path}.{key}",
                        node.root_schema,
                    ),
                )
            )
    return issues
