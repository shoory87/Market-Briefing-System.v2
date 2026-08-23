from __future__ import annotations

from typing import Any


def compact_llm_payload(
    value: Any,
    *,
    max_list_items: int = 8,
    max_string_length: int = 700,
    max_depth: int = 8,
) -> Any:
    return _compact(
        value,
        max_list_items=max_list_items,
        max_string_length=max_string_length,
        max_depth=max_depth,
        depth=0,
    )


def _compact(
    value: Any,
    *,
    max_list_items: int,
    max_string_length: int,
    max_depth: int,
    depth: int,
) -> Any:
    if depth > max_depth:
        return "[truncated]"
    if isinstance(value, str):
        return _compact_string(value, max_string_length)
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    if isinstance(value, list):
        items = [
            _compact(
                item,
                max_list_items=max_list_items,
                max_string_length=max_string_length,
                max_depth=max_depth,
                depth=depth + 1,
            )
            for item in value[:max_list_items]
        ]
        if len(value) > max_list_items:
            items.append(
                {
                    "truncated_count": len(value) - max_list_items,
                    "note": "Additional records omitted from LLM prompt; do not infer omitted facts.",
                }
            )
        return items
    if isinstance(value, dict):
        compacted: dict[str, Any] = {}
        for key, item in value.items():
            compacted[str(key)] = _compact(
                item,
                max_list_items=max_list_items,
                max_string_length=max_string_length,
                max_depth=max_depth,
                depth=depth + 1,
            )
        return compacted
    return str(value)


def _compact_string(value: str, max_string_length: int) -> str:
    text = value.strip()
    if len(text) <= max_string_length:
        return text
    return text[:max_string_length].rstrip() + " [truncated]"
