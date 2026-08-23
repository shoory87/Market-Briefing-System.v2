from pathlib import Path
from tempfile import TemporaryDirectory
import copy
import json
import unittest

from market_briefing.analyst_memo import (
    _briefing_memo_contract,
    _ground_after_hours_live_memo,
    build_analyst_memo,
)
from market_briefing.analyst_review import (
    _normalize_advisory_review_false_positives,
    build_analyst_review_prompt,
)
from market_briefing.config import RuntimeConfig
from market_briefing.event_clustering import build_event_clusters
from market_briefing.evidence_pack import generate_evidence_pack
from market_briefing.final_writer import (
    FinalBriefingError,
    build_final_briefing,
    final_briefing_issue_codes,
    final_writing_prompt_for,
    _final_writing_contract,
    _polish_part,
)
from market_briefing.final_source_guard import final_source_guard_issue_codes
from market_briefing.fixture import load_fixture
from market_briefing.jsonio import load_json_file
from market_briefing.master_context import build_master_context
from market_briefing.pipeline import run_briefing_pipeline
from market_briefing.quality_gate import evaluate_quality
from market_briefing.renderer.telegram import render_final_telegram_preview
from market_briefing.routing import load_model_routing
from market_briefing.schema_validation import JsonSchemaValidator, SchemaRegistry
from market_briefing.structured_briefing import build_structured_briefing


class Phase5PipelineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(__file__).resolve().parents[1]
        self.fixture = load_fixture(self.root / "fixtures" / "intraday_sample_input.json")
        self.evidence = generate_evidence_pack(self.fixture)
        self.master_context = build_master_context(project_root=self.root, fixture=self.fixture)
        self.event_clusters = build_event_clusters(
            fixture=self.fixture,
            evidence_pack=self.evidence,
        )
        self.structured = build_structured_briefing(
            self.fixture,
            self.evidence,
            load_json_file(self.root / "samples" / "expected" / "analysis_output.sample.json"),
        )
        self.analyst_memo = build_analyst_memo(
            master_context=self.master_context,
            evidence_pack=self.evidence,
            event_clusters=self.event_clusters,
            structured_briefing=self.structured,
        )

    def test_pipeline_writes_phase5_artifacts_and_uses_final_briefing_preview(self) -> None:
        runtime = RuntimeConfig.load(self.root, env_file=self.root / ".env.missing")
        routing = load_model_routing(self.root / "configs" / "model_routing.example.json")
        with TemporaryDirectory() as temp_dir:
            summary = run_briefing_pipeline(
                project_root=self.root,
                fixture_path=self.root / "fixtures" / "intraday_sample_input.json",
                runtime=runtime,
                routing=routing,
                output_dir=Path(temp_dir),
                llm_mode="sample",
            )
            run_dir = Path(summary["run_dir"])
            final_briefing = json.loads(
                (run_dir / "final_briefing.json").read_text(encoding="utf-8")
            )
            preview = (run_dir / "telegram_preview.txt").read_text(encoding="utf-8")
            master_exists = (run_dir / "master_context.json").exists()
            clusters_exists = (run_dir / "event_clusters.json").exists()
            memo_exists = (run_dir / "analyst_memo.json").exists()

            self.assertTrue(master_exists)
            self.assertTrue(clusters_exists)
            self.assertTrue(memo_exists)
            self.assertIn(final_briefing["parts"][0].splitlines()[0], preview)
            self.assertEqual(summary["telegram_parts"], len(final_briefing["parts"]))

    def test_event_clustering_deduplicates_same_event_cluster(self) -> None:
        fixture_data = copy.deepcopy(self.fixture.data)
        duplicate = copy.deepcopy(fixture_data["raw_data"]["events"][0])
        duplicate["event_id"] = "event_001_dup"
        duplicate["source"] = "fixture_duplicate_feed"
        fixture_data["raw_data"]["events"].append(duplicate)

        with TemporaryDirectory() as temp_dir:
            fixture_path = Path(temp_dir) / "duplicate_fixture.json"
            fixture_path.write_text(
                json.dumps(fixture_data, ensure_ascii=False),
                encoding="utf-8",
            )
            fixture = load_fixture(fixture_path)
            evidence = generate_evidence_pack(fixture)
            clusters = build_event_clusters(fixture=fixture, evidence_pack=evidence)

        self.assertEqual(clusters["dedupe_summary"]["input_event_count"], 3)
        self.assertEqual(clusters["dedupe_summary"]["cluster_count"], 2)
        self.assertEqual(clusters["dedupe_summary"]["duplicates_removed"], 1)
        self.assertEqual(clusters["clusters"][0]["event_ids"], ["event_001", "event_001_dup"])

    def test_event_clustering_uses_canonical_news_key_before_scoring(self) -> None:
        fixture_data = copy.deepcopy(self.fixture.data)
        fixture_data["raw_data"]["events"][0]["canonical_event_key"] = "same-policy-event"
        duplicate = copy.deepcopy(fixture_data["raw_data"]["events"][0])
        duplicate["event_id"] = "event_001_google"
        duplicate["headline"] = "Different headline for the same policy event"
        duplicate["source_id"] = "google_news_rss"
        duplicate["canonical_event_key"] = "same-policy-event"
        fixture_data["raw_data"]["events"].append(duplicate)

        with TemporaryDirectory() as temp_dir:
            fixture_path = Path(temp_dir) / "canonical_fixture.json"
            fixture_path.write_text(
                json.dumps(fixture_data, ensure_ascii=False),
                encoding="utf-8",
            )
            fixture = load_fixture(fixture_path)
            evidence = generate_evidence_pack(fixture)
            clusters = build_event_clusters(fixture=fixture, evidence_pack=evidence)

        self.assertEqual(clusters["dedupe_summary"]["duplicates_removed"], 1)
        self.assertIn("event_001_google", clusters["clusters"][0]["event_ids"])

    def test_confirmed_replacement_hides_discovery_only_wire_reference(self) -> None:
        fixture_data = copy.deepcopy(self.fixture.data)
        fixture_data["raw_data"]["events"].extend(
            [
                {
                    "event_id": "event_wire_signal",
                    "headline": "Wire report: chip policy risk rises",
                    "source": "Reuters",
                    "source_tier": "B",
                    "verification_status": "confirmed",
                    "event_type": "news",
                    "canonical_event_key": "chip-policy-risk",
                    "content_policy": "headline_summary_link_only",
                },
                {
                    "event_id": "event_dart_replacement",
                    "headline": "회사 반도체 투자계획 공시",
                    "source": "open_dart",
                    "source_tier": "S",
                    "verification_status": "confirmed",
                    "event_type": "disclosure",
                    "canonical_event_key": "chip-policy-risk",
                    "content_policy": "filing_metadata_only",
                },
            ]
        )

        with TemporaryDirectory() as temp_dir:
            fixture_path = Path(temp_dir) / "replacement_fixture.json"
            fixture_path.write_text(
                json.dumps(fixture_data, ensure_ascii=False),
                encoding="utf-8",
            )
            fixture = load_fixture(fixture_path)
            evidence = generate_evidence_pack(fixture)
            clusters = build_event_clusters(fixture=fixture, evidence_pack=evidence)
            structured = build_structured_briefing(
                fixture,
                evidence,
                load_json_file(
                    self.root / "samples" / "expected" / "analysis_output.sample.json"
                ),
            )

        replacement_cluster = next(
            cluster
            for cluster in clusters["clusters"]
            if "event_wire_signal" in cluster["event_ids"]
        )
        sources = {ref["source"] for ref in structured["source_refs"]}

        self.assertEqual(replacement_cluster["cluster_title"], "회사 반도체 투자계획 공시")
        self.assertIn("open_dart", sources)
        self.assertNotIn("Reuters", sources)

    def test_discovery_only_cluster_uses_generic_subscriber_safe_context(self) -> None:
        fixture_data = copy.deepcopy(self.fixture.data)
        fixture_data["raw_data"]["events"].append(
            {
                "event_id": "event_wire_only",
                "headline": "Wire report: unconfirmed policy risk",
                "source": "Reuters",
                "source_tier": "B",
                "verification_status": "needs_confirmation",
                "event_type": "news",
                "canonical_event_key": "wire-only-policy-risk",
                "content_policy": "headline_summary_link_only",
            }
        )

        with TemporaryDirectory() as temp_dir:
            fixture_path = Path(temp_dir) / "wire_only_fixture.json"
            fixture_path.write_text(
                json.dumps(fixture_data, ensure_ascii=False),
                encoding="utf-8",
            )
            fixture = load_fixture(fixture_path)
            evidence = generate_evidence_pack(fixture)
            clusters = build_event_clusters(fixture=fixture, evidence_pack=evidence)

        discovery_cluster = next(
            cluster
            for cluster in clusters["clusters"]
            if "event_wire_only" in cluster["event_ids"]
        )

        self.assertEqual(
            discovery_cluster["cluster_title"],
            "외부 보도 기반 시장 관찰 재료",
        )
        self.assertEqual(discovery_cluster["dominant_theme"], "외부 이벤트")
        self.assertEqual(discovery_cluster["source_refs"], [])

    def test_event_cluster_score_requires_rationale_in_quality_gate(self) -> None:
        clusters = copy.deepcopy(self.event_clusters)
        clusters["clusters"][0]["impact_rationale"] = ""
        final_briefing = build_final_briefing(
            master_context=self.master_context,
            event_clusters=self.event_clusters,
            analyst_memo=self.analyst_memo,
            structured_briefing=self.structured,
        )

        review = evaluate_quality(
            self.structured,
            self.evidence,
            master_context=self.master_context,
            event_clusters=clusters,
            analyst_memo=self.analyst_memo,
            final_briefing=final_briefing,
            require_phase5_artifacts=True,
        )

        warn_codes = [issue["code"] for issue in review["warn_issues"]]
        self.assertIn("cluster_score_without_rationale", warn_codes)

    def test_final_writer_requires_analyst_memo_before_final_writing(self) -> None:
        with self.assertRaises(FinalBriefingError):
            build_final_briefing(
                master_context=self.master_context,
                event_clusters=self.event_clusters,
                analyst_memo=None,
                structured_briefing=self.structured,
            )

    def test_final_prompt_profiles_are_briefing_specific(self) -> None:
        self.assertNotEqual(
            final_writing_prompt_for("morning_briefing"),
            final_writing_prompt_for("afternoon_briefing"),
        )
        self.assertNotEqual(
            final_writing_prompt_for("afternoon_briefing"),
            final_writing_prompt_for("after_hours_briefing"),
        )

    def test_strategy_final_writing_contracts_are_briefing_specific(self) -> None:
        expectations = {
            "closing_briefing": [
                "closing market structure",
                "what matters for the next trading day",
                "tomorrow checkpoints",
            ],
            "weekly_strategy_report": [
                "weekly market structure",
                "sector rotation summary",
                "next week priority",
            ],
            "monthly_strategy_report": [
                "monthly market structure",
                "industry cycle view",
                "capital flow view",
            ],
        }

        for briefing_type, tokens in expectations.items():
            with self.subTest(briefing_type=briefing_type):
                text = json.dumps(_final_writing_contract(briefing_type), ensure_ascii=False)
                for token in tokens:
                    self.assertIn(token, text)
                self.assertNotEqual(
                    _final_writing_contract(briefing_type),
                    _final_writing_contract("morning_briefing"),
                )

    def test_closing_final_contract_locks_numeric_and_flow_polarity(self) -> None:
        contract = _final_writing_contract("closing_briefing")

        self.assertEqual(
            contract.get("fact_lock"),
            {
                "preserve_numeric_expressions_verbatim": True,
                "forbid_unverified_etf_direction": True,
                "preserve_risk_polarity": True,
                "forbid_unreferenced_causality": True,
            },
        )

    def test_afternoon_final_contract_requires_decisive_first_sentence(self) -> None:
        contract = _final_writing_contract("afternoon_briefing")
        contract_text = json.dumps(contract, ensure_ascii=False)

        self.assertIn("first sentence", contract["opening"])
        self.assertIn("valid, partially valid, or damaged", contract["opening"])
        self.assertIn("driver", contract["opening"])
        self.assertIn("close implication", contract["opening"])
        self.assertIn("Do not open with a neutral summary", contract_text)
        self.assertIn("morning scenario verdict", contract_text)

    def test_after_hours_final_contract_locks_trigger_materiality_and_flow_facts(self) -> None:
        contract = _final_writing_contract("after_hours_briefing")

        self.assertEqual(
            contract["trigger_policy"],
            {
                "require_source_backed": True,
                "minimum_scope": "market_or_sector_material",
                "company_specific_default": "no_trigger_unless_systemic_linkage",
            },
        )
        self.assertEqual(
            contract["fact_lock"],
            {
                "forbid_unsupported_liquidity_direction": True,
                "forbid_unsupported_program_trade_direction": True,
                "forbid_unreferenced_industry_linkage": True,
            },
        )
        self.assertIn("conditional risk trigger", contract["must_include"])

    def test_after_hours_memo_contract_preserves_conditional_send_boundary(self) -> None:
        contract = _briefing_memo_contract("after_hours_briefing")

        self.assertEqual(
            contract["trigger_policy"]["minimum_scope"],
            "market_or_sector_material",
        )
        self.assertTrue(contract["fact_lock"]["forbid_unsupported_flow_claims"])
        self.assertIn(
            "Treat a company-specific disclosure as no trigger unless the evidence links it to market-wide or sector-wide strategy.",
            contract["final_writer_instructions"],
        )

    def test_after_hours_live_memo_falls_back_to_locked_baseline_without_market_facts(
        self,
    ) -> None:
        baseline = {
            "schema_version": "analyst_memo.v1",
            "as_of_kst": "2026-07-20 20:20",
            "briefing_type": "after_hours_briefing",
            "facts_locked": True,
            "market_read": "공식 정책 변화가 내일 확인 순서를 바꾸는지 판단한다.",
            "liquidity_read": "시간외 수급 방향은 다음 세션 반응으로 검증한다.",
            "event_cluster_read": "공식 정책 사건을 시장 범위 기준으로 묶었다.",
            "scenario_notes": ["시장 전체 파급 여부를 확인한다."],
            "risk_notes": ["실제 반응이 약해지면 트리거 판단도 약화된다."],
            "final_writer_instructions": ["근거가 있는 사건 판단만 쓴다."],
            "evidence_constraints": ["새 사실을 만들지 않는다."],
            "referenced_cluster_ids": ["cluster_001"],
            "referenced_judgment_ids": ["market_character"],
        }
        generated = {
            **baseline,
            "market_read": "Immediate after-market reaction remains subdued.",
            "liquidity_read": "Verified flows show no liquidity stress.",
            "event_cluster_read": "The regulatory event is market-wide.",
            "scenario_notes": ["Current volatility is limited."],
            "risk_notes": ["No liquidity stress is visible."],
            "final_writer_instructions": ["State that NXT volatility is limited."],
        }

        grounded = _ground_after_hours_live_memo(
            generated,
            baseline=baseline,
            evidence_pack={
                "verified_facts": [],
                "confirmed_events": [],
            },
        )

        self.assertEqual(grounded, baseline)

    def test_after_hours_baseline_memo_uses_selected_trigger_not_unrelated_top_cluster(
        self,
    ) -> None:
        memo = build_analyst_memo(
            master_context={},
            evidence_pack={
                "as_of_kst": "2026-07-20 20:20",
                "briefing_type": "after_hours_briefing",
            },
            event_clusters={
                "clusters": [
                    {
                        "cluster_id": "cluster_001",
                        "canonical_title": "상장적격성 실질심사 관련 안내",
                        "impact_score": 99,
                    }
                ]
            },
            structured_briefing={
                "briefing_type": "after_hours_briefing",
                "one_line": "정책 변화의 내일 영향 범위를 판단한다.",
                "market_character": "장후 정책 이벤트 점검 구간",
                "analyst_take": {
                    "market_character": "장후 정책 이벤트 점검 구간",
                    "core_judgment": "정책 변화의 내일 영향 범위를 판단한다.",
                    "after_hours_trigger": "단일종목 레버리지 ETF 정책 변화",
                },
                "judgment_refs": [],
                "risk_notes": [],
            },
        )

        self.assertIn("단일종목 레버리지 ETF 정책 변화", memo["event_cluster_read"])
        self.assertNotIn("상장적격성", memo["event_cluster_read"])

    def test_after_hours_final_source_guard_rejects_unverified_nxt_and_macro_state(
        self,
    ) -> None:
        final_briefing = {
            "parts": [
                (
                    "NXT 거래 흐름은 제한적이며 변동성 확대 신호는 미미하다. "
                    "미국 국채 금리와 달러 환율 변동성은 존재하지만 "
                    "한국 증시 영향은 제한적이다."
                )
            ]
        }
        structured = {
            "briefing_type": "after_hours_briefing",
            "judgment_refs": [],
        }
        evidence = {
            "verified_facts": [],
            "confirmed_events": [],
            "needs_confirmation": [],
        }

        codes = final_source_guard_issue_codes(
            final_briefing=final_briefing,
            structured_briefing=structured,
            evidence_pack=evidence,
        )

        self.assertIn("unsupported_after_hours_nxt_state", codes)
        self.assertIn("unsupported_after_hours_macro_state", codes)

    def test_after_hours_final_source_guard_rejects_unverified_flow_state(
        self,
    ) -> None:
        codes = final_source_guard_issue_codes(
            final_briefing={
                "parts": ["외국인과 기관 수급은 안정적이어서 시장 충격은 제한적이다."]
            },
            structured_briefing={
                "briefing_type": "after_hours_briefing",
                "judgment_refs": [],
            },
            evidence_pack={
                "verified_facts": [],
                "confirmed_events": [],
                "needs_confirmation": [],
            },
        )

        self.assertIn("unsupported_after_hours_flow_state", codes)

    def test_after_hours_final_source_guard_rejects_unverified_capital_movement_forecast(
        self,
    ) -> None:
        codes = final_source_guard_issue_codes(
            final_briefing={
                "parts": ["관련 섹터 내 제한적 자금 이동에 그칠 전망이다."]
            },
            structured_briefing={
                "briefing_type": "after_hours_briefing",
                "judgment_refs": [],
            },
            evidence_pack={
                "verified_facts": [],
                "confirmed_events": [],
                "needs_confirmation": [],
            },
        )

        self.assertIn("unsupported_after_hours_flow_state", codes)

    def test_after_hours_final_source_guard_allows_observation_only_checks(self) -> None:
        final_briefing = {
            "parts": [
                (
                    "NXT 반응은 실제 체결과 거래대금 변화로 검증한다. "
                    "미국 선물·환율·금리 변화가 시간외 트리거와 충돌하는지는 "
                    "장전까지 관찰한다."
                )
            ]
        }
        structured = {
            "briefing_type": "after_hours_briefing",
            "judgment_refs": [],
        }
        evidence = {
            "verified_facts": [],
            "confirmed_events": [],
            "needs_confirmation": [],
        }

        codes = final_source_guard_issue_codes(
            final_briefing=final_briefing,
            structured_briefing=structured,
            evidence_pack=evidence,
        )

        self.assertNotIn("unsupported_after_hours_nxt_state", codes)
        self.assertNotIn("unsupported_after_hours_macro_state", codes)

    def test_final_writer_corrects_nxt_index_terminology(self) -> None:
        self.assertEqual(
            _polish_part("NXT 지수의 시간외 체결을 확인한다."),
            "NXT 시장의 시간외 체결을 확인한다.",
        )

    def test_final_writer_removes_prompt_hint_parenthetical_from_delivery_text(
        self,
    ) -> None:
        self.assertEqual(
            _polish_part(
                "거래대금이 둔화하거나 프로그램 매매가 약해지면"
                "(약해지면, 둔화, 전환) 우선순위는 방어적으로 전환될 수 있다."
            ),
            (
                "거래대금이 둔화하거나 프로그램 매매가 약해지면 "
                "우선순위는 방어적으로 전환될 수 있다."
            ),
        )

    def test_strategy_analyst_memo_contains_briefing_specific_writer_instructions(self) -> None:
        expectations = {
            "fixtures/closing_sample_input.json": "final market verdict",
            "fixtures/weekly_strategy_sample_input.json": "weekly structure",
            "fixtures/monthly_strategy_sample_input.json": "monthly structure",
        }

        for fixture_path, expected_text in expectations.items():
            with self.subTest(fixture_path=fixture_path):
                fixture = load_fixture(self.root / fixture_path)
                evidence = generate_evidence_pack(fixture)
                master_context = build_master_context(project_root=self.root, fixture=fixture)
                event_clusters = build_event_clusters(
                    fixture=fixture,
                    evidence_pack=evidence,
                )
                structured = build_structured_briefing(
                    fixture,
                    evidence,
                    fixture.data["expected_analysis_output"],
                )
                memo = build_analyst_memo(
                    master_context=master_context,
                    evidence_pack=evidence,
                    event_clusters=event_clusters,
                    structured_briefing=structured,
                )

                instructions = "\n".join(memo["final_writer_instructions"])
                self.assertIn(expected_text, instructions)

    def test_structured_briefing_rewrites_raw_internal_labels_in_delivery_fields(self) -> None:
        fixture = load_fixture(self.root / "fixtures" / "weekly_strategy_sample_input.json")
        evidence = generate_evidence_pack(fixture)
        analysis = copy.deepcopy(fixture.data["expected_analysis_output"])
        analysis["analyst_take"]["market_character"] = (
            "이번 주 시장은 정책 이벤트와 매크로 변수에 따라 분산 수급 흐름이 이어졌다."
        )
        analysis["analyst_take"]["weekly_market_structure"] = (
            "ETF/테마 자금 유입이 정책 이벤트와 연계되어 지속되는지 확인 필요"
        )
        analysis["analyst_take"]["next_week_checkpoints"] = [
            "정책 이벤트와 연동된 자금 흐름 지속 확인 필요",
            "공식 데이터 부족으로 판단 유보",
            "데이터 없음",
        ]
        analysis["narrative_blocks"][0]["text"] = (
            "공식 데이터 부족으로 추가 확인 필요하다는 표현이 아니라 수급 반응으로 풀어야 한다."
        )

        structured = build_structured_briefing(fixture, evidence, analysis)
        review = evaluate_quality(structured, evidence)
        text = json.dumps(structured, ensure_ascii=False)
        block_codes = {issue["code"] for issue in review["block_issues"]}

        for raw_label in (
            "확인 필요",
            "데이터 없음",
            "자료 없음",
            "공식 데이터 부족",
            "판단 유보",
            "추가 확인 필요",
        ):
            self.assertNotIn(raw_label, text)
        self.assertNotIn("raw_needs_confirmation_label", block_codes)
        self.assertNotIn("raw_data_gap_label", block_codes)
        self.assertNotIn("입니다.입니다", structured["telegram"]["parts"][0])

    def test_closing_structured_briefing_rewrites_source_gap_exposure(self) -> None:
        fixture = load_fixture(self.root / "fixtures" / "closing_sample_input.json")
        evidence = generate_evidence_pack(fixture)
        analysis = copy.deepcopy(fixture.data["expected_analysis_output"])
        analysis["analyst_take"]["market_character"] = (
            "공식 수급 및 프로그램 매매 source 오류로 인해 시장 전반의 구조적 흐름은 확인이 어렵고, "
            "DART 공시 기반 이벤트 종목 중심의 협소한 장세가 마감되었다."
        )
        analysis["analyst_take"]["core_judgment"] = (
            "공식 수급 및 프로그램 매매 source 오류로 인해 시장 전반의 유동성 판단이 제한되었으며, "
            "DART 공시 기반 이벤트 종목에 자금이 집중되는 장세가 마감되었다. "
            "내일도 공식 수급 source 복구 여부가 시장 구조 변화의 핵심 변수다."
        )
        analysis["analyst_take"]["program_trade_view"] = (
            "KRX 공식 source 오류로 프로그램 매매 흐름은 공식 검증 전. "
            "내일 source 복구 시 프로그램 매매 방향성이 시장 구조 변화의 핵심이 될 전망."
        )
        analysis["analyst_take"]["liquidity_quality"] = (
            "공식 수급 및 프로그램 매매 수급 공백로 인해 시장 유동성의 질적 변화는 확인이 불가하며, "
            "거래는 이벤트성 종목에 집중되는 양상이다."
        )
        analysis["analyst_take"]["base_case"] = (
            "공식 수급 및 프로그램 매매 수급 공백로 인해 시장 전반의 유동성 방향은 확인이 어렵지만, "
            "개별 공시와 뉴스에 기반한 이벤트성 종목 중심의 거래가 지속될 가능성이 높다."
        )
        analysis["analyst_take"]["risk_case"] = (
            "만약 내일 공식 수급 및 프로그램 매매 데이터 오류가 약해지면, "
            "시장은 이벤트 중심의 변동성에서 벗어날 수 있다."
        )
        analysis["narrative_blocks"][0]["text"] = (
            "오늘 장은 공식 수급 수급 공백로 인해 유동성 및 프로그램 매매 흐름의 공식 집계가 제한되었으며, "
            "리더십 산업으로의 자금 유입은 공식적으로 확인되지 않았습니다."
        )

        structured = build_structured_briefing(fixture, evidence, analysis)
        text = json.dumps(structured, ensure_ascii=False)

        for raw_label in (
            "source 오류",
            "source 복구",
            "공식 검증 전",
            "확인할 수 없",
            "확인이 어렵",
            "확인이 불가",
            "판단이 제한",
            "데이터 오류",
            "데이터 부재",
            "데이터 복구",
            "뉴스에 기반한",
            "수급 공백",
            "집계 오류",
            "정상 집계",
            "공식 집계",
            "공식적으로 확인",
        ):
            self.assertNotIn(raw_label, text)
        self.assertIn("수급 방향", text)
        self.assertIn("DART 공시 기반 이벤트", text)

    def test_final_briefing_rewrites_source_gap_exposure(self) -> None:
        structured = copy.deepcopy(self.structured)
        structured["telegram"]["parts"] = [
            "오늘 장은 공식 수급 및 프로그램 매매 source 오류로 인해 시장 전반의 구조적 흐름을 확인하기 어려웠으며, "
            "DART 공시 기반 이벤트 종목에만 자금이 집중되는 협소한 장세가 마감되었습니다. "
            "공식 source 복구 전까지는 제한적으로 판단할 수밖에 없으며, "
            "내일은 공식 수급 source 복구 여부가 핵심입니다. "
            "공식 수급 및 프로그램 매매 데이터 정상 제공 여부와 데이터 복구 여부도 체크포인트입니다. "
            "오류가 지속되면 투자자 신뢰 둔화가 이어질 수 있습니다. "
            "KRX 공식 수급 공백로 프로그램 매매 집계가 제한되었으며, "
            "대형주 수급이 약해지면(약해지면) 변동성이 커질 수 있습니다. "
            "반도체 및 AI 업종의 추가 하락 여부와 외국인·기관 매도세 지속 여부가 변수입니다. "
            "실제 수급 이탈이 멈추는지 확인이 필요하고 장 초반 검증이 필요합니다."
        ]

        final_briefing = build_final_briefing(
            master_context=self.master_context,
            event_clusters=self.event_clusters,
            analyst_memo=self.analyst_memo,
            structured_briefing=structured,
        )
        text = "\n".join(final_briefing["parts"])

        for raw_label in (
            "source 오류",
            "source 복구",
            "확인하기 어려웠",
            "판단할 수밖에",
            "데이터 정상 제공 여부",
            "데이터 복구",
            "오류가 지속",
            "투자자 신뢰 둔화",
            "수급 공백",
            "집계가 제한",
            "약해지면(약해지면)",
            "반도체 및 AI 업종의 추가 하락 여부",
            "외국인·기관 매도세 지속 여부",
            "확인이 필요",
            "검증이 필요",
        ):
            self.assertNotIn(raw_label, text)
        self.assertIn("장 초반 수급 방향", text)

    def test_final_briefing_rewrites_afternoon_gap_and_trading_instruction(self) -> None:
        structured = copy.deepcopy(self.structured)
        structured["briefing_type"] = "afternoon_briefing"
        structured["telegram"]["max_parts"] = 3
        structured["telegram"]["parts"] = [
            "오전 시나리오는 KRX 공식 수급 및 투자자별 거래 실적 데이터의 수집 제한으로 인해 부분적으로만 유효한 상태입니다. "
            "수급 데이터 공백이 장 마감까지 지속될 경우 장 후반 변동성 확대 가능성이 존재합니다.",
            "현재는 자금 유입 데이터 제한으로 인해 수급의 질적 개선 여부를 확정하기 어렵습니다. "
            "무리한 추격 매수보다는 현금 비중을 유지하는 보수적 접근이 필요합니다.",
            "KIS 시장 호가 기준 주요 지수 지지선의 이탈 여부와 장 마감 직후 투자자별 매매동향을 통해 확정 데이터를 검증해야 합니다.",
        ]

        final_briefing = build_final_briefing(
            master_context=self.master_context,
            event_clusters=self.event_clusters,
            analyst_memo=self.analyst_memo,
            structured_briefing=structured,
        )
        text = "\n".join(final_briefing["parts"])

        for raw_label in (
            "수집 제한",
            "수급 데이터 공백",
            "자금 유입 데이터 제한",
            "확정 데이터",
            "추격 매수",
            "현금 비중",
            "지지선",
        ):
            self.assertNotIn(raw_label, text)
        self.assertIn("장마감 수급 방향", text)

    def test_final_briefing_rewrites_closing_plain_data_gap_before_preview(self) -> None:
        structured = copy.deepcopy(self.structured)
        structured["briefing_type"] = "closing_briefing"
        structured["title"] = "장마감 브리핑"
        structured["telegram"]["max_parts"] = 2
        structured["telegram"]["parts"] = [
            "오늘 장마감은 데이터 공백 때문에 시장 전체의 수급 방향을 명확히 판단하기 어렵습니다. "
            "내일은 외국인과 기관의 장마감 수급 반응을 우선 확인해야 합니다.",
        ]

        final_briefing = build_final_briefing(
            master_context=self.master_context,
            event_clusters=self.event_clusters,
            analyst_memo=self.analyst_memo,
            structured_briefing=structured,
        )
        text = "\n".join(final_briefing["parts"])

        self.assertNotIn("데이터 공백", text)
        self.assertIn("수급 방향 불확실성", text)
        render_final_telegram_preview(final_briefing)

    def test_final_briefing_rewrites_morning_intraday_unverified_event_language(self) -> None:
        structured = copy.deepcopy(self.structured)
        structured["briefing_type"] = "morning_intraday_briefing"
        structured["telegram"]["parts"] = [
            "중국 DeepSeek의 자체 AI 칩 개발 추진설은 공식 확인 전 단계의 미확정 재료이므로, "
            "이를 단정하기보다는 향후 후속 공시와 관련 공급망의 실제 거래대금 반응을 통해 "
            "유효성을 검증해야 하는 다음 단계의 verification 축으로 판단된다. 추가 확인 중입니다. "
            "또 다른 보도는 아직 공식 확인 전 단계로, 즉각적인 추종 매수보다는 거래대금 반응을 봐야 한다."
        ]

        final_briefing = build_final_briefing(
            master_context=self.master_context,
            event_clusters=self.event_clusters,
            analyst_memo=self.analyst_memo,
            structured_briefing=structured,
        )
        text = "\n".join(final_briefing["parts"])

        for raw_label in (
            "공식 확인 전",
            "미확정 재료",
            "확인 필요",
            "추가 확인 중",
            "verification",
            "검증 구간로",
            "추종 매수",
        ):
            self.assertNotIn(raw_label, text)
        self.assertIn("거래대금 반응으로 검증할 관찰 재료", text)
        self.assertIn("거래대금 반응을 검증할 관찰 재료로", text)
        self.assertIn("성급한 방향 단정보다는", text)

    def test_analyst_review_prompt_forbids_raw_confirmation_label_recommendations(self) -> None:
        quality_review = evaluate_quality(self.structured, self.evidence)

        prompt = build_analyst_review_prompt(
            structured_briefing=self.structured,
            evidence_pack=self.evidence,
            quality_review=quality_review,
        )

        self.assertIn("Never recommend subscriber-facing rewrites", prompt)
        self.assertIn("확인 필요", prompt)
        self.assertIn("추가 확인 중", prompt)
        self.assertIn("market-verification language", prompt)

    def test_closing_review_false_positive_does_not_force_missing_numbers(self) -> None:
        structured = copy.deepcopy(self.structured)
        structured["briefing_type"] = "closing_briefing"
        structured["analyst_take"] = {
            "base_case": "매도세가 둔화되면 ETF·테마 중심의 제한적 반발 시도가 가능하다.",
            "risk_case": "외국인·기관 매도와 프로그램 매도가 이어지면 반등 시도는 약해진다.",
            "tomorrow_checkpoints": [
                "외국인·기관 수급 이탈 완화 여부",
                "프로그램 매도 방향 변화",
            ],
        }
        quality_review = {
            "quality_score": 100,
            "block_issues": [],
            "professional_quality": {"score": 100, "issue_codes": []},
        }
        review = {
            "briefing_type": "closing_briefing",
            "reviewer_step": "final_review",
            "professional_quality_score": 82,
            "passed": False,
            "issue_codes": [
                "TEMPLATE_LIKE_PHRASING",
                "LACKS_SPECIFIC_NUMBERS",
                "UNBALANCED_SCENARIOS",
            ],
            "dimension_scores": [],
            "rewrite_instructions": [
                {
                    "issue_code": "LACKS_SPECIFIC_NUMBERS",
                    "fields": ["narrative_blocks"],
                    "instruction": "verified numbers are needed, but no verified numbers are present.",
                    "facts_locked": True,
                }
            ],
            "facts_locked": True,
            "reviewer_summary": "Numbers are missing.",
        }

        normalized = _normalize_advisory_review_false_positives(
            review,
            structured_briefing=structured,
            evidence_pack={"verified_facts": []},
            quality_review=quality_review,
        )

        self.assertTrue(normalized["passed"])
        self.assertGreaterEqual(normalized["professional_quality_score"], 88)
        self.assertEqual(normalized["issue_codes"], [])

    def test_morning_final_writing_contract_hides_raw_gap_labels(self) -> None:
        contract = _final_writing_contract("morning_briefing")
        text = json.dumps(contract, ensure_ascii=False)

        self.assertIn("first-30-minute", text)
        self.assertIn("확인 필요", text)
        self.assertIn("판단 유보", text)
        self.assertIn("market-verification", text)

    def test_final_text_json_like_output_is_detected(self) -> None:
        final_briefing = build_final_briefing(
            master_context=self.master_context,
            event_clusters=self.event_clusters,
            analyst_memo=self.analyst_memo,
            structured_briefing=self.structured,
        )
        final_briefing["parts"] = [
            "시장 성격: 반도체 중심\n핵심 판단: 수급 확인\n리스크: 단기 변동"
        ]

        self.assertIn(
            "final_text_too_json_like",
            final_briefing_issue_codes(
                structured_briefing=self.structured,
                final_briefing=final_briefing,
            ),
        )

    def test_phase5_artifacts_validate_against_schemas(self) -> None:
        registry = SchemaRegistry(self.root / "schemas")
        validator = JsonSchemaValidator(registry)
        final_briefing = build_final_briefing(
            master_context=self.master_context,
            event_clusters=self.event_clusters,
            analyst_memo=self.analyst_memo,
            structured_briefing=self.structured,
        )

        checks = [
            (self.event_clusters, "event-clusters.schema.json"),
            (self.analyst_memo, "analyst-memo.schema.json"),
            (final_briefing, "final-briefing.schema.json"),
        ]
        for data, schema_name in checks:
            with self.subTest(schema_name=schema_name):
                issues = validator.validate(data, registry.load(schema_name))
                self.assertEqual([issue.format() for issue in issues], [])


if __name__ == "__main__":
    unittest.main()
