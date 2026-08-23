from __future__ import annotations

import re
from typing import Any

from .fixture import FixtureInput


EVENT_CLUSTERS_SCHEMA_VERSION = "event_clusters.v1"


def build_event_clusters(
    *,
    fixture: FixtureInput,
    evidence_pack: dict[str, Any],
) -> dict[str, Any]:
    raw_events = _raw_events_by_id(fixture.data.get("raw_data", {}).get("events", []))
    events = _evidence_events(evidence_pack)
    grouped: dict[str, list[dict[str, Any]]] = {}

    for event in events:
        raw_event = raw_events.get(str(event.get("event_id", "")), {})
        key = _cluster_key(event, raw_event)
        grouped.setdefault(key, []).append({**event, "_raw_event": raw_event})

    clusters = [
        _cluster_from_events(index, items)
        for index, items in enumerate(grouped.values(), start=1)
    ]

    return {
        "schema_version": EVENT_CLUSTERS_SCHEMA_VERSION,
        "as_of_kst": str(evidence_pack.get("as_of_kst", fixture.as_of_kst)),
        "briefing_type": str(evidence_pack.get("briefing_type", fixture.briefing_type)),
        "clusters": clusters,
        "dedupe_summary": {
            "input_event_count": len(events),
            "cluster_count": len(clusters),
            "duplicates_removed": max(0, len(events) - len(clusters)),
        },
    }


def _evidence_events(evidence_pack: dict[str, Any]) -> list[dict[str, Any]]:
    events = []
    for key in ("confirmed_events", "needs_confirmation"):
        for event in evidence_pack.get(key, []):
            if isinstance(event, dict):
                events.append(event)
    return events


def _raw_events_by_id(value: Any) -> dict[str, dict[str, Any]]:
    if not isinstance(value, list):
        return {}
    result: dict[str, dict[str, Any]] = {}
    for event in value:
        if isinstance(event, dict) and event.get("event_id"):
            result[str(event["event_id"])] = event
    return result


def _cluster_key(event: dict[str, Any], raw_event: dict[str, Any]) -> str:
    canonical_key = str(raw_event.get("canonical_event_key", "")).strip()
    if canonical_key:
        return canonical_key

    grouped_terms = []
    for key in ("event_type", "sectors", "themes", "companies", "tickers"):
        value = raw_event.get(key)
        if isinstance(value, list) and value:
            grouped_terms.extend(str(item) for item in value)
        elif isinstance(value, str) and value:
            grouped_terms.append(value)
    if grouped_terms:
        return "|".join(sorted(_normalise_text(item) for item in grouped_terms))
    return _normalise_text(str(event.get("headline", "")))


def _cluster_from_events(index: int, events: list[dict[str, Any]]) -> dict[str, Any]:
    subscriber_events = [
        event
        for event in events
        if event.get("verification_status") == "confirmed"
        and event.get("_raw_event", {}).get("content_policy")
        != "headline_summary_link_only"
    ]
    first = next(
        (
            event for event in subscriber_events
        ),
        events[0],
    )
    raw_first = first.get("_raw_event", {})
    statuses = {
        str(event.get("verification_status", "unsupported"))
        for event in events
    }
    status = (
        statuses.pop()
        if subscriber_events and len(statuses) == 1
        else "mixed"
        if subscriber_events
        else "needs_confirmation"
    )
    event_ids = [
        str(event.get("event_id", ""))
        for event in events
        if str(event.get("event_id", "")).strip()
    ]
    source_refs = _unique(
        str(event.get("source", ""))
        for event in subscriber_events
        if str(event.get("source", "")).strip()
    )
    dominant_theme = (
        _dominant_theme(raw_first, first) if subscriber_events else "외부 이벤트"
    )
    score = _impact_score(status=status, raw_event=raw_first, dominant_theme=dominant_theme)

    return {
        "cluster_id": f"cluster_{index:03d}",
        "cluster_title": (
            str(first.get("headline", dominant_theme)).strip() or dominant_theme
            if subscriber_events
            else "외부 보도 기반 시장 관찰 재료"
        ),
        "event_ids": event_ids,
        "fact_ids": [],
        "dominant_theme": dominant_theme,
        "verification_status": status,
        "investment_impact_score": score,
        "impact_rationale": _impact_rationale(status, dominant_theme, len(events)),
        "source_refs": source_refs,
        "data_refs": [f"raw_data.events.{event_id}" for event_id in event_ids],
    }


def _dominant_theme(raw_event: dict[str, Any], event: dict[str, Any]) -> str:
    for key in ("themes", "sectors", "companies", "tickers"):
        value = raw_event.get(key)
        if isinstance(value, list) and value:
            return str(value[0])
        if isinstance(value, str) and value:
            return value
    headline = str(event.get("headline", "시장 이벤트"))
    return headline[:24]


def _impact_score(*, status: str, raw_event: dict[str, Any], dominant_theme: str) -> int:
    base = 88 if status == "confirmed" else 74 if status == "mixed" else 68
    event_type = str(raw_event.get("event_type", ""))
    if any(word in event_type for word in ("market_flow", "disclosure", "earnings")):
        base += 4
    if any(word in dominant_theme for word in ("반도체", "AI", "전력", "금리", "환율")):
        base += 3
    return max(0, min(100, base))


def _impact_rationale(status: str, dominant_theme: str, event_count: int) -> str:
    if status == "confirmed":
        prefix = "공식 또는 확인된 입력으로 분류된 사건이다."
    elif status == "mixed":
        prefix = "확인된 입력과 추가 확인이 필요한 입력이 섞여 있다."
    else:
        prefix = "공식 확인 전 단계라 단정 강도는 낮춘다."
    return (
        f"{prefix} {dominant_theme} 관련 사건을 개별 뉴스가 아니라 "
        f"{event_count}개 입력이 설명하는 하나의 투자 판단 단위로 묶었다."
    )


def _normalise_text(value: str) -> str:
    text = re.sub(r"\s+", "", value.lower())
    return re.sub(r"[^0-9a-z가-힣]+", "", text)


def _unique(values: Any) -> list[str]:
    result: list[str] = []
    for value in values:
        if value not in result:
            result.append(value)
    return result
