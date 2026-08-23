from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, TypeAlias
import unittest

import market_briefing.editorial_repair as editorial_repair
from market_briefing.evidence_pack import generate_evidence_pack
from market_briefing.fixture import load_fixture
from market_briefing.llm.base import LlmResponse
from market_briefing.llm.router import LlmRouteSelection
from market_briefing.regular_repair import generate_regular_analysis_repair


JsonMap: TypeAlias = dict[str, Any]


class Phase15BBEditorialRepairTests(unittest.TestCase):
    def setUp(self) -> None:
        root = Path(__file__).resolve().parents[1]
        self.fixture = load_fixture(root / "fixtures" / "closing_sample_input.json")
        self.evidence_pack = generate_evidence_pack(self.fixture)
        self.analysis = copy.deepcopy(
            self.fixture.data["expected_analysis_output"]
        )

    def test_repair_removes_exact_duplicate_sentence_from_noop_response(self) -> None:
        sentence = self.analysis["narrative_blocks"][1]["text"]
        self.analysis["narrative_blocks"][1]["text"] = f"{sentence} {sentence}"
        router = _RepairRouter(review_response=self.analysis)

        result = self._repair(self.analysis, router)

        self.assertEqual(
            result["narrative_blocks"][1]["text"].count(sentence),
            1,
        )
        self.assertEqual(router.generate_steps, ["review"])

    def test_repair_tries_next_unique_route_when_response_is_content_noop(self) -> None:
        primary_response = copy.deepcopy(self.analysis)
        primary_response["analyst_take"]["risk_case"] = (
            primary_response["analyst_take"]["risk_case"]
            + " Next-session breadth remains the invalidation condition."
        )
        router = _RepairRouter(
            review_response=self.analysis,
            primary_response=primary_response,
        )

        result = self._repair(self.analysis, router)

        self.assertEqual(router.generate_steps, ["review", "primary"])
        self.assertEqual(
            result["analyst_take"]["risk_case"],
            primary_response["analyst_take"]["risk_case"],
        )

    def test_structured_cleanup_removes_duplicate_telegram_sentences(self) -> None:
        sentence = "Foreign flow was mixed across markets."
        structured = {"telegram": {"parts": [f"{sentence} {sentence}"]}}

        cleaned = editorial_repair.clean_structured_editorial_content(structured)

        self.assertEqual(cleaned["telegram"]["parts"][0].count(sentence), 1)

    def test_structured_cleanup_preserves_telegram_paragraphs(self) -> None:
        sentence = "Program flow stayed positive."
        part = f"Opening view.\n\n{sentence} {sentence}\n\nRisk remains conditional."
        structured = {"telegram": {"parts": [part]}}

        cleaned = editorial_repair.clean_structured_editorial_content(structured)

        self.assertEqual(cleaned["telegram"]["parts"][0].count("\n\n"), 2)

    def _repair(self, analysis: JsonMap, router: _RepairRouter) -> JsonMap:
        return generate_regular_analysis_repair(
            briefing_type="closing_briefing",
            analysis_output=analysis,
            structured_briefing={},
            evidence_pack=self.evidence_pack,
            quality_review={"delivery_decision": "send", "block_issues": []},
            analyst_review={
                "professional_quality_score": 82,
                "issue_codes": ["REPETITIVE_PHRASING"],
                "rewrite_instructions": [],
            },
            llm_router=router,
        )


class _RepairRouter:
    def __init__(
        self,
        *,
        review_response: JsonMap,
        primary_response: JsonMap | None = None,
    ) -> None:
        self.responses = {
            "review": review_response,
            "primary": primary_response or review_response,
        }
        self.generate_steps: list[str] = []

    def select(self, briefing_type: str, step: str) -> LlmRouteSelection:
        review_route = step in {"review", "fallback"}
        return LlmRouteSelection(
            step=step,
            provider="gemini" if review_route else "github_models_gpt",
            model_id="gemini-3.5-flash" if review_route else "openai/gpt-4.1",
            credential_env=(
                "GEMINI_API_KEY" if review_route else "GITHUB_MODELS_TOKEN"
            ),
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
        response_json_schema: JsonMap | None,
        max_tokens: int,
    ) -> LlmResponse:
        self.generate_steps.append(step)
        return LlmResponse(
            provider="test",
            model_id=step,
            text=json.dumps(self.responses[step], ensure_ascii=False),
            raw={},
        )


if __name__ == "__main__":
    unittest.main()
