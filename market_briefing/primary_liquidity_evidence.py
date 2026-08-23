from __future__ import annotations

from typing import Final

from .json_types import JsonObject, JsonValue
from .liquidity_evidence import is_confirmed_attributed


ALLOWED_SOURCE_TIERS: Final = {"S", "A", "B", "C", "unrated"}


def build_primary_liquidity_facts(
    liquidity_snapshot: JsonObject,
    source_health: JsonValue,
    fixture_source: str,
) -> list[JsonObject]:
    foreign_flow = _object(liquidity_snapshot.get("foreign_flow"))
    institution_flow = _object(liquidity_snapshot.get("institution_flow"))
    program_trade = _object(liquidity_snapshot.get("program_trade"))
    facts: list[JsonObject] = []

    kospi_foreign = _numeric(foreign_flow.get("kospi_net_buy_krw"))
    kosdaq_foreign = _numeric(foreign_flow.get("kosdaq_net_buy_krw"))
    if (
        is_confirmed_attributed(foreign_flow)
        and kospi_foreign is not None
        and kosdaq_foreign is not None
    ):
        facts.append(
            {
                "fact_id": "fact_002",
                "text": (
                    "외국인은 KOSPI에서 "
                    f"{_net_flow_text(kospi_foreign)}, KOSDAQ에서 "
                    f"{_net_flow_text(kosdaq_foreign)}다."
                ),
                "source": fixture_source,
                "source_tier": _source_tier_any(
                    source_health,
                    (str(foreign_flow.get("source_id", "")), "krx_investor_flow", "investor_flow"),
                ),
                "verification_status": "confirmed",
                "numeric_values": [kospi_foreign, kosdaq_foreign],
                "data_refs": [
                    "raw_data.liquidity_snapshot.foreign_flow.kospi_net_buy_krw",
                    "raw_data.liquidity_snapshot.foreign_flow.kosdaq_net_buy_krw",
                ],
            }
        )

    kospi_institution = _numeric(institution_flow.get("kospi_net_buy_krw"))
    if is_confirmed_attributed(institution_flow) and kospi_institution is not None:
        facts.append(
            {
                "fact_id": "fact_004",
                "text": f"기관은 KOSPI에서 {_net_flow_text(kospi_institution)}다.",
                "source": fixture_source,
                "source_tier": _source_tier_any(
                    source_health,
                    (
                        str(institution_flow.get("source_id", "")),
                        "krx_investor_flow",
                        "investor_flow",
                    ),
                ),
                "verification_status": "confirmed",
                "numeric_values": [kospi_institution],
                "data_refs": [
                    "raw_data.liquidity_snapshot.institution_flow.kospi_net_buy_krw"
                ],
            }
        )

    kospi_program = _numeric(program_trade.get("kospi_net_buy_krw"))
    if is_confirmed_attributed(program_trade) and kospi_program is not None:
        facts.append(
            {
                "fact_id": "fact_003",
                "text": f"KOSPI 프로그램 매매는 {_net_flow_text(kospi_program)} 방향이다.",
                "source": fixture_source,
                "source_tier": _source_tier_any(
                    source_health,
                    (str(program_trade.get("source_id", "")), "krx_program_trade", "program_trade"),
                ),
                "verification_status": "confirmed",
                "numeric_values": [kospi_program],
                "data_refs": [
                    "raw_data.liquidity_snapshot.program_trade.kospi_net_buy_krw"
                ],
            }
        )
    return facts


def _object(value: JsonValue) -> JsonObject:
    return value if isinstance(value, dict) else {}


def _numeric(value: JsonValue) -> int | float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value


def _source_tier_any(source_health: JsonValue, keys: tuple[str, ...]) -> str:
    for key in keys:
        tier = _source_tier(source_health, key)
        if tier != "unrated":
            return tier
    return "unrated"


def _source_tier(source_health: JsonValue, key: str) -> str:
    if not isinstance(source_health, dict):
        return "unrated"
    value = source_health.get(key)
    tier = (
        value.get("source_tier")
        if isinstance(value, dict)
        else source_health.get(f"{key}_source_tier")
    )
    return str(tier) if tier in ALLOWED_SOURCE_TIERS else "unrated"


def _net_flow_text(value: int | float) -> str:
    amount = f"{int(round(abs(value) / 100_000_000))}억원"
    if value > 0:
        return f"{amount} 순매수"
    if value < 0:
        return f"{amount} 순매도"
    return f"{amount} 중립"
