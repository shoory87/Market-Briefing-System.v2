from pathlib import Path
import copy
import unittest

from market_briefing.analyst_review import (
    build_analyst_review_prompt,
    deterministic_analyst_review,
)
from market_briefing.evidence_pack import generate_evidence_pack
from market_briefing.fixture import load_fixture
from market_briefing.jsonio import load_json_file
from market_briefing.professional_quality import evaluate_professional_quality
from market_briefing.quality_gate import clone_structured_briefing, evaluate_quality
from market_briefing.structured_briefing import build_structured_briefing


class ProfessionalQualityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(__file__).resolve().parents[1]
        self.structured = load_json_file(
            self.root / "samples" / "expected" / "structured_briefing.sample.json"
        )
        self.evidence = load_json_file(
            self.root / "samples" / "expected" / "evidence_pack.sample.json"
        )

    def test_normal_sample_passes_professional_quality_threshold(self) -> None:
        professional = evaluate_professional_quality(self.structured, self.evidence)

        self.assertEqual(professional["score"], 98)
        self.assertTrue(professional["passed"])
        self.assertEqual(professional["issue_codes"], [])
        self.assertGreaterEqual(len(professional["evidence_trace"]), 3)

    def test_risk_balance_accepts_program_selloff_downside_condition(self) -> None:
        structured = clone_structured_briefing(self.structured)
        risk_case = (
            "글로벌 매크로 불확실성 속에서 외국인의 프로그램 매도세가 가속화될 경우 "
            "지수의 추가 낙폭 확대 우려가 존재합니다."
        )
        structured["analyst_take"]["risk_case"] = risk_case
        structured["risk_notes"] = [risk_case]

        professional = evaluate_professional_quality(structured, self.evidence)

        self.assertNotIn("generic_risk_comment", professional["issue_codes"])

    def test_risk_balance_accepts_specific_macro_shock_condition(self) -> None:
        structured = clone_structured_briefing(self.structured)
        risk_case = (
            "만약 금리 급등, 지정학적 긴장 고조, 환율 급변동이 발생할 경우 "
            "국내 시장의 위험선호와 수급에 추가 부담으로 작용할 수 있다."
        )
        structured["analyst_take"]["risk_case"] = risk_case
        structured["risk_notes"] = [risk_case]

        professional = evaluate_professional_quality(structured, self.evidence)

        self.assertNotIn("generic_risk_comment", professional["issue_codes"])

    def test_weak_liquidity_quality_creates_rewrite_target(self) -> None:
        structured = clone_structured_briefing(self.structured)
        structured["source_refs"][0]["source_tier"] = "A"
        structured["analyst_take"].pop("liquidity_quality", None)

        review = evaluate_quality(structured, self.evidence)
        issue_codes = review["professional_quality"]["issue_codes"]

        self.assertIn("no_liquidity_quality_view", issue_codes)
        self.assertIn("professional_quality_below_threshold", issue_codes)
        self.assertEqual(review["delivery_decision"], "repair_then_send")
        self.assertTrue(
            any(action["action"] == "rewrite_professional_quality" for action in review["repair_actions"])
        )

    def test_afternoon_requires_morning_flow_persistence(self) -> None:
        fixture = load_fixture(self.root / "fixtures" / "afternoon_sample_input.json")
        evidence = generate_evidence_pack(fixture)
        structured = build_structured_briefing(
            fixture,
            evidence,
            fixture.data["expected_analysis_output"],
        )
        structured["source_refs"][0]["source_tier"] = "A"
        structured["analyst_take"].pop("morning_flow_persistence", None)

        review = evaluate_quality(structured, evidence)

        self.assertIn(
            "no_morning_flow_persistence",
            review["professional_quality"]["issue_codes"],
        )
        self.assertEqual(review["delivery_decision"], "repair_then_send")

    def test_afternoon_strategy_points_count_as_checkpoints(self) -> None:
        fixture = load_fixture(self.root / "fixtures" / "afternoon_sample_input.json")
        evidence = generate_evidence_pack(fixture)
        structured = build_structured_briefing(
            fixture,
            evidence,
            fixture.data["expected_analysis_output"],
        )
        structured["source_refs"][0]["source_tier"] = "A"
        structured["analyst_take"].pop("what_to_watch", None)
        structured["analyst_take"]["afternoon_strategy_points"] = [
            "반도체 대형주 거래대금 유지",
            "프로그램 순매수 방향",
            "외국인 KOSPI 순매수 지속",
        ]

        review = evaluate_quality(structured, evidence)

        self.assertNotIn("weak_checkpoints", review["professional_quality"]["issue_codes"])

    def test_afternoon_rejects_operational_or_trading_checkpoints(self) -> None:
        fixture = load_fixture(self.root / "fixtures" / "afternoon_sample_input.json")
        evidence = generate_evidence_pack(fixture)
        structured = build_structured_briefing(
            fixture,
            evidence,
            fixture.data["expected_analysis_output"],
        )
        structured["source_refs"][0]["source_tier"] = "A"
        structured["analyst_take"].pop("what_to_watch", None)
        structured["analyst_take"]["afternoon_strategy_points"] = [
            "KIS 시장 호가 기준 주요 지수 지지선의 이탈 여부",
            "장 마감 직후 투자자별 매매동향을 통해 확정 데이터를 검증",
            "현금 비중을 유지하는 보수적 접근",
        ]

        review = evaluate_quality(structured, evidence)

        self.assertIn("weak_checkpoints", review["professional_quality"]["issue_codes"])

    def test_weekly_purpose_fit_uses_weekly_report_terms(self) -> None:
        fixture = load_fixture(self.root / "fixtures" / "weekly_strategy_sample_input.json")
        evidence = generate_evidence_pack(fixture)
        structured = build_structured_briefing(
            fixture,
            evidence,
            fixture.data["expected_analysis_output"],
        )

        professional = evaluate_professional_quality(structured, evidence)
        purpose = next(
            item for item in professional["dimensions"] if item["code"] == "purpose_fit"
        )

        self.assertEqual(purpose["score"], 10)
        self.assertNotIn("purpose_mismatch", professional["issue_codes"])

    def test_morning_does_not_invent_industry_linkage_without_industry_evidence(
        self,
    ) -> None:
        fixture = load_fixture(self.root / "fixtures" / "morning_sample_input.json")
        evidence = generate_evidence_pack(fixture)
        evidence["verified_facts"] = []
        evidence["confirmed_events"] = []
        analysis = {
            "briefing_type": "morning_briefing",
            "analyst_take": {
                "market_character": "장전 공시 이벤트를 개장 수급으로 검증하는 구간",
                "core_judgment": (
                    "한국장 출발은 개장 첫 30분 수급과 거래대금 반응으로 판단한다."
                ),
                "liquidity_quality": "외국인과 기관의 초반 동행 여부를 관찰한다.",
                "program_trade_view": "프로그램 매매 방향은 개장 이후 확인한다.",
                "what_to_watch": [
                    "외국인과 기관의 초반 동행 여부",
                    "개장 첫 30분 거래대금 확산 여부",
                ],
                "confidence": "medium",
            },
            "narrative_blocks": [],
        }
        structured = build_structured_briefing(fixture, evidence, analysis)

        professional = evaluate_professional_quality(structured, evidence)
        industry = next(
            item
            for item in professional["dimensions"]
            if item["code"] == "industry_linkage"
        )

        self.assertEqual(industry["score"], 10)
        self.assertNotIn("weak_industry_linkage", professional["issue_codes"])

    def test_morning_event_specific_verdict_does_not_force_unrelated_industry_linkage(
        self,
    ) -> None:
        fixture = load_fixture(self.root / "fixtures" / "morning_sample_input.json")
        evidence = generate_evidence_pack(fixture)
        evidence["confirmed_events"] = [
            {
                "event_id": "industry-policy",
                "headline": "산업별 혁신기업 선정 정책 발표",
                "verification_status": "confirmed",
            }
        ]
        analysis = {
            "briefing_type": "morning_briefing",
            "analyst_take": {
                "market_character": "공시 이벤트를 개장 수급으로 검증하는 구간",
                "core_judgment": (
                    "개별 종목 공시 중심 반응이어서 광범위한 산업 흐름으로 "
                    "단정하지 않고 개장 거래대금으로 검증한다."
                ),
                "liquidity_quality": "외국인과 기관의 초반 동행 여부를 관찰한다.",
                "program_trade_view": "프로그램 매매 방향은 개장 이후 확인한다.",
                "sector_rotation_view": (
                    "개별 공시 종목의 반응이 ETF와 시장 전반으로 확산되는지 확인한다."
                ),
                "what_to_watch": [
                    "개별 공시 종목 거래대금이 시장 전반으로 확산되는지",
                    "외국인과 기관 수급이 같은 방향으로 확인되는지",
                ],
                "confidence": "medium",
            },
            "narrative_blocks": [],
        }
        structured = build_structured_briefing(fixture, evidence, analysis)

        professional = evaluate_professional_quality(structured, evidence)
        industry = next(
            item
            for item in professional["dimensions"]
            if item["code"] == "industry_linkage"
        )

        self.assertEqual(industry["score"], 10)
        self.assertNotIn("weak_industry_linkage", professional["issue_codes"])

    def test_morning_conditional_market_transmission_counts_as_industry_boundary(
        self,
    ) -> None:
        fixture = load_fixture(self.root / "fixtures" / "morning_sample_input.json")
        evidence = generate_evidence_pack(fixture)
        evidence["confirmed_events"] = [
            {
                "event_id": "industry-policy",
                "headline": "산업별 혁신기업 선정 정책 발표",
                "verification_status": "confirmed",
            }
        ]
        analysis = {
            "briefing_type": "morning_briefing",
            "analyst_take": {
                "market_character": "개별 공시 반응을 개장 수급으로 검증하는 구간",
                "core_judgment": (
                    "개별 종목 변동성이 우선이며 거래대금과 수급 반응이 핵심이다."
                ),
                "liquidity_quality": "외국인과 기관의 초반 동행 여부를 관찰한다.",
                "program_trade_view": "프로그램 매매 방향은 개장 이후 확인한다.",
                "sector_rotation_view": (
                    "ETF·테마 수급이 동반될 경우에만 단기 섹터 순환으로 판단한다."
                ),
                "what_to_watch": [
                    "개별 공시 종목 거래대금이 ETF로 동반되는지",
                    "외국인과 기관 수급이 같은 방향으로 확인되는지",
                ],
                "confidence": "medium",
            },
            "narrative_blocks": [],
        }
        structured = build_structured_briefing(fixture, evidence, analysis)

        professional = evaluate_professional_quality(structured, evidence)
        industry = next(
            item
            for item in professional["dimensions"]
            if item["code"] == "industry_linkage"
        )

        self.assertEqual(industry["score"], 10)
        self.assertNotIn("weak_industry_linkage", professional["issue_codes"])

    def test_morning_company_disclosure_focus_does_not_force_unrelated_industry_story(
        self,
    ) -> None:
        fixture = load_fixture(self.root / "fixtures" / "morning_sample_input.json")
        evidence = generate_evidence_pack(fixture)
        evidence["confirmed_events"] = [
            {
                "event_id": "unrelated-industry-policy",
                "headline": "산업별 혁신기업 선정 정책 발표",
                "verification_status": "confirmed",
            }
        ]
        analysis = {
            "briefing_type": "morning_briefing",
            "analyst_take": {
                "market_character": "기업 공시를 개장 수급으로 검증하는 선택적 장세",
                "core_judgment": (
                    "상장적격성 심사와 거래정지 공시 영향은 첫 30분 수급과 "
                    "거래대금 반응이 방향을 가른다."
                ),
                "liquidity_quality": "외국인과 기관의 초반 동행 여부를 관찰한다.",
                "program_trade_view": "프로그램 매매 방향은 개장 이후 확인한다.",
                "sector_rotation_view": (
                    "실질심사 및 거래정지 이슈 종목의 수급 집중 여부를 확인한다."
                ),
                "what_to_watch": [
                    "이슈 종목 거래대금의 개장 반응",
                    "외국인과 기관 수급의 동행 여부",
                ],
                "confidence": "medium",
            },
            "narrative_blocks": [],
        }
        structured = build_structured_briefing(fixture, evidence, analysis)

        professional = evaluate_professional_quality(structured, evidence)
        industry = next(
            item
            for item in professional["dimensions"]
            if item["code"] == "industry_linkage"
        )

        self.assertEqual(industry["score"], 10)
        self.assertNotIn("weak_industry_linkage", professional["issue_codes"])

    def test_after_hours_no_trigger_analysis_is_not_penalized_for_absent_flow(self) -> None:
        fixture = load_fixture(self.root / "fixtures" / "after_hours_sample_input.json")
        evidence = generate_evidence_pack(fixture)
        evidence["verified_facts"] = []
        analysis = copy.deepcopy(fixture.data["expected_analysis_output"])
        analysis["analyst_take"] = {
            "market_character": "시장성 시간외 트리거 부재로 장전 점검 순서를 유지하는 장세",
            "core_judgment": (
                "개별 공시와 정책 재료는 시장·섹터 전이 근거가 제한적이어서 "
                "내일 전략을 바꾸지 않고 기존 점검 순서를 유지한다."
            ),
            "what_to_watch": [
                "정책 재료가 ETF 시장 전반으로 확산되는지",
                "장전 거래대금이 정책 민감 상품으로 집중되는지",
            ],
            "confidence": "medium",
        }
        analysis["narrative_blocks"] = [
            {
                "block_id": "after_hours_trigger",
                "role": "opening",
                "title": "시간외 판단",
                "text": "시장이나 섹터 전략을 바꿀 시간외 트리거는 형성되지 않았다.",
            },
            {
                "block_id": "next_day_strategy",
                "role": "analysis",
                "title": "내일 점검",
                "text": "기존 장전 점검 순서를 유지하되 ETF 확산과 거래대금 집중을 관찰한다.",
            },
        ]
        structured = build_structured_briefing(fixture, evidence, analysis)

        professional = evaluate_professional_quality(structured, evidence)

        self.assertGreaterEqual(professional["score"], 88)
        self.assertNotIn("no_after_hours_trigger", professional["issue_codes"])
        self.assertNotIn("no_liquidity_quality_view", professional["issue_codes"])
        self.assertNotIn("weak_industry_linkage", professional["issue_codes"])

    def test_after_hours_no_trigger_does_not_require_send_message_density(self) -> None:
        fixture = load_fixture(self.root / "fixtures" / "after_hours_sample_input.json")
        evidence = generate_evidence_pack(fixture)
        evidence["verified_facts"] = []
        analysis = copy.deepcopy(fixture.data["expected_analysis_output"])
        analysis["analyst_take"] = {
            "market_character": "공식 정책과 개별 섹터 규제를 점검하는 장후 구간",
            "core_judgment": (
                "정책 변화는 시장 전체 전략을 바꿀 트리거로 보기 어려워 "
                "기존 시장 대응 전략 기조를 그대로 유지한다."
            ),
            "what_to_watch": [
                "정책 재료가 ETF 시장 전반으로 확산되는지",
                "장전 거래대금이 정책 민감 상품으로 집중되는지",
            ],
            "confidence": "medium",
        }
        structured = build_structured_briefing(fixture, evidence, analysis)
        structured["telegram"]["parts"] = ["조건부 발송 트리거가 없어 발송하지 않는다."]

        professional = evaluate_professional_quality(structured, evidence)

        self.assertGreaterEqual(professional["score"], 88)
        self.assertNotIn("no_after_hours_trigger", professional["issue_codes"])
        self.assertNotIn("no_market_character", professional["issue_codes"])
        self.assertNotIn("low_telegram_density", professional["issue_codes"])

    def test_after_hours_review_prompt_treats_no_trigger_as_valid_outcome(self) -> None:
        fixture = load_fixture(self.root / "fixtures" / "after_hours_sample_input.json")
        evidence = generate_evidence_pack(fixture)
        analysis = copy.deepcopy(fixture.data["expected_analysis_output"])
        analysis["analyst_take"].pop("after_hours_trigger", None)
        structured = build_structured_briefing(fixture, evidence, analysis)
        quality_review = evaluate_quality(structured, evidence)

        prompt = build_analyst_review_prompt(
            structured_briefing=structured,
            evidence_pack=evidence,
            quality_review=quality_review,
        )

        self.assertIn("A source-backed no-trigger verdict is a valid outcome", prompt)

    def test_deterministic_analyst_review_matches_contract_shape(self) -> None:
        quality_review = evaluate_quality(self.structured, self.evidence)
        prompt = build_analyst_review_prompt(
            structured_briefing=self.structured,
            evidence_pack=self.evidence,
            quality_review=quality_review,
        )
        analyst_review = deterministic_analyst_review(self.structured, self.evidence)

        self.assertIn("Do not change or invent facts", prompt)
        self.assertEqual(analyst_review["professional_quality_score"], 98)
        self.assertTrue(analyst_review["facts_locked"])
        self.assertEqual(analyst_review["rewrite_instructions"], [])


if __name__ == "__main__":
    unittest.main()
