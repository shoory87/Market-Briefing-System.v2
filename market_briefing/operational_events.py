from __future__ import annotations

import json
from typing import Any, TypedDict

from .operational_trace import SAFE_LLM_ERROR_CATEGORIES


OPERATIONAL_EVENT_SCHEMA_VERSION = "market_briefing_operational_event.v1"


class ScheduledOperationalEvent(TypedDict):
    schema_version: str
    event_type: str
    severity: str
    briefing_type: str
    date_kst: str
    status: str
    schedule_due: bool
    collector_mode: str
    llm_mode: str
    llm_run_call_budget: int | None
    llm_call_count: int
    llm_trace_status: str
    llm_error_categories: list[str]
    llm_limit_categories: list[str]
    telegram_mode: str
    source_count: int
    source_record_count: int
    source_required_gap_count: int
    source_nonblocking_gap_count: int
    source_status_counts: dict[str, int]
    quality_score: int | None
    professional_quality_score: int | None
    delivery_decision: str
    telegram_dispatch_status: str
    telegram_api_call_performed: bool
    durable_output_status: str
    durable_output_store: str
    error_categories: list[str]


class SourceCollectionSummary(TypedDict):
    source_count: int
    source_record_count: int
    source_required_gap_count: int
    source_nonblocking_gap_count: int
    source_status_counts: dict[str, int]


def build_scheduled_operational_event(
    manifest: dict[str, Any],
) -> ScheduledOperationalEvent:
    pipeline_step = _step(manifest, "run_pipeline")
    collection_step = _step(manifest, "collect_sources")
    telegram_step = _step(manifest, "send_telegram")
    durable_step = _step(manifest, "persist_outputs")
    status = _text(manifest.get("status"))
    durable_status = _text(durable_step.get("status"))
    error_categories = _error_categories(manifest)
    return {
        "schema_version": OPERATIONAL_EVENT_SCHEMA_VERSION,
        "event_type": "scheduled_briefing_run",
        "severity": _severity(
            status=status,
            durable_status=durable_status,
            has_errors=bool(error_categories),
        ),
        "briefing_type": _text(manifest.get("briefing_type")),
        "date_kst": _text(manifest.get("date_kst")),
        "status": status,
        "schedule_due": manifest.get("schedule_due") is True,
        "collector_mode": _text(manifest.get("collector_mode")),
        "llm_mode": _text(manifest.get("llm_mode")),
        "llm_run_call_budget": _integer(manifest.get("llm_run_call_budget")),
        "llm_call_count": _integer_or_zero(manifest.get("llm_call_count")),
        "llm_trace_status": _trace_status(manifest.get("llm_trace_status")),
        "llm_error_categories": _llm_categories(
            manifest.get("llm_error_categories")
        ),
        "llm_limit_categories": _llm_categories(
            manifest.get("llm_limit_categories")
        ),
        "telegram_mode": _text(manifest.get("telegram_mode")),
        "source_count": _integer_or_zero(collection_step.get("source_count")),
        "source_record_count": _integer_or_zero(
            collection_step.get("source_record_count")
        ),
        "source_required_gap_count": _integer_or_zero(
            collection_step.get("source_required_gap_count")
        ),
        "source_nonblocking_gap_count": _integer_or_zero(
            collection_step.get("source_nonblocking_gap_count")
        ),
        "source_status_counts": _status_counts(
            collection_step.get("source_status_counts")
        ),
        "quality_score": _integer(pipeline_step.get("quality_score")),
        "professional_quality_score": _integer(
            pipeline_step.get("professional_quality_score")
        ),
        "delivery_decision": _text(
            telegram_step.get("dispatch_decision")
            or pipeline_step.get("delivery_decision")
        ),
        "telegram_dispatch_status": _text(telegram_step.get("status")),
        "telegram_api_call_performed": telegram_step.get("api_call_performed") is True,
        "durable_output_status": durable_status,
        "durable_output_store": _text(durable_step.get("store")),
        "error_categories": error_categories,
    }


def emit_scheduled_operational_event(manifest: dict[str, Any]) -> None:
    event = build_scheduled_operational_event(manifest)
    print(json.dumps(event, ensure_ascii=True, separators=(",", ":")))


def summarize_source_collection(
    collection_manifest: dict[str, Any],
) -> SourceCollectionSummary:
    sources = collection_manifest.get("sources")
    if not isinstance(sources, list):
        sources = []
    source_count = 0
    record_count = 0
    required_gap_count = 0
    nonblocking_gap_count = 0
    status_counts: dict[str, int] = {}
    for source in sources:
        if not isinstance(source, dict):
            continue
        source_count += 1
        status = _text(source.get("status")) or "unknown"
        status_counts[status] = status_counts.get(status, 0) + 1
        record_count += _integer_or_zero(source.get("record_count"))
        if status == "licensed_required":
            nonblocking_gap_count += 1
        elif status != "collected":
            required_gap_count += 1
    return {
        "source_count": source_count,
        "source_record_count": record_count,
        "source_required_gap_count": required_gap_count,
        "source_nonblocking_gap_count": nonblocking_gap_count,
        "source_status_counts": dict(sorted(status_counts.items())),
    }


def _step(manifest: dict[str, Any], name: str) -> dict[str, Any]:
    steps = manifest.get("steps")
    if not isinstance(steps, list):
        return {}
    for candidate in reversed(steps):
        if isinstance(candidate, dict) and candidate.get("name") == name:
            return candidate
    return {}


def _error_categories(manifest: dict[str, Any]) -> list[str]:
    errors = manifest.get("errors")
    if not isinstance(errors, list):
        return []
    categories: list[str] = []
    for candidate in errors:
        if not isinstance(candidate, dict):
            continue
        category = _text(candidate.get("category"))
        if category and category not in categories:
            categories.append(category)
    return categories


def _severity(*, status: str, durable_status: str, has_errors: bool) -> str:
    if status == "failed" or durable_status == "failed" or has_errors:
        return "ERROR"
    if status in {"blocked", "partial_sent", "repair_required"}:
        return "WARNING"
    return "INFO"


def _integer(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value


def _integer_or_zero(value: Any) -> int:
    parsed = _integer(value)
    return parsed if parsed is not None else 0


def _status_counts(value: Any) -> dict[str, int]:
    if not isinstance(value, dict):
        return {}
    counts: dict[str, int] = {}
    for key, candidate in value.items():
        if not isinstance(key, str):
            continue
        parsed = _integer(candidate)
        if parsed is not None and parsed >= 0:
            counts[key] = parsed
    return dict(sorted(counts.items()))


def _llm_categories(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return sorted(
        {
            candidate
            for candidate in value
            if isinstance(candidate, str)
            and candidate in SAFE_LLM_ERROR_CATEGORIES
        }
    )


def _trace_status(value: Any) -> str:
    return value if value in {"loaded", "missing", "invalid"} else "missing"


def _text(value: Any) -> str:
    return value if isinstance(value, str) else ""
