from __future__ import annotations

import json
from dataclasses import dataclass

from pydantic import JsonValue
from typing_extensions import override


@dataclass(frozen=True, slots=True)
class StrictJsonError(ValueError):
    code: str

    @override
    def __str__(self) -> str:
        return self.code


def require_strict_json(payload: bytes, *, max_bytes: int) -> None:
    """Reject oversized, malformed, or duplicate-key JSON at every depth."""
    if len(payload) > max_bytes:
        raise StrictJsonError("json_payload_oversized")
    try:
        json.loads(payload, object_pairs_hook=_unique_pairs)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise StrictJsonError("json_payload_invalid") from exc


def _unique_pairs(pairs: list[tuple[str, JsonValue]]) -> dict[str, JsonValue]:
    names = tuple(name for name, _ in pairs)
    if len(names) != len(set(names)):
        raise StrictJsonError("json_duplicate_key")
    return dict(pairs)
