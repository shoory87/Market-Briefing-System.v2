from __future__ import annotations

import json
from typing import Any, TypeAlias
import unittest

from market_briefing.analyst_review import (
    build_analyst_review_prompt,
    generate_analyst_review,
)
from market_briefing.llm.base import LlmResponse
from market_briefing.llm.router import LlmRouteSelection


JsonMap: TypeAlias = dict[str, Any]


class Phase15BBEditorialReviewTests(unittest.TestCase):
    def test_review_prompt_keeps_complete_telegram_part_without_truncation_marker(self) -> None:
        part = "A" * 558

        prompt = build_analyst_review_prompt(
            structured_briefing=_structured_briefing(part=part),
            evidence_pack=_evidence_pack(),
            quality_review=_clean_quality_review(),
        )
        payload = json.loads(prompt)

        self.assertEqual(
            payload["structured_briefing"]["telegram"]["parts"],
            [part],
        )
        self.assertNotIn("[truncated]", prompt)

    def test_review_normalizes_smoke_issue_variants_when_artifacts_are_clean(self) -> None:
        review = generate_analyst_review(
            structured_briefing=_structured_briefing(
                part="Complete Telegram copy."
            ),
            evidence_pack=_evidence_pack(),
            quality_review=_clean_quality_review(),
            llm_mode="live",
            llm_router=_ReviewRouter(
                issue_codes=[
                    "REPETITIVE_PHRASING",
                    "TELEGRAM_TRUNCATED",
                    "TEMPLATE_LIKE_FLOW",
                ]
            ),
        )

        self.assertTrue(review["passed"])
        self.assertGreaterEqual(review["professional_quality_score"], 88)
        self.assertEqual(review["issue_codes"], [])
        self.assertEqual(review["rewrite_instructions"], [])

    def test_review_keeps_repetitive_issue_when_exact_duplicate_remains(self) -> None:
        structured = _structured_briefing(part="Complete Telegram copy.")
        structured["narrative_blocks"][0]["text"] = (
            "Program flow stayed positive. Program flow stayed positive."
        )

        review = generate_analyst_review(
            structured_briefing=structured,
            evidence_pack=_evidence_pack(),
            quality_review=_clean_quality_review(),
            llm_mode="live",
            llm_router=_ReviewRouter(issue_codes=["REPETITIVE_PHRASING"]),
        )

        self.assertFalse(review["passed"])
        self.assertEqual(review["issue_codes"], ["REPETITIVE_PHRASING"])

    def test_review_keeps_truncation_issue_when_marker_is_in_artifact(self) -> None:
        review = generate_analyst_review(
            structured_briefing=_structured_briefing(
                part="Incomplete [truncated]"
            ),
            evidence_pack=_evidence_pack(),
            quality_review=_clean_quality_review(),
            llm_mode="live",
            llm_router=_ReviewRouter(issue_codes=["TELEGRAM_TRUNCATED"]),
        )

        self.assertFalse(review["passed"])
        self.assertEqual(review["issue_codes"], ["TELEGRAM_TRUNCATED"])


class _ReviewRouter:
    def __init__(self, *, issue_codes: list[str]) -> None:
        self.issue_codes = issue_codes

    def select(self, briefing_type: str, step: str) -> LlmRouteSelection:
        return LlmRouteSelection(
            step=step,
            provider="gemini",
            model_id="gemini-3.5-flash",
            credential_env="GEMINI_API_KEY",
            credential_status="present",
        )

    def generate(self, briefing_type: str, prompt: str, **kwargs) -> LlmResponse:
        response = {
            "briefing_type": briefing_type,
            "reviewer_step": "final_review",
            "professional_quality_score": 85,
            "passed": False,
            "issue_codes": self.issue_codes,
            "dimension_scores": [],
            "rewrite_instructions": [
                {
                    "issue_code": code,
                    "fields": ["structured_briefing"],
                    "instruction": f"Resolve {code}.",
                    "facts_locked": True,
                }
                for code in self.issue_codes
            ],
            "facts_locked": True,
            "reviewer_summary": "Editorial review requires repair.",
        }
        return LlmResponse(
            provider="gemini",
            model_id="gemini-3.5-flash",
            text=json.dumps(response),
            raw={},
        )


def _structured_briefing(*, part: str) -> JsonMap:
    return {
        "briefing_type": "closing_briefing",
        "title": "Closing briefing",
        "one_line": "Flow direction remained mixed.",
        "market_character": "Selective strength with mixed liquidity.",
        "analyst_take": {
            "core_judgment": "Liquidity confirmation matters next session.",
            "base_case": "Breadth improves with aligned flow.",
            "risk_case": "Narrow breadth keeps volatility elevated.",
            "tomorrow_checkpoints": ["Foreign flow", "Program flow"],
        },
        "narrative_blocks": [
            {
                "block_id": "closing_structure",
                "role": "analyst",
                "title": "Closing structure",
                "text": "Foreign and program flow did not align.",
            }
        ],
        "summary_bullets": ["Breadth remains the next-session checkpoint."],
        "risk_notes": ["Watch for renewed concentration."],
        "judgment_refs": [],
        "telegram": {"max_parts": 4, "parts": [part]},
    }


def _evidence_pack() -> JsonMap:
    return {
        "briefing_type": "closing_briefing",
        "as_of_kst": "2026-07-22 16:10",
        "verified_facts": [],
        "confirmed_events": [],
        "needs_confirmation": [],
        "source_health": {},
    }


def _clean_quality_review() -> JsonMap:
    return {
        "quality_score": 98,
        "block_issues": [],
        "professional_quality": {"score": 98, "issue_codes": []},
    }


if __name__ == "__main__":
    unittest.main()
