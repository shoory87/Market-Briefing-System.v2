from pathlib import Path
from tempfile import TemporaryDirectory
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import unittest

from market_briefing.cli import main
from market_briefing.final_writer import final_writing_prompt_for
from market_briefing.jsonio import load_json_file
from market_briefing.quality_gate import (
    clone_structured_briefing,
    delivery_decision_for,
    evaluate_quality,
    quality_case_result,
    quality_status_for_score,
)
from market_briefing.schema_validation import JsonSchemaValidator, SchemaRegistry


def _closing_source_lock_payload(statement: str) -> dict[str, object]:
    return {
        "briefing_type": "closing_briefing",
        "source_refs": [{"source_id": "briefing_input"}],
        "delivery_policy": {"schedule_type": "regular"},
        "analyst_take": {
            "market_character": "근거 일치 여부를 우선하는 장마감",
            "core_judgment": statement,
            "liquidity_quality": "수급 판단은 명시된 근거만 사용한다.",
            "program_trade_view": "프로그램 매매는 이번 판단 근거에서 제외한다.",
            "risk_case": "근거가 달라지면 다음 거래일 판단도 달라질 수 있다.",
        },
        "telegram": {"max_parts": 4, "parts": [statement]},
    }


class QualityGateTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(__file__).resolve().parents[1]
        self.structured = load_json_file(
            self.root / "samples" / "expected" / "structured_briefing.sample.json"
        )
        self.evidence = load_json_file(
            self.root / "samples" / "expected" / "evidence_pack.sample.json"
        )

    def test_normal_sample_matches_expected_quality_review(self) -> None:
        review = evaluate_quality(self.structured, self.evidence)

        self.assertEqual(review["quality_score"], 94)
        self.assertEqual(review["professional_quality"]["score"], 98)
        self.assertTrue(review["professional_quality"]["passed"])
        self.assertEqual(review["status"], "send_with_review_recommended")
        self.assertEqual(review["delivery_decision"], "send")
        self.assertEqual(review["block_issues"], [])
        self.assertEqual(
            [issue["code"] for issue in review["warn_issues"]],
            ["source_tier_unrated_fixture"],
        )

    def test_quality_review_validates_against_schema(self) -> None:
        registry = SchemaRegistry(self.root / "schemas")
        validator = JsonSchemaValidator(registry)

        issues = validator.validate(
            evaluate_quality(self.structured, self.evidence),
            registry.load("quality-review.schema.json"),
        )

        self.assertEqual(issues, [])

    def test_detects_core_block_issues(self) -> None:
        structured = clone_structured_briefing(self.structured)
        structured["source_refs"] = []
        del structured["analyst_take"]
        structured["telegram"]["parts"].append("extra")
        structured["telegram"]["parts"].append("extra 2")
        structured["telegram"]["parts"][0] += "\n목표가 9999억원, 매수 추천"

        review = evaluate_quality(structured, self.evidence)
        codes = {issue["code"] for issue in review["block_issues"]}

        self.assertIn("missing_source_refs", codes)
        self.assertIn("missing_analyst_take", codes)
        self.assertIn("telegram_max_parts_exceeded", codes)
        self.assertIn("buy_sell_recommendation", codes)
        self.assertIn("price_target_or_stop_loss", codes)
        self.assertIn("unsupported_numbers", codes)
        self.assertEqual(review["delivery_decision"], "repair_then_send")

    def test_detects_raw_internal_labels(self) -> None:
        structured = clone_structured_briefing(self.structured)
        structured["telegram"]["parts"][0] += "\n확인 필요. 데이터 없음."

        review = evaluate_quality(structured, self.evidence)
        codes = {issue["code"] for issue in review["block_issues"]}

        self.assertIn("raw_needs_confirmation_label", codes)
        self.assertIn("raw_data_gap_label", codes)

    def test_closing_blocks_directional_flow_claims_without_verified_facts(self) -> None:
        structured = clone_structured_briefing(self.structured)
        structured["briefing_type"] = "closing_briefing"
        structured["analyst_take"]["core_judgment"] = (
            "외국인과 기관의 동반 매수와 프로그램 매수가 반도체에 집중됐다."
        )
        structured["telegram"]["parts"] = [
            "외국인과 기관의 동반 매수와 프로그램 매수가 반도체에 집중됐다."
        ]
        evidence = {
            "verified_facts": [],
            "confirmed_events": [],
            "needs_confirmation": [],
            "unsupported_items": [],
        }

        review = evaluate_quality(structured, evidence)
        codes = {issue["code"] for issue in review["block_issues"]}

        self.assertIn("unsupported_liquidity_direction", codes)
        self.assertEqual(review["delivery_decision"], "repair_then_send")

    def test_closing_blocks_program_direction_opposite_to_verified_fact(self) -> None:
        structured = {
            "briefing_type": "closing_briefing",
            "source_refs": [{"source_id": "krx_program_trade"}],
            "delivery_policy": {"schedule_type": "regular"},
            "analyst_take": {
                "market_character": "프로그램 매도 중심 마감 장세",
                "core_judgment": "프로그램 순매도 압력이 장마감 흐름을 약화했다.",
                "liquidity_quality": "프로그램 순매도 압력이 이어졌다.",
                "program_trade_view": "프로그램 순매도 방향이다.",
                "risk_case": "프로그램 매도 압력이 약해지면 흐름이 달라질 수 있다.",
            },
            "telegram": {
                "max_parts": 4,
                "parts": ["프로그램 순매도 압력이 장마감 흐름을 약화했다."],
            },
        }
        evidence = {
            "verified_facts": [
                {
                    "fact_id": "program_flow",
                    "text": "KOSPI 프로그램 매매는 순매수 방향이다.",
                    "numeric_values": [125_000_000_000],
                    "data_refs": [
                        "raw_data.liquidity_snapshot.program_trade.kospi_net_buy_krw"
                    ],
                }
            ],
            "confirmed_events": [],
            "needs_confirmation": [],
            "unsupported_items": [],
        }

        review = evaluate_quality(structured, evidence)
        codes = {issue["code"] for issue in review["block_issues"]}

        self.assertIn("unsupported_liquidity_direction", codes)

    def test_closing_allows_neutral_flow_verification_language_without_facts(
        self,
    ) -> None:
        structured = {
            "briefing_type": "closing_briefing",
            "source_refs": [{"source_id": "briefing_input"}],
            "delivery_policy": {"schedule_type": "regular"},
            "analyst_take": {
                "market_character": "다음 거래일 수급 검증을 우선하는 선택 장세",
                "core_judgment": (
                    "다음 거래일 첫 30분 외국인·기관 수급과 프로그램 매매 방향을 "
                    "가격과 거래대금 반응으로 검증한다."
                ),
                "liquidity_quality": (
                    "수급의 질은 외국인·기관 동행 여부와 시장 폭의 변화로 판단한다."
                ),
                "program_trade_view": (
                    "프로그램 매매는 현재 결론의 방향 근거로 사용하지 않는다."
                ),
                "risk_case": (
                    "첫 30분 가격 반응이 이어지지 않으면 개별 이벤트 변동성이 "
                    "커질 수 있다."
                ),
            },
            "telegram": {
                "max_parts": 4,
                "parts": [
                    "다음 거래일 첫 30분 외국인·기관 수급과 프로그램 매매 방향을 "
                    "가격과 거래대금 반응으로 검증합니다. 가격 반응이 이어지지 "
                    "않으면 개별 이벤트 장세로 좁혀 봅니다."
                ],
            },
        }
        evidence = {
            "verified_facts": [],
            "confirmed_events": [],
            "needs_confirmation": [],
            "unsupported_items": [],
        }

        review = evaluate_quality(structured, evidence)
        codes = {issue["code"] for issue in review["block_issues"]}

        self.assertNotIn("unsupported_liquidity_direction", codes)

    def test_closing_blocks_detailed_investor_and_etf_claims_without_facts(
        self,
    ) -> None:
        statement = (
            "금융투자와 기금의 순매수, AI 반도체 ETF 순유입이 마감을 지지했다."
        )
        structured = _closing_source_lock_payload(statement)
        evidence = {
            "verified_facts": [],
            "confirmed_events": [],
            "needs_confirmation": [],
            "unsupported_items": [],
        }

        review = evaluate_quality(structured, evidence)
        codes = {issue["code"] for issue in review["block_issues"]}

        self.assertIn("unsupported_liquidity_direction", codes)

    def test_closing_blocks_detailed_investor_direction_opposite_to_fact(
        self,
    ) -> None:
        structured = _closing_source_lock_payload(
            "금융투자 순매도가 장마감 흐름을 압박했다."
        )
        evidence = {
            "verified_facts": [
                {
                    "fact_id": "financial_investment_flow",
                    "text": "금융투자는 KOSPI에서 순매수였다.",
                    "numeric_values": [210_000_000],
                    "data_refs": [
                        "raw_data.liquidity_snapshot.financial_investment_flow.kospi_net_buy_krw"
                    ],
                }
            ],
            "confirmed_events": [],
            "needs_confirmation": [],
            "unsupported_items": [],
        }

        review = evaluate_quality(structured, evidence)
        codes = {issue["code"] for issue in review["block_issues"]}

        self.assertIn("unsupported_liquidity_direction", codes)

    def test_closing_blocks_etf_direction_opposite_to_confirmed_fact(self) -> None:
        structured = _closing_source_lock_payload(
            "AI 반도체 ETF 순유출이 장마감 흐름을 압박했다."
        )
        evidence = {
            "verified_facts": [
                {
                    "fact_id": "etf_flow",
                    "text": "AI 반도체 ETF는 순유입이었다.",
                    "numeric_values": [96_000_000_000],
                    "data_refs": [
                        "raw_data.liquidity_snapshot.etf_theme_flows.0.net_flow_krw"
                    ],
                }
            ],
            "confirmed_events": [],
            "needs_confirmation": [],
            "unsupported_items": [],
        }

        review = evaluate_quality(structured, evidence)
        codes = {issue["code"] for issue in review["block_issues"]}

        self.assertIn("unsupported_liquidity_direction", codes)

    def test_closing_blocks_market_specific_claim_when_axis_is_mixed(self) -> None:
        structured = _closing_source_lock_payload(
            "외국인은 KOSPI에서 순매도해 장마감 흐름을 압박했다."
        )
        evidence = {
            "verified_facts": [
                {
                    "fact_id": "foreign_flow",
                    "text": "외국인은 KOSPI 순매수, KOSDAQ 순매도였다.",
                    "numeric_values": [100_000_000_000, -50_000_000_000],
                    "data_refs": [
                        "raw_data.liquidity_snapshot.foreign_flow.kospi_net_buy_krw",
                        "raw_data.liquidity_snapshot.foreign_flow.kosdaq_net_buy_krw",
                    ],
                }
            ],
            "confirmed_events": [],
            "needs_confirmation": [],
            "unsupported_items": [],
        }

        review = evaluate_quality(structured, evidence)
        codes = {issue["code"] for issue in review["block_issues"]}

        self.assertIn("unsupported_liquidity_direction", codes)

    def test_closing_blocks_opposite_actor_claim_in_compound_sentence(self) -> None:
        structured = _closing_source_lock_payload(
            "외국인 순매도와 기관 순매수가 장마감까지 이어졌다."
        )
        evidence = {
            "verified_facts": [
                {
                    "fact_id": "foreign_flow",
                    "numeric_values": [100_000_000_000],
                    "data_refs": [
                        "raw_data.liquidity_snapshot.foreign_flow.kospi_net_buy_krw"
                    ],
                },
                {
                    "fact_id": "institution_flow",
                    "numeric_values": [80_000_000_000],
                    "data_refs": [
                        "raw_data.liquidity_snapshot.institution_flow.kospi_net_buy_krw"
                    ],
                },
            ],
            "confirmed_events": [],
            "needs_confirmation": [],
            "unsupported_items": [],
        }

        review = evaluate_quality(structured, evidence)
        codes = {issue["code"] for issue in review["block_issues"]}

        self.assertIn("unsupported_liquidity_direction", codes)

    def test_closing_preserves_kospi_context_across_compound_clauses(self) -> None:
        structured = _closing_source_lock_payload(
            "외국인은 KOSPI에서 순매수, 기관은 순매수, 프로그램도 순매수였다."
        )
        evidence = {
            "verified_facts": [
                {
                    "fact_id": "foreign_flow",
                    "numeric_values": [100_000_000_000, -50_000_000_000],
                    "data_refs": [
                        "raw_data.liquidity_snapshot.foreign_flow.kospi_net_buy_krw",
                        "raw_data.liquidity_snapshot.foreign_flow.kosdaq_net_buy_krw",
                    ],
                },
                {
                    "fact_id": "institution_flow",
                    "numeric_values": [80_000_000_000, -10_000_000_000],
                    "data_refs": [
                        "raw_data.liquidity_snapshot.institution_flow.kospi_net_buy_krw",
                        "raw_data.liquidity_snapshot.institution_flow.kosdaq_net_buy_krw",
                    ],
                },
                {
                    "fact_id": "program_flow",
                    "numeric_values": [70_000_000_000, -20_000_000_000],
                    "data_refs": [
                        "raw_data.liquidity_snapshot.program_trade.kospi_net_buy_krw",
                        "raw_data.liquidity_snapshot.program_trade.kosdaq_net_buy_krw",
                    ],
                },
            ],
            "confirmed_events": [],
            "needs_confirmation": [],
            "unsupported_items": [],
        }

        review = evaluate_quality(structured, evidence)
        codes = {issue["code"] for issue in review["block_issues"]}

        self.assertNotIn("unsupported_liquidity_direction", codes)

    def test_closing_allows_explicit_mixed_market_directions(self) -> None:
        structured = _closing_source_lock_payload(
            "외국인은 KOSPI에서 순매수, KOSDAQ에서 순매도였다."
        )
        evidence = {
            "verified_facts": [
                {
                    "fact_id": "foreign_flow",
                    "numeric_values": [100_000_000_000, -50_000_000_000],
                    "data_refs": [
                        "raw_data.liquidity_snapshot.foreign_flow.kospi_net_buy_krw",
                        "raw_data.liquidity_snapshot.foreign_flow.kosdaq_net_buy_krw",
                    ],
                }
            ],
            "confirmed_events": [],
            "needs_confirmation": [],
            "unsupported_items": [],
        }

        review = evaluate_quality(structured, evidence)
        codes = {issue["code"] for issue in review["block_issues"]}

        self.assertNotIn("unsupported_liquidity_direction", codes)

    def test_closing_blocks_theme_specific_etf_claim_when_axis_is_mixed(self) -> None:
        structured = _closing_source_lock_payload(
            "AI 반도체 ETF 순유출이 장마감 흐름을 압박했다."
        )
        evidence = {
            "verified_facts": [
                {
                    "fact_id": "ai_etf_flow",
                    "text": "AI 반도체 ETF는 순유입이었다.",
                    "numeric_values": [96_000_000_000],
                    "data_refs": [
                        "raw_data.liquidity_snapshot.etf_theme_flows.0.net_flow_krw"
                    ],
                },
                {
                    "fact_id": "battery_etf_flow",
                    "text": "2차전지 ETF는 순유출이었다.",
                    "numeric_values": [-42_000_000_000],
                    "data_refs": [
                        "raw_data.liquidity_snapshot.etf_theme_flows.1.net_flow_krw"
                    ],
                },
            ],
            "confirmed_events": [],
            "needs_confirmation": [],
            "unsupported_items": [],
        }

        review = evaluate_quality(structured, evidence)
        codes = {issue["code"] for issue in review["block_issues"]}

        self.assertIn("unsupported_liquidity_direction", codes)

    def test_closing_blocks_asserted_flow_claim_containing_case_marker(self) -> None:
        structured = _closing_source_lock_payload(
            "외국인 순매수가 이어진 경우로 해석된다."
        )
        evidence = {
            "verified_facts": [],
            "confirmed_events": [],
            "needs_confirmation": [],
            "unsupported_items": [],
        }

        review = evaluate_quality(structured, evidence)
        codes = {issue["code"] for issue in review["block_issues"]}

        self.assertIn("unsupported_liquidity_direction", codes)

    def test_detects_core_block_issues_in_final_briefing_parts(self) -> None:
        final_briefing = {
            "briefing_type": self.structured["briefing_type"],
            "title": "Final preview",
            "prompt_profile": final_writing_prompt_for(self.structured["briefing_type"]),
            "max_parts": 2,
            "parts": [
                "확인 필요. 데이터 없음. 목표가 9999원, 매수 추천 표현이 포함됐다."
            ],
        }

        review = evaluate_quality(
            self.structured,
            self.evidence,
            final_briefing=final_briefing,
            require_phase5_artifacts=True,
        )
        codes = {issue["code"] for issue in review["block_issues"]}

        self.assertIn("raw_needs_confirmation_label", codes)
        self.assertIn("raw_data_gap_label", codes)
        self.assertIn("price_target_or_stop_loss", codes)
        self.assertIn("buy_sell_recommendation", codes)
        self.assertIn("unsupported_numbers", codes)

    def test_blocks_unsupported_event_causality_in_final_text(self) -> None:
        final_briefing = {
            "briefing_type": "closing_briefing",
            "title": "장마감 브리핑",
            "prompt_profile": final_writing_prompt_for("closing_briefing"),
            "max_parts": 4,
            "parts": ["공식 확인된 삼성전자 IR이 오늘 시장 구조에 영향을 줬다."],
        }

        review = evaluate_quality(
            self.structured,
            self.evidence,
            final_briefing=final_briefing,
        )
        codes = {issue["code"] for issue in review["block_issues"]}

        self.assertIn("unsupported_event_causality", codes)

    def test_blocks_unconfirmed_headline_numeric_replay_in_final_text(self) -> None:
        evidence = json.loads(json.dumps(self.evidence, ensure_ascii=False))
        evidence["needs_confirmation"] = [
            {
                "event_id": "news:unconfirmed-index-drop",
                "headline": "코스피 7000·코스닥 800 무너짐",
                "verification_status": "needs_confirmation",
            }
        ]
        final_briefing = {
            "briefing_type": "closing_briefing",
            "title": "장마감 브리핑",
            "prompt_profile": final_writing_prompt_for("closing_briefing"),
            "max_parts": 4,
            "parts": ["일부 뉴스는 코스피 7000·코스닥 800 무너짐을 전했다."],
        }

        review = evaluate_quality(
            self.structured,
            evidence,
            final_briefing=final_briefing,
        )
        codes = {issue["code"] for issue in review["block_issues"]}

        self.assertIn("unconfirmed_headline_numeric_replay", codes)

    def test_allows_event_causality_explicitly_supported_by_judgment_ref(self) -> None:
        structured = clone_structured_briefing(self.structured)
        structured["judgment_refs"].append(
            {
                "judgment_id": "confirmed_ir_effect",
                "statement": "삼성전자 IR이 오늘 시장 구조에 영향을 줬다.",
            }
        )
        final_briefing = {
            "briefing_type": "closing_briefing",
            "title": "장마감 브리핑",
            "prompt_profile": final_writing_prompt_for("closing_briefing"),
            "max_parts": 4,
            "parts": ["삼성전자 IR이 오늘 시장 구조에 영향을 줬다."],
        }

        review = evaluate_quality(
            structured,
            self.evidence,
            final_briefing=final_briefing,
        )
        codes = {issue["code"] for issue in review["block_issues"]}

        self.assertNotIn("unsupported_event_causality", codes)

    def test_allows_unconfirmed_headline_without_numeric_replay(self) -> None:
        evidence = json.loads(json.dumps(self.evidence, ensure_ascii=False))
        evidence["needs_confirmation"] = [
            {
                "event_id": "news:unconfirmed-index-drop",
                "headline": "코스피 7000·코스닥 800 무너짐",
                "verification_status": "needs_confirmation",
            }
        ]
        final_briefing = {
            "briefing_type": "closing_briefing",
            "title": "장마감 브리핑",
            "prompt_profile": final_writing_prompt_for("closing_briefing"),
            "max_parts": 4,
            "parts": ["지수 급락 보도는 후속 공시와 거래대금 반응으로 검증한다."],
        }

        review = evaluate_quality(
            self.structured,
            evidence,
            final_briefing=final_briefing,
        )
        codes = {issue["code"] for issue in review["block_issues"]}

        self.assertNotIn("unconfirmed_headline_numeric_replay", codes)

    def test_detects_afternoon_source_gap_and_portfolio_action_in_final_text(self) -> None:
        final_briefing = {
            "briefing_type": "afternoon_briefing",
            "title": "Final preview",
            "prompt_profile": final_writing_prompt_for("afternoon_briefing"),
            "max_parts": 3,
            "parts": [
                "KRX 공식 수급 및 투자자별 거래 실적 데이터의 수집 제한과 수급 데이터 공백이 이어진다. "
                "무리한 추격 매수보다는 현금 비중을 유지하는 보수적 접근이 필요하다."
            ],
        }

        review = evaluate_quality(
            self.structured,
            self.evidence,
            final_briefing=final_briefing,
            require_phase5_artifacts=True,
        )
        codes = {issue["code"] for issue in review["block_issues"]}

        self.assertIn("raw_data_gap_label", codes)
        self.assertIn("buy_sell_recommendation", codes)

    def test_detects_issues_in_narrative_pdf_and_web_text(self) -> None:
        structured = clone_structured_briefing(self.structured)
        structured["narrative_blocks"][0]["text"] += "\n추가로 9999억원 유입이 확인됩니다."
        structured["pdf"]["sections"].append(
            {"title": "PDF 전략", "lines": ["목표가 언급은 금지됩니다."]}
        )
        structured["web"] = {"summary": "확인 필요"}

        review = evaluate_quality(structured, self.evidence)
        codes = {issue["code"] for issue in review["block_issues"]}

        self.assertIn("unsupported_numbers", codes)
        self.assertIn("price_target_or_stop_loss", codes)
        self.assertIn("raw_needs_confirmation_label", codes)

    def test_non_regular_delivery_requires_trigger_and_score(self) -> None:
        self.assertEqual(
            delivery_decision_for(
                schedule_type="non_regular",
                quality_score=95,
                has_unresolved_block=False,
                conditional_trigger=None,
            ),
            "do_not_send",
        )
        self.assertEqual(
            delivery_decision_for(
                schedule_type="non_regular",
                quality_score=85,
                has_unresolved_block=False,
                conditional_trigger="trigger",
            ),
            "send",
        )

    def test_threshold_statuses_match_quality_cases(self) -> None:
        cases = load_json_file(
            self.root / "samples" / "quality_cases" / "quality_cases.index.json"
        )["cases"]
        threshold_case = next(c for c in cases if c["case_id"] == "case_14_quality_score_thresholds")
        result = quality_case_result(threshold_case)
        actual = result["thresholds"]

        for expected, observed in zip(threshold_case["thresholds"], actual, strict=True):
            self.assertEqual(observed["status"], expected["expected_status"])
            self.assertEqual(
                observed["regular_delivery_decision"],
                expected["regular_delivery_decision"],
            )
            self.assertEqual(
                observed["non_regular_delivery_decision"],
                expected["non_regular_delivery_decision"],
            )

        self.assertEqual(quality_status_for_score(69), "blocked")
        self.assertEqual(quality_status_for_score(85), "send_with_review_recommended")
        self.assertEqual(quality_status_for_score(95), "auto_send_possible")

    def test_quality_review_cli_writes_output(self) -> None:
        with TemporaryDirectory() as temp_dir:
            with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
                code = main(
                    [
                        "quality-review",
                        "--structured",
                        "samples/expected/structured_briefing.sample.json",
                        "--evidence",
                        "samples/expected/evidence_pack.sample.json",
                        "--output-dir",
                        temp_dir,
                    ]
                )
            quality_path = (
                Path(temp_dir)
                / "2026-06-03"
                / "morning_intraday_briefing"
                / "quality_review.json"
            )
            review = json.loads(quality_path.read_text(encoding="utf-8"))

        self.assertEqual(code, 0)
        self.assertEqual(review["status"], "send_with_review_recommended")


if __name__ == "__main__":
    unittest.main()
