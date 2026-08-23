from __future__ import annotations

import copy
import json
from pathlib import Path
import unittest

from market_briefing.evidence_pack import generate_evidence_pack
from market_briefing.fixture import load_fixture
from market_briefing.liquidity_source_lock import (
    has_unsupported_liquidity_direction,
)
from market_briefing.llm.base import LlmResponse
from market_briefing.llm.router import LlmRouteSelection
from market_briefing.quality_gate import _all_delivery_text
from market_briefing.regular_repair import generate_regular_analysis_repair
from market_briefing.structured_briefing import build_structured_briefing


class Phase15BBClosingRepairGroundingTests(unittest.TestCase):
    def test_closing_repair_grounds_new_marketless_flow_claim(self) -> None:
        root = Path(__file__).resolve().parents[1]
        fixture = load_fixture(root / "fixtures" / "closing_sample_input.json")
        evidence_pack = generate_evidence_pack(fixture)
        repaired = copy.deepcopy(fixture.data["expected_analysis_output"])
        repaired["analyst_take"]["sector_rotation_view"] = (
            "외국인 순매수와 기관 순매수가 업종별 확산을 이끌었다."
        )
        router = _RepairRouter(repaired)

        result = generate_regular_analysis_repair(
            briefing_type="closing_briefing",
            analysis_output=fixture.data["expected_analysis_output"],
            structured_briefing={},
            evidence_pack=evidence_pack,
            quality_review={
                "delivery_decision": "send",
                "block_issues": [],
            },
            analyst_review={
                "professional_quality_score": 82,
                "issue_codes": ["TEMPLATE_LIKE_PHRASING"],
                "rewrite_instructions": [],
            },
            llm_router=router,
        )
        structured = build_structured_briefing(fixture, evidence_pack, result)

        self.assertTrue(
            result["analysis_flags"][
                "unsupported_liquidity_direction_grounded"
            ]
        )
        self.assertFalse(
            has_unsupported_liquidity_direction(
                _all_delivery_text(structured),
                evidence_pack,
            )
        )


class _RepairRouter:
    def __init__(self, response: dict) -> None:
        self.response = response

    def select(self, briefing_type: str, step: str) -> LlmRouteSelection:
        return LlmRouteSelection(
            step=step,
            provider="gemini",
            model_id="gemini-3.5-flash",
            credential_env="GEMINI_API_KEY",
            credential_status="present",
        )

    def generate(
        self,
        briefing_type: str,
        prompt: str,
        *,
        step: str,
        artifact_stage: str,
        system_prompt: str,
        response_json_schema: dict | None,
        max_tokens: int,
    ) -> LlmResponse:
        return LlmResponse(
            provider="gemini",
            model_id="gemini-3.5-flash",
            text=json.dumps(self.response, ensure_ascii=False),
            raw={},
        )


if __name__ == "__main__":
    unittest.main()
