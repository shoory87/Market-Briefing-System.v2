from pathlib import Path
import unittest

from market_briefing.source_collection import merge_raw_snapshots
from market_briefing.source_dataset_mapping import load_source_dataset_mapping


class SourceDatasetMappingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(__file__).resolve().parents[1]
        self.mapping = load_source_dataset_mapping(
            self.root / "configs" / "source_dataset_mapping.example.json"
        )

    def test_maps_market_macro_and_liquidity_records_to_briefing_fields(self) -> None:
        raw_data = merge_raw_snapshots(
            [
                {
                    "record_group": "market_snapshot",
                    "records": [
                        {
                            "source_id": "kis_market_quote",
                            "source_tier": "A",
                            "record_type": "market_quote",
                            "symbol": "005930",
                            "value": "73500",
                            "change_percent": "1.25%",
                            "published_at": "2026-06-03 10:30",
                            "verification_status": "confirmed",
                        },
                        {
                            "source_id": "data_go_kr_market_data",
                            "source_tier": "A",
                            "record_type": "stock_price_info",
                            "verification_status": "confirmed",
                            "payload": {
                                "basDt": "20260603",
                                "srtnCd": "000660",
                                "itmsNm": "SK hynix",
                                "clpr": "215000",
                                "fltRt": "2.11",
                                "trPrc": "870000000000"
                            },
                        }
                    ],
                },
                {
                    "record_group": "macro_snapshot",
                    "records": [
                        {
                            "source_id": "fred_macro",
                            "source_tier": "S",
                            "record_type": "macro_observation",
                            "metric_id": "DGS10",
                            "value": "4.37",
                            "published_at": "2026-06-02",
                            "verification_status": "confirmed",
                        },
                        {
                            "source_id": "alpha_vantage_global",
                            "source_tier": "A",
                            "record_type": "fx_rate",
                            "metric_id": "USDKRW",
                            "value": "1372.4",
                            "published_at": "2026-06-03 10:20",
                            "verification_status": "confirmed",
                        },
                        {
                            "source_id": "bok_ecos",
                            "source_tier": "S",
                            "record_type": "macro_observation",
                            "metric_id": "ecos_base_rate",
                            "value": "2.50",
                            "published_at": "20260603",
                            "verification_status": "confirmed",
                        },
                    ],
                },
                {
                    "record_group": "liquidity_snapshot",
                    "records": [
                        {
                            "source_id": "krx_investor_flow",
                            "source_tier": "S",
                            "record_type": "investor_flow",
                            "investor": "foreign",
                            "market": "KOSPI",
                            "net_buy_krw": "185000000000",
                            "published_at": "2026-06-03 10:30",
                            "verification_status": "confirmed",
                        },
                        {
                            "source_id": "krx_program_trade",
                            "source_tier": "S",
                            "record_type": "program_trade",
                            "market": "KOSPI",
                            "net_buy_krw": "-128000000000",
                            "published_at": "2026-06-03 10:30",
                            "verification_status": "confirmed",
                        },
                    ],
                },
            ],
            dataset_mapping=self.mapping,
        )

        quotes = {
            quote["symbol"]: quote
            for quote in raw_data["market_snapshot"]["stock_quotes"]
        }
        self.assertEqual(quotes["005930"]["price"], 73500.0)
        self.assertEqual(quotes["000660"]["trading_value_krw"], 870000000000.0)
        self.assertEqual(
            raw_data["macro_snapshot"]["rates"]["us_10y_yield"]["value"],
            4.37,
        )
        self.assertEqual(
            raw_data["macro_snapshot"]["fx"]["usdkrw_realtime"]["value"],
            1372.4,
        )
        self.assertEqual(
            raw_data["macro_snapshot"]["rates"]["korea_base_rate"]["value"],
            2.5,
        )
        self.assertEqual(
            raw_data["liquidity_snapshot"]["foreign_flow"]["kospi_net_buy_krw"],
            185000000000.0,
        )
        self.assertEqual(
            raw_data["liquidity_snapshot"]["program_trade"]["kospi_net_buy_krw"],
            -128000000000.0,
        )
        self.assertEqual(raw_data["liquidity_snapshot"]["program_trade"]["direction"], "net_sell")
        self.assertEqual(raw_data["mapping_metadata"]["mapped_record_count"], 7)

    def test_does_not_map_official_webpage_snapshot_to_numbers(self) -> None:
        raw_data = merge_raw_snapshots(
            [
                {
                    "record_group": "liquidity_snapshot",
                    "records": [
                        {
                            "source_id": "krx_program_trade",
                            "source_tier": "S",
                            "record_type": "official_webpage_snapshot",
                            "headline": "KRX program trading page",
                            "verification_status": "confirmed",
                        }
                    ],
                }
            ],
            dataset_mapping=self.mapping,
        )

        self.assertEqual(raw_data["liquidity_snapshot"].get("program_trade", {}), {})
        self.assertEqual(raw_data["mapping_metadata"]["mapped_record_count"], 0)
        self.assertEqual(raw_data["mapping_metadata"]["unmapped_record_count"], 1)

    def test_maps_phase15au_kis_detailed_investor_and_program_records(self) -> None:
        raw_data = merge_raw_snapshots(
            [
                {
                    "record_group": "liquidity_snapshot",
                    "records": [
                        {
                            "source_id": "kis_market_liquidity",
                            "source_tier": "A",
                            "record_type": "investor_flow",
                            "investor": "financial_investment",
                            "market": "KOSPI",
                            "net_buy_krw": 210_000_000,
                            "published_at": "2026-07-10 16:10",
                            "data_as_of_kst": "2026-07-10 15:30:00",
                            "verification_status": "confirmed",
                        },
                        {
                            "source_id": "kis_market_liquidity",
                            "source_tier": "A",
                            "record_type": "investor_flow",
                            "investor": "fund",
                            "market": "KOSPI",
                            "net_buy_krw": -35_000_000,
                            "published_at": "2026-07-10 16:10",
                            "data_as_of_kst": "2026-07-10 15:30:00",
                            "verification_status": "confirmed",
                        },
                        {
                            "source_id": "kis_market_liquidity",
                            "source_tier": "A",
                            "record_type": "program_trade",
                            "market": "KOSDAQ",
                            "net_buy_krw": -315_000_000,
                            "published_at": "2026-07-10 16:10",
                            "data_as_of_kst": "2026-07-10 15:30:00",
                            "verification_status": "confirmed",
                        },
                    ],
                }
            ],
            dataset_mapping=self.mapping,
        )

        liquidity = raw_data["liquidity_snapshot"]
        self.assertEqual(
            liquidity["financial_investment_flow"]["kospi_net_buy_krw"],
            210_000_000,
        )
        self.assertEqual(
            liquidity["fund_flow"]["kospi_net_buy_krw"],
            -35_000_000,
        )
        self.assertEqual(
            liquidity["program_trade"]["kosdaq_net_buy_krw"],
            -315_000_000,
        )
        self.assertEqual(
            liquidity["financial_investment_flow"]["data_as_of_kst"],
            "2026-07-10 15:30:00",
        )
        self.assertEqual(
            liquidity["program_trade"]["data_as_of_kst"],
            "2026-07-10 15:30:00",
        )
        self.assertEqual(raw_data["mapping_metadata"]["mapped_record_count"], 3)

    def test_keeps_kospi_program_direction_when_kosdaq_record_follows(self) -> None:
        raw_data = merge_raw_snapshots(
            [
                {
                    "record_group": "liquidity_snapshot",
                    "records": [
                        {
                            "source_id": "kis_market_liquidity",
                            "source_tier": "A",
                            "record_type": "program_trade",
                            "market": "KOSPI",
                            "net_buy_krw": 1_525_540_000_000,
                            "published_at": "2026-07-22 15:30:00",
                            "verification_status": "confirmed",
                        },
                        {
                            "source_id": "kis_market_liquidity",
                            "source_tier": "A",
                            "record_type": "program_trade",
                            "market": "KOSDAQ",
                            "net_buy_krw": -125_508_000_000,
                            "published_at": "2026-07-22 15:30:00",
                            "verification_status": "confirmed",
                        },
                    ],
                }
            ],
            dataset_mapping=self.mapping,
        )

        program = raw_data["liquidity_snapshot"]["program_trade"]
        self.assertEqual(program["kospi_net_buy_krw"], 1_525_540_000_000)
        self.assertEqual(program["kosdaq_net_buy_krw"], -125_508_000_000)
        self.assertEqual(program["direction"], "net_buy")


if __name__ == "__main__":
    unittest.main()
