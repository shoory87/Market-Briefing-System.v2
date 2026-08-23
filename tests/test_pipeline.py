from pathlib import Path
from tempfile import TemporaryDirectory
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import unittest

from market_briefing.cli import main
from market_briefing.config import RuntimeConfig
from market_briefing.evidence_pack import generate_evidence_pack
from market_briefing.errors import MarketBriefingError
from market_briefing.fixture import load_fixture
from market_briefing.pipeline import run_briefing_pipeline, run_morning_intraday_pipeline
from market_briefing.routing import load_model_routing
from market_briefing.structured_briefing import build_structured_briefing


class PipelineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(__file__).resolve().parents[1]

    def test_pipeline_writes_all_vertical_slice_outputs(self) -> None:
        runtime = RuntimeConfig.load(self.root, env_file=self.root / ".env.missing")
        routing = load_model_routing(
            self.root / "configs" / "model_routing.example.json"
        )
        with TemporaryDirectory() as temp_dir:
            summary = run_morning_intraday_pipeline(
                project_root=self.root,
                fixture_path=self.root / "fixtures" / "intraday_sample_input.json",
                runtime=runtime,
                routing=routing,
                output_dir=Path(temp_dir),
                llm_mode="sample",
            )
            run_dir = Path(summary["run_dir"])
            expected_files = [
                "master_context.json",
                "evidence_pack.json",
                "evidence_pack_comparison.json",
                "event_clusters.json",
                "analysis_output.json",
                "structured_briefing.json",
                "analyst_memo.json",
                "final_briefing.json",
                "quality_review.json",
                "analyst_review.json",
                "telegram_preview.txt",
            ]

            for name in expected_files:
                self.assertTrue((run_dir / name).exists(), name)

            review = json.loads((run_dir / "quality_review.json").read_text(encoding="utf-8"))
            analyst_review = json.loads((run_dir / "analyst_review.json").read_text(encoding="utf-8"))
            final_briefing = json.loads((run_dir / "final_briefing.json").read_text(encoding="utf-8"))
            preview = (run_dir / "telegram_preview.txt").read_text(encoding="utf-8")

        self.assertEqual(summary["quality_score"], 94)
        self.assertEqual(summary["professional_quality_score"], 98)
        self.assertEqual(review["delivery_decision"], "send")
        self.assertEqual(analyst_review["professional_quality_score"], 98)
        self.assertEqual(final_briefing["prompt_profile"], "final_writer.morning_intraday.flow_check.v1")
        self.assertLessEqual(len(final_briefing["parts"]), final_briefing["max_parts"])
        self.assertIn("[오전장중]", preview)
        self.assertIn("오전장은 뉴스보다 실제 돈", preview)

    def test_afternoon_pipeline_uses_common_briefing_flow(self) -> None:
        runtime = RuntimeConfig.load(self.root, env_file=self.root / ".env.missing")
        routing = load_model_routing(
            self.root / "configs" / "model_routing.example.json"
        )
        with TemporaryDirectory() as temp_dir:
            summary = run_briefing_pipeline(
                project_root=self.root,
                fixture_path=self.root / "fixtures" / "afternoon_sample_input.json",
                runtime=runtime,
                routing=routing,
                output_dir=Path(temp_dir),
                llm_mode="sample",
            )
            run_dir = Path(summary["run_dir"])
            structured = json.loads(
                (run_dir / "structured_briefing.json").read_text(encoding="utf-8")
            )
            review = json.loads((run_dir / "quality_review.json").read_text(encoding="utf-8"))
            preview = (run_dir / "telegram_preview.txt").read_text(encoding="utf-8")

        self.assertEqual(summary["briefing_type"], "afternoon_briefing")
        self.assertEqual(summary["quality_score"], 94)
        self.assertEqual(summary["professional_quality_score"], 98)
        self.assertLessEqual(summary["telegram_parts"], 3)
        self.assertEqual(review["professional_quality"]["issue_codes"], [])
        self.assertIn("morning_flow_persistence", structured["analyst_take"])
        self.assertIn("turnover_expansion_view", structured["analyst_take"])
        self.assertIn("[오후]", preview)
        self.assertIn("오전에 세운 반도체 주도 시나리오", preview)

    def test_afternoon_intraday_pipeline_uses_common_briefing_flow(self) -> None:
        runtime = RuntimeConfig.load(self.root, env_file=self.root / ".env.missing")
        routing = load_model_routing(
            self.root / "configs" / "model_routing.example.json"
        )
        with TemporaryDirectory() as temp_dir:
            summary = run_briefing_pipeline(
                project_root=self.root,
                fixture_path=self.root / "fixtures" / "afternoon_intraday_sample_input.json",
                runtime=runtime,
                routing=routing,
                output_dir=Path(temp_dir),
                llm_mode="sample",
                require_evidence_match=True,
            )
            run_dir = Path(summary["run_dir"])
            structured = json.loads(
                (run_dir / "structured_briefing.json").read_text(encoding="utf-8")
            )
            review = json.loads((run_dir / "quality_review.json").read_text(encoding="utf-8"))
            preview = (run_dir / "telegram_preview.txt").read_text(encoding="utf-8")

        self.assertEqual(summary["briefing_type"], "afternoon_intraday_briefing")
        self.assertEqual(summary["quality_score"], 94)
        self.assertEqual(summary["professional_quality_score"], 98)
        self.assertLessEqual(summary["telegram_parts"], 2)
        self.assertEqual(review["professional_quality"]["issue_codes"], [])
        self.assertIn("afternoon_flow_persistence", structured["analyst_take"])
        self.assertIn("program_trade_shift", structured["analyst_take"])
        self.assertIn("sector_leadership_status", structured["analyst_take"])
        self.assertIn("[오후장중]", preview)
        self.assertIn("장마감 전", preview)

    def test_morning_pipeline_uses_common_briefing_flow(self) -> None:
        runtime = RuntimeConfig.load(self.root, env_file=self.root / ".env.missing")
        routing = load_model_routing(
            self.root / "configs" / "model_routing.example.json"
        )
        with TemporaryDirectory() as temp_dir:
            summary = run_briefing_pipeline(
                project_root=self.root,
                fixture_path=self.root / "fixtures" / "morning_sample_input.json",
                runtime=runtime,
                routing=routing,
                output_dir=Path(temp_dir),
                llm_mode="sample",
                require_evidence_match=True,
            )
            run_dir = Path(summary["run_dir"])
            structured = json.loads(
                (run_dir / "structured_briefing.json").read_text(encoding="utf-8")
            )
            review = json.loads((run_dir / "quality_review.json").read_text(encoding="utf-8"))
            preview = (run_dir / "telegram_preview.txt").read_text(encoding="utf-8")

        self.assertEqual(summary["briefing_type"], "morning_briefing")
        self.assertEqual(summary["quality_score"], 94)
        self.assertEqual(summary["professional_quality_score"], 100)
        self.assertLessEqual(summary["telegram_parts"], 4)
        self.assertEqual(review["professional_quality"]["issue_codes"], [])
        self.assertIn("overnight_to_korea_link", structured["analyst_take"])
        self.assertIn("opening_30min_check", structured["analyst_take"])
        self.assertIn("[오전]", preview)
        self.assertIn("첫 30분", preview)

    def test_closing_pipeline_uses_common_briefing_flow(self) -> None:
        runtime = RuntimeConfig.load(self.root, env_file=self.root / ".env.missing")
        routing = load_model_routing(
            self.root / "configs" / "model_routing.example.json"
        )
        with TemporaryDirectory() as temp_dir:
            summary = run_briefing_pipeline(
                project_root=self.root,
                fixture_path=self.root / "fixtures" / "closing_sample_input.json",
                runtime=runtime,
                routing=routing,
                output_dir=Path(temp_dir),
                llm_mode="sample",
                require_evidence_match=True,
            )
            run_dir = Path(summary["run_dir"])
            structured = json.loads(
                (run_dir / "structured_briefing.json").read_text(encoding="utf-8")
            )
            review = json.loads((run_dir / "quality_review.json").read_text(encoding="utf-8"))
            preview = (run_dir / "telegram_preview.txt").read_text(encoding="utf-8")

        self.assertEqual(summary["briefing_type"], "closing_briefing")
        self.assertEqual(summary["quality_score"], 94)
        self.assertEqual(summary["professional_quality_score"], 100)
        self.assertLessEqual(summary["telegram_parts"], 4)
        self.assertEqual(review["professional_quality"]["issue_codes"], [])
        self.assertIn("what_matters_tomorrow", structured["analyst_take"])
        self.assertIn("base_case", structured["analyst_take"])
        self.assertIn("[장마감]", preview)
        self.assertIn("다음 거래일", preview)

    def test_weekend_news_pipeline_uses_common_briefing_flow(self) -> None:
        runtime = RuntimeConfig.load(self.root, env_file=self.root / ".env.missing")
        routing = load_model_routing(
            self.root / "configs" / "model_routing.example.json"
        )
        with TemporaryDirectory() as temp_dir:
            summary = run_briefing_pipeline(
                project_root=self.root,
                fixture_path=self.root / "fixtures" / "weekend_news_sample_input.json",
                runtime=runtime,
                routing=routing,
                output_dir=Path(temp_dir),
                llm_mode="sample",
                require_evidence_match=True,
            )
            run_dir = Path(summary["run_dir"])
            structured = json.loads(
                (run_dir / "structured_briefing.json").read_text(encoding="utf-8")
            )
            review = json.loads((run_dir / "quality_review.json").read_text(encoding="utf-8"))
            preview = (run_dir / "telegram_preview.txt").read_text(encoding="utf-8")

        self.assertEqual(summary["briefing_type"], "weekend_news_briefing")
        self.assertEqual(summary["quality_score"], 100)
        self.assertEqual(summary["professional_quality_score"], 100)
        self.assertLessEqual(summary["telegram_parts"], 2)
        self.assertEqual(review["professional_quality"]["issue_codes"], [])
        self.assertIn("weekend_to_monday_link", structured["analyst_take"])
        self.assertIn("global_risk_view", structured["analyst_take"])
        self.assertIn("monday_opening_checkpoints", structured["analyst_take"])
        self.assertIn("[주말뉴스]", preview)
        self.assertIn("월요일", preview)

    def test_weekly_strategy_pipeline_uses_common_briefing_flow(self) -> None:
        runtime = RuntimeConfig.load(self.root, env_file=self.root / ".env.missing")
        routing = load_model_routing(
            self.root / "configs" / "model_routing.example.json"
        )
        with TemporaryDirectory() as temp_dir:
            summary = run_briefing_pipeline(
                project_root=self.root,
                fixture_path=self.root / "fixtures" / "weekly_strategy_sample_input.json",
                runtime=runtime,
                routing=routing,
                output_dir=Path(temp_dir),
                llm_mode="sample",
                require_evidence_match=True,
            )
            run_dir = Path(summary["run_dir"])
            structured = json.loads(
                (run_dir / "structured_briefing.json").read_text(encoding="utf-8")
            )
            review = json.loads((run_dir / "quality_review.json").read_text(encoding="utf-8"))
            preview = (run_dir / "telegram_preview.txt").read_text(encoding="utf-8")

        self.assertEqual(summary["briefing_type"], "weekly_strategy_report")
        self.assertEqual(summary["quality_score"], 100)
        self.assertEqual(summary["professional_quality_score"], 100)
        self.assertLessEqual(summary["telegram_parts"], 2)
        self.assertEqual(review["professional_quality"]["issue_codes"], [])
        self.assertIn("weekly_market_structure", structured["analyst_take"])
        self.assertIn("sector_rotation_summary", structured["analyst_take"])
        self.assertIn("next_week_priority", structured["analyst_take"])
        self.assertIn("next_week_checkpoints", structured["analyst_take"])
        self.assertIn("[주간전략]", preview)
        self.assertIn("다음 주", preview)

    def test_monthly_strategy_pipeline_uses_common_briefing_flow(self) -> None:
        runtime = RuntimeConfig.load(self.root, env_file=self.root / ".env.missing")
        routing = load_model_routing(
            self.root / "configs" / "model_routing.example.json"
        )
        with TemporaryDirectory() as temp_dir:
            summary = run_briefing_pipeline(
                project_root=self.root,
                fixture_path=self.root / "fixtures" / "monthly_strategy_sample_input.json",
                runtime=runtime,
                routing=routing,
                output_dir=Path(temp_dir),
                llm_mode="sample",
                require_evidence_match=True,
            )
            run_dir = Path(summary["run_dir"])
            structured = json.loads(
                (run_dir / "structured_briefing.json").read_text(encoding="utf-8")
            )
            review = json.loads((run_dir / "quality_review.json").read_text(encoding="utf-8"))
            preview = (run_dir / "telegram_preview.txt").read_text(encoding="utf-8")

        self.assertEqual(summary["briefing_type"], "monthly_strategy_report")
        self.assertEqual(summary["quality_score"], 100)
        self.assertEqual(summary["professional_quality_score"], 100)
        self.assertLessEqual(summary["telegram_parts"], 2)
        self.assertEqual(review["professional_quality"]["issue_codes"], [])
        self.assertIn("monthly_market_structure", structured["analyst_take"])
        self.assertIn("industry_cycle_view", structured["analyst_take"])
        self.assertIn("capital_flow_view", structured["analyst_take"])
        self.assertIn("next_month_priority", structured["analyst_take"])
        self.assertIn("next_month_checkpoints", structured["analyst_take"])
        self.assertIn("[월간전략]", preview)
        self.assertIn("다음 달", preview)

    def test_after_hours_pipeline_uses_conditional_delivery_flow(self) -> None:
        runtime = RuntimeConfig.load(self.root, env_file=self.root / ".env.missing")
        routing = load_model_routing(
            self.root / "configs" / "model_routing.example.json"
        )
        with TemporaryDirectory() as temp_dir:
            summary = run_briefing_pipeline(
                project_root=self.root,
                fixture_path=self.root / "fixtures" / "after_hours_sample_input.json",
                runtime=runtime,
                routing=routing,
                output_dir=Path(temp_dir),
                llm_mode="sample",
                require_evidence_match=True,
            )
            run_dir = Path(summary["run_dir"])
            structured = json.loads(
                (run_dir / "structured_briefing.json").read_text(encoding="utf-8")
            )
            review = json.loads((run_dir / "quality_review.json").read_text(encoding="utf-8"))
            preview = (run_dir / "telegram_preview.txt").read_text(encoding="utf-8")

        self.assertEqual(summary["briefing_type"], "after_hours_briefing")
        self.assertEqual(summary["quality_score"], 100)
        self.assertEqual(summary["professional_quality_score"], 100)
        self.assertEqual(summary["delivery_decision"], "send")
        self.assertLessEqual(summary["telegram_parts"], 2)
        self.assertEqual(review["schedule_type"], "non_regular")
        self.assertEqual(review["delivery_decision"], "send")
        self.assertIn("conditional_trigger", structured["delivery_policy"])
        self.assertEqual(
            structured["delivery_policy"]["conditional_trigger"],
            structured["analyst_take"]["after_hours_trigger"],
        )
        self.assertIn("after_hours_trigger", structured["analyst_take"])
        self.assertIn("next_day_strategy_change", structured["analyst_take"])
        self.assertIn("nxt_after_market_view", structured["analyst_take"])
        self.assertIn("overnight_risk_view", structured["analyst_take"])
        self.assertIn("next_day_checkpoints", structured["analyst_take"])
        self.assertIn("[시간외]", preview)
        self.assertIn("내일", preview)

    def test_after_hours_structured_briefing_clears_collection_trigger_without_analyst_trigger(
        self,
    ) -> None:
        fixture = load_fixture(self.root / "fixtures" / "after_hours_sample_input.json")
        evidence = generate_evidence_pack(fixture)
        analysis = json.loads(
            json.dumps(fixture.data["expected_analysis_output"], ensure_ascii=False)
        )
        analysis["analyst_take"].pop("after_hours_trigger")

        structured = build_structured_briefing(fixture, evidence, analysis)

        self.assertIsNone(structured["delivery_policy"]["conditional_trigger"])

    def test_after_hours_no_flow_evidence_omits_synthetic_flow_sections(self) -> None:
        fixture = load_fixture(self.root / "fixtures" / "after_hours_sample_input.json")
        evidence = generate_evidence_pack(fixture)
        evidence["verified_facts"] = []
        analysis = {
            "briefing_type": "after_hours_briefing",
            "analyst_take": {
                "market_character": "공식 정책 이벤트를 점검하는 장후 구간",
                "core_judgment": (
                    "시장 전체 전략을 바꿀 트리거로 보기 어려워 "
                    "기존 점검 순서를 유지한다."
                ),
                "what_to_watch": [
                    "정책 재료가 ETF 시장 전반으로 확산되는지",
                    "장전 거래대금이 정책 민감 상품에 집중되는지",
                ],
                "confidence": "medium",
            },
            "narrative_blocks": [],
        }

        structured = build_structured_briefing(fixture, evidence, analysis)

        section_ids = {section["section_id"] for section in structured["sections"]}
        self.assertNotIn("liquidity_check", section_ids)
        self.assertNotIn("program_trade", section_ids)
        trigger_section = next(
            section
            for section in structured["sections"]
            if section["section_id"] == "after_hours_trigger_check"
        )
        self.assertNotIn("foreign_flow", trigger_section["data_refs"])
        self.assertNotIn("program_trade", trigger_section["data_refs"])
        market_ref = next(
            ref
            for ref in structured["judgment_refs"]
            if ref["judgment_id"] == "market_character"
        )
        self.assertNotIn("프로그램 매매", market_ref["rationale"])

    def test_run_cli_executes_sample_pipeline(self) -> None:
        with TemporaryDirectory() as temp_dir:
            with redirect_stdout(StringIO()) as stdout, redirect_stderr(StringIO()):
                code = main(
                    [
                        "run",
                        "--input",
                        "fixtures/intraday_sample_input.json",
                        "--llm-mode",
                        "sample",
                        "--output-dir",
                        temp_dir,
                    ]
                )

        self.assertEqual(code, 0)
        self.assertIn("quality_score: 94", stdout.getvalue())
        self.assertIn("professional_quality_score: 98", stdout.getvalue())

    def test_run_cli_accepts_promoted_collection_input(self) -> None:
        with TemporaryDirectory() as temp_dir:
            with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
                collect_code = main(
                    [
                        "collect-sources",
                        "--briefing-type",
                        "morning_intraday_briefing",
                        "--as-of-kst",
                        "2026-06-03 10:30",
                        "--output-dir",
                        temp_dir,
                    ]
                )
            briefing_input = (
                Path(temp_dir)
                / "2026-06-03"
                / "morning_intraday_briefing"
                / "briefing_input.json"
            )
            with redirect_stdout(StringIO()) as stdout, redirect_stderr(StringIO()):
                run_code = main(
                    [
                        "run",
                        "--input",
                        str(briefing_input),
                        "--llm-mode",
                        "sample",
                        "--output-dir",
                        temp_dir,
                    ]
                )

        self.assertEqual(collect_code, 0)
        self.assertEqual(run_code, 0)
        self.assertIn("quality_status:", stdout.getvalue())

    def test_pipeline_can_require_expected_evidence_match(self) -> None:
        runtime = RuntimeConfig.load(self.root, env_file=self.root / ".env.missing")
        routing = load_model_routing(
            self.root / "configs" / "model_routing.example.json"
        )
        fixture_data = json.loads(
            (self.root / "fixtures" / "intraday_sample_input.json").read_text(encoding="utf-8")
        )
        fixture_data["expected_evidence_pack"]["verified_facts"][0]["text"] = "mismatch"

        with TemporaryDirectory() as temp_dir:
            fixture_path = Path(temp_dir) / "mismatch_fixture.json"
            fixture_path.write_text(
                json.dumps(fixture_data, ensure_ascii=False),
                encoding="utf-8",
            )

            with self.assertRaises(MarketBriefingError):
                run_briefing_pipeline(
                    project_root=self.root,
                    fixture_path=fixture_path,
                    runtime=runtime,
                    routing=routing,
                    output_dir=Path(temp_dir) / "outputs",
                    llm_mode="sample",
                    require_evidence_match=True,
                )


if __name__ == "__main__":
    unittest.main()
