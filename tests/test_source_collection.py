from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import urllib.error
import unittest

from market_briefing.cli import main
from market_briefing.collection_promotion import normalize_raw_data_for_briefing
from market_briefing.source_collection import build_collection_manifest
from market_briefing.source_registry import load_source_registry


class SourceCollectionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(__file__).resolve().parents[1]
        self.registry = load_source_registry(
            self.root / "configs" / "source_registry.example.json"
        )

    def test_builds_collection_manifest_from_source_registry(self) -> None:
        manifest = build_collection_manifest(
            registry=self.registry,
            briefing_type="after_hours_briefing",
            as_of_kst="2026-06-03 20:20",
            run_dir=self.root / "outputs" / "2026-06-03" / "after_hours_briefing",
        )
        source_ids = {source["source_id"] for source in manifest["sources"]}

        self.assertEqual(manifest["schema_version"], "collection_manifest.v1")
        self.assertEqual(manifest["collection_stage"], "phase3_local_skeleton")
        self.assertEqual(manifest["network_execution"], "not_executed")
        self.assertIn("nxt_after_hours_delayed", source_ids)
        self.assertIn("after_hours_snapshot", manifest["output_keys"])
        self.assertEqual(
            manifest["source_health"]["nxt_after_hours_delayed"]["status"],
            "planned",
        )

    def test_collect_sources_cli_writes_manifest_and_raw_stubs(self) -> None:
        with TemporaryDirectory() as temp_dir:
            with redirect_stdout(StringIO()) as stdout, redirect_stderr(StringIO()):
                code = main(
                    [
                        "collect-sources",
                        "--briefing-type",
                        "after_hours_briefing",
                        "--as-of-kst",
                        "2026-06-03 20:20",
                        "--output-dir",
                        temp_dir,
                    ]
                )

            run_dir = Path(temp_dir) / "2026-06-03" / "after_hours_briefing"
            manifest_path = run_dir / "collection_manifest.json"
            raw_path = run_dir / "raw_data" / "nxt_after_hours_delayed.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            raw_snapshot = json.loads(raw_path.read_text(encoding="utf-8"))
            briefing_input = json.loads(
                (run_dir / "briefing_input.json").read_text(encoding="utf-8")
            )
            event_clusters_path = run_dir / "event_clusters.json"
            evidence_pack_path = run_dir / "evidence_pack.json"
            event_clusters_exists = event_clusters_path.exists()
            evidence_pack_exists = evidence_pack_path.exists()

        self.assertEqual(code, 0)
        self.assertIn("source_count: 13", stdout.getvalue())
        self.assertEqual(manifest["source_count"], 13)
        self.assertEqual(manifest["collector_mode"], "planned")
        self.assertIn("event_clusters", manifest["pipeline_candidate_paths"])
        self.assertEqual(briefing_input["input_stage"], "phase7_collection_promoted_input")
        self.assertEqual(briefing_input["delivery_schedule"]["send_at_kst"], "2026-06-03 20:30")
        self.assertEqual(briefing_input["delivery_schedule"]["data_cutoff_kst"], "2026-06-03 20:20")
        self.assertEqual(
            briefing_input["collection_summary"]["dataset_mapping_stage"],
            "phase8_source_dataset_mapping",
        )
        self.assertEqual(raw_snapshot["schema_version"], "raw_source_snapshot.v1")
        self.assertEqual(raw_snapshot["status"], "planned")
        self.assertEqual(raw_snapshot["records"], [])
        self.assertEqual(raw_snapshot["record_group"], "after_hours_snapshot")
        self.assertTrue(event_clusters_exists)
        self.assertTrue(evidence_pack_exists)

    def test_collect_sources_cli_promotes_iso_as_of_to_valid_send_time(self) -> None:
        with TemporaryDirectory() as temp_dir:
            with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
                code = main(
                    [
                        "collect-sources",
                        "--briefing-type",
                        "after_hours_briefing",
                        "--as-of-kst",
                        "2026-06-03T20:20:00",
                        "--output-dir",
                        temp_dir,
                    ]
                )

            run_dir = Path(temp_dir) / "2026-06-03" / "after_hours_briefing"
            briefing_input = json.loads(
                (run_dir / "briefing_input.json").read_text(encoding="utf-8")
            )

        self.assertEqual(code, 0)
        self.assertEqual(
            briefing_input["delivery_schedule"]["send_at_kst"],
            "2026-06-03 20:30",
        )

    def test_collect_sources_cli_defaults_to_scheduled_cutoff(self) -> None:
        with TemporaryDirectory() as temp_dir:
            with patch(
                "market_briefing.cli_handlers_automation.default_date_kst",
                return_value="2026-06-03",
            ):
                with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
                    code = main(
                        [
                            "collect-sources",
                            "--briefing-type",
                            "morning_briefing",
                            "--output-dir",
                            temp_dir,
                        ]
                    )

            run_dir = Path(temp_dir) / "2026-06-03" / "morning_briefing"
            briefing_input = json.loads(
                (run_dir / "briefing_input.json").read_text(encoding="utf-8")
            )

        self.assertEqual(code, 0)
        self.assertEqual(briefing_input["as_of_kst"], "2026-06-03 07:50")
        self.assertEqual(
            briefing_input["delivery_schedule"]["data_cutoff_kst"],
            "2026-06-03 07:50",
        )

    def test_promoted_input_preserves_mapped_listed_companies(self) -> None:
        normalized = normalize_raw_data_for_briefing(
            {
                "market_snapshot": {
                    "stock_quotes": [{"symbol": "005930", "price": 70000}],
                    "listed_companies": [{"symbol": "005930", "name": "Samsung Electronics"}],
                    "records": [],
                },
                "liquidity_snapshot": {},
                "events": [],
                "macro_snapshot": {"records": []},
                "after_hours_snapshot": {"records": []},
            }
        )

        self.assertEqual(
            normalized["market_snapshot"]["listed_companies"],
            [{"symbol": "005930", "name": "Samsung Electronics"}],
        )

    def test_promoted_input_preserves_phase15au_detailed_liquidity(self) -> None:
        normalized = normalize_raw_data_for_briefing(
            {
                "market_snapshot": {"records": []},
                "liquidity_snapshot": {
                    "individual_flow": {"kospi_net_buy_krw": -790_000_000},
                    "financial_investment_flow": {
                        "kospi_net_buy_krw": 210_000_000
                    },
                    "fund_flow": {"kospi_net_buy_krw": 35_000_000},
                    "records": [],
                },
                "events": [],
                "macro_snapshot": {"records": []},
                "after_hours_snapshot": {"records": []},
            }
        )

        liquidity = normalized["liquidity_snapshot"]
        self.assertEqual(
            liquidity["individual_flow"]["kospi_net_buy_krw"],
            -790_000_000,
        )
        self.assertEqual(
            liquidity["financial_investment_flow"]["kospi_net_buy_krw"],
            210_000_000,
        )
        self.assertEqual(
            liquidity["fund_flow"]["kospi_net_buy_krw"],
            35_000_000,
        )

    def test_unconfirmed_news_alone_does_not_trigger_after_hours_send(self) -> None:
        with TemporaryDirectory() as temp_dir:
            with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
                main(
                    [
                        "collect-sources",
                        "--briefing-type",
                        "after_hours_briefing",
                        "--as-of-kst",
                        "2026-06-03 20:20",
                        "--output-dir",
                        temp_dir,
                    ]
                )
            run_dir = Path(temp_dir) / "2026-06-03" / "after_hours_briefing"
            raw_candidate = {
                "market_snapshot": {},
                "liquidity_snapshot": {},
                "events": [
                    {
                        "event_id": "evt_naver_only",
                        "headline": "unconfirmed headline",
                        "verification_status": "needs_confirmation",
                        "source_id": "naver_news_search",
                    }
                ],
                "after_hours_snapshot": {"records": []},
                "macro_snapshot": {"records": []},
            }
            (run_dir / "raw_data_candidate.json").write_text(
                json.dumps(raw_candidate, ensure_ascii=False),
                encoding="utf-8",
            )
            promoted_path = run_dir / "promoted_unconfirmed.json"

            with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
                code = main(
                    [
                        "promote-collection",
                        "--collection-dir",
                        str(run_dir),
                        "--output",
                        str(promoted_path),
                    ]
                )
            promoted = json.loads(promoted_path.read_text(encoding="utf-8"))

        self.assertEqual(code, 0)
        self.assertIsNone(promoted["delivery_schedule"]["conditional_trigger"])

    def test_collect_sources_cli_plan_only_skips_raw_stubs(self) -> None:
        with TemporaryDirectory() as temp_dir:
            with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
                code = main(
                    [
                        "collect-sources",
                        "--briefing-type",
                        "morning_intraday_briefing",
                        "--as-of-kst",
                        "2026-06-03 10:30",
                        "--output-dir",
                        temp_dir,
                        "--plan-only",
                    ]
            )

            run_dir = Path(temp_dir) / "2026-06-03" / "morning_intraday_briefing"
            manifest_exists = (run_dir / "collection_manifest.json").exists()
            raw_dir_exists = (run_dir / "raw_data").exists()
            briefing_input_exists = (run_dir / "briefing_input.json").exists()

        self.assertEqual(code, 0)
        self.assertTrue(manifest_exists)
        self.assertFalse(raw_dir_exists)
        self.assertFalse(briefing_input_exists)

    def test_live_mode_records_missing_secret_without_failing(self) -> None:
        with TemporaryDirectory() as temp_dir:
            with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
                with patch.dict("os.environ", {}, clear=True), patch(
                    "urllib.request.urlopen",
                    side_effect=urllib.error.URLError("network disabled in tests"),
                ):
                    code = main(
                        [
                            "collect-sources",
                            "--briefing-type",
                            "morning_intraday_briefing",
                            "--as-of-kst",
                            "2026-06-03 10:30",
                            "--output-dir",
                            temp_dir,
                            "--env-file",
                            ".env.missing",
                            "--collector-mode",
                            "live",
                        ]
                    )

            run_dir = Path(temp_dir) / "2026-06-03" / "morning_intraday_briefing"
            manifest = json.loads((run_dir / "collection_manifest.json").read_text(encoding="utf-8"))
            kis_snapshot = json.loads(
                (run_dir / "raw_data" / "kis_market_quote.json").read_text(encoding="utf-8")
            )
            event_clusters = json.loads((run_dir / "event_clusters.json").read_text(encoding="utf-8"))
            briefing_input = json.loads((run_dir / "briefing_input.json").read_text(encoding="utf-8"))

        self.assertEqual(code, 0)
        self.assertEqual(manifest["collector_mode"], "live")
        self.assertEqual(manifest["network_execution"], "executed")
        self.assertEqual(kis_snapshot["status"], "missing_secret")
        self.assertEqual(kis_snapshot["error_code"], "missing_secret")
        self.assertEqual(event_clusters["schema_version"], "event_clusters.v1")
        self.assertEqual(briefing_input["briefing_type"], "morning_intraday_briefing")
        self.assertIn("analysis_input", briefing_input)

    def test_collector_secrets_cli_reports_names_without_values(self) -> None:
        with TemporaryDirectory() as temp_dir:
            env_path = Path(temp_dir) / ".env.test"
            env_path.write_text(
                "\n".join(
                    [
                        "NAVER_CLIENT_ID=client-id-value",
                        "NAVER_CLIENT_SECRET=client-secret-value",
                    ]
                ),
                encoding="utf-8",
            )
            with redirect_stdout(StringIO()) as stdout, redirect_stderr(StringIO()):
                code = main(
                    [
                        "collector-secrets",
                        "--briefing-type",
                        "morning_intraday_briefing",
                        "--env-file",
                        str(env_path),
                    ]
                )

        output = stdout.getvalue()
        self.assertEqual(code, 0)
        self.assertIn("naver_news_search: ready", output)
        self.assertIn("kis_market_quote: missing_secret", output)
        self.assertNotIn("client-id-value", output)
        self.assertNotIn("client-secret-value", output)

    def test_promote_collection_cli_rebuilds_formal_input(self) -> None:
        with TemporaryDirectory() as temp_dir:
            with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
                main(
                    [
                        "collect-sources",
                        "--briefing-type",
                        "after_hours_briefing",
                        "--as-of-kst",
                        "2026-06-03 20:20",
                        "--output-dir",
                        temp_dir,
                    ]
                )
            run_dir = Path(temp_dir) / "2026-06-03" / "after_hours_briefing"
            promoted_path = run_dir / "promoted_again.json"
            with redirect_stdout(StringIO()) as stdout, redirect_stderr(StringIO()):
                code = main(
                    [
                        "promote-collection",
                        "--collection-dir",
                        str(run_dir),
                        "--output",
                        str(promoted_path),
                    ]
                )
            promoted = json.loads(promoted_path.read_text(encoding="utf-8"))

        self.assertEqual(code, 0)
        self.assertIn("input_stage: phase7_collection_promoted_input", stdout.getvalue())
        self.assertEqual(promoted["briefing_type"], "after_hours_briefing")
        self.assertEqual(promoted["delivery_schedule"]["schedule_type"], "non_regular")


if __name__ == "__main__":
    unittest.main()
