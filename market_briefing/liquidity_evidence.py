from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from .json_types import JsonObject, JsonValue


@dataclass(frozen=True, slots=True)
class FlowAxis:
    path: str
    label: str


@dataclass(frozen=True, slots=True)
class EvidenceContext:
    source_health: JsonValue
    fixture_source: str


DETAILED_FLOW_AXES: Final = (
    FlowAxis("individual_flow", "개인"),
    FlowAxis("financial_investment_flow", "금융투자"),
    FlowAxis("fund_flow", "기금"),
)
SECONDARY_MARKET_AXES: Final = (
    FlowAxis("institution_flow", "기관"),
    FlowAxis("program_trade", "프로그램 매매"),
)
ALLOWED_SOURCE_TIERS: Final = {"S", "A", "B", "C", "unrated"}


def build_detailed_liquidity_facts(
    liquidity_snapshot: JsonObject,
    source_health: JsonValue,
    fixture_source: str,
) -> list[JsonObject]:
    """Build facts only from attributed, confirmed detailed liquidity values."""

    context = EvidenceContext(
        source_health=source_health,
        fixture_source=fixture_source,
    )
    facts: list[JsonObject] = []
    for axis in DETAILED_FLOW_AXES:
        flow = liquidity_snapshot.get(axis.path)
        if not isinstance(flow, dict) or not is_confirmed_attributed(flow):
            continue
        fact = _market_flow_fact(
            axis=axis,
            flow=flow,
            context=context,
        )
        if fact is not None:
            facts.append(fact)

    for axis in SECONDARY_MARKET_AXES:
        flow = liquidity_snapshot.get(axis.path)
        if not isinstance(flow, dict) or not is_confirmed_attributed(flow):
            continue
        if flow.get("source_id") != "kis_market_liquidity":
            continue
        fact = _secondary_market_fact(axis=axis, flow=flow, context=context)
        if fact is not None:
            facts.append(fact)

    etf_flows = liquidity_snapshot.get("etf_theme_flows")
    if not isinstance(etf_flows, list):
        return facts
    for index, item in enumerate(etf_flows):
        if not isinstance(item, dict) or not is_confirmed_attributed(item):
            continue
        value = _numeric(item.get("net_flow_krw"))
        theme = str(item.get("theme", "")).strip()
        if value is None or not theme:
            continue
        source_id = str(item["source_id"])
        facts.append(
            {
                "fact_id": f"fact_etf_theme_flow_{index + 1:03d}",
                "text": f"{theme} 흐름은 {_net_flow_text(value)}다.",
                "source": context.fixture_source,
                "source_tier": _source_tier(context.source_health, source_id),
                "verification_status": "confirmed",
                "numeric_values": [value],
                "data_refs": [
                    f"raw_data.liquidity_snapshot.etf_theme_flows.{index}.net_flow_krw"
                ],
            }
        )
    return facts


def _secondary_market_fact(
    *,
    axis: FlowAxis,
    flow: JsonObject,
    context: EvidenceContext,
) -> JsonObject | None:
    value = _numeric(flow.get("kosdaq_net_buy_krw"))
    if value is None:
        return None
    source_id = str(flow["source_id"])
    return {
        "fact_id": f"fact_{axis.path}_kosdaq",
        "text": f"{axis.label}는 KOSDAQ에서 {_net_flow_text(value)}다.",
        "source": context.fixture_source,
        "source_tier": _source_tier(context.source_health, source_id),
        "verification_status": "confirmed",
        "numeric_values": [value],
        "data_refs": [
            f"raw_data.liquidity_snapshot.{axis.path}.kosdaq_net_buy_krw"
        ],
    }


def _market_flow_fact(
    *,
    axis: FlowAxis,
    flow: JsonObject,
    context: EvidenceContext,
) -> JsonObject | None:
    values: list[int | float] = []
    refs: list[str] = []
    descriptions: list[str] = []
    for market_key, market_label in (("kospi", "KOSPI"), ("kosdaq", "KOSDAQ")):
        value = _numeric(flow.get(f"{market_key}_net_buy_krw"))
        if value is None:
            continue
        values.append(value)
        refs.append(
            f"raw_data.liquidity_snapshot.{axis.path}.{market_key}_net_buy_krw"
        )
        descriptions.append(f"{market_label}에서 {_net_flow_text(value)}")
    if not values:
        return None
    source_id = str(flow["source_id"])
    return {
        "fact_id": f"fact_{axis.path}",
        "text": f"{axis.label}은 " + ", ".join(descriptions) + "다.",
        "source": context.fixture_source,
        "source_tier": _source_tier(context.source_health, source_id),
        "verification_status": "confirmed",
        "numeric_values": values,
        "data_refs": refs,
    }


def is_confirmed_attributed(value: JsonValue) -> bool:
    return (
        isinstance(value, dict)
        and value.get("verification_status") == "confirmed"
        and bool(str(value.get("source_id", "")).strip())
    )


def _source_tier(source_health: JsonValue, source_id: str) -> str:
    if not isinstance(source_health, dict):
        return "unrated"
    health = source_health.get(source_id)
    if not isinstance(health, dict):
        return "unrated"
    tier = health.get("source_tier")
    return str(tier) if tier in ALLOWED_SOURCE_TIERS else "unrated"


def _numeric(value: JsonValue) -> int | float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value


def _net_flow_text(value: int | float) -> str:
    amount = f"{int(round(abs(value) / 100_000_000))}억원"
    if value > 0:
        return f"{amount} 순매수"
    if value < 0:
        return f"{amount} 순매도"
    return f"{amount} 중립"
