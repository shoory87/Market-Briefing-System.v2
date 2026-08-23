from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .errors import MarketBriefingError
from .fixture import FixtureInput
from .liquidity_evidence import build_detailed_liquidity_facts
from .primary_liquidity_evidence import build_primary_liquidity_facts


class EvidencePackError(MarketBriefingError):
    """Raised when evidence pack generation fails."""


@dataclass(frozen=True)
class EvidencePackComparison:
    matches: bool
    missing: list[str]
    extra: list[str]
    changed: list[str]

    def as_dict(self) -> dict[str, object]:
        return {
            "matches": self.matches,
            "missing": self.missing,
            "extra": self.extra,
            "changed": self.changed,
        }


def generate_evidence_pack(fixture: FixtureInput) -> dict[str, Any]:
    raw_data = fixture.data["raw_data"]
    events = raw_data.get("events", [])
    fixture_source = _fixture_source(fixture.path)
    source_health = fixture.data.get("source_health", {})

    return {
        "as_of_kst": fixture.as_of_kst,
        "briefing_type": fixture.briefing_type,
        "verified_facts": _verified_facts(raw_data, fixture_source, source_health),
        "confirmed_events": _events_by_status(events, "confirmed", fixture_source),
        "needs_confirmation": _events_by_status(
            events,
            "needs_confirmation",
            fixture_source,
        ),
        "unsupported_items": [],
        "source_health": source_health,
    }


def compare_expected_evidence_pack(
    generated: dict[str, Any],
    expected: dict[str, Any],
) -> EvidencePackComparison:
    comparison_keys = (
        "verified_facts",
        "confirmed_events",
        "needs_confirmation",
        "unsupported_items",
    )
    if not any(expected.get(key) for key in comparison_keys):
        return EvidencePackComparison(
            matches=True,
            missing=[],
            extra=[],
            changed=[],
        )

    missing: list[str] = []
    extra: list[str] = []
    changed: list[str] = []

    for key in comparison_keys:
        gen_items = _items_by_id(generated.get(key, []))
        exp_items = _items_by_id(expected.get(key, []))

        for item_id in sorted(set(exp_items) - set(gen_items)):
            missing.append(f"{key}.{item_id}")
        for item_id in sorted(set(gen_items) - set(exp_items)):
            extra.append(f"{key}.{item_id}")
        for item_id in sorted(set(gen_items) & set(exp_items)):
            if gen_items[item_id] != exp_items[item_id]:
                changed.append(f"{key}.{item_id}")

    return EvidencePackComparison(
        matches=not missing and not extra and not changed,
        missing=missing,
        extra=extra,
        changed=changed,
    )


def _verified_facts(
    raw_data: dict[str, Any],
    fixture_source: str,
    source_health: Any,
) -> list[dict[str, Any]]:
    market_snapshot = _object(raw_data, "market_snapshot")
    liquidity_snapshot = _object(raw_data, "liquidity_snapshot")
    market_source_tier = _source_tier(source_health, "krx_market_snapshot")

    facts: list[dict[str, Any]] = []
    total_trading_value = market_snapshot.get("total_trading_value_krw")
    if total_trading_value is not None:
        facts.append(
            {
                "fact_id": "fact_001",
                "text": f"KOSPI와 KOSDAQ 합산 거래대금은 {_krw_to_trillion_text(total_trading_value)}이다.",
                "source": fixture_source,
                "source_tier": market_source_tier,
                "verification_status": "confirmed",
                "numeric_values": [total_trading_value],
                "data_refs": ["raw_data.market_snapshot.total_trading_value_krw"],
            }
        )

    facts.extend(
        build_primary_liquidity_facts(
            liquidity_snapshot,
            source_health,
            fixture_source,
        )
    )
    facts.extend(
        build_detailed_liquidity_facts(
            liquidity_snapshot,
            source_health,
            fixture_source,
        )
    )
    return facts


def _events_by_status(
    events: Any,
    status: str,
    fixture_source: str,
) -> list[dict[str, Any]]:
    if not isinstance(events, list):
        raise EvidencePackError("raw_data.events must be an array")

    selected: list[dict[str, Any]] = []
    for event in events:
        if not isinstance(event, dict):
            continue
        if event.get("verification_status") != status:
            continue
        selected.append(
            {
                "event_id": str(event.get("event_id", "")),
                "headline": str(event.get("headline", "")),
                "source": fixture_source,
                "source_tier": str(event.get("source_tier", "unrated")),
                "verification_status": status,
                "published_at": str(event.get("published_at", "")),
            }
        )
    return selected


def _object(parent: dict[str, Any], key: str) -> dict[str, Any]:
    value = parent.get(key, {})
    if not isinstance(value, dict):
        raise EvidencePackError(f"{key} must be an object")
    return value


def _items_by_id(items: Any) -> dict[str, Any]:
    if not isinstance(items, list):
        return {}
    result: dict[str, Any] = {}
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            result[str(index)] = item
            continue
        item_id = (
            item.get("fact_id")
            or item.get("event_id")
            or item.get("item_id")
            or str(index)
        )
        result[str(item_id)] = item
    return result


def _source_tier(source_health: Any, key: str) -> str:
    allowed = {"S", "A", "B", "C", "unrated"}
    if not isinstance(source_health, dict):
        return "unrated"

    value = source_health.get(key)
    if isinstance(value, dict):
        tier = value.get("source_tier")
    else:
        tier = source_health.get(f"{key}_source_tier")

    if isinstance(tier, str) and tier in allowed:
        return tier
    return "unrated"


def _fixture_source(path: Any) -> str:
    parts = list(path.parts)
    if "fixtures" in parts:
        index = parts.index("fixtures")
        return "/".join(parts[index:])
    return path.as_posix()


def _krw_to_trillion_text(value: Any) -> str:
    number = _number(value)
    trillion = number / 1_000_000_000_000
    text = f"{trillion:.1f}".rstrip("0").rstrip(".")
    return f"{text}조원"


def _number(value: Any) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise EvidencePackError(f"Expected numeric KRW value, got {value!r}")
    return float(value)
