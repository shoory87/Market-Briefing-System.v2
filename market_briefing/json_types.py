from __future__ import annotations

from typing import Final, TypeAlias

from pydantic import JsonValue, TypeAdapter, ValidationError

JsonObject: TypeAlias = dict[str, JsonValue]
JsonScalar: TypeAlias = str | int | float | bool | None

_JSON_OBJECT_ADAPTER: Final[TypeAdapter[JsonObject]] = TypeAdapter(JsonObject)
_JSON_LIST_ADAPTER: Final[TypeAdapter[list[JsonValue]]] = TypeAdapter(list[JsonValue])
_JSON_STRING_ADAPTER: Final[TypeAdapter[str]] = TypeAdapter(str)
_JSON_INT_ADAPTER: Final[TypeAdapter[int]] = TypeAdapter(int)

__all__ = [
    "JsonObject",
    "JsonScalar",
    "JsonValue",
    "json_int",
    "json_list",
    "json_object",
    "json_string",
    "parse_json_object",
]


def parse_json_object(value: JsonValue) -> JsonObject | None:
    try:
        return _JSON_OBJECT_ADAPTER.validate_python(value, strict=True)
    except ValidationError:
        return None


def json_object(value: JsonValue) -> JsonObject:
    return parse_json_object(value) or {}


def json_list(value: JsonValue) -> list[JsonValue]:
    try:
        return _JSON_LIST_ADAPTER.validate_python(value, strict=True)
    except ValidationError:
        return []


def json_string(value: JsonValue) -> str | None:
    try:
        return _JSON_STRING_ADAPTER.validate_python(value, strict=True)
    except ValidationError:
        return None


def json_int(value: JsonValue) -> int | None:
    try:
        return _JSON_INT_ADAPTER.validate_python(value, strict=True)
    except ValidationError:
        return None
