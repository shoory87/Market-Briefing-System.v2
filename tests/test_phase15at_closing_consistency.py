from __future__ import annotations

import json
from typing import Any
import unittest

from market_briefing.analysis import _normalize_live_analysis


class Phase15ATClosingConsistencyTests(unittest.TestCase):
    def test_closing_normalizer_preserves_program_buy_direction(self) -> None:
        payload = _closing_payload()

        normalized = _normalize_live_analysis(payload, "closing_briefing")

        market_character = normalized["analyst_take"]["market_character"]
        self.assertIn("매수", market_character)
        self.assertNotIn("매도 중심", market_character)

    def test_closing_normalizer_aligns_neutral_program_market_character(self) -> None:
        payload = _closing_payload()
        payload["analyst_take"]["market_character"] = (
            "프로그램 매수와 외국인·기관 수급 유입이 반도체 주도 흐름을 강화한 마감 장세"
        )
        payload["analyst_take"]["core_judgment"] = (
            "외국인과 기관의 동시 매수는 개별 종목에 집중된 제한적 확산 구조였다."
        )
        payload["analyst_take"]["liquidity_quality"] = (
            "외국인과 기관의 동시 매수는 개별 종목에 집중됐고 전체 유동성 확장은 제한적이었다."
        )
        payload["analyst_take"]["program_trade_view"] = (
            "KRX 공식 source 기준 프로그램 매매는 중립적이며 장 후반 방향 전환은 없었다."
        )

        normalized = _normalize_live_analysis(payload, "closing_briefing")

        market_character = normalized["analyst_take"]["market_character"]
        self.assertIn("프로그램 매매", market_character)
        self.assertNotIn("프로그램 매수", market_character)
        self.assertNotIn("프로그램 매도", market_character)

    def test_closing_normalizer_does_not_infer_program_direction_from_investor_flow(
        self,
    ) -> None:
        payload = _closing_payload()
        payload["analyst_take"]["market_character"] = (
            "프로그램 매수와 외국인·기관 수급 유입이 반도체 주도 흐름을 강화한 마감 장세"
        )
        payload["analyst_take"]["program_trade_view"] = (
            "프로그램 매매는 시장 폭과 지속성을 확인하는 변수다."
        )

        normalized = _normalize_live_analysis(payload, "closing_briefing")

        market_character = normalized["analyst_take"]["market_character"]
        self.assertIn("프로그램 매매", market_character)
        self.assertNotIn("프로그램 매수", market_character)
        self.assertNotIn("프로그램 매도", market_character)

    def test_closing_normalizer_keeps_bullish_risk_as_downside_condition(self) -> None:
        payload = _closing_payload()
        payload["analyst_take"]["risk_case"] = (
            "개별 이벤트 중심 변동성이 커지면 시장 흐름이 달라질 수 있다."
        )

        normalized = _normalize_live_analysis(payload, "closing_briefing")

        risk_case = normalized["analyst_take"]["risk_case"]
        self.assertIn("매수세가 약해지고", risk_case)
        self.assertIn("매도 우위로 전환되면", risk_case)
        self.assertNotIn("매도세가 약해지고", risk_case)

    def test_closing_normalizer_removes_record_meta_phrasing_everywhere(self) -> None:
        payload = _closing_payload()
        payload["analyst_take"]["market_character"] = (
            "공식 수급 및 프로그램 매매 기록에 근거한 상승 마감"
        )
        payload["analyst_take"]["program_trade_view"] = (
            "KRX 공식 기록에 따르면 프로그램 매수세가 반도체로 유입됐다."
        )
        payload["narrative_blocks"][0]["text"] = (
            "공식 수급 및 프로그램 매매 기록에 근거해 외국인 매수세가 이어졌다."
        )

        normalized = _normalize_live_analysis(payload, "closing_briefing")

        combined = json.dumps(normalized, ensure_ascii=False)
        self.assertNotIn("공식 수급 및 프로그램 매매 기록", combined)
        self.assertNotIn("KRX 공식 기록에 따르면", combined)


def _closing_payload() -> dict[str, Any]:
    return {
        "briefing_type": "closing_briefing",
        "analyst_take": {
            "market_character": "상승 마감",
            "core_judgment": (
                "외국인과 기관의 매수세가 이어지며 반도체 중심으로 자금이 집중됐다."
            ),
            "liquidity_quality": (
                "거래대금이 확대되고 외국인과 기관 수급이 함께 유입됐다."
            ),
            "program_trade_view": (
                "프로그램 매수세가 반도체 주도 업종으로 강하게 유입됐다."
            ),
            "sector_rotation_view": "반도체와 AI/HBM이 섹터 흐름을 주도했다.",
            "what_matters_tomorrow": "외국인과 기관의 매수 흐름 지속 여부를 본다.",
            "base_case": "수급과 거래대금이 유지되면 주도 흐름이 이어질 수 있다.",
            "tomorrow_checkpoints": [
                "외국인과 기관의 수급 지속 여부",
                "프로그램 매수와 거래대금의 동행 여부",
            ],
            "risk_case": "프로그램 매수가 둔화하고 거래대금이 줄면 흐름이 약해질 수 있다.",
            "confidence": "medium",
        },
        "analysis_flags": {
            "template_like_output": False,
            "has_liquidity_quality_view": True,
            "has_program_trade_view": True,
        },
        "narrative_blocks": [
            {
                "block_id": "closing_market_structure",
                "role": "analyst",
                "title": "마감 구조",
                "text": "외국인과 기관의 매수 흐름이 반도체에 집중됐다.",
            },
            {
                "block_id": "tomorrow_strategy",
                "role": "analyst",
                "title": "다음 거래일",
                "text": "프로그램 매수와 거래대금의 지속성을 확인한다.",
            },
        ],
    }


if __name__ == "__main__":
    unittest.main()
