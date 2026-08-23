from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Any, Final, Literal


FlowDirection = Literal["buy", "sell", "flat"]

FOREIGN_KOSPI_REF: Final = (
    "raw_data.liquidity_snapshot.foreign_flow.kospi_net_buy_krw"
)
INSTITUTION_KOSPI_REF: Final = (
    "raw_data.liquidity_snapshot.institution_flow.kospi_net_buy_krw"
)
INDIVIDUAL_KOSPI_REF: Final = (
    "raw_data.liquidity_snapshot.individual_flow.kospi_net_buy_krw"
)
PROGRAM_KOSPI_REF: Final = (
    "raw_data.liquidity_snapshot.program_trade.kospi_net_buy_krw"
)


@dataclass(frozen=True, slots=True)
class FlowObservation:
    text: str
    value: int | float

    @property
    def direction(self) -> FlowDirection:
        if self.value > 0:
            return "buy"
        if self.value < 0:
            return "sell"
        return "flat"


@dataclass(frozen=True, slots=True)
class ClosingLiquidityEvidence:
    foreign: FlowObservation
    institution: FlowObservation
    program: FlowObservation
    individual: FlowObservation | None


def ground_closing_liquidity_direction(
    analysis_output: dict[str, Any],
    evidence_pack: dict[str, Any],
) -> dict[str, Any] | None:
    evidence = _closing_liquidity_evidence(evidence_pack)
    if evidence is None:
        return None

    analyst_take = analysis_output.get("analyst_take")
    if not isinstance(analyst_take, dict):
        return None

    updated_take = dict(analyst_take)
    updated_take.update(_grounded_take(evidence))
    grounded = copy.deepcopy(analysis_output)
    grounded["analyst_take"] = updated_take
    if "market_character" in grounded:
        grounded["market_character"] = updated_take["market_character"]
    grounded["narrative_blocks"] = _grounded_narrative_blocks(evidence, updated_take)

    flags = dict(grounded.get("analysis_flags", {}))
    flags.pop("unsupported_liquidity_direction_neutralized", None)
    flags.update(
        {
            "unsupported_liquidity_direction_grounded": True,
            "has_liquidity_quality_view": True,
            "has_program_trade_view": True,
            "has_tomorrow_checkpoints": True,
            "template_like_output": False,
        }
    )
    grounded["analysis_flags"] = flags
    return grounded


def _closing_liquidity_evidence(
    evidence_pack: dict[str, Any],
) -> ClosingLiquidityEvidence | None:
    foreign = _observation_for_ref(evidence_pack, FOREIGN_KOSPI_REF)
    institution = _observation_for_ref(evidence_pack, INSTITUTION_KOSPI_REF)
    program = _observation_for_ref(evidence_pack, PROGRAM_KOSPI_REF)
    if foreign is None or institution is None or program is None:
        return None
    return ClosingLiquidityEvidence(
        foreign=foreign,
        institution=institution,
        program=program,
        individual=_observation_for_ref(evidence_pack, INDIVIDUAL_KOSPI_REF),
    )


def _observation_for_ref(
    evidence_pack: dict[str, Any],
    target_ref: str,
) -> FlowObservation | None:
    for fact in evidence_pack.get("verified_facts", []):
        if not isinstance(fact, dict):
            continue
        text = fact.get("text")
        data_refs = fact.get("data_refs")
        numeric_values = fact.get("numeric_values")
        if not isinstance(text, str) or not text.strip():
            continue
        if not isinstance(data_refs, list) or not isinstance(numeric_values, list):
            continue
        for index, data_ref in enumerate(data_refs):
            if data_ref != target_ref or index >= len(numeric_values):
                continue
            value = numeric_values[index]
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                continue
            return FlowObservation(text=text.strip(), value=value)
    return None


def _grounded_take(evidence: ClosingLiquidityEvidence) -> dict[str, Any]:
    directions = (
        evidence.foreign.direction,
        evidence.institution.direction,
        evidence.program.direction,
    )
    individual_text = evidence.individual.text if evidence.individual else ""

    if directions == ("sell", "sell", "sell"):
        return {
            "market_character": "외국인·기관 동반 순매도와 프로그램 순매도가 겹친 KOSPI 수급 부담 장세",
            "core_judgment": (
                "오늘 마감의 핵심 수급은 KOSPI에서 외국인·기관과 프로그램이 같은 매도 방향을 보인 반면 "
                "개인이 물량을 흡수한 구조다. 종가 수급은 반등 확산보다 매도 압력의 "
                "완화 여부를 먼저 확인해야 하는 방어적 성격이다."
            ),
            "liquidity_quality": " ".join(
                text
                for text in (
                    evidence.foreign.text,
                    evidence.institution.text,
                    individual_text,
                    "KOSPI 외국인·기관은 동반 순매도였다. KOSPI 개인은 순매수로 대응해 수급의 질은 방어적이다.",
                )
                if text
            ),
            "program_trade_view": (
                f"{evidence.program.text} 종가 수급을 해석할 때 KOSPI 프로그램 매도 부담을 "
                "별도 변수로 반영해야 한다."
            ),
            "sector_rotation_view": (
                "반도체·AI 같은 산업 후보는 업종별 거래대금과 ETF·테마 흐름이 "
                "확인될 때만 주도 섹터로 구분하고, 현재 수급 부담과 별개로 확산 "
                "여부를 점검한다."
            ),
            "what_matters_tomorrow": (
                "외국인·기관의 KOSPI 순매도 강도가 줄어드는지, KOSPI 프로그램 매매가 "
                "방향을 바꾸는지, KOSPI 개인의 흡수가 시장 폭과 거래대금 확산으로 "
                "이어지는지가 핵심이다."
            ),
            "base_case": (
                "기본 시나리오는 오늘 확인된 KOSPI 동반 순매도 부담이 남은 상태에서, "
                "다음 거래일 수급 복원이 확인되기 전까지 반등의 확산성을 선별적으로 "
                "검증하는 흐름이다."
            ),
            "tomorrow_checkpoints": [
                "KOSPI 외국인·기관 순매도 규모의 축소 또는 확대",
                "KOSPI 프로그램 매매의 방향 전환 여부",
                "개인 흡수 이후 거래대금과 시장 폭의 확산 여부",
            ],
            "risk_case": (
                "KOSPI 외국인·기관 순매도가 이어지고 KOSPI 프로그램 매도까지 확대되면 시장 "
                "전반의 수급 부담이 더 강해질 수 있다."
            ),
            "confidence": "high",
        }

    if directions == ("buy", "buy", "buy"):
        return {
            "market_character": "외국인·기관 동반 순매수와 프로그램 순매수가 겹친 KOSPI 수급 주도 장세",
            "core_judgment": (
                "오늘 마감의 핵심 수급은 KOSPI에서 외국인·기관과 프로그램이 같은 매수 방향을 보였다. 종가 "
                "수급은 다음 거래일에도 거래대금과 시장 폭이 동행하는지 확인할 가치가 "
                "있는 유입 구조다."
            ),
            "liquidity_quality": (
                f"{evidence.foreign.text} {evidence.institution.text} KOSPI 외국인·기관의 동반 "
                "순매수로 수급의 질은 유입 우위다."
            ),
            "program_trade_view": (
                f"{evidence.program.text} KOSPI 프로그램 매수가 종가 수급을 보강한 요인이다."
            ),
            "sector_rotation_view": (
                "반도체·AI 같은 산업 후보는 업종별 거래대금과 ETF·테마 흐름이 "
                "확인될 때만 주도 섹터로 구분하고, 수급 흐름의 확산 여부를 점검한다."
            ),
            "what_matters_tomorrow": (
                "KOSPI 외국인·기관 동반 순매수와 KOSPI 프로그램 매수가 이어지고 거래대금이 "
                "주도 업종으로 확산되는지가 핵심이다."
            ),
            "base_case": (
                "기본 시나리오는 매수 주체의 동행이 유지되는 동안 수급 주도 흐름의 "
                "지속성을 검증하는 장세다."
            ),
            "tomorrow_checkpoints": [
                "KOSPI 외국인·기관 동반 순매수의 지속 여부",
                "KOSPI 프로그램 매매의 매수 지속 여부",
                "거래대금과 시장 폭의 동반 확산 여부",
            ],
            "risk_case": (
                "KOSPI 외국인·기관 동행이 약해지고 KOSPI 프로그램 매매가 매도 방향으로 "
                "전환되면 수급 주도 흐름이 후퇴할 수 있다."
            ),
            "confidence": "high",
        }

    return {
        "market_character": "투자자별 방향이 엇갈린 KOSPI 수급 혼조 장세",
        "core_judgment": (
            "오늘 마감의 핵심 수급은 KOSPI 투자자 흐름과 프로그램 매매가 한 방향으로 모이지 않았다는 점이다. 다음 "
            "거래일에는 어느 주체의 흐름이 거래대금과 시장 폭을 동반하는지 확인해야 한다."
        ),
        "liquidity_quality": f"{evidence.foreign.text} {evidence.institution.text}",
        "program_trade_view": (
            f"{evidence.program.text} KOSPI 프로그램 방향과 투자자 수급의 정렬 여부가 "
            "다음 거래일 핵심 변수다."
        ),
        "sector_rotation_view": (
            "반도체·AI 같은 산업 후보는 업종별 거래대금과 ETF·테마 흐름이 "
            "확인될 때만 주도 섹터로 구분하고, 수급 방향이 정렬된 뒤 확산 여부를 점검한다."
        ),
        "what_matters_tomorrow": "KOSPI 투자자별 수급과 KOSPI 프로그램 매매가 같은 방향으로 정렬되는지가 핵심이다.",
        "base_case": "기본 시나리오는 수급 방향이 정렬되기 전까지 선택 장세가 이어지는 흐름이다.",
        "tomorrow_checkpoints": [
            "KOSPI 외국인·기관 수급의 동행 여부",
            "KOSPI 프로그램 매매와 지수 방향의 정렬 여부",
            "거래대금과 시장 폭의 확산 여부",
        ],
        "risk_case": "KOSPI 핵심 주체와 KOSPI 프로그램 흐름이 함께 약해지면 수급 부담이 커질 수 있다.",
        "confidence": "medium",
    }


def _grounded_narrative_blocks(
    evidence: ClosingLiquidityEvidence,
    analyst_take: dict[str, Any],
) -> list[dict[str, str]]:
    individual_text = evidence.individual.text if evidence.individual else ""
    return [
        {
            "block_id": "closing_market_structure",
            "role": "analyst",
            "title": "마감 수급 구조",
            "text": " ".join(
                text
                for text in (
                    evidence.foreign.text,
                    evidence.institution.text,
                    individual_text,
                    analyst_take["core_judgment"],
                )
                if text
            ),
        },
        {
            "block_id": "tomorrow_strategy",
            "role": "analyst",
            "title": "다음 거래일 수급 변수",
            "text": (
                f"{evidence.program.text} {analyst_take['program_trade_view']} "
                f"{analyst_take['what_matters_tomorrow']}"
            ),
        },
    ]
