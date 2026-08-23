from __future__ import annotations

from pathlib import Path
from typing import Any, Final, TypedDict

from .jsonio import JsonFileError, load_json_file
from .llm.base import LIMIT_ERROR_CATEGORIES


SAFE_LLM_ERROR_CATEGORIES: Final[frozenset[str]] = frozenset(
    {
        *LIMIT_ERROR_CATEGORIES,
        "missing_credential",
        "network_error",
        "provider_error",
    }
)


class LlmTraceSummary(TypedDict):
    llm_trace_status: str
    llm_call_count: int
    llm_error_categories: list[str]
    llm_limit_categories: list[str]


def summarize_llm_trace(run_dir: Path) -> LlmTraceSummary:
    trace_path = run_dir / "llm_trace.json"
    if not trace_path.exists():
        return _empty_summary("missing")
    try:
        trace = load_json_file(trace_path)
    except JsonFileError:
        return _empty_summary("invalid")

    calls = trace.get("calls")
    if not isinstance(calls, list):
        return _empty_summary("invalid")
    call_count = 0
    categories: set[str] = set()
    for call in calls:
        if not isinstance(call, dict):
            continue
        status = call.get("status")
        if status in {"success", "error", "failed"}:
            call_count += 1
        category = call.get("error_category")
        if isinstance(category, str) and category in SAFE_LLM_ERROR_CATEGORIES:
            categories.add(category)
    errors = sorted(categories)
    return {
        "llm_trace_status": "loaded",
        "llm_call_count": call_count,
        "llm_error_categories": errors,
        "llm_limit_categories": [
            category for category in errors if category in LIMIT_ERROR_CATEGORIES
        ],
    }


def _empty_summary(status: str) -> LlmTraceSummary:
    return {
        "llm_trace_status": status,
        "llm_call_count": 0,
        "llm_error_categories": [],
        "llm_limit_categories": [],
    }
