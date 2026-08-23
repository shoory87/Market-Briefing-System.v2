from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
import unittest
from unittest.mock import patch

from market_briefing.config import RuntimeConfig
from market_briefing.llm.base import LlmError, LlmResponse
from market_briefing.llm.router import LlmRouteSelection
from market_briefing.pipeline import run_briefing_pipeline
from market_briefing.pipeline_artifacts import ReviewedBriefingArtifacts
from market_briefing.routing import load_model_routing


class Phase15ATRegularRepairTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(__file__).resolve().parents[1]

    def test_regular_live_pipeline_runs_one_repair_cycle_after_failed_review(self) -> None:
        runtime = RuntimeConfig.load(self.root, env_file=self.root / ".env.missing")
        routing = load_model_routing(self.root / "configs" / "model_routing.example.json")

        with TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            sample_summary = run_briefing_pipeline(
                project_root=self.root,
                fixture_path=self.root / "fixtures" / "closing_sample_input.json",
                runtime=runtime,
                routing=routing,
                output_dir=temp_root / "sample",
                llm_mode="sample",
            )
            sample_run_dir = Path(sample_summary["run_dir"])
            analysis_output = _load_json(sample_run_dir / "analysis_output.json")
            analyst_memo = _load_json(sample_run_dir / "analyst_memo.json")
            final_briefing = _load_json(sample_run_dir / "final_briefing.json")
            failed_review = {
                "briefing_type": "closing_briefing",
                "reviewer_step": "final_review",
                "professional_quality_score": 75,
                "passed": False,
                "issue_codes": ["CONTRADICTORY_MARKET_CHARACTER"],
                "dimension_scores": [],
                "rewrite_instructions": [
                    {
                        "issue_code": "CONTRADICTORY_MARKET_CHARACTER",
                        "fields": [
                            "analyst_take.market_character",
                            "analyst_take.program_trade_view",
                        ],
                        "instruction": "Align the market character with the program flow.",
                        "facts_locked": True,
                    }
                ],
                "facts_locked": True,
                "reviewer_summary": "Direction conflict requires repair.",
            }
            passed_review = {
                **failed_review,
                "professional_quality_score": 94,
                "passed": True,
                "issue_codes": [],
                "rewrite_instructions": [],
                "reviewer_summary": "Repair passed.",
            }

            with (
                patch(
                    "market_briefing.pipeline.generate_analysis_output",
                    return_value=analysis_output,
                ),
                patch(
                    "market_briefing.pipeline_artifacts.generate_analyst_memo",
                    return_value=analyst_memo,
                ),
                patch(
                    "market_briefing.pipeline_artifacts.generate_final_briefing",
                    return_value=final_briefing,
                ),
                patch(
                    "market_briefing.pipeline_artifacts.generate_analyst_review",
                    side_effect=[failed_review, passed_review],
                ) as review_mock,
                patch(
                    "market_briefing.pipeline.generate_regular_analysis_repair",
                    return_value=analysis_output,
                ) as repair_mock,
            ):
                summary = run_briefing_pipeline(
                    project_root=self.root,
                    fixture_path=self.root / "fixtures" / "closing_sample_input.json",
                    runtime=runtime,
                    routing=routing,
                    output_dir=temp_root / "live",
                    llm_mode="live",
                )

            run_dir = Path(summary["run_dir"])
            repair_manifest = _load_json(run_dir / "regular_repair_manifest.json")
            initial_analysis = _load_json(run_dir / "analysis_output.initial.json")
            initial_structured = _load_json(
                run_dir / "structured_briefing.initial.json"
            )
            initial_memo = _load_json(run_dir / "analyst_memo.initial.json")
            initial_final = _load_json(run_dir / "final_briefing.initial.json")
            initial_quality = _load_json(run_dir / "quality_review.initial.json")
            initial_review = _load_json(run_dir / "analyst_review.initial.json")
            initial_preview = (
                run_dir / "telegram_preview.initial.txt"
            ).read_text(encoding="utf-8")
            final_review = _load_json(run_dir / "analyst_review.json")

        self.assertEqual(repair_mock.call_count, 1)
        self.assertEqual(review_mock.call_count, 2)
        self.assertTrue(summary["repair_attempted"])
        self.assertTrue(summary["repair_succeeded"])
        self.assertEqual(summary["professional_quality_score"], 94)
        self.assertEqual(repair_manifest["status"], "completed")
        self.assertEqual(repair_manifest["attempt_count"], 1)
        self.assertEqual(
            initial_analysis,
            repair_mock.call_args.kwargs["analysis_output"],
        )
        self.assertEqual(initial_structured["briefing_type"], "closing_briefing")
        self.assertEqual(initial_memo, analyst_memo)
        self.assertEqual(initial_final, final_briefing)
        self.assertEqual(initial_quality["briefing_type"], "closing_briefing")
        self.assertEqual(initial_review["professional_quality_score"], 75)
        self.assertTrue(initial_preview.strip())
        self.assertEqual(final_review["professional_quality_score"], 94)

    def test_regular_repair_uses_review_route_and_locks_facts(self) -> None:
        from market_briefing.regular_repair import generate_regular_analysis_repair

        repaired = {
            "briefing_type": "closing_briefing",
            "analyst_take": {
                "market_character": "프로그램 매수와 외국인 수급 유입이 주도한 마감 장세",
                "core_judgment": "외국인과 기관 매수세가 거래대금과 함께 이어졌다.",
                "liquidity_quality": "거래대금과 외국인·기관 수급이 함께 확대됐다.",
                "program_trade_view": "프로그램 매수세가 반도체 주도 업종에 유입됐다.",
                "sector_rotation_view": "반도체와 AI/HBM 중심으로 자금이 집중됐다.",
                "what_matters_tomorrow": "외국인과 기관 매수의 지속 여부를 본다.",
                "base_case": "수급과 거래대금이 유지되면 주도 흐름이 이어질 수 있다.",
                "tomorrow_checkpoints": [
                    "외국인과 기관의 수급 지속 여부",
                    "프로그램 매수와 거래대금의 동행 여부",
                ],
                "risk_case": "프로그램 매수가 둔화하면 주도 흐름이 약해질 수 있다.",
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
                    "text": "외국인과 기관 매수가 반도체에 집중됐다.",
                },
                {
                    "block_id": "tomorrow_strategy",
                    "role": "analyst",
                    "title": "다음 거래일",
                    "text": "프로그램 매수와 거래대금의 지속성을 확인한다.",
                },
            ],
        }
        router = _RepairRouter(repaired)
        failed_review = {
            "professional_quality_score": 75,
            "passed": False,
            "issue_codes": ["CONTRADICTORY_MARKET_CHARACTER"],
            "rewrite_instructions": [
                {
                    "issue_code": "CONTRADICTORY_MARKET_CHARACTER",
                    "fields": ["analyst_take.market_character"],
                    "instruction": "Align market character with program flow.",
                    "facts_locked": True,
                }
            ],
            "facts_locked": True,
        }

        result = generate_regular_analysis_repair(
            briefing_type="closing_briefing",
            analysis_output=repaired,
            structured_briefing={"briefing_type": "closing_briefing"},
            evidence_pack={"as_of_kst": "2026-07-10 16:10"},
            quality_review={"schedule_type": "regular", "delivery_decision": "send"},
            analyst_review=failed_review,
            llm_router=router,
        )

        self.assertEqual(router.calls, [("review", "regular_briefing_repair")])
        self.assertTrue(result["analysis_flags"]["regular_repair_applied"])
        self.assertIn("매수", result["analyst_take"]["market_character"])

    def test_regular_repair_is_not_requested_for_after_hours(self) -> None:
        from market_briefing.regular_repair import regular_repair_required

        required = regular_repair_required(
            briefing_type="after_hours_briefing",
            llm_mode="live",
            quality_review={
                "schedule_type": "non_regular",
                "delivery_decision": "repair_then_send",
            },
            analyst_review={
                "professional_quality_score": 75,
                "passed": False,
                "issue_codes": ["WEAK_ANALYST_TAKE"],
            },
        )

        self.assertFalse(required)

    def test_regular_repair_preserves_required_fields_omitted_by_provider(self) -> None:
        from market_briefing.regular_repair import generate_regular_analysis_repair

        fixture = _load_json(self.root / "fixtures" / "closing_sample_input.json")
        original = fixture["expected_analysis_output"]
        repaired = json.loads(json.dumps(original, ensure_ascii=False))
        repaired["analyst_take"].pop("what_matters_tomorrow")
        router = _RepairRouter(repaired)

        result = generate_regular_analysis_repair(
            briefing_type="closing_briefing",
            analysis_output=original,
            structured_briefing=_load_json(
                self.root / "samples" / "expected" / "structured_briefing.sample.json"
            ),
            evidence_pack=fixture["expected_evidence_pack"],
            quality_review={"schedule_type": "regular", "delivery_decision": "send"},
            analyst_review={
                "professional_quality_score": 85,
                "passed": False,
                "issue_codes": ["unsupported_liquidity_direction"],
                "rewrite_instructions": [],
            },
            llm_router=router,
        )

        self.assertEqual(
            result["analyst_take"]["what_matters_tomorrow"],
            original["analyst_take"]["what_matters_tomorrow"],
        )

    def test_regular_repair_prompt_blocks_direction_from_availability_snapshot(
        self,
    ) -> None:
        from market_briefing.regular_repair import _repair_prompt

        prompt = _repair_prompt(
            briefing_type="closing_briefing",
            analysis_output={"briefing_type": "closing_briefing"},
            structured_briefing={"briefing_type": "closing_briefing"},
            evidence_pack={"verified_facts": []},
            quality_review={
                "block_issues": [
                    {"code": "unsupported_liquidity_direction", "severity": "block"}
                ]
            },
            analyst_review={"professional_quality_score": 92},
        )

        self.assertIn(
            "Source availability records are not directional liquidity facts.",
            prompt,
        )
        self.assertIn("without exposing raw data-gap labels", prompt)

    def test_regular_repair_prompt_uses_focused_context_under_token_limit(
        self,
    ) -> None:
        from market_briefing.regular_repair_policy import (
            build_regular_repair_prompt,
        )

        long_text = "수급과 거래대금의 연결을 검증하는 시장 문장 " * 40
        analysis_output = {
            "briefing_type": "weekend_news_briefing",
            "analyst_take": {
                key: long_text
                for key in (
                    "market_character",
                    "core_judgment",
                    "liquidity_quality",
                    "sector_rotation_view",
                    "base_case",
                    "risk_case",
                    "next_week_priority",
                )
            },
            "narrative_blocks": [
                {
                    "block_type": f"block-{index}",
                    "title": long_text,
                    "content": long_text,
                }
                for index in range(12)
            ],
            "analysis_flags": {"template_like_output": True},
        }
        structured_briefing = {
            **analysis_output,
            "one_line": long_text,
            "market_character": long_text,
            "summary_bullets": [long_text] * 12,
            "risk_notes": [long_text] * 12,
            "judgment_refs": [
                {"judgment_id": f"J-{index}", "data_refs": [f"D-{index}"]}
                for index in range(12)
            ],
            "source_refs": [
                {"source_id": f"S-{index}", "url": f"https://example.com/{index}"}
                for index in range(12)
            ],
            "sections": [{"title": long_text, "body": long_text}] * 12,
            "telegram": {"parts": [long_text] * 3},
            "pdf": {"full_content": long_text},
            "style_directives": [long_text] * 12,
        }
        evidence_pack = {
            "as_of_kst": "2026-07-20 07:30",
            "briefing_type": "weekend_news_briefing",
            "verified_facts": [
                {"fact_id": f"F-{index}", "text": long_text}
                for index in range(12)
            ],
            "confirmed_events": [
                {"event_id": f"E-{index}", "title": long_text, "summary": long_text}
                for index in range(20)
            ],
            "needs_confirmation": [
                {"event_id": f"N-{index}", "title": long_text}
                for index in range(12)
            ],
            "source_health": {
                f"source-{index}": {"status": "ready", "detail": long_text}
                for index in range(12)
            },
        }
        quality_review = {
            "delivery_decision": "repair_then_send",
            "block_issues": [
                {"code": f"issue-{index}", "message": long_text}
                for index in range(12)
            ],
        }
        analyst_review = {
            "professional_quality_score": 72,
            "issue_codes": ["weak_core_conclusion", "template_like_output"],
            "rewrite_instructions": [
                {"issue_code": "weak_core_conclusion", "instruction": long_text}
            ],
            "reviewer_summary": long_text,
        }

        prompt = build_regular_repair_prompt(
            briefing_type="weekend_news_briefing",
            analysis_output=analysis_output,
            structured_briefing=structured_briefing,
            evidence_pack=evidence_pack,
            quality_review=quality_review,
            analyst_review=analyst_review,
        )
        payload = json.loads(prompt)

        self.assertLessEqual(len(prompt), 12_000)
        self.assertIn("analysis_output", payload)
        self.assertIn("judgment_refs", payload["structured_briefing"])
        self.assertIn("confirmed_events", payload["evidence_pack"])
        self.assertNotIn("telegram", payload["structured_briefing"])
        self.assertNotIn("pdf", payload["structured_briefing"])

    def test_blocked_quality_skips_live_analyst_review_call(self) -> None:
        from market_briefing.analyst_review import generate_analyst_review

        fixture = _load_json(self.root / "fixtures" / "closing_sample_input.json")
        router = _FailIfReviewRouter()

        review = generate_analyst_review(
            structured_briefing=_load_json(
                self.root / "samples" / "expected" / "structured_briefing.sample.json"
            ),
            evidence_pack=fixture["expected_evidence_pack"],
            quality_review={
                "professional_quality": {
                    "score": 98,
                    "dimensions": [],
                },
                "block_issues": [
                    {
                        "code": "unsupported_liquidity_direction",
                        "message": "verified fact 없이 수급 방향을 단정했다.",
                        "severity": "block",
                        "path": "delivery_text",
                    }
                ],
            },
            llm_mode="live",
            llm_router=router,
        )

        self.assertEqual(router.select_count, 0)
        self.assertEqual(review["reviewer_step"], "deterministic_block_issues")
        self.assertFalse(review["passed"])
        self.assertEqual(
            review["issue_codes"],
            ["unsupported_liquidity_direction"],
        )

    def test_regular_repair_falls_back_after_review_provider_error(self) -> None:
        from market_briefing.regular_repair import generate_regular_analysis_repair

        fixture = _load_json(self.root / "fixtures" / "closing_sample_input.json")
        repaired = fixture["expected_analysis_output"]
        router = _FallbackRepairRouter(repaired)

        result = generate_regular_analysis_repair(
            briefing_type="closing_briefing",
            analysis_output=repaired,
            structured_briefing=_load_json(
                self.root / "samples" / "expected" / "structured_briefing.sample.json"
            ),
            evidence_pack=fixture["expected_evidence_pack"],
            quality_review={"schedule_type": "regular", "delivery_decision": "send"},
            analyst_review={
                "professional_quality_score": 75,
                "passed": False,
                "issue_codes": ["unsupported_liquidity_direction"],
                "rewrite_instructions": [],
            },
            llm_router=router,
        )

        self.assertEqual(router.generate_steps, ["review", "primary"])
        self.assertTrue(result["analysis_flags"]["regular_repair_applied"])

    def test_regular_repair_falls_back_when_market_character_is_unchanged(
        self,
    ) -> None:
        from market_briefing.regular_repair import generate_regular_analysis_repair

        fixture = _load_json(self.root / "fixtures" / "closing_sample_input.json")
        original = fixture["expected_analysis_output"]
        narrative_only = json.loads(json.dumps(original, ensure_ascii=False))
        narrative_only["narrative_blocks"][0]["text"] = (
            "Narrative wording changed without changing the market character."
        )
        repaired = json.loads(json.dumps(original, ensure_ascii=False))
        repaired["analyst_take"]["market_character"] = (
            "프로그램 수급과 거래대금 확산을 함께 확인하는 선택적 마감 장세"
        )
        router = _MarketCharacterFallbackRepairRouter(narrative_only, repaired)

        result = generate_regular_analysis_repair(
            briefing_type="closing_briefing",
            analysis_output=original,
            structured_briefing={"briefing_type": "closing_briefing"},
            evidence_pack={"verified_facts": []},
            quality_review={"schedule_type": "regular", "delivery_decision": "send"},
            analyst_review={
                "professional_quality_score": 78,
                "passed": False,
                "issue_codes": ["no_market_character"],
                "rewrite_instructions": [
                    {
                        "issue_code": "no_market_character",
                        "fields": ["analyst_take.market_character"],
                        "instruction": "Make the market character specific.",
                    }
                ],
            },
            llm_router=router,
        )

        self.assertEqual(router.generate_steps, ["review", "fallback"])
        self.assertEqual(
            result["analyst_take"]["market_character"],
            repaired["analyst_take"]["market_character"],
        )

    def test_regular_repair_neutralizes_unsupported_liquidity_direction(
        self,
    ) -> None:
        from market_briefing.regular_repair import generate_regular_analysis_repair

        fixture = _load_json(self.root / "fixtures" / "closing_sample_input.json")
        directional = fixture["expected_analysis_output"]
        router = _RepairRouter(directional)

        result = generate_regular_analysis_repair(
            briefing_type="closing_briefing",
            analysis_output=directional,
            structured_briefing=_load_json(
                self.root / "samples" / "expected" / "structured_briefing.sample.json"
            ),
            evidence_pack={"verified_facts": []},
            quality_review={
                "block_issues": [
                    {
                        "code": "unsupported_liquidity_direction",
                        "message": "verified fact 없이 수급 방향을 단정했다.",
                        "severity": "block",
                    }
                ]
            },
            analyst_review={
                "professional_quality_score": 75,
                "passed": False,
                "issue_codes": ["unsupported_liquidity_direction"],
                "rewrite_instructions": [],
            },
            llm_router=router,
        )

        combined = json.dumps(result, ensure_ascii=False)
        for prohibited in (
            "순매수",
            "순매도",
            "매수세",
            "매도세",
            "자금 유입",
            "자금 유출",
            "자금 집중",
            "프로그램 매수",
            "프로그램 매도",
        ):
            self.assertNotIn(prohibited, combined)
        self.assertTrue(
            result["analysis_flags"][
                "unsupported_liquidity_direction_neutralized"
            ]
        )

    def test_regular_repair_preserves_verified_closing_liquidity_facts(
        self,
    ) -> None:
        from market_briefing.liquidity_source_lock import (
            has_unsupported_liquidity_direction,
        )
        from market_briefing.professional_quality import (
            evaluate_professional_quality,
        )
        from market_briefing.quality_gate import _has_unsupported_numbers
        from market_briefing.regular_repair import generate_regular_analysis_repair
        from market_briefing.fixture import load_fixture
        from market_briefing.structured_briefing import build_structured_briefing

        fixture = _load_json(self.root / "fixtures" / "closing_sample_input.json")
        directional = fixture["expected_analysis_output"]
        router = _RepairRouter(directional)
        verified_fact_texts = [
            "외국인은 KOSPI에서 13788억원 순매도, KOSDAQ에서 3036억원 순매도다.",
            "기관은 KOSPI에서 23690억원 순매도다.",
            "개인은 KOSPI에서 36631억원 순매수, KOSDAQ에서 4467억원 순매수다.",
            "KOSPI 프로그램 매매는 13012억원 순매도 방향이다.",
        ]
        evidence_pack = {
            "verified_facts": [
                {
                    "fact_id": "fact_foreign",
                    "text": verified_fact_texts[0],
                    "data_refs": [
                        "raw_data.liquidity_snapshot.foreign_flow.kospi_net_buy_krw",
                        "raw_data.liquidity_snapshot.foreign_flow.kosdaq_net_buy_krw",
                    ],
                    "numeric_values": [-1_378_817_000_000, -303_649_000_000],
                },
                {
                    "fact_id": "fact_institution",
                    "text": verified_fact_texts[1],
                    "data_refs": [
                        "raw_data.liquidity_snapshot.institution_flow.kospi_net_buy_krw"
                    ],
                    "numeric_values": [-2_369_033_000_000],
                },
                {
                    "fact_id": "fact_individual",
                    "text": verified_fact_texts[2],
                    "data_refs": [
                        "raw_data.liquidity_snapshot.individual_flow.kospi_net_buy_krw",
                        "raw_data.liquidity_snapshot.individual_flow.kosdaq_net_buy_krw",
                    ],
                    "numeric_values": [3_663_078_000_000, 446_667_000_000],
                },
                {
                    "fact_id": "fact_program",
                    "text": verified_fact_texts[3],
                    "data_refs": [
                        "raw_data.liquidity_snapshot.program_trade.kospi_net_buy_krw"
                    ],
                    "numeric_values": [-1_301_156_000_000],
                },
            ]
        }

        result = generate_regular_analysis_repair(
            briefing_type="closing_briefing",
            analysis_output=directional,
            structured_briefing={"briefing_type": "closing_briefing"},
            evidence_pack=evidence_pack,
            quality_review={
                "block_issues": [
                    {
                        "code": "unsupported_liquidity_direction",
                        "message": "verified fact 없이 수급 방향을 단정했다.",
                        "severity": "block",
                    }
                ]
            },
            analyst_review={
                "professional_quality_score": 75,
                "passed": False,
                "issue_codes": ["unsupported_liquidity_direction"],
                "rewrite_instructions": [],
            },
            llm_router=router,
        )

        combined = json.dumps(result, ensure_ascii=False)
        for fact_text in verified_fact_texts:
            self.assertIn(fact_text, combined)
        self.assertIn("KOSPI", result["analyst_take"]["market_character"])
        self.assertNotIn("현재 방향을 단정하지 않고", combined)
        self.assertTrue(
            result["analysis_flags"][
                "unsupported_liquidity_direction_grounded"
            ]
        )
        self.assertFalse(has_unsupported_liquidity_direction(combined, evidence_pack))
        self.assertFalse(_has_unsupported_numbers(combined, evidence_pack))
        professional = evaluate_professional_quality(
            build_structured_briefing(
                load_fixture(self.root / "fixtures" / "closing_sample_input.json"),
                evidence_pack,
                result,
            ),
            evidence_pack,
        )
        self.assertGreaterEqual(professional["score"], 88)
        self.assertEqual(professional["issue_codes"], [])

    def test_live_closing_pipeline_grounds_verified_flows_before_artifacts(
        self,
    ) -> None:
        runtime = RuntimeConfig.load(self.root, env_file=self.root / ".env.missing")
        routing = load_model_routing(self.root / "configs" / "model_routing.example.json")
        fixture = _load_json(self.root / "fixtures" / "closing_sample_input.json")
        captured_analysis: list[dict[str, Any]] = []

        def reviewed_artifacts(**kwargs: Any) -> ReviewedBriefingArtifacts:
            captured_analysis.append(kwargs["analysis_output"])
            return ReviewedBriefingArtifacts(
                structured_briefing={"briefing_type": "closing_briefing"},
                analyst_memo={},
                final_briefing={"parts": ["안전한 장마감 브리핑"]},
                quality_review={
                    "schedule_type": "regular",
                    "quality_score": 98,
                    "status": "send_with_review_recommended",
                    "delivery_decision": "send",
                    "block_issues": [],
                    "professional_quality": {"score": 98},
                },
                analyst_review={
                    "professional_quality_score": 98,
                    "passed": True,
                    "issue_codes": [],
                },
                telegram_preview="안전한 장마감 브리핑",
            )

        with TemporaryDirectory() as temp_dir:
            with (
                patch(
                    "market_briefing.pipeline.generate_analysis_output",
                    return_value=fixture["expected_analysis_output"],
                ),
                patch(
                    "market_briefing.pipeline.generate_reviewed_artifacts",
                    side_effect=reviewed_artifacts,
                ),
            ):
                summary = run_briefing_pipeline(
                    project_root=self.root,
                    fixture_path=self.root / "fixtures" / "closing_sample_input.json",
                    runtime=runtime,
                    routing=routing,
                    output_dir=Path(temp_dir),
                    llm_mode="live",
                )

        self.assertEqual(len(captured_analysis), 1)
        self.assertTrue(
            captured_analysis[0]["analysis_flags"][
                "unsupported_liquidity_direction_grounded"
            ]
        )
        self.assertFalse(summary["repair_attempted"])


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


class _RepairRouter:
    def __init__(self, response: dict) -> None:
        self.response = response
        self.calls: list[tuple[str, str]] = []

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
        response_json_schema: dict,
        max_tokens: int,
    ) -> LlmResponse:
        self.calls.append((step, artifact_stage))
        return LlmResponse(
            provider="gemini",
            model_id="gemini-3.5-flash",
            text=json.dumps(self.response, ensure_ascii=False),
            raw={},
        )


class _FailIfReviewRouter:
    def __init__(self) -> None:
        self.select_count = 0

    def select(self, briefing_type: str, step: str):
        self.select_count += 1
        raise AssertionError(f"unexpected live review route: {briefing_type}/{step}")


class _FallbackRepairRouter:
    def __init__(self, response: dict) -> None:
        self.response = response
        self.generate_steps: list[str] = []

    def select(self, briefing_type: str, step: str) -> LlmRouteSelection:
        provider = "github_models_gpt" if step == "primary" else "gemini"
        model_id = "openai/gpt-4.1" if step == "primary" else "gemini-3.5-flash"
        credential_env = (
            "GITHUB_MODELS_TOKEN" if step == "primary" else "GEMINI_API_KEY"
        )
        return LlmRouteSelection(
            step=step,
            provider=provider,
            model_id=model_id,
            credential_env=credential_env,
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
        response_json_schema: dict,
        max_tokens: int,
    ) -> LlmResponse:
        self.generate_steps.append(step)
        if step == "review":
            raise LlmError(
                "provider unavailable",
                error_category="provider_error",
                http_status=503,
            )
        return LlmResponse(
            provider="github_models_gpt",
            model_id="openai/gpt-4.1",
            text=json.dumps(self.response, ensure_ascii=False),
            raw={},
        )


class _MarketCharacterFallbackRepairRouter:
    def __init__(self, review_response: dict, fallback_response: dict) -> None:
        self.review_response = review_response
        self.fallback_response = fallback_response
        self.generate_steps: list[str] = []

    def select(self, briefing_type: str, step: str) -> LlmRouteSelection:
        provider = "github_models_gpt" if step == "fallback" else "gemini"
        model_id = "openai/gpt-4.1-mini" if step == "fallback" else "gemini-3.5-flash"
        credential_env = (
            "GITHUB_MODELS_TOKEN" if step == "fallback" else "GEMINI_API_KEY"
        )
        return LlmRouteSelection(
            step=step,
            provider=provider,
            model_id=model_id,
            credential_env=credential_env,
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
        response_json_schema: dict,
        max_tokens: int,
    ) -> LlmResponse:
        self.generate_steps.append(step)
        response = (
            self.review_response if step == "review" else self.fallback_response
        )
        return LlmResponse(
            provider="github_models_gpt",
            model_id="openai/gpt-4.1-mini",
            text=json.dumps(response, ensure_ascii=False),
            raw={},
        )


if __name__ == "__main__":
    unittest.main()
