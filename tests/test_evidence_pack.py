from pathlib import Path
from tempfile import TemporaryDirectory
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import unittest

from market_briefing.cli import main
from market_briefing.evidence_pack import (
    compare_expected_evidence_pack,
    generate_evidence_pack,
)
from market_briefing.fixture import load_fixture
from market_briefing.schema_validation import JsonSchemaValidator, SchemaRegistry


class EvidencePackTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(__file__).resolve().parents[1]
        self.fixture = load_fixture(self.root / "fixtures" / "intraday_sample_input.json")

    def test_generates_expected_evidence_pack_from_fixture(self) -> None:
        evidence_pack = generate_evidence_pack(self.fixture)
        comparison = compare_expected_evidence_pack(
            evidence_pack,
            self.fixture.data["expected_evidence_pack"],
        )

        self.assertTrue(comparison.matches, comparison.as_dict())
        self.assertEqual(evidence_pack["as_of_kst"], "2026-06-03 10:30")
        self.assertEqual(evidence_pack["briefing_type"], "morning_intraday_briefing")

    def test_empty_expected_pack_means_no_golden_comparison(self) -> None:
        generated = generate_evidence_pack(self.fixture)

        comparison = compare_expected_evidence_pack(generated, {})

        self.assertTrue(comparison.matches)
        self.assertEqual(comparison.missing, [])
        self.assertEqual(comparison.extra, [])
        self.assertEqual(comparison.changed, [])

    def test_generates_expected_morning_evidence_pack_from_fixture(self) -> None:
        fixture = load_fixture(self.root / "fixtures" / "morning_sample_input.json")
        evidence_pack = generate_evidence_pack(fixture)
        comparison = compare_expected_evidence_pack(
            evidence_pack,
            fixture.data["expected_evidence_pack"],
        )

        self.assertTrue(comparison.matches, comparison.as_dict())
        self.assertEqual(evidence_pack["as_of_kst"], "2026-06-04 07:50")
        self.assertEqual(evidence_pack["briefing_type"], "morning_briefing")
        self.assertEqual(len(evidence_pack["verified_facts"]), 4)

    def test_generates_expected_afternoon_evidence_pack_from_fixture(self) -> None:
        fixture = load_fixture(self.root / "fixtures" / "afternoon_sample_input.json")
        evidence_pack = generate_evidence_pack(fixture)
        comparison = compare_expected_evidence_pack(
            evidence_pack,
            fixture.data["expected_evidence_pack"],
        )

        self.assertTrue(comparison.matches, comparison.as_dict())
        self.assertEqual(evidence_pack["as_of_kst"], "2026-06-03 12:20")
        self.assertEqual(evidence_pack["briefing_type"], "afternoon_briefing")
        self.assertEqual(len(evidence_pack["verified_facts"]), 4)

    def test_generates_expected_afternoon_intraday_evidence_pack_from_fixture(self) -> None:
        fixture = load_fixture(
            self.root / "fixtures" / "afternoon_intraday_sample_input.json"
        )
        evidence_pack = generate_evidence_pack(fixture)
        comparison = compare_expected_evidence_pack(
            evidence_pack,
            fixture.data["expected_evidence_pack"],
        )

        self.assertTrue(comparison.matches, comparison.as_dict())
        self.assertEqual(evidence_pack["as_of_kst"], "2026-06-03 14:10")
        self.assertEqual(evidence_pack["briefing_type"], "afternoon_intraday_briefing")
        self.assertEqual(len(evidence_pack["verified_facts"]), 4)

    def test_generates_expected_closing_evidence_pack_from_fixture(self) -> None:
        fixture = load_fixture(self.root / "fixtures" / "closing_sample_input.json")
        evidence_pack = generate_evidence_pack(fixture)
        comparison = compare_expected_evidence_pack(
            evidence_pack,
            fixture.data["expected_evidence_pack"],
        )

        self.assertTrue(comparison.matches, comparison.as_dict())
        self.assertEqual(evidence_pack["as_of_kst"], "2026-06-04 16:10")
        self.assertEqual(evidence_pack["briefing_type"], "closing_briefing")
        self.assertEqual(len(evidence_pack["verified_facts"]), 7)

    def test_generates_expected_weekend_news_evidence_pack_from_fixture(self) -> None:
        fixture = load_fixture(self.root / "fixtures" / "weekend_news_sample_input.json")
        evidence_pack = generate_evidence_pack(fixture)
        comparison = compare_expected_evidence_pack(
            evidence_pack,
            fixture.data["expected_evidence_pack"],
        )

        self.assertTrue(comparison.matches, comparison.as_dict())
        self.assertEqual(evidence_pack["as_of_kst"], "2026-06-07 07:30")
        self.assertEqual(evidence_pack["briefing_type"], "weekend_news_briefing")
        self.assertEqual(len(evidence_pack["verified_facts"]), 4)

    def test_generates_expected_weekly_strategy_evidence_pack_from_fixture(self) -> None:
        fixture = load_fixture(self.root / "fixtures" / "weekly_strategy_sample_input.json")
        evidence_pack = generate_evidence_pack(fixture)
        comparison = compare_expected_evidence_pack(
            evidence_pack,
            fixture.data["expected_evidence_pack"],
        )

        self.assertTrue(comparison.matches, comparison.as_dict())
        self.assertEqual(evidence_pack["as_of_kst"], "2026-06-07 19:50")
        self.assertEqual(evidence_pack["briefing_type"], "weekly_strategy_report")
        self.assertEqual(len(evidence_pack["verified_facts"]), 4)

    def test_generates_expected_monthly_strategy_evidence_pack_from_fixture(self) -> None:
        fixture = load_fixture(self.root / "fixtures" / "monthly_strategy_sample_input.json")
        evidence_pack = generate_evidence_pack(fixture)
        comparison = compare_expected_evidence_pack(
            evidence_pack,
            fixture.data["expected_evidence_pack"],
        )

        self.assertTrue(comparison.matches, comparison.as_dict())
        self.assertEqual(evidence_pack["as_of_kst"], "2026-06-30 19:50")
        self.assertEqual(evidence_pack["briefing_type"], "monthly_strategy_report")
        self.assertEqual(len(evidence_pack["verified_facts"]), 4)

    def test_generates_expected_after_hours_evidence_pack_from_fixture(self) -> None:
        fixture = load_fixture(self.root / "fixtures" / "after_hours_sample_input.json")
        evidence_pack = generate_evidence_pack(fixture)
        comparison = compare_expected_evidence_pack(
            evidence_pack,
            fixture.data["expected_evidence_pack"],
        )

        self.assertTrue(comparison.matches, comparison.as_dict())
        self.assertEqual(evidence_pack["as_of_kst"], "2026-06-03 20:20")
        self.assertEqual(evidence_pack["briefing_type"], "after_hours_briefing")
        self.assertEqual(len(evidence_pack["verified_facts"]), 4)

    def test_generated_evidence_pack_validates_against_schema(self) -> None:
        registry = SchemaRegistry(self.root / "schemas")
        validator = JsonSchemaValidator(registry)

        issues = validator.validate(
            generate_evidence_pack(self.fixture),
            registry.load("evidence-pack.schema.json"),
        )

        self.assertEqual(issues, [])

    def test_source_tier_comes_from_source_health_metadata(self) -> None:
        fixture = load_fixture(self.root / "fixtures" / "intraday_sample_input.json")
        fixture.data["source_health"] = {
            "krx_market_snapshot": {"status": "ok", "source_tier": "S"},
            "investor_flow": {"status": "ok", "source_tier": "A"},
            "program_trade": {"status": "ok", "source_tier": "A"},
        }

        evidence_pack = generate_evidence_pack(fixture)
        facts = {fact["fact_id"]: fact for fact in evidence_pack["verified_facts"]}

        self.assertEqual(facts["fact_001"]["source_tier"], "S")
        self.assertEqual(facts["fact_002"]["source_tier"], "A")
        self.assertEqual(facts["fact_003"]["source_tier"], "A")
        self.assertEqual(facts["fact_004"]["source_tier"], "A")

    def test_source_tier_uses_phase6_source_registry_ids(self) -> None:
        fixture = load_fixture(self.root / "fixtures" / "intraday_sample_input.json")
        fixture.data["source_health"] = {
            "krx_market_snapshot": {"status": "collected", "source_tier": "S"},
            "krx_investor_flow": {"status": "collected", "source_tier": "S"},
            "krx_program_trade": {"status": "collected", "source_tier": "S"},
        }

        evidence_pack = generate_evidence_pack(fixture)
        facts = {fact["fact_id"]: fact for fact in evidence_pack["verified_facts"]}

        self.assertEqual(facts["fact_001"]["source_tier"], "S")
        self.assertEqual(facts["fact_002"]["source_tier"], "S")
        self.assertEqual(facts["fact_003"]["source_tier"], "S")
        self.assertEqual(facts["fact_004"]["source_tier"], "S")

    def test_negative_liquidity_values_are_described_as_net_selling(self) -> None:
        fixture = load_fixture(self.root / "fixtures" / "intraday_sample_input.json")
        liquidity = fixture.data["raw_data"]["liquidity_snapshot"]
        liquidity["foreign_flow"]["kospi_net_buy_krw"] = -310_000_000_000
        liquidity["foreign_flow"]["kosdaq_net_buy_krw"] = -60_000_000_000
        liquidity["institution_flow"]["kospi_net_buy_krw"] = -180_000_000_000
        liquidity["program_trade"]["kospi_net_buy_krw"] = -125_000_000_000

        evidence_pack = generate_evidence_pack(fixture)
        facts = {fact["fact_id"]: fact for fact in evidence_pack["verified_facts"]}

        self.assertIn("KOSPI에서 3100억원 순매도", facts["fact_002"]["text"])
        self.assertIn("KOSDAQ에서 600억원 순매도", facts["fact_002"]["text"])
        self.assertIn("1800억원 순매도", facts["fact_004"]["text"])
        self.assertIn("1250억원 순매도 방향", facts["fact_003"]["text"])
        self.assertNotIn("-", facts["fact_002"]["text"])

    def test_phase15au_promotes_confirmed_detailed_investor_and_etf_facts(
        self,
    ) -> None:
        fixture = load_fixture(self.root / "fixtures" / "closing_sample_input.json")
        liquidity = fixture.data["raw_data"]["liquidity_snapshot"]
        liquidity["individual_flow"] = {
            "kospi_net_buy_krw": -79_000_000_000,
            "source_id": "kis_market_liquidity",
            "verification_status": "confirmed",
        }
        liquidity["financial_investment_flow"] = {
            "kospi_net_buy_krw": 21_000_000_000,
            "source_id": "kis_market_liquidity",
            "verification_status": "confirmed",
        }
        liquidity["fund_flow"] = {
            "kospi_net_buy_krw": 3_500_000_000,
            "source_id": "kis_market_liquidity",
            "verification_status": "confirmed",
        }
        liquidity["etf_theme_flows"] = [
            {
                "theme": "AI 반도체 ETF",
                "net_flow_krw": 96_000_000_000,
                "source_id": "krx_etf_theme_flow",
                "verification_status": "confirmed",
            }
        ]
        fixture.data["source_health"]["kis_market_liquidity"] = {
            "status": "collected",
            "source_tier": "A",
        }
        fixture.data["source_health"]["krx_etf_theme_flow"] = {
            "status": "collected",
            "source_tier": "A",
        }

        evidence_pack = generate_evidence_pack(fixture)
        facts_by_ref = {
            data_ref: fact
            for fact in evidence_pack["verified_facts"]
            for data_ref in fact.get("data_refs", [])
        }

        self.assertIn(
            "790억원 순매도",
            facts_by_ref[
                "raw_data.liquidity_snapshot.individual_flow.kospi_net_buy_krw"
            ]["text"],
        )
        self.assertIn(
            "210억원 순매수",
            facts_by_ref[
                "raw_data.liquidity_snapshot.financial_investment_flow.kospi_net_buy_krw"
            ]["text"],
        )
        self.assertIn(
            "35억원 순매수",
            facts_by_ref[
                "raw_data.liquidity_snapshot.fund_flow.kospi_net_buy_krw"
            ]["text"],
        )
        self.assertIn(
            "AI 반도체 ETF",
            facts_by_ref[
                "raw_data.liquidity_snapshot.etf_theme_flows.0.net_flow_krw"
            ]["text"],
        )
        phase15au_refs = (
            "raw_data.liquidity_snapshot.individual_flow.kospi_net_buy_krw",
            "raw_data.liquidity_snapshot.financial_investment_flow.kospi_net_buy_krw",
            "raw_data.liquidity_snapshot.fund_flow.kospi_net_buy_krw",
            "raw_data.liquidity_snapshot.etf_theme_flows.0.net_flow_krw",
        )
        self.assertTrue(
            all(facts_by_ref[data_ref]["source_tier"] == "A" for data_ref in phase15au_refs)
        )

    def test_phase15au_does_not_promote_unattributed_etf_fixture_values(self) -> None:
        fixture = load_fixture(self.root / "fixtures" / "closing_sample_input.json")
        for item in fixture.data["raw_data"]["liquidity_snapshot"][
            "etf_theme_flows"
        ]:
            item.pop("source_id", None)
            item.pop("verification_status", None)

        evidence_pack = generate_evidence_pack(fixture)
        data_refs = {
            data_ref
            for fact in evidence_pack["verified_facts"]
            for data_ref in fact.get("data_refs", [])
        }

        self.assertFalse(
            any("etf_theme_flows" in data_ref for data_ref in data_refs)
        )

    def test_phase15au_excludes_unconfirmed_primary_liquidity_facts(self) -> None:
        fixture = load_fixture(self.root / "fixtures" / "closing_sample_input.json")
        liquidity = fixture.data["raw_data"]["liquidity_snapshot"]
        for key in ("foreign_flow", "institution_flow", "program_trade"):
            liquidity[key]["source_id"] = "kis_market_liquidity"
            liquidity[key]["verification_status"] = "needs_confirmation"

        evidence_pack = generate_evidence_pack(fixture)
        data_refs = {
            data_ref
            for fact in evidence_pack["verified_facts"]
            for data_ref in fact.get("data_refs", [])
        }

        self.assertFalse(
            any(
                data_ref.startswith(
                    "raw_data.liquidity_snapshot.foreign_flow."
                )
                for data_ref in data_refs
            )
        )
        self.assertFalse(
            any(
                data_ref.startswith(
                    "raw_data.liquidity_snapshot.institution_flow."
                )
                for data_ref in data_refs
            )
        )
        self.assertFalse(
            any(
                data_ref.startswith(
                    "raw_data.liquidity_snapshot.program_trade."
                )
                for data_ref in data_refs
            )
        )

    def test_phase15au_preserves_attributed_kosdaq_institution_and_program_facts(
        self,
    ) -> None:
        fixture = load_fixture(self.root / "fixtures" / "closing_sample_input.json")
        liquidity = fixture.data["raw_data"]["liquidity_snapshot"]
        for key in ("foreign_flow", "institution_flow", "program_trade"):
            liquidity[key]["source_id"] = "kis_market_liquidity"
            liquidity[key]["verification_status"] = "confirmed"
        fixture.data["source_health"]["kis_market_liquidity"] = {
            "status": "collected",
            "source_tier": "A",
        }

        evidence_pack = generate_evidence_pack(fixture)
        facts_by_ref = {
            data_ref: fact
            for fact in evidence_pack["verified_facts"]
            for data_ref in fact.get("data_refs", [])
        }

        institution_ref = (
            "raw_data.liquidity_snapshot.institution_flow.kosdaq_net_buy_krw"
        )
        program_ref = (
            "raw_data.liquidity_snapshot.program_trade.kosdaq_net_buy_krw"
        )
        self.assertIn(institution_ref, facts_by_ref)
        self.assertIn(program_ref, facts_by_ref)
        self.assertEqual(facts_by_ref[institution_ref]["source_tier"], "A")
        self.assertEqual(facts_by_ref[program_ref]["source_tier"], "A")
        self.assertEqual(
            facts_by_ref[
                "raw_data.liquidity_snapshot.foreign_flow.kospi_net_buy_krw"
            ]["source_tier"],
            "A",
        )

    def test_build_evidence_cli_writes_outputs(self) -> None:
        with TemporaryDirectory() as temp_dir:
            with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
                code = main(
                    [
                        "build-evidence",
                        "--input",
                        "fixtures/intraday_sample_input.json",
                        "--output-dir",
                        temp_dir,
                        "--require-match",
                    ]
                )

            evidence_path = (
                Path(temp_dir)
                / "2026-06-03"
                / "morning_intraday_briefing"
                / "evidence_pack.json"
            )
            evidence_pack = json.loads(evidence_path.read_text(encoding="utf-8"))

        self.assertEqual(code, 0)
        self.assertEqual(len(evidence_pack["verified_facts"]), 4)


if __name__ == "__main__":
    unittest.main()
