from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from market_briefing.config import RuntimeConfig
from market_briefing.closing_liquidity_grounding import (
    ground_closing_liquidity_direction,
)
from market_briefing.jsonio import load_json_file
from market_briefing.liquidity_source_lock import (
    has_unsupported_liquidity_direction,
)
from market_briefing.pipeline import run_briefing_pipeline
from market_briefing.routing import load_model_routing


def _flow_fact(
    axis: str,
    text: str,
    value: int = 1,
    market: str = "kospi",
) -> dict[str, str | list[int] | list[str]]:
    return {
        "fact_id": f"{axis}_{market}",
        "text": text,
        "numeric_values": [value],
        "data_refs": [
            f"raw_data.liquidity_snapshot.{axis}.{market}_net_buy_krw"
        ],
    }


class Phase15AvFixPackTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(__file__).resolve().parents[1]

    def test_source_enriched_closing_sample_follows_verified_sell_direction(
        self,
    ) -> None:
        source = load_json_file(self.root / "fixtures" / "closing_sample_input.json")
        source.pop("expected_analysis_output", None)
        source["expected_evidence_pack"] = {}
        liquidity = source["raw_data"]["liquidity_snapshot"]
        liquidity["foreign_flow"]["kospi_net_buy_krw"] = -1_684_998_000_000
        liquidity["foreign_flow"]["kosdaq_net_buy_krw"] = -387_841_000_000
        liquidity["institution_flow"]["kospi_net_buy_krw"] = -2_219_399_000_000
        liquidity["institution_flow"]["kosdaq_net_buy_krw"] = 173_625_000_000
        liquidity["program_trade"]["kospi_net_buy_krw"] = -1_771_480_000_000
        liquidity["program_trade"]["kosdaq_net_buy_krw"] = -185_555_000_000
        liquidity["program_trade"]["direction"] = "net_sell"
        liquidity["etf_theme_flows"] = []

        runtime = RuntimeConfig.load(self.root, env_file=self.root / ".env.example")
        routing = load_model_routing(
            self.root / "configs" / "model_routing.example.json"
        )
        with TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            input_path = temp_root / "briefing_input.json"
            input_path.write_text(
                json.dumps(source, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )

            summary = run_briefing_pipeline(
                project_root=self.root,
                fixture_path=input_path,
                runtime=runtime,
                routing=routing,
                output_dir=temp_root / "outputs",
                llm_mode="sample",
            )
            run_dir = Path(summary["run_dir"])
            analysis = load_json_file(run_dir / "analysis_output.json")
            evidence = load_json_file(run_dir / "evidence_pack.json")
            final_briefing = load_json_file(run_dir / "final_briefing.json")
            quality_review = load_json_file(run_dir / "quality_review.json")
            analyst_review = load_json_file(run_dir / "analyst_review.json")

        delivery_text = "\n".join(final_briefing["parts"])
        self.assertIn("순매도", delivery_text)
        self.assertNotIn("프로그램 순매수", delivery_text)
        self.assertNotIn("반도체 수급은 살아남고", delivery_text)
        self.assertFalse(
            has_unsupported_liquidity_direction(delivery_text, evidence)
        )
        self.assertEqual(
            summary["delivery_decision"],
            "send",
            msg=json.dumps(quality_review, ensure_ascii=False, indent=2),
        )
        self.assertGreaterEqual(summary["quality_score"], 85)
        self.assertGreaterEqual(summary["professional_quality_score"], 88)
        self.assertNotIn(
            "generic_risk_comment",
            analyst_review["issue_codes"],
        )
        self.assertTrue(
            analysis["analysis_flags"]["source_enriched_sample_adaptation"]
        )

    def test_closing_sample_qualifies_kospi_when_kosdaq_direction_opposes(
        self,
    ) -> None:
        source = load_json_file(self.root / "fixtures" / "closing_sample_input.json")
        source.pop("expected_analysis_output", None)
        source["expected_evidence_pack"] = {}
        source["source_health"]["kis_market_liquidity"] = {
            "status": "collected",
            "source_tier": "A",
        }
        liquidity = source["raw_data"]["liquidity_snapshot"]
        liquidity["foreign_flow"]["kospi_net_buy_krw"] = 952_291_000_000
        liquidity["foreign_flow"]["kosdaq_net_buy_krw"] = -247_188_000_000
        liquidity["institution_flow"]["kospi_net_buy_krw"] = 3_215_898_000_000
        liquidity["institution_flow"]["kosdaq_net_buy_krw"] = 158_686_000_000
        liquidity["program_trade"]["kospi_net_buy_krw"] = 1_067_432_000_000
        liquidity["program_trade"]["kosdaq_net_buy_krw"] = -184_137_000_000
        liquidity["program_trade"]["direction"] = "net_buy"
        liquidity["etf_theme_flows"] = []

        runtime = RuntimeConfig.load(self.root, env_file=self.root / ".env.example")
        routing = load_model_routing(
            self.root / "configs" / "model_routing.example.json"
        )
        with TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            input_path = temp_root / "briefing_input.json"
            input_path.write_text(
                json.dumps(source, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )

            summary = run_briefing_pipeline(
                project_root=self.root,
                fixture_path=input_path,
                runtime=runtime,
                routing=routing,
                output_dir=temp_root / "outputs",
                llm_mode="sample",
            )
            run_dir = Path(summary["run_dir"])
            evidence = load_json_file(run_dir / "evidence_pack.json")
            final_briefing = load_json_file(run_dir / "final_briefing.json")
            quality_review = load_json_file(run_dir / "quality_review.json")

        delivery_text = "\n".join(final_briefing["parts"])
        evidence["verified_facts"] = [
            {
                "fact_id": "foreign_mixed_market",
                "text": "외국인은 KOSPI 순매수, KOSDAQ 순매도다.",
                "source": "fixture",
                "source_tier": "A",
                "verification_status": "confirmed",
                "numeric_values": [952_291_000_000, -247_188_000_000],
                "data_refs": [
                    "raw_data.liquidity_snapshot.foreign_flow.kospi_net_buy_krw",
                    "raw_data.liquidity_snapshot.foreign_flow.kosdaq_net_buy_krw",
                ],
            },
            {
                "fact_id": "institution_buy_both_markets",
                "text": "기관은 KOSPI와 KOSDAQ에서 순매수다.",
                "source": "fixture",
                "source_tier": "A",
                "verification_status": "confirmed",
                "numeric_values": [3_215_898_000_000, 158_686_000_000],
                "data_refs": [
                    "raw_data.liquidity_snapshot.institution_flow.kospi_net_buy_krw",
                    "raw_data.liquidity_snapshot.institution_flow.kosdaq_net_buy_krw",
                ],
            },
            {
                "fact_id": "program_mixed_market",
                "text": "프로그램은 KOSPI 순매수, KOSDAQ 순매도다.",
                "source": "fixture",
                "source_tier": "A",
                "verification_status": "confirmed",
                "numeric_values": [1_067_432_000_000, -184_137_000_000],
                "data_refs": [
                    "raw_data.liquidity_snapshot.program_trade.kospi_net_buy_krw",
                    "raw_data.liquidity_snapshot.program_trade.kosdaq_net_buy_krw",
                ],
            },
        ]
        self.assertIn("KOSPI 외국인·기관·프로그램 순매수가", delivery_text)
        self.assertNotIn(
            "현재 시장은 외국인·기관·프로그램 순매수가",
            delivery_text,
        )
        self.assertFalse(
            has_unsupported_liquidity_direction(delivery_text, evidence)
        )
        self.assertEqual(
            summary["delivery_decision"],
            "send",
            msg=json.dumps(quality_review, ensure_ascii=False, indent=2),
        )
        self.assertGreaterEqual(summary["quality_score"], 85)
        self.assertGreaterEqual(summary["professional_quality_score"], 88)

    def test_closing_grounding_qualifies_mixed_market_flow_claims(self) -> None:
        analysis_output = {
            "analyst_take": {
                "market_character": "마감 수급 장세",
                "core_judgment": "마감 수급을 점검한다.",
                "liquidity_quality": "투자자별 수급을 점검한다.",
                "program_trade_view": "프로그램 수급을 점검한다.",
                "sector_rotation_view": "업종 확산을 점검한다.",
                "what_matters_tomorrow": "다음 거래일 수급을 점검한다.",
                "base_case": "수급 지속성을 점검한다.",
                "tomorrow_checkpoints": ["수급 지속 여부"],
                "risk_case": "수급 동행이 약해지면 흐름도 약해질 수 있다.",
                "confidence": "medium",
            }
        }
        evidence_pack = {
            "verified_facts": [
                _flow_fact("foreign_flow", "외국인은 KOSPI에서 순매수다."),
                _flow_fact("institution_flow", "기관은 KOSPI에서 순매수다."),
                _flow_fact("individual_flow", "개인은 KOSPI에서 순매도다.", -1),
                _flow_fact("program_trade", "KOSPI 프로그램 매매는 순매수다."),
                _flow_fact("foreign_flow", "외국인은 KOSDAQ에서 순매도다.", -1, "kosdaq"),
                _flow_fact("institution_flow", "기관은 KOSDAQ에서 순매도다.", -1, "kosdaq"),
                _flow_fact("individual_flow", "개인은 KOSDAQ에서 순매수다.", 1, "kosdaq"),
                _flow_fact("program_trade", "KOSDAQ 프로그램 매매는 순매도다.", -1, "kosdaq"),
            ]
        }

        grounded = ground_closing_liquidity_direction(
            analysis_output,
            evidence_pack,
        )

        self.assertIsNotNone(grounded)
        combined = json.dumps(grounded, ensure_ascii=False)
        self.assertFalse(has_unsupported_liquidity_direction(combined, evidence_pack))
        risk_case = grounded["analyst_take"]["risk_case"]
        self.assertIn("전환되면", risk_case)
        self.assertIn("후퇴", risk_case)


if __name__ == "__main__":
    unittest.main()
