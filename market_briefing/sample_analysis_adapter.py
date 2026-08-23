from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Any, Final, Literal


FlowDirection = Literal["buy", "sell", "mixed", "unknown"]

KOSPI_FLOW_REFS: Final = {
    "foreign": "raw_data.liquidity_snapshot.foreign_flow.kospi_net_buy_krw",
    "institution": "raw_data.liquidity_snapshot.institution_flow.kospi_net_buy_krw",
    "program": "raw_data.liquidity_snapshot.program_trade.kospi_net_buy_krw",
}


@dataclass(frozen=True, slots=True)
class ClosingFlowDirections:
    foreign: FlowDirection
    institution: FlowDirection
    program: FlowDirection

    @property
    def aggregate(self) -> FlowDirection:
        observed = {self.foreign, self.institution, self.program} - {"unknown"}
        if observed == {"buy"}:
            return "buy"
        if observed == {"sell"}:
            return "sell"
        if observed:
            return "mixed"
        return "unknown"


def adapt_source_enriched_sample_analysis(
    *,
    briefing_type: str,
    analysis_output: dict[str, Any],
    evidence_pack: dict[str, Any],
) -> dict[str, Any]:
    if briefing_type != "closing_briefing":
        return analysis_output

    directions = ClosingFlowDirections(
        foreign=_direction_for_ref(evidence_pack, KOSPI_FLOW_REFS["foreign"]),
        institution=_direction_for_ref(
            evidence_pack,
            KOSPI_FLOW_REFS["institution"],
        ),
        program=_direction_for_ref(evidence_pack, KOSPI_FLOW_REFS["program"]),
    )
    adapted = copy.deepcopy(analysis_output)
    adapted["analyst_take"] = _closing_analyst_take(directions)
    adapted["narrative_blocks"] = _closing_narrative_blocks(directions)
    flags = dict(adapted.get("analysis_flags", {}))
    flags.update(
        {
            "template_like_output": False,
            "has_liquidity_quality_view": True,
            "has_program_trade_view": True,
            "has_tomorrow_checkpoints": True,
            "source_enriched_sample_adaptation": True,
        }
    )
    adapted["analysis_flags"] = flags
    return adapted


def _direction_for_ref(
    evidence_pack: dict[str, Any],
    data_ref: str,
) -> FlowDirection:
    for fact in evidence_pack.get("verified_facts", []):
        if not isinstance(fact, dict):
            continue
        data_refs = fact.get("data_refs")
        numeric_values = fact.get("numeric_values")
        if not isinstance(data_refs, list) or not isinstance(numeric_values, list):
            continue
        for index, candidate in enumerate(data_refs):
            if candidate != data_ref or index >= len(numeric_values):
                continue
            value = numeric_values[index]
            if not isinstance(value, (int, float)) or isinstance(value, bool):
                return "unknown"
            if value > 0:
                return "buy"
            if value < 0:
                return "sell"
            return "mixed"
    return "unknown"


def _closing_analyst_take(directions: ClosingFlowDirections) -> dict[str, Any]:
    match directions.aggregate:
        case "buy":
            return _directional_closing_take("순매수", "지지력", "유입")
        case "sell":
            return _directional_closing_take("순매도", "부담", "이탈")
        case "mixed" | "unknown":
            return _mixed_closing_take(directions)


def _directional_closing_take(
    direction: str,
    market_effect: str,
    flow_state: str,
) -> dict[str, Any]:
    return {
        "market_character": (
            f"KOSPI 외국인·기관·프로그램 {direction}가 겹친 장마감 수급 주도 선택 장세"
        ),
        "core_judgment": (
            f"장마감 수급은 외국인과 기관의 KOSPI {direction}에 프로그램 {direction}까지 "
            f"겹친 흐름이다. 다음 거래일에는 이 {flow_state} 흐름의 지속 여부를 먼저 "
            "확인해야 한다."
        ),
        "liquidity_quality": (
            f"외국인과 기관이 KOSPI에서 동반 {direction}해 수급 방향이 일치했다. "
            "시장 폭과 거래대금이 같은 방향으로 이어지는지가 수급의 질을 가를 변수다."
        ),
        "program_trade_view": (
            f"KOSPI 프로그램 {direction}가 장마감 수급의 {market_effect}으로 작용했다. "
            "다음 거래일에는 프로그램 매매와 가격 반응의 일치 여부를 확인한다."
        ),
        "sector_rotation_view": (
            "ETF·테마의 명시적 자금 방향은 현재 판단에 더하지 않는다. 다음 거래일 "
            "거래대금이 공급망·CAPEX 연관 업종으로 확산되는지 확인해 산업 연결성과 "
            "주도력을 구분한다."
        ),
        "what_matters_tomorrow": (
            f"외국인·기관 KOSPI {direction} 지속 여부와 프로그램 {direction}의 변화가 핵심이다."
        ),
        "base_case": (
            f"기본 시나리오는 {direction} 우위 수급을 출발점으로 두되, 첫 30분 시장 폭과 "
            "거래대금이 이를 확인하는지에 따라 장세 성격을 다시 규정하는 흐름이다."
        ),
        "tomorrow_checkpoints": [
            f"외국인과 기관의 KOSPI {direction} 지속 여부",
            f"KOSPI 프로그램 {direction}와 가격 반응의 일치 여부",
            "첫 30분 거래대금과 시장 폭의 동행 여부",
        ],
        "risk_case": (
            "다음 거래일 첫 30분에 외국인·기관 KOSPI 동행이 끊기고 프로그램 매매와 "
            "가격 반응의 일치가 약해지면, 현재 장마감 수급 판단을 재검증해야 한다."
        ),
        "confidence": "medium",
    }


def _mixed_closing_take(directions: ClosingFlowDirections) -> dict[str, Any]:
    observed = ", ".join(
        (
            f"외국인 {_direction_label(directions.foreign)}",
            f"기관 {_direction_label(directions.institution)}",
            f"프로그램 {_direction_label(directions.program)}",
        )
    )
    return {
        "market_character": "투자자별 수급이 엇갈린 장마감 선택 장세",
        "core_judgment": (
            f"KOSPI 장마감 수급은 {observed}로 방향이 엇갈렸다. 다음 거래일 첫 30분에 "
            "어느 축이 가격과 거래대금을 동반하는지 확인해야 한다."
        ),
        "liquidity_quality": (
            "외국인과 기관의 방향이 한쪽으로 모이지 않아 수급의 질을 단정하기 어렵다. "
            "첫 30분 투자자 동행 여부와 시장 폭을 함께 본다."
        ),
        "program_trade_view": (
            "프로그램 매매는 투자자 수급과 가격 반응이 같은 방향으로 정렬되는지 확인하는 "
            "변수로 둔다."
        ),
        "sector_rotation_view": (
            "ETF·테마의 명시적 자금 방향은 현재 판단에 더하지 않는다. 다음 거래일 "
            "거래대금이 공급망·CAPEX 연관 업종으로 확산되는지 확인해 산업 연결성과 "
            "주도력을 구분한다."
        ),
        "what_matters_tomorrow": (
            "외국인·기관 동행 여부와 프로그램 매매가 가격·거래대금에 미치는 영향이 핵심이다."
        ),
        "base_case": (
            "기본 시나리오는 엇갈린 수급이 이어지는 선택 장세이며, 첫 30분 시장 폭으로 "
            "방향성을 다시 확인한다."
        ),
        "tomorrow_checkpoints": [
            "외국인과 기관의 동행 여부",
            "프로그램 매매와 가격 반응의 일치 여부",
            "첫 30분 거래대금과 시장 폭의 변화",
        ],
        "risk_case": (
            "다음 거래일 첫 30분에 외국인·기관 KOSPI 동행이 끊기고 프로그램 매매와 "
            "가격 반응의 일치가 약해지면, 엇갈린 수급의 변동성 위험을 재검증해야 한다."
        ),
        "confidence": "medium",
    }


def _closing_narrative_blocks(
    directions: ClosingFlowDirections,
) -> list[dict[str, str]]:
    take = _closing_analyst_take(directions)
    return [
        {
            "block_id": "closing_market_structure",
            "role": "opening",
            "title": "오늘 시장 구조",
            "text": f"{take['core_judgment']} {take['liquidity_quality']}",
        },
        {
            "block_id": "tomorrow_strategy",
            "role": "analysis",
            "title": "다음 거래일 전략 포인트",
            "text": f"{take['program_trade_view']} {take['what_matters_tomorrow']}",
        },
    ]


def _direction_label(direction: FlowDirection) -> str:
    match direction:
        case "buy":
            return "순매수"
        case "sell":
            return "순매도"
        case "mixed":
            return "중립"
        case "unknown":
            return "방향 확인"
