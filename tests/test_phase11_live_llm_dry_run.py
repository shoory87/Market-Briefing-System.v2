from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
from types import SimpleNamespace
from tempfile import TemporaryDirectory
from typing import Any
import unittest
from unittest.mock import patch

from market_briefing.analyst_review import AnalystReviewError, generate_analyst_review
from market_briefing.analyst_review_normalization import (
    normalize_advisory_review_false_positives,
)
from market_briefing.analyst_memo import build_analyst_memo, generate_analyst_memo
from market_briefing.cli import main
from market_briefing.config import RuntimeConfig
from market_briefing.event_clustering import build_event_clusters
from market_briefing.evidence_pack import generate_evidence_pack
from market_briefing.final_writer import (
    FinalBriefingError,
    build_final_briefing,
    generate_final_briefing,
)
from market_briefing.fixture import load_fixture
from market_briefing.jsonio import load_json_file
from market_briefing.llm.base import LlmError, LlmResponse
from market_briefing.master_context import build_master_context
from market_briefing.phase11_live_llm_dry_run import (
    PHASE11_BRIEFING_TYPES,
    REQUIRED_ARTIFACTS,
    _final_safety_issue_codes,
    _selected_briefing_types,
    generate_phase11_live_llm_dry_run_report,
)
from market_briefing.phase10_sample_dry_run import PHASE10_BRIEFING_TYPES
from market_briefing.pipeline import run_briefing_pipeline
from market_briefing.routing import load_model_routing
from market_briefing.schema_validation import JsonSchemaValidator, SchemaRegistry
from market_briefing.structured_briefing import build_structured_briefing


class Phase11LiveLlmDryRunTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(__file__).resolve().parents[1]
        self.fixture = load_fixture(self.root / "fixtures" / "intraday_sample_input.json")
        self.evidence = generate_evidence_pack(self.fixture)
        self.master_context = build_master_context(project_root=self.root, fixture=self.fixture)
        self.event_clusters = build_event_clusters(
            fixture=self.fixture,
            evidence_pack=self.evidence,
        )
        analysis = load_json_file(self.root / "samples" / "expected" / "analysis_output.sample.json")
        self.structured = build_structured_briefing(self.fixture, self.evidence, analysis)
        self.routing = load_model_routing(self.root / "configs" / "model_routing.example.json")
        self.runtime = RuntimeConfig.load(self.root, env_file=self.root / ".env.example")

    def test_explicit_selection_accepts_all_nine_operating_briefing_types(self) -> None:
        selected = _selected_briefing_types(PHASE10_BRIEFING_TYPES)

        self.assertEqual(selected, PHASE10_BRIEFING_TYPES)

    def test_default_selection_remains_the_original_five_briefing_types(self) -> None:
        selected = _selected_briefing_types(None)

        self.assertEqual(selected, PHASE11_BRIEFING_TYPES)

    def test_report_reuses_caller_supplied_llm_cooldown_mapping(self) -> None:
        with TemporaryDirectory() as temp_dir:
            temp = Path(temp_dir)
            input_dir = temp / "phase9b" / "2026-06-07"
            output_dir = temp / "phase11"
            _write_inputs(input_dir)
            shared_cooldowns: dict[str, dict[str, Any]] = {}
            observed: list[Any] = []

            def fake_pipeline(**kwargs: Any) -> dict[str, Any]:
                observed.append(kwargs["llm_cooldowns"])
                return _fake_pipeline_success(**kwargs)

            with patch(
                "market_briefing.phase11_live_llm_dry_run.run_briefing_pipeline",
                side_effect=fake_pipeline,
            ):
                generate_phase11_live_llm_dry_run_report(
                    project_root=self.root,
                    input_dir=input_dir,
                    output_dir=output_dir,
                    runtime=self.runtime,
                    routing=self.routing,
                    briefing_types=("morning_briefing",),
                    llm_cooldowns=shared_cooldowns,
                )

        self.assertEqual(len(observed), 1)
        self.assertIs(observed[0], shared_cooldowns)

    def test_multi_briefing_report_paces_provider_calls_between_briefings(self) -> None:
        with TemporaryDirectory() as temp_dir:
            temp = Path(temp_dir)
            result = {
                "status": "PASS",
                "success": True,
                "phase12_required": False,
                "llm_limit_summary": {},
            }
            with (
                patch(
                    "market_briefing.phase11_live_llm_dry_run._run_one_briefing",
                    return_value=result,
                ) as run_one,
                patch("market_briefing.phase11_live_llm_dry_run.time.sleep") as sleep,
            ):
                report = generate_phase11_live_llm_dry_run_report(
                    project_root=self.root,
                    input_dir=temp / "inputs" / "2026-07-20",
                    output_dir=temp / "phase11",
                    runtime=self.runtime,
                    routing=self.routing,
                    briefing_types=(
                        "morning_briefing",
                        "morning_intraday_briefing",
                        "after_hours_briefing",
                    ),
                    inter_briefing_delay_seconds=65,
                )

        self.assertEqual(run_one.call_count, 3)
        self.assertEqual([call.args for call in sleep.call_args_list], [(65,), (65,)])
        self.assertEqual(report["inter_briefing_delay_seconds"], 65)

    def test_live_analyst_memo_generation_validates_against_schema(self) -> None:
        memo = generate_analyst_memo(
            master_context=self.master_context,
            evidence_pack=self.evidence,
            event_clusters=self.event_clusters,
            structured_briefing=self.structured,
            llm_mode="live",
            llm_router=_StageRouter(),
        )

        issues = _validator(self.root).validate(
            memo,
            SchemaRegistry(self.root / "schemas").load("analyst-memo.schema.json"),
        )
        self.assertEqual([issue.format() for issue in issues], [])
        self.assertIn("외국인", memo["market_read"])

    def test_live_analyst_memo_backfills_missing_optional_model_field(self) -> None:
        baseline = build_analyst_memo(
            master_context=self.master_context,
            evidence_pack=self.evidence,
            event_clusters=self.event_clusters,
            structured_briefing=self.structured,
        )
        memo = generate_analyst_memo(
            master_context=self.master_context,
            evidence_pack=self.evidence,
            event_clusters=self.event_clusters,
            structured_briefing=self.structured,
            llm_mode="live",
            llm_router=_MemoMissingFieldRouter(),
        )

        self.assertEqual(memo["event_cluster_read"], baseline["event_cluster_read"])
        self.assertEqual(memo["schema_version"], "analyst_memo.v1")

    def test_live_final_briefing_generation_validates_against_schema(self) -> None:
        memo = generate_analyst_memo(
            master_context=self.master_context,
            evidence_pack=self.evidence,
            event_clusters=self.event_clusters,
            structured_briefing=self.structured,
            llm_mode="sample",
        )
        final = generate_final_briefing(
            master_context=self.master_context,
            evidence_pack=self.evidence,
            event_clusters=self.event_clusters,
            analyst_memo=memo,
            structured_briefing=self.structured,
            llm_mode="live",
            llm_router=_StageRouter(),
        )

        issues = _validator(self.root).validate(
            final,
            SchemaRegistry(self.root / "schemas").load("final-briefing.schema.json"),
        )
        self.assertEqual([issue.format() for issue in issues], [])
        self.assertLessEqual(len(final["parts"]), final["max_parts"])
        self.assertIn("전문 애널리스트", final["parts"][0])

    def test_live_final_writer_uses_fallback_after_source_guard_rejection(self) -> None:
        fixture = load_fixture(self.root / "fixtures" / "closing_sample_input.json")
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
        memo = generate_analyst_memo(
            master_context=master_context,
            evidence_pack=evidence,
            event_clusters=event_clusters,
            structured_briefing=structured,
            llm_mode="sample",
        )
        router = _FinalSourceGuardFallbackRouter()

        final = generate_final_briefing(
            master_context=master_context,
            evidence_pack=evidence,
            event_clusters=event_clusters,
            analyst_memo=memo,
            structured_briefing=structured,
            llm_mode="live",
            llm_router=router,
        )

        self.assertEqual(router.generate_steps, ["primary", "fallback"])
        self.assertEqual(
            final["parts"],
            ["공시와 IR은 다음 거래일 거래대금 반응으로 검증한다."],
        )

    def test_live_closing_final_writer_retries_unqualified_mixed_market_flow(
        self,
    ) -> None:
        fixture = load_fixture(self.root / "fixtures" / "closing_sample_input.json")
        liquidity = fixture.data["raw_data"]["liquidity_snapshot"]
        liquidity["institution_flow"]["kosdaq_net_buy_krw"] = -10_000_000_000
        liquidity["program_trade"]["kosdaq_net_buy_krw"] = -20_000_000_000
        evidence = generate_evidence_pack(fixture)
        evidence["verified_facts"].extend(
            [
                {
                    "fact_id": "institution_kosdaq",
                    "text": "기관은 KOSDAQ에서 순매도다.",
                    "numeric_values": [-10_000_000_000],
                    "data_refs": [
                        "raw_data.liquidity_snapshot.institution_flow.kosdaq_net_buy_krw"
                    ],
                },
                {
                    "fact_id": "program_kosdaq",
                    "text": "KOSDAQ 프로그램 매매는 순매도다.",
                    "numeric_values": [-20_000_000_000],
                    "data_refs": [
                        "raw_data.liquidity_snapshot.program_trade.kosdaq_net_buy_krw"
                    ],
                },
            ]
        )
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
        memo = generate_analyst_memo(
            master_context=master_context,
            evidence_pack=evidence,
            event_clusters=event_clusters,
            structured_briefing=structured,
            llm_mode="sample",
        )
        router = _FinalLiquidityGuardFallbackRouter()

        final = generate_final_briefing(
            master_context=master_context,
            evidence_pack=evidence,
            event_clusters=event_clusters,
            analyst_memo=memo,
            structured_briefing=structured,
            llm_mode="live",
            llm_router=router,
        )

        self.assertEqual(router.generate_steps, ["primary", "fallback"])
        self.assertEqual(
            final["parts"],
            ["KOSPI 외국인·기관과 KOSPI 프로그램 순매수의 지속 여부를 점검한다."],
        )

    def test_live_closing_final_writer_uses_locked_baseline_after_all_routes_are_unsafe(
        self,
    ) -> None:
        fixture = load_fixture(self.root / "fixtures" / "closing_sample_input.json")
        liquidity = fixture.data["raw_data"]["liquidity_snapshot"]
        liquidity["institution_flow"]["kosdaq_net_buy_krw"] = -10_000_000_000
        liquidity["program_trade"]["kosdaq_net_buy_krw"] = -20_000_000_000
        evidence = generate_evidence_pack(fixture)
        evidence["verified_facts"].extend(
            [
                {
                    "fact_id": "institution_kosdaq",
                    "text": "기관은 KOSDAQ에서 순매도다.",
                    "numeric_values": [-10_000_000_000],
                    "data_refs": [
                        "raw_data.liquidity_snapshot.institution_flow.kosdaq_net_buy_krw"
                    ],
                },
                {
                    "fact_id": "program_kosdaq",
                    "text": "KOSDAQ 프로그램 매매는 순매도다.",
                    "numeric_values": [-20_000_000_000],
                    "data_refs": [
                        "raw_data.liquidity_snapshot.program_trade.kosdaq_net_buy_krw"
                    ],
                },
            ]
        )
        master_context = build_master_context(project_root=self.root, fixture=fixture)
        event_clusters = build_event_clusters(fixture=fixture, evidence_pack=evidence)
        structured = build_structured_briefing(
            fixture,
            evidence,
            fixture.data["expected_analysis_output"],
        )
        memo = generate_analyst_memo(
            master_context=master_context,
            evidence_pack=evidence,
            event_clusters=event_clusters,
            structured_briefing=structured,
            llm_mode="sample",
        )
        baseline = build_final_briefing(
            master_context=master_context,
            event_clusters=event_clusters,
            analyst_memo=memo,
            structured_briefing=structured,
        )
        router = _FinalRateLimitThenUnsafeLiquidityRouter()

        final = generate_final_briefing(
            master_context=master_context,
            evidence_pack=evidence,
            event_clusters=event_clusters,
            analyst_memo=memo,
            structured_briefing=structured,
            llm_mode="live",
            llm_router=router,
        )

        self.assertEqual(router.generate_steps, ["primary", "fallback"])
        self.assertEqual(final, baseline)

        structured["telegram"]["parts"] = [
            "외국인과 프로그램 순매수가 장마감 흐름을 지지했다."
        ]
        with self.assertRaises(FinalBriefingError):
            generate_final_briefing(
                master_context=master_context,
                evidence_pack=evidence,
                event_clusters=event_clusters,
                analyst_memo=memo,
                structured_briefing=structured,
                llm_mode="live",
                llm_router=_FinalRateLimitThenUnsafeLiquidityRouter(),
            )

    def test_phase11_final_safety_reports_source_guard_codes(self) -> None:
        evidence = {
            "verified_facts": [],
            "needs_confirmation": [
                {
                    "headline": "코스피 7000·코스닥 800 무너짐",
                    "verification_status": "needs_confirmation",
                }
            ],
        }
        final = {
            "parts": [
                "삼성전자 IR이 시장 구조에 영향을 줬고, "
                "코스피 7000·코스닥 800 무너짐 뉴스가 이어졌다."
            ]
        }

        codes = _final_safety_issue_codes(
            final,
            evidence,
            {"judgment_refs": []},
        )

        self.assertIn("unsupported_event_causality", codes)
        self.assertIn("unconfirmed_headline_numeric_replay", codes)

    def test_live_pipeline_calls_analysis_memo_final_and_review(self) -> None:
        with TemporaryDirectory() as temp_dir:
            with patch("market_briefing.pipeline.LlmRouter", _StageRouter):
                summary = run_briefing_pipeline(
                    project_root=self.root,
                    fixture_path=self.root / "fixtures" / "intraday_sample_input.json",
                    runtime=self.runtime,
                    routing=self.routing,
                    output_dir=Path(temp_dir),
                    llm_mode="live",
                )
            run_dir = Path(summary["run_dir"])
            trace = load_json_file(run_dir / "llm_trace.json")

        self.assertEqual(summary["llm_call_count"], 4)
        self.assertEqual(len(trace["calls"]), 4)
        self.assertEqual([call["component"] for call in trace["calls"]], [
            "analysis",
            "analyst_memo",
            "final_briefing",
            "analyst_review",
        ])

    def test_analyst_review_falls_back_after_review_quota_error(self) -> None:
        router = _ReviewFallbackRouter(
            selections={
                "review": _selection("gemini", "gemini-3.5-flash", "GEMINI_API_KEY", "present"),
                "fallback": _selection("gemini", "gemini-3.5-flash", "GEMINI_API_KEY", "present"),
                "primary": _selection("github_models_gpt", "openai/gpt-4.1", "GITHUB_MODELS_TOKEN", "present"),
            },
            fail_steps={"review"},
        )

        review = generate_analyst_review(
            structured_briefing=self.structured,
            evidence_pack=self.evidence,
            quality_review={"professional_quality": {"score": 92, "issue_codes": []}},
            llm_mode="live",
            llm_router=router,
        )

        issues = _validator(self.root).validate(
            review,
            SchemaRegistry(self.root / "schemas").load("analyst-review.schema.json"),
        )
        self.assertEqual([issue.format() for issue in issues], [])
        self.assertEqual(review["reviewer_step"], "live_review_primary")
        self.assertEqual(router.generate_steps, ["review", "primary"])
        self.assertEqual(
            [(item["step"], item["status"]) for item in router.trace],
            [("review", "error"), ("primary", "success")],
        )

    def test_analyst_review_removes_policy_conflicting_needs_confirmation_issue(self) -> None:
        review = generate_analyst_review(
            structured_briefing=self.structured,
            evidence_pack=self.evidence,
            quality_review={
                "quality_score": 100,
                "block_issues": [],
                "professional_quality": {"score": 100, "issue_codes": []},
            },
            llm_mode="live",
            llm_router=_PolicyConflictReviewRouter(),
        )

        self.assertTrue(review["passed"])
        self.assertTrue(review["facts_locked"])
        self.assertGreaterEqual(review["professional_quality_score"], 88)
        self.assertEqual(review["issue_codes"], [])
        self.assertEqual(review["rewrite_instructions"], [])

    def test_analyst_review_downgrades_advisory_false_positive_when_quality_gate_is_clean(self) -> None:
        review = generate_analyst_review(
            structured_briefing=self.structured,
            evidence_pack=self.evidence,
            quality_review={
                "quality_score": 100,
                "block_issues": [],
                "professional_quality": {"score": 100, "issue_codes": []},
            },
            llm_mode="live",
            llm_router=_AdvisoryFalsePositiveReviewRouter(),
        )

        self.assertTrue(review["passed"])
        self.assertTrue(review["facts_locked"])
        self.assertGreaterEqual(review["professional_quality_score"], 88)
        self.assertEqual(review["issue_codes"], [])
        self.assertEqual(review["rewrite_instructions"], [])

    def test_after_hours_no_trigger_review_false_positives_are_removed(self) -> None:
        structured = {
            "briefing_type": "after_hours_briefing",
            "market_character": "공식 정책과 개별 섹터 규제를 점검하는 장후 구간",
            "delivery_policy": {"conditional_trigger": None},
            "analyst_take": {
                "market_character": "공식 정책과 개별 섹터 규제를 점검하는 장후 구간",
                "core_judgment": (
                    "시장 전체 전략을 바꿀 트리거로 보기 어려워 "
                    "기존 시장 대응 전략 기조를 그대로 유지한다."
                ),
                "what_to_watch": [
                    "정책 재료가 ETF 시장 전반으로 확산되는지",
                    "장전 거래대금이 정책 민감 상품으로 집중되는지",
                ],
            },
            "narrative_blocks": [
                {"text": "시장성 트리거는 형성되지 않았다."},
                {"text": "기존 점검 순서를 유지한다."},
            ],
            "telegram": {"max_parts": 2, "parts": ["미발송 판단"]},
        }
        review = {
            "professional_quality_score": 85,
            "passed": False,
            "issue_codes": [
                "generic_risk_comment",
                "low_telegram_density",
                "no_after_hours_trigger",
                "no_market_character",
                "weak_checkpoints",
            ],
            "rewrite_instructions": [
                {
                    "issue_code": code,
                    "fields": ["analyst_take"],
                    "instruction": "보강한다.",
                    "facts_locked": True,
                }
                for code in (
                    "generic_risk_comment",
                    "low_telegram_density",
                    "no_after_hours_trigger",
                    "no_market_character",
                    "weak_checkpoints",
                )
            ],
            "facts_locked": True,
            "reviewer_summary": "보강 필요",
        }

        normalized = normalize_advisory_review_false_positives(
            review,
            structured_briefing=structured,
            evidence_pack={"verified_facts": []},
            quality_review={
                "quality_score": 100,
                "block_issues": [],
                "professional_quality": {"score": 100, "issue_codes": []},
            },
        )

        self.assertTrue(normalized["passed"])
        self.assertGreaterEqual(normalized["professional_quality_score"], 88)
        self.assertEqual(normalized["issue_codes"], [])
        self.assertEqual(normalized["rewrite_instructions"], [])

    def test_analyst_review_uses_backup_when_review_credential_missing(self) -> None:
        router = _ReviewFallbackRouter(
            selections={
                "review": _selection("gemini", "gemini-3.5-flash", "GEMINI_API_KEY", "missing"),
                "fallback": _selection("github_models_gpt", "openai/gpt-4.1-mini", "GITHUB_MODELS_TOKEN", "present"),
                "primary": _selection("gemini", "gemini-3.5-flash", "GEMINI_API_KEY", "missing"),
            },
            fail_steps=set(),
        )

        review = generate_analyst_review(
            structured_briefing=self.structured,
            evidence_pack=self.evidence,
            quality_review={"professional_quality": {"score": 92, "issue_codes": []}},
            llm_mode="live",
            llm_router=router,
        )

        self.assertEqual(review["reviewer_step"], "live_review_fallback")
        self.assertEqual(router.generate_steps, ["fallback"])

    def test_analyst_review_live_raises_when_all_api_routes_fail(self) -> None:
        router = _ReviewFallbackRouter(
            selections={
                "review": _selection("gemini", "gemini-3.5-flash", "GEMINI_API_KEY", "present"),
                "fallback": _selection("github_models_gpt", "openai/gpt-4.1-mini", "GITHUB_MODELS_TOKEN", "present"),
                "primary": _selection("github_models_gpt", "openai/gpt-4.1", "GITHUB_MODELS_TOKEN", "present"),
            },
            fail_steps={"review", "fallback", "primary"},
        )

        with self.assertRaises(AnalystReviewError):
            generate_analyst_review(
                structured_briefing=self.structured,
                evidence_pack=self.evidence,
                quality_review={"professional_quality": {"score": 92, "issue_codes": []}},
                llm_mode="live",
                llm_router=router,
            )

        self.assertEqual(router.generate_steps, ["review", "fallback", "primary"])

    def test_phase11_report_keeps_source_gap_as_needs_review_not_fail(self) -> None:
        with TemporaryDirectory() as temp_dir:
            temp = Path(temp_dir)
            input_dir = temp / "phase9b" / "2026-06-07"
            output_dir = temp / "phase11"
            _write_inputs(input_dir, source_gap=True)

            with patch(
                "market_briefing.phase11_live_llm_dry_run.run_briefing_pipeline",
                side_effect=_fake_pipeline_success,
            ):
                report = generate_phase11_live_llm_dry_run_report(
                    project_root=self.root,
                    input_dir=input_dir,
                    output_dir=output_dir,
                    runtime=self.runtime,
                    routing=self.routing,
                )

        self.assertEqual(report["briefing_count"], 5)
        self.assertEqual(report["summary"]["overall_status"], "NEEDS_REVIEW")
        self.assertEqual(report["summary"]["status_counts"]["FAIL"], 0)
        self.assertEqual(report["summary"]["phase12_required_count"], 5)
        self.assertTrue(all(item["phase12_required"] for item in report["results"]))
        self.assertEqual(report["results"][0]["quality_review_professional_score"], 92)
        self.assertEqual(report["results"][0]["analyst_review_score"], 92)

    def test_phase11_report_treats_licensed_required_as_non_blocking_policy_status(self) -> None:
        with TemporaryDirectory() as temp_dir:
            temp = Path(temp_dir)
            input_dir = temp / "phase9b" / "2026-06-07"
            output_dir = temp / "phase11"
            _write_inputs(input_dir, licensed_required=True)

            with patch(
                "market_briefing.phase11_live_llm_dry_run.run_briefing_pipeline",
                side_effect=_fake_pipeline_success,
            ):
                report = generate_phase11_live_llm_dry_run_report(
                    project_root=self.root,
                    input_dir=input_dir,
                    output_dir=output_dir,
                    runtime=self.runtime,
                    routing=self.routing,
                )

        self.assertEqual(report["summary"]["overall_status"], "PASS")
        self.assertEqual(report["summary"]["phase12_required_count"], 0)
        self.assertTrue(all(not item["phase12_required"] for item in report["results"]))
        self.assertTrue(all(item["source_gap_codes"] == [] for item in report["results"]))
        self.assertEqual(
            report["results"][0]["source_status_counts"]["licensed_required"],
            1,
        )

    def test_phase11_cli_reports_paths_and_returns_nonzero_only_for_fail(self) -> None:
        fake_report = {
            "briefing_count": 5,
            "report_dir": "outputs/phase11_live_llm_dry_run/2026-06-07",
            "summary": {
                "overall_status": "NEEDS_REVIEW",
                "status_counts": {"PASS": 2, "NEEDS_REVIEW": 3, "FAIL": 0},
                "success_count": 5,
                "phase12_required_count": 3,
            },
        }
        with patch(
            "market_briefing.cli_handlers_reports.generate_phase11_live_llm_dry_run_report",
            return_value=fake_report,
        ):
            with redirect_stdout(StringIO()) as stdout, redirect_stderr(StringIO()):
                code = main(["phase11-live-llm-dry-run"])

        self.assertEqual(code, 0)
        self.assertIn("overall_status: NEEDS_REVIEW", stdout.getvalue())
        self.assertIn("phase11_live_llm_dry_run_report.json", stdout.getvalue())

    def test_phase11_cli_accepts_briefing_types_and_retry_override(self) -> None:
        captured = {}
        fake_report = {
            "briefing_count": 1,
            "report_dir": "outputs/phase11_live_smoke/2026-06-07",
            "summary": {
                "overall_status": "FAIL",
                "status_counts": {"PASS": 0, "NEEDS_REVIEW": 0, "FAIL": 1},
                "success_count": 0,
                "phase12_required_count": 0,
                "llm_limit_summary": {"quota_exhausted": 1},
            },
        }

        def fake_generate(**kwargs):
            captured.update(kwargs)
            return fake_report

        with patch(
            "market_briefing.cli_handlers_reports.generate_phase11_live_llm_dry_run_report",
            side_effect=fake_generate,
        ):
            with redirect_stdout(StringIO()) as stdout, redirect_stderr(StringIO()):
                code = main(
                    [
                        "phase11-live-llm-dry-run",
                        "--briefing-types",
                        "morning_briefing",
                        "--llm-max-retries",
                        "0",
                    ]
                )

        self.assertEqual(code, 1)
        self.assertEqual(captured["briefing_types"], ("morning_briefing",))
        self.assertEqual(captured["runtime"].llm_max_retries, 0)
        self.assertIn("llm_limit_summary", stdout.getvalue())

    def test_phase11_report_includes_limit_summary_from_partial_trace(self) -> None:
        with TemporaryDirectory() as temp_dir:
            temp = Path(temp_dir)
            input_dir = temp / "phase9b" / "2026-06-07"
            output_dir = temp / "phase11"
            _write_inputs(input_dir, source_gap=False)

            with patch(
                "market_briefing.phase11_live_llm_dry_run.run_briefing_pipeline",
                side_effect=_fake_pipeline_limit_failure,
            ):
                report = generate_phase11_live_llm_dry_run_report(
                    project_root=self.root,
                    input_dir=input_dir,
                    output_dir=output_dir,
                    runtime=self.runtime,
                    routing=self.routing,
                    briefing_types=("morning_briefing",),
                )

        result = report["results"][0]
        self.assertEqual(report["briefing_count"], 1)
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(result["llm_limit_summary"]["quota_exhausted"], 1)
        self.assertEqual(report["summary"]["llm_limit_summary"]["quota_exhausted"], 1)
        self.assertEqual(result["llm_trace_summary"]["error_count"], 1)

    def test_phase11_report_classifies_invalid_input_without_llm_call(self) -> None:
        with TemporaryDirectory() as temp_dir:
            temp = Path(temp_dir)
            input_dir = temp / "phase9b" / "2026-06-07"
            output_dir = temp / "phase11"
            path = input_dir / "morning_briefing" / "briefing_input.json"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("{invalid", encoding="utf-8")

            report = generate_phase11_live_llm_dry_run_report(
                project_root=self.root,
                input_dir=input_dir,
                output_dir=output_dir,
                runtime=self.runtime,
                routing=self.routing,
                briefing_types=("morning_briefing",),
            )

        result = report["results"][0]
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(result["error_type"], "invalid_input")
        self.assertEqual(result["llm_trace_summary"]["call_count"], 0)


class _StageRouter:
    runtime = SimpleNamespace(llm_max_retries=0)

    def __init__(self, *args, **kwargs) -> None:
        self.trace = []

    def select(self, briefing_type: str, step: str = "primary"):
        return SimpleNamespace(
            provider="fake",
            model_id=f"model-{step}",
            credential_env=f"{step.upper()}_KEY",
            credential_status="present",
        )

    def generate(self, briefing_type: str, prompt: str, **kwargs):
        schema = kwargs.get("response_json_schema", {})
        props = schema.get("properties", {}) if isinstance(schema, dict) else {}
        if "analyst_take" in props:
            component = "analysis"
            text = json.dumps(
                {
                    "briefing_type": briefing_type,
                    "analyst_take": {
                        "market_character": "외국인 수급 확인 장세",
                        "core_judgment": "전문 애널리스트 관점에서는 장중 수급의 질이 핵심이다.",
                        "liquidity_quality": "외국인과 기관 수급, 거래대금과 프로그램 매매를 함께 확인한다.",
                        "program_trade_view": "프로그램 매매는 방향보다 지속성이 중요하다.",
                        "sector_rotation_view": "반도체와 AI/HBM, 전력 인프라, CAPEX 축의 선별 주도력이 유지되는지 본다.",
                        "next_1h_checkpoints": ["거래대금 확산", "프로그램 매매 지속"],
                        "what_to_watch": ["거래대금 확산", "프로그램 매매 지속"],
                        "risk_case": "수급이 약해지면 판단 강도도 낮춘다.",
                        "confidence": "medium",
                    },
                    "narrative_blocks": [
                        {
                            "block_id": "opening_view",
                            "role": "opening",
                            "title": "장중 판단",
                            "text": "전문 애널리스트 관점에서 장중 수급의 질을 먼저 본다.",
                        },
                        {
                            "block_id": "liquidity_quality",
                            "role": "analysis",
                            "title": "수급의 질",
                            "text": "외국인과 기관 수급, 거래대금 확산과 프로그램 매매 지속성을 함께 본다.",
                        }
                    ],
                },
                ensure_ascii=False,
            )
        elif "market_read" in props:
            component = "analyst_memo"
            text = json.dumps(
                {
                    "schema_version": "analyst_memo.v1",
                    "as_of_kst": "2026-06-07 10:30",
                    "briefing_type": briefing_type,
                    "facts_locked": True,
                    "market_read": "외국인 수급과 거래대금 확산이 시장 성격을 가른다.",
                    "liquidity_read": "프로그램 매매와 ETF 흐름을 함께 봐야 한다.",
                    "event_cluster_read": "사건보다 실제 돈의 이동이 우선이다.",
                    "scenario_notes": ["수급 지속성을 확인한다."],
                    "risk_notes": ["거래대금 둔화는 판단 약화 요인이다."],
                    "final_writer_instructions": ["전문 애널리스트 문장으로 압축한다."],
                    "evidence_constraints": ["Evidence Pack 밖 숫자를 만들지 않는다."],
                },
                ensure_ascii=False,
            )
        elif "parts" in props:
            component = "final_briefing"
            text = json.dumps(
                {
                    "schema_version": "final_briefing.v1",
                    "as_of_kst": "2026-06-07 10:30",
                    "briefing_type": briefing_type,
                    "title": "장중 수급 판단",
                    "prompt_profile": "ignored",
                    "facts_locked": True,
                    "max_parts": 2,
                    "parts": ["전문 애널리스트 관점에서는 지금 수급의 질과 거래대금 확산이 먼저입니다."],
                    "source_refs": [],
                    "derived_from": {},
                },
                ensure_ascii=False,
            )
        else:
            component = "analyst_review"
            text = json.dumps(
                {
                    "briefing_type": briefing_type,
                    "reviewer_step": "live_review",
                    "professional_quality_score": 92,
                    "passed": True,
                    "issue_codes": [],
                    "dimension_scores": [
                        {
                            "code": "market_character",
                            "score": 18,
                            "max_points": 20,
                            "rationale": "시장 성격이 보인다.",
                        }
                    ],
                    "rewrite_instructions": [],
                    "facts_locked": True,
                    "reviewer_summary": "전문 품질 기준을 통과했다.",
                },
                ensure_ascii=False,
            )
        self.trace.append(
            {
                "component": component,
                "briefing_type": briefing_type,
                "step": kwargs.get("step", "primary"),
                "provider": "fake",
                "model_id": "model",
                "status": "success",
            }
        )
        return LlmResponse(provider="fake", model_id="model", text=text, raw={})


class _FinalSourceGuardFallbackRouter(_StageRouter):
    def __init__(self) -> None:
        super().__init__()
        self.generate_steps: list[str] = []

    def generate(self, briefing_type: str, prompt: str, **kwargs):
        step = str(kwargs.get("step", "primary"))
        self.generate_steps.append(step)
        parts = (
            ["삼성전자 IR이 오늘 시장 구조에 영향을 줬다."]
            if step == "primary"
            else ["공시와 IR은 다음 거래일 거래대금 반응으로 검증한다."]
        )
        return LlmResponse(
            provider="fake",
            model_id=f"model-{step}",
            text=json.dumps(
                {
                    "title": "장마감 브리핑",
                    "parts": parts,
                },
                ensure_ascii=False,
            ),
            raw={},
        )


class _FinalLiquidityGuardFallbackRouter(_FinalSourceGuardFallbackRouter):
    def generate(self, briefing_type: str, prompt: str, **kwargs):
        step = str(kwargs.get("step", "primary"))
        self.generate_steps.append(step)
        parts = (
            ["외국인·기관과 프로그램 순매수의 지속 여부를 점검한다."]
            if step == "primary"
            else ["KOSPI 외국인·기관과 KOSPI 프로그램 순매수의 지속 여부를 점검한다."]
        )
        return LlmResponse(
            provider="fake",
            model_id=f"model-{step}",
            text=json.dumps(
                {
                    "title": "장마감 브리핑",
                    "parts": parts,
                },
                ensure_ascii=False,
            ),
            raw={},
        )


class _FinalRateLimitThenUnsafeLiquidityRouter(_FinalSourceGuardFallbackRouter):
    def generate(self, briefing_type: str, prompt: str, **kwargs):
        step = str(kwargs.get("step", "primary"))
        self.generate_steps.append(step)
        if step == "primary":
            raise LlmError(
                "Too many requests",
                http_status=429,
                error_category="rate_limited",
                retry_after_seconds=60,
            )
        return LlmResponse(
            provider="fake",
            model_id=f"model-{step}",
            text=json.dumps(
                {
                    "title": "장마감 브리핑",
                    "parts": ["외국인과 프로그램 순매수가 장마감 흐름을 지지했다."],
                },
                ensure_ascii=False,
            ),
            raw={},
        )


class _PolicyConflictReviewRouter(_StageRouter):
    def generate(self, briefing_type: str, prompt: str, **kwargs):
        text = json.dumps(
            {
                "briefing_type": briefing_type,
                "reviewer_step": "live_review",
                "professional_quality_score": 82,
                "passed": False,
                "issue_codes": ["UNRESOLVED_DISCOVERY_CONTEXT", "LACKS_SPECIFIC_NUMBERS"],
                "dimension_scores": [
                    {
                        "code": "market_character",
                        "score": 16,
                        "max_points": 20,
                        "rationale": "needs_confirmation의 reported 급락 숫자를 다루라고 요구했다.",
                    }
                ],
                "rewrite_instructions": [
                    {
                        "issue_code": "UNRESOLVED_DISCOVERY_CONTEXT",
                        "fields": ["analyst_take.market_character"],
                        "instruction": (
                            "needs_confirmation contains reported Samsung Electronics -9% and "
                            "SK Hynix -14.5%; address these unverified numbers directly."
                        ),
                        "facts_locked": False,
                    },
                    {
                        "issue_code": "LACKS_SPECIFIC_NUMBERS",
                        "fields": ["summary_bullets"],
                        "instruction": "Add specific numbers from unverified discovery context.",
                        "facts_locked": False,
                    },
                ],
                "facts_locked": False,
                "reviewer_summary": "미확인 discovery context를 확정 근거처럼 요구한 응답이다.",
            },
            ensure_ascii=False,
        )
        self.trace.append(
            {
                "component": "analyst_review",
                "briefing_type": briefing_type,
                "step": kwargs.get("step", "review"),
                "provider": "fake",
                "model_id": "model",
                "status": "success",
            }
        )
        return LlmResponse(provider="fake", model_id="model", text=text, raw={})


class _AdvisoryFalsePositiveReviewRouter(_StageRouter):
    def generate(self, briefing_type: str, prompt: str, **kwargs):
        text = json.dumps(
            {
                "briefing_type": briefing_type,
                "reviewer_step": "live_review",
                "professional_quality_score": 82,
                "passed": False,
                "issue_codes": ["TEMPLATE_LIKE_PHRASING", "UNSUBSTANTIATED_NUMERICAL_OMISSION"],
                "dimension_scores": [
                    {
                        "code": "market_character",
                        "score": 17,
                        "max_points": 20,
                        "rationale": "deterministic gate는 통과했지만 주관적 반복성을 지적했다.",
                    }
                ],
                "rewrite_instructions": [
                    {
                        "issue_code": "TEMPLATE_LIKE_PHRASING",
                        "fields": ["analyst_take.core_judgment"],
                        "instruction": "Reduce repeated wording around foreigners and institutions.",
                        "facts_locked": True,
                    },
                    {
                        "issue_code": "UNSUBSTANTIATED_NUMERICAL_OMISSION",
                        "fields": ["telegram.parts"],
                        "instruction": "The compact prompt looked truncated, but the artifact itself is complete.",
                        "facts_locked": True,
                    },
                ],
                "facts_locked": True,
                "reviewer_summary": "주관적 reviewer false-positive 응답이다.",
            },
            ensure_ascii=False,
        )
        self.trace.append(
            {
                "component": "analyst_review",
                "briefing_type": briefing_type,
                "step": kwargs.get("step", "review"),
                "provider": "fake",
                "model_id": "model",
                "status": "success",
            }
        )
        return LlmResponse(provider="fake", model_id="model", text=text, raw={})


class _MemoMissingFieldRouter(_StageRouter):
    def generate(self, briefing_type: str, prompt: str, **kwargs):
        text = json.dumps(
            {
                "market_read": "외국인 수급과 거래대금 확산이 시장 성격을 가른다.",
                "liquidity_read": "프로그램 매매와 ETF 흐름을 함께 봐야 한다.",
                "scenario_notes": ["수급 지속성을 확인한다."],
                "risk_notes": ["거래대금 둔화는 판단 약화 요인이다."],
                "final_writer_instructions": ["전문 애널리스트 문장으로 압축한다."],
            },
            ensure_ascii=False,
        )
        self.trace.append(
            {
                "component": "analyst_memo",
                "briefing_type": briefing_type,
                "step": kwargs.get("step", "primary"),
                "provider": "fake",
                "model_id": "model",
                "status": "success",
            }
        )
        return LlmResponse(provider="fake", model_id="model", text=text, raw={})


class _ReviewFallbackRouter:
    runtime = SimpleNamespace(llm_max_retries=0)

    def __init__(self, *, selections: dict[str, SimpleNamespace], fail_steps: set[str]) -> None:
        self.selections = selections
        self.fail_steps = fail_steps
        self.generate_steps: list[str] = []
        self.trace: list[dict[str, str]] = []

    def select(self, briefing_type: str, step: str = "primary"):
        return self.selections[step]

    def generate(self, briefing_type: str, prompt: str, **kwargs):
        step = str(kwargs.get("step", "primary"))
        selection = self.select(briefing_type, step)
        self.generate_steps.append(step)
        if step in self.fail_steps:
            self.trace.append(
                {
                    "component": "analyst_review",
                    "briefing_type": briefing_type,
                    "step": step,
                    "provider": selection.provider,
                    "model_id": selection.model_id,
                    "status": "error",
                    "error_type": "LlmError",
                    "error_message": "LLM HTTP 429: quota exceeded",
                }
            )
            raise LlmError("LLM HTTP 429: quota exceeded")

        self.trace.append(
            {
                "component": "analyst_review",
                "briefing_type": briefing_type,
                "step": step,
                "provider": selection.provider,
                "model_id": selection.model_id,
                "status": "success",
            }
        )
        text = json.dumps(
            {
                "briefing_type": briefing_type,
                "reviewer_step": f"live_review_{step}",
                "professional_quality_score": 92,
                "passed": True,
                "issue_codes": [],
                "dimension_scores": [
                    {
                        "code": "market_character",
                        "score": 18,
                        "max_points": 20,
                        "rationale": "Market character is clear.",
                    }
                ],
                "rewrite_instructions": [],
                "facts_locked": True,
                "reviewer_summary": "Review passed through fallback route.",
            },
            ensure_ascii=False,
        )
        return LlmResponse(
            provider=selection.provider,
            model_id=selection.model_id,
            text=text,
            raw={},
        )


def _selection(
    provider: str,
    model_id: str,
    credential_env: str,
    credential_status: str,
) -> SimpleNamespace:
    return SimpleNamespace(
        provider=provider,
        model_id=model_id,
        credential_env=credential_env,
        credential_status=credential_status,
    )


def _write_inputs(
    input_dir: Path,
    *,
    source_gap: bool = False,
    licensed_required: bool = False,
) -> None:
    for briefing_type in PHASE11_BRIEFING_TYPES:
        path = input_dir / briefing_type / "briefing_input.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        if licensed_required:
            source_health = {
                "licensed_news_feeds": {
                    "status": "licensed_required",
                    "source_tier": "A",
                }
            }
            status_counts = {"licensed_required": 1}
        else:
            source_health = {
                "mock_source": {
                    "status": "planned" if source_gap else "collected",
                    "source_tier": "S",
                }
            }
            status_counts = {"planned" if source_gap else "collected": 1}
        payload = {
            "fixture_id": f"phase11_test_{briefing_type}",
            "as_of_kst": "2026-06-07 07:50",
            "briefing_type": briefing_type,
            "timezone": "Asia/Seoul",
            "delivery_schedule": {
                "data_cutoff_kst": "2026-06-07 07:50",
                "cutoff_rule": "send_at_kst - 10m",
            },
            "raw_data": {
                "events": [],
                "market_snapshot": {"records": []},
                "liquidity_snapshot": {"records": []},
                "macro_snapshot": {"records": []},
                "after_hours_snapshot": {"records": []},
            },
            "analysis_input": {},
            "expected_evidence_pack": {},
            "source_health": source_health,
            "collection_summary": {"status_counts": status_counts},
        }
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def _fake_pipeline_success(**kwargs: object) -> dict[str, object]:
    fixture_path = Path(str(kwargs["fixture_path"]))
    output_dir = Path(str(kwargs["output_dir"]))
    briefing_type = fixture_path.parent.name
    run_dir = output_dir / "2026-06-07" / briefing_type
    run_dir.mkdir(parents=True, exist_ok=True)
    for artifact in REQUIRED_ARTIFACTS:
        path = run_dir / artifact
        if artifact == "quality_review.json":
            path.write_text(
                json.dumps(
                    {
                        "quality_score": 95,
                        "status": "auto_send_possible",
                        "delivery_decision": "send",
                        "block_issues": [],
                        "warn_issues": [],
                        "professional_quality": {
                            "score": 92,
                            "passed": True,
                            "issue_codes": [],
                        },
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
        elif artifact == "analyst_review.json":
            path.write_text(
                json.dumps(
                    {
                        "professional_quality_score": 92,
                        "issue_codes": [],
                        "passed": True,
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
        elif artifact == "final_briefing.json":
            path.write_text(
                json.dumps(
                    {
                        "max_parts": 2,
                        "parts": ["전문 애널리스트 관점의 최종 문장입니다."],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
        elif artifact == "event_clusters.json":
            path.write_text(json.dumps({"clusters": []}, ensure_ascii=False), encoding="utf-8")
        elif artifact == "evidence_pack.json":
            path.write_text(json.dumps({"verified_facts": []}, ensure_ascii=False), encoding="utf-8")
        elif artifact == "llm_trace.json":
            path.write_text(
                json.dumps(
                    {"calls": [{"step": "primary", "provider": "fake", "model_id": "model", "status": "success"}]},
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
        elif artifact.endswith(".json"):
            path.write_text("{}", encoding="utf-8")
        else:
            path.write_text("전문 애널리스트 관점의 최종 문장입니다.", encoding="utf-8")
    return {
        "run_dir": str(run_dir),
        "briefing_type": briefing_type,
        "quality_score": 95,
        "professional_quality_score": 92,
        "quality_status": "auto_send_possible",
        "delivery_decision": "send",
        "telegram_parts": 1,
        "llm_call_count": 1,
    }


def _fake_pipeline_limit_failure(**kwargs: object) -> dict[str, object]:
    fixture_path = Path(str(kwargs["fixture_path"]))
    output_dir = Path(str(kwargs["output_dir"]))
    briefing_type = fixture_path.parent.name
    run_dir = output_dir / "2026-06-07" / briefing_type
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "llm_trace.json").write_text(
        json.dumps(
            {
                "calls": [
                    {
                        "briefing_type": briefing_type,
                        "step": "primary",
                        "provider": "gemini",
                        "model_id": "gemini-3.5-flash",
                        "status": "error",
                        "error_type": "LlmError",
                        "error_message": "LLM HTTP 429: quota exceeded",
                        "error_category": "quota_exhausted",
                        "http_status": 429,
                        "retry_after_seconds": 27,
                        "quota_metric": "generate_content_free_tier_requests",
                        "quota_id": "GenerateRequestsPerDayPerProjectPerModel-FreeTier",
                    }
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    raise LlmError(
        "LLM HTTP 429: quota exceeded",
        http_status=429,
        error_category="quota_exhausted",
    )


def _validator(root: Path) -> JsonSchemaValidator:
    return JsonSchemaValidator(SchemaRegistry(root / "schemas"))


if __name__ == "__main__":
    unittest.main()
