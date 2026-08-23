from __future__ import annotations


def int_or_none(value: object) -> int | None:
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.isdigit():
        return int(value)
    return None


def expiring_retry_after_seconds(
    error_category: str,
    value: object,
) -> int | None:
    seconds = int_or_none(value)
    if error_category == "rate_limited" and seconds and seconds > 0:
        return seconds
    return None


def artifact_trace_fields(artifact_stage: str) -> dict[str, str]:
    stage = artifact_stage.strip()
    if not stage:
        return {}
    return {
        "artifact_stage": stage,
        "component": stage,
    }
