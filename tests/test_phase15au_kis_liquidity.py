from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest
from datetime import datetime

from market_briefing.collectors import CollectorContext, collector_for_source
from market_briefing.config import RuntimeConfig
from market_briefing.json_types import JsonObject, JsonValue


class Phase15AuKisLiquidityTests(unittest.TestCase):
    def _runtime(self, values: str) -> RuntimeConfig:
        root = Path(__file__).resolve().parents[1]
        with TemporaryDirectory() as temp_dir:
            env_file = Path(temp_dir) / ".env"
            env_file.write_text(values, encoding="utf-8")
            with patch.dict("os.environ", {}, clear=True):
                return RuntimeConfig.load(root, env_file=env_file)

    def _source(self) -> JsonObject:
        return {
            "source_id": "kis_market_liquidity",
            "name": "KIS read-only Korean market liquidity",
            "source_tier": "A",
            "access_method": "official_api",
            "output_keys": [
                "liquidity_snapshot.foreign_flow",
                "liquidity_snapshot.institution_flow",
                "liquidity_snapshot.individual_flow",
                "liquidity_snapshot.financial_investment_flow",
                "liquidity_snapshot.fund_flow",
                "liquidity_snapshot.program_trade",
            ],
            "amount_multiplier_krw": 1_000_000,
            "markets": [
                {
                    "market": "KOSPI",
                    "investor_params": {
                        "FID_COND_MRKT_DIV_CODE": "U",
                        "FID_INPUT_ISCD": "0001",
                        "FID_INPUT_ISCD_1": "KSP",
                        "FID_INPUT_ISCD_2": "0001",
                    },
                    "program_params": {
                        "FID_COND_MRKT_DIV_CODE": "J",
                        "FID_MRKT_CLS_CODE": "K",
                        "FID_SCTN_CLS_CODE": "",
                        "FID_INPUT_ISCD": "",
                        "FID_COND_MRKT_DIV_CODE1": "",
                        "FID_INPUT_HOUR_1": "",
                    },
                },
                {
                    "market": "KOSDAQ",
                    "investor_params": {
                        "FID_COND_MRKT_DIV_CODE": "U",
                        "FID_INPUT_ISCD": "1001",
                        "FID_INPUT_ISCD_1": "KSQ",
                        "FID_INPUT_ISCD_2": "1001",
                    },
                    "program_params": {
                        "FID_COND_MRKT_DIV_CODE": "J",
                        "FID_MRKT_CLS_CODE": "Q",
                        "FID_SCTN_CLS_CODE": "",
                        "FID_INPUT_ISCD": "",
                        "FID_COND_MRKT_DIV_CODE1": "",
                        "FID_INPUT_HOUR_1": "",
                    },
                },
            ],
        }

    def _context(
        self,
        env: str,
        *,
        source: JsonObject | None = None,
    ) -> CollectorContext:
        return CollectorContext(
            source=source or self._source(),
            briefing_type="closing_briefing",
            as_of_kst="2026-07-10 16:10",
            runtime=self._runtime(env),
        )

    def test_collects_only_read_only_investor_and_program_records(self) -> None:
        calls: list[str] = []

        def fake_get_json(url: str, **_: JsonValue) -> JsonObject:
            calls.append(url)
            if "inquire-investor-daily-by-market" in url:
                return {
                    "output": [
                        {
                            "stck_bsop_date": "20260710",
                            "frgn_ntby_tr_pbmn": "1250",
                            "orgn_ntby_tr_pbmn": "-430",
                            "prsn_ntby_tr_pbmn": "-790",
                            "scrt_ntby_tr_pbmn": "210",
                            "fund_ntby_tr_pbmn": "35",
                        }
                    ]
                }
            if "comp-program-trade-today" in url:
                return {
                    "output": [
                        {
                            "stck_bsop_date": "20260710",
                            "bsop_hour": "170000",
                            "whol_smtn_ntby_tr_pbmn": "-315",
                        }
                    ]
                }
            self.fail(f"unexpected KIS URL: {url}")

        collector = collector_for_source(self._source())
        with (
            patch(
                "market_briefing.kis_liquidity_collector.now_kst",
                return_value=datetime(2026, 7, 10, 16, 20),
            ),
            patch(
                "market_briefing.collectors.http_get_json",
                side_effect=fake_get_json,
            ),
        ):
            result = collector.collect(
                self._context(
                    "KIS_APP_KEY=app\nKIS_APP_SECRET=secret\nKIS_ACCESS_TOKEN=token\n"
                )
            )

        self.assertEqual(type(collector).__name__, "KisMarketLiquidityCollector")
        self.assertEqual(result.status, "collected")
        self.assertEqual(result.record_group, "liquidity_snapshot")
        self.assertEqual(len(result.records), 12)
        self.assertEqual(len(calls), 4)
        investor_calls = [
            call for call in calls if "inquire-investor-daily-by-market" in call
        ]
        self.assertEqual(len(investor_calls), 2)
        self.assertTrue(
            all("FID_INPUT_DATE_1=20260710" in call for call in investor_calls)
        )
        self.assertTrue(
            all("FID_INPUT_DATE_2=20260710" in call for call in investor_calls)
        )
        program_calls = [call for call in calls if "comp-program-trade-today" in call]
        self.assertTrue(
            all("FID_SCTN_CLS_CODE=" in call for call in program_calls)
        )
        self.assertFalse(any("order" in call.lower() for call in calls))
        self.assertFalse(any("account" in call.lower() for call in calls))

        by_key = {
            (record["record_type"], record.get("market"), record.get("investor")): record
            for record in result.records
        }
        self.assertEqual(
            by_key[("investor_flow", "KOSPI", "foreign")]["net_buy_krw"],
            1_250_000_000,
        )
        self.assertEqual(
            by_key[("investor_flow", "KOSPI", "foreign")]["provider_value"],
            "1250",
        )
        self.assertEqual(
            by_key[("investor_flow", "KOSPI", "foreign")][
                "amount_multiplier_krw"
            ],
            1_000_000,
        )
        self.assertEqual(
            by_key[("investor_flow", "KOSPI", "foreign")]["retrieved_at"],
            "2026-07-10 16:20:00",
        )
        self.assertEqual(
            by_key[("investor_flow", "KOSPI", "foreign")]["published_at"],
            "2026-07-10 15:30:00",
        )
        self.assertEqual(
            by_key[("investor_flow", "KOSPI", "foreign")]["data_as_of_kst"],
            "2026-07-10 15:30:00",
        )
        self.assertEqual(
            by_key[("investor_flow", "KOSPI", "financial_investment")][
                "net_buy_krw"
            ],
            210_000_000,
        )
        self.assertEqual(
            by_key[("investor_flow", "KOSPI", "fund")]["net_buy_krw"],
            35_000_000,
        )
        self.assertEqual(
            by_key[("program_trade", "KOSPI", None)]["net_buy_krw"],
            -315_000_000,
        )
        self.assertEqual(
            by_key[("program_trade", "KOSPI", None)]["published_at"],
            "2026-07-10 15:30:00",
        )
        self.assertEqual(
            by_key[("program_trade", "KOSPI", None)]["data_as_of_kst"],
            "2026-07-10 15:30:00",
        )
        self.assertEqual(
            by_key[("program_trade", "KOSPI", None)]["provider_observation_time"],
            "170000",
        )
        self.assertTrue(
            all(record["verification_status"] == "confirmed" for record in result.records)
        )

    def test_missing_credentials_stop_before_any_provider_call(self) -> None:
        collector = collector_for_source(self._source())
        with patch("market_briefing.collectors.http_get_json") as get_json:
            result = collector.collect(self._context(""))

        self.assertEqual(result.status, "missing_secret")
        self.assertEqual(result.records, [])
        get_json.assert_not_called()

    def test_historical_program_collection_stops_before_provider_calls(self) -> None:
        collector = collector_for_source(self._source())
        with (
            patch(
                "market_briefing.kis_liquidity_collector.now_kst",
                return_value=datetime(2026, 7, 11, 9, 0),
                create=True,
            ),
            patch("market_briefing.collectors.http_get_json") as get_json,
        ):
            result = collector.collect(
                self._context(
                    "KIS_APP_KEY=app\nKIS_APP_SECRET=secret\nKIS_ACCESS_TOKEN=token\n"
                )
            )

        self.assertEqual(result.status, "source_error")
        self.assertEqual(result.error_code, "normalization_error")
        self.assertIn("today-only", result.error_message or "")
        get_json.assert_not_called()

    def test_partial_provider_fields_return_source_error_without_inference(self) -> None:
        def fake_get_json(url: str, **_: JsonValue) -> JsonObject:
            if "inquire-investor-daily-by-market" in url:
                return {"output": [{"frgn_ntby_tr_pbmn": "10"}]}
            return {"output": []}

        collector = collector_for_source(self._source())
        with (
            patch(
                "market_briefing.kis_liquidity_collector.now_kst",
                return_value=datetime(2026, 7, 10, 16, 20),
            ),
            patch(
                "market_briefing.collectors.http_get_json",
                side_effect=fake_get_json,
            ),
        ):
            result = collector.collect(
                self._context(
                    "KIS_APP_KEY=app\nKIS_APP_SECRET=secret\nKIS_ACCESS_TOKEN=token\n"
                )
            )

        self.assertEqual(result.status, "source_error")
        self.assertEqual(result.error_code, "normalization_error")
        self.assertEqual(result.records, [])
        self.assertIn("incomplete", result.error_message or "")

    def test_missing_market_config_stops_before_provider_calls(self) -> None:
        source = self._source()
        source["markets"] = []
        collector = collector_for_source(source)
        with (
            patch(
                "market_briefing.kis_liquidity_collector.now_kst",
                return_value=datetime(2026, 7, 10, 16, 20),
            ),
            patch("market_briefing.collectors.http_get_json") as get_json,
        ):
            result = collector.collect(
                self._context(
                    "KIS_APP_KEY=app\nKIS_APP_SECRET=secret\nKIS_ACCESS_TOKEN=token\n",
                    source=source,
                )
            )

        self.assertEqual(result.status, "source_error")
        self.assertEqual(result.error_code, "normalization_error")
        self.assertIn("KOSPI and KOSDAQ", result.error_message or "")
        get_json.assert_not_called()

    def test_provider_error_keeps_only_safe_kis_code_and_message(self) -> None:
        def fake_get_json(url: str, **_: JsonValue) -> JsonObject:
            return {
                "rt_cd": "1",
                "msg_cd": "TEST_PARAM_ERROR",
                "msg1": "market parameter is invalid",
            }

        collector = collector_for_source(self._source())
        with (
            patch(
                "market_briefing.kis_liquidity_collector.now_kst",
                return_value=datetime(2026, 7, 10, 16, 20),
            ),
            patch(
                "market_briefing.collectors.http_get_json",
                side_effect=fake_get_json,
            ),
        ):
            result = collector.collect(
                self._context(
                    "KIS_APP_KEY=app\nKIS_APP_SECRET=secret\nKIS_ACCESS_TOKEN=token\n"
                )
            )

        self.assertEqual(result.status, "source_error")
        self.assertEqual(result.error_code, "normalization_error")
        self.assertIn("TEST_PARAM_ERROR", result.error_message or "")
        self.assertIn("market parameter is invalid", result.error_message or "")
        self.assertNotIn("token", result.error_message or "")


if __name__ == "__main__":
    unittest.main()
