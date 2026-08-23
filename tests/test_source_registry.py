from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
import unittest

from market_briefing.cli import main
from market_briefing.source_registry import (
    SourceRegistryError,
    load_source_registry,
    validate_source_registry,
)


class SourceRegistryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(__file__).resolve().parents[1]
        self.registry = load_source_registry(
            self.root / "configs" / "source_registry.example.json"
        )

    def test_loads_source_registry(self) -> None:
        self.assertEqual(self.registry.schema_version, "source_registry.v1")
        self.assertGreaterEqual(len(self.registry.sources), 8)

    def test_afternoon_intraday_source_plan_contains_market_flow_sources(self) -> None:
        sources = self.registry.sources_for_briefing("afternoon_intraday_briefing")
        source_ids = {source["source_id"] for source in sources}

        self.assertIn("krx_market_snapshot", source_ids)
        self.assertIn("krx_investor_flow", source_ids)
        self.assertIn("krx_program_trade", source_ids)
        self.assertIn("krx_etf_theme_flow", source_ids)
        self.assertIn("kis_market_quote", source_ids)
        self.assertIn("market_snapshot", self.registry.output_keys_for_briefing("afternoon_intraday_briefing"))

    def test_all_operational_briefing_types_have_source_requirements(self) -> None:
        expected = {
            "morning_briefing",
            "morning_intraday_briefing",
            "afternoon_briefing",
            "afternoon_intraday_briefing",
            "closing_briefing",
            "weekend_news_briefing",
            "weekly_strategy_report",
            "monthly_strategy_report",
            "after_hours_briefing",
        }

        for briefing_type in expected:
            with self.subTest(briefing_type=briefing_type):
                self.assertTrue(self.registry.sources_for_briefing(briefing_type))

    def test_phase6_registry_contains_all_requested_official_providers(self) -> None:
        source_ids = {source["source_id"] for source in self.registry.sources}
        expected = {
            "dart_disclosures",
            "naver_news_search",
            "krx_market_snapshot",
            "krx_investor_flow",
            "krx_program_trade",
            "krx_etf_theme_flow",
            "fred_macro",
            "bls_macro",
            "alpha_vantage_global",
            "bok_ecos",
            "kis_market_quote",
            "kis_market_liquidity",
            "data_go_kr_market_data",
            "nxt_after_hours_delayed",
            "official_news_rss",
            "domestic_major_news_rss",
            "global_high_trust_news_rss",
            "google_news_rss",
            "licensed_news_feeds",
        }

        self.assertTrue(expected.issubset(source_ids))

    def test_phase15au_routes_kis_liquidity_to_closing_only(self) -> None:
        closing_ids = {
            source["source_id"]
            for source in self.registry.sources_for_briefing("closing_briefing")
        }
        intraday_ids = {
            source["source_id"]
            for source in self.registry.sources_for_briefing(
                "morning_intraday_briefing"
            )
        }

        self.assertIn("kis_market_liquidity", closing_ids)
        self.assertNotIn("kis_market_liquidity", intraday_ids)

        source = next(
            item
            for item in self.registry.sources
            if item["source_id"] == "kis_market_liquidity"
        )
        self.assertTrue(source["read_only_only"])
        self.assertEqual(source["amount_multiplier_krw"], 1_000_000)
        self.assertEqual(
            source["excluded_endpoint_classes"],
            ["orders", "accounts", "auto_trading"],
        )

    def test_phase15au_registry_rejects_incomplete_kis_market_contract(self) -> None:
        data = deepcopy(self.registry.data)
        source = next(
            item
            for item in data["sources"]
            if item["source_id"] == "kis_market_liquidity"
        )
        source["markets"] = [source["markets"][0]]

        with self.assertRaisesRegex(SourceRegistryError, "KOSPI and KOSDAQ"):
            validate_source_registry(data, Path("source_registry.test.json"))

    def test_phase15au_registry_rejects_missing_kis_request_parameter(self) -> None:
        data = deepcopy(self.registry.data)
        source = next(
            item
            for item in data["sources"]
            if item["source_id"] == "kis_market_liquidity"
        )
        del source["markets"][0]["program_params"]["FID_SCTN_CLS_CODE"]

        with self.assertRaisesRegex(SourceRegistryError, "FID_SCTN_CLS_CODE"):
            validate_source_registry(data, Path("source_registry.test.json"))

    def test_phase9a_registry_routes_high_trust_news_sources(self) -> None:
        morning_sources = {
            source["source_id"]
            for source in self.registry.sources_for_briefing("morning_briefing")
        }
        intraday_sources = {
            source["source_id"]
            for source in self.registry.sources_for_briefing("morning_intraday_briefing")
        }

        self.assertIn("domestic_major_news_rss", morning_sources)
        self.assertIn("global_high_trust_news_rss", morning_sources)
        self.assertIn("google_news_rss", morning_sources)
        self.assertIn("licensed_news_feeds", morning_sources)
        self.assertIn("google_news_rss", intraday_sources)
        self.assertEqual(
            self.registry.data["briefing_requirements"]["afternoon_intraday_briefing"],
            [
                "krx_market_snapshot",
                "krx_investor_flow",
                "krx_program_trade",
                "krx_etf_theme_flow",
                "kis_market_quote",
            ],
        )

    def test_phase12_source_gap_sources_have_operational_detail_configs(self) -> None:
        by_id = {source["source_id"]: source for source in self.registry.sources}

        self.assertGreaterEqual(len(by_id["official_news_rss"].get("feed_urls", [])), 3)
        self.assertGreaterEqual(len(by_id["bok_ecos"].get("series", [])), 3)
        self.assertGreaterEqual(len(by_id["data_go_kr_market_data"].get("endpoints", [])), 2)
        self.assertGreaterEqual(len(by_id["company_ir"].get("urls", [])), 3)
        self.assertGreaterEqual(len(by_id["sec_filings"].get("ciks", [])), 3)
        self.assertEqual(
            by_id["company_ir"]["collector_stage"],
            "phase12_live_ready_official_page_registry",
        )
        self.assertEqual(
            by_id["sec_filings"]["collector_stage"],
            "phase12_live_ready_sec_submissions",
        )

    def test_licensed_news_feeds_are_non_blocking_until_contract(self) -> None:
        by_id = {source["source_id"]: source for source in self.registry.sources}
        licensed = by_id["licensed_news_feeds"]

        self.assertEqual(licensed["license_status_policy"], "non_blocking_until_contract")
        self.assertFalse(licensed["required_for_default_operation"])
        self.assertFalse(licensed["blocks_phase_reports"])
        self.assertTrue(licensed["contract_required_before_collection"])
        self.assertEqual(licensed["content_policy"], "metadata_only_after_contract")

    def test_source_health_template_keeps_tier_and_access_method(self) -> None:
        template = self.registry.source_health_template("afternoon_intraday_briefing")

        self.assertEqual(template["krx_market_snapshot"]["source_tier"], "S")
        self.assertEqual(template["krx_program_trade"]["access_method"], "official_webpage")
        self.assertEqual(template["krx_program_trade"]["status"], "planned")

    def test_source_plan_cli(self) -> None:
        with redirect_stdout(StringIO()) as stdout, redirect_stderr(StringIO()):
            code = main(["source-plan", "--briefing-type", "afternoon_intraday_briefing"])

        self.assertEqual(code, 0)
        self.assertIn("source_count: 5", stdout.getvalue())
        self.assertIn("krx_program_trade", stdout.getvalue())


if __name__ == "__main__":
    unittest.main()
