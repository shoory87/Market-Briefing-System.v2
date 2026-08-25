from __future__ import annotations

from pathlib import Path
from typing import Final, final

from pydantic import JsonValue, TypeAdapter, ValidationError

from .json_types import JsonObject
from .jsonio import JsonFileError
from .schema_validation_types import SchemaValidationError

_JSON_OBJECT: Final = TypeAdapter(JsonObject)


@final
class SchemaRegistry:
    def __init__(self, schema_dir: Path):
        self.schema_dir: Path = schema_dir
        self._schemas: dict[str, JsonObject] = {}

    def load(self, schema_name: str) -> JsonObject:
        if schema_name not in self._schemas:
            self._schemas[schema_name] = _load_json_object(
                self.schema_dir / schema_name
            )
        return self._schemas[schema_name]

    def load_data(self, path: Path) -> JsonObject:
        return _load_json_object(path)

    def resolve_ref(self, ref: str, current_schema: JsonObject) -> JsonObject:
        if ref.startswith("#/"):
            target: JsonValue = current_schema
            for part in ref[2:].split("/"):
                if not isinstance(target, dict):
                    raise SchemaValidationError(
                        f"Schema reference does not point to object: {ref}"
                    )
                target = target[part]
            if not isinstance(target, dict):
                raise SchemaValidationError(
                    f"Schema reference does not point to object: {ref}"
                )
            return target

        if "#" in ref:
            file_ref, pointer = ref.split("#", 1)
        else:
            file_ref, pointer = ref, ""
        schema = self.load(file_ref)
        if pointer:
            return self.resolve_ref("#" + pointer, schema)
        return schema


def _load_json_object(path: Path) -> JsonObject:
    try:
        payload = path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise JsonFileError(f"Cannot read JSON file: {path}") from exc
    try:
        return _JSON_OBJECT.validate_json(payload)
    except ValidationError as exc:
        raise JsonFileError(f"Invalid JSON in {path}: {exc.title}") from exc
