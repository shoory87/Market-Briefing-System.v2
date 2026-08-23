from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import json
import unittest

from market_briefing.collectors import (
    AlphaVantageCollector,
    BlsMacroCollector,
    CollectorContext,
    DataGoKrCollector,
    DartDisclosureCollector,
    EcosCollector,
    FredMacroCollector,
    GoogleNewsRssCollector,
    KisMarketQuoteCollector,
    LicensedNewsCollector,
    NaverNewsCollector,
    OfficialWebpageCollector,
    RssCollector,
    SecFilingsCollector,
)
from market_briefing.config import RuntimeConfig


class CollectorTests(unittest.TestCase):
    def runtime(self, values: str) -> RuntimeConfig:
        root = Path(__file__).resolve().parents[1]
        with TemporaryDirectory() as temp_dir:
            env_file = Path(temp_dir) / ".env"
            env_file.write_text(values, encoding="utf-8")
            with patch.dict("os.environ", {}, clear=True):
                return RuntimeConfig.load(root, env_file=env_file)

    def context(self, source: dict[str, object], env: str) -> CollectorContext:
        return CollectorContext(
            source=source,
            briefing_type="morning_briefing",
            as_of_kst="2026-06-03 07:50",
            runtime=self.runtime(env),
        )

    def test_dart_disclosures_normalize_to_events(self) -> None:
        source = {
            "source_id": "dart_disclosures",
            "source_tier": "S",
            "output_keys": ["events"],
            "lookback_days": 1,
            "page_count": 1,
        }
        payload = {
            "status": "000",
            "list": [
                {
                    "corp_code": "00126380",
                    "corp_name": "삼성전자",
                    "stock_code": "005930",
                    "report_nm": "분기보고서",
                    "rcept_no": "20260603000123",
                    "rcept_dt": "20260603",
                }
            ],
        }

        with patch("market_briefing.collectors.http_get_json", return_value=payload):
            result = DartDisclosureCollector().collect(
                self.context(source, "DART_API_KEY=dart-secret\n")
            )

        self.assertEqual(result.status, "collected")
        self.assertEqual(result.record_group, "events")
        self.assertEqual(result.records[0]["verification_status"], "confirmed")
        self.assertEqual(result.records[0]["record_type"], "disclosure")

    def test_naver_news_records_need_confirmation(self) -> None:
        source = {
            "source_id": "naver_news_search",
            "source_tier": "B",
            "output_keys": ["events"],
            "query": "코스피",
            "display": 1,
        }
        payload = {
            "items": [
                {
                    "title": "<b>코스피</b> 상승",
                    "description": "외국인 수급 영향",
                    "originallink": "https://news.example/item",
                    "pubDate": "Wed, 03 Jun 2026 07:00:00 +0900",
                }
            ]
        }

        with patch("market_briefing.collectors.http_get_json", return_value=payload):
            result = NaverNewsCollector().collect(
                self.context(
                    source,
                    "NAVER_CLIENT_ID=naver-id\nNAVER_CLIENT_SECRET=naver-secret\n",
                )
            )

        self.assertEqual(result.status, "collected")
        self.assertEqual(result.records[0]["headline"], "코스피 상승")
        self.assertEqual(result.records[0]["verification_status"], "needs_confirmation")

    def test_naver_news_filters_stale_and_future_items(self) -> None:
        source = {
            "source_id": "naver_news_search",
            "source_tier": "B",
            "output_keys": ["events"],
            "query": "코스피",
            "display": 3,
            "recency_window_hours_by_briefing": {"morning_briefing": 20},
        }
        payload = {
            "items": [
                {
                    "title": "fresh headline",
                    "description": "fresh",
                    "originallink": "https://news.example/fresh",
                    "pubDate": "Tue, 02 Jun 2026 20:00:00 +0900",
                },
                {
                    "title": "stale headline",
                    "description": "stale",
                    "originallink": "https://news.example/stale",
                    "pubDate": "Mon, 01 Jun 2026 08:00:00 +0900",
                },
                {
                    "title": "future headline",
                    "description": "future",
                    "originallink": "https://news.example/future",
                    "pubDate": "Wed, 03 Jun 2026 08:30:00 +0900",
                },
            ]
        }

        with patch("market_briefing.collectors.http_get_json", return_value=payload):
            result = NaverNewsCollector().collect(
                self.context(
                    source,
                    "NAVER_CLIENT_ID=naver-id\nNAVER_CLIENT_SECRET=naver-secret\n",
                )
            )

        self.assertEqual(result.status, "collected")
        self.assertEqual([record["headline"] for record in result.records], ["fresh headline"])
        self.assertTrue(any("dropped_stale=1" in note for note in result.notes))
        self.assertTrue(any("dropped_future=1" in note for note in result.notes))

    def test_rss_collector_normalizes_items(self) -> None:
        source = {
            "source_id": "official_news_rss",
            "source_tier": "A",
            "output_keys": ["events"],
            "feed_urls": ["https://official.example/rss.xml"],
        }
        feed = """
        <rss><channel><item>
          <title>정책 &amp;quot;발표&amp;quot;</title>
          <link>https://official.example/news/1</link>
          <pubDate>Wed, 03 Jun 2026 07:00:00 +0900</pubDate>
          <description>공식 발표</description>
        </item></channel></rss>
        """

        with patch(
            "market_briefing.collectors.http_get_text",
            return_value=type("Response", (), {"text": feed})(),
        ):
            result = RssCollector().collect(self.context(source, ""))

        self.assertEqual(result.status, "collected")
        self.assertEqual(result.records[0]["record_type"], "rss_item")
        self.assertEqual(result.records[0]["verification_status"], "confirmed")
        self.assertEqual(result.records[0]["headline"], '정책 "발표"')

    def test_rss_collector_preserves_feed_metadata(self) -> None:
        source = {
            "source_id": "domestic_major_news_rss",
            "source_tier": "B",
            "output_keys": ["events"],
            "verification_policy": "needs_confirmation",
            "feed_urls": [
                {
                    "url": "https://media.example/rss.xml",
                    "publisher": "Example Business Daily",
                    "country": "KR",
                    "category": "finance",
                    "source_tier": "B",
                    "verification_policy": "needs_confirmation",
                }
            ],
        }
        feed = """
        <rss><channel><item>
          <title>Chip exporters rally on policy signal</title>
          <link>https://media.example/news/1</link>
          <pubDate>Wed, 03 Jun 2026 07:00:00 +0900</pubDate>
          <description>Headline summary only.</description>
        </item></channel></rss>
        """

        with patch(
            "market_briefing.collectors.http_get_text",
            return_value=type("Response", (), {"text": feed})(),
        ):
            result = RssCollector().collect(self.context(source, ""))

        self.assertEqual(result.status, "collected")
        record = result.records[0]
        self.assertEqual(record["publisher"], "Example Business Daily")
        self.assertEqual(record["country"], "KR")
        self.assertEqual(record["category"], "finance")
        self.assertEqual(record["source_tier"], "B")
        self.assertEqual(record["verification_status"], "needs_confirmation")
        self.assertEqual(record["content_policy"], "headline_summary_link_only")
        self.assertIn("canonical_event_key", record)

    def test_google_news_rss_filters_allowlist_and_needs_confirmation(self) -> None:
        source = {
            "source_id": "google_news_rss",
            "source_tier": "B",
            "output_keys": ["events"],
            "publisher_allowlist": ["Reuters"],
            "search_queries": [
                {
                    "query": "source:Reuters markets",
                    "publisher": "Reuters",
                    "country": "US",
                    "category": "global_market",
                    "source_tier": "B",
                }
            ],
            "max_items": 10,
        }
        feed = """
        <rss><channel>
        <item>
          <title>Stocks rise as yields ease</title>
          <link>https://news.google.com/rss/articles/1</link>
          <source url="https://www.reuters.com">Reuters</source>
          <pubDate>Tue, 02 Jun 2026 22:00:00 GMT</pubDate>
          <description>Reuters headline summary.</description>
        </item>
        <item>
          <title>Untrusted item</title>
          <link>https://news.google.com/rss/articles/2</link>
          <source url="https://low.example">Low Trust Blog</source>
          <pubDate>Tue, 02 Jun 2026 22:01:00 GMT</pubDate>
          <description>Should be filtered.</description>
        </item>
        </channel></rss>
        """

        with patch(
            "market_briefing.collectors.http_get_text",
            return_value=type("Response", (), {"text": feed})(),
        ) as request:
            result = GoogleNewsRssCollector().collect(self.context(source, ""))

        self.assertEqual(result.status, "collected")
        self.assertEqual(len(result.records), 1)
        self.assertIn("source%3AReuters", request.call_args.args[0])
        self.assertEqual(result.records[0]["publisher"], "Reuters")
        self.assertEqual(result.records[0]["record_type"], "google_news_rss_item")
        self.assertEqual(result.records[0]["verification_status"], "needs_confirmation")
        self.assertEqual(result.records[0]["aggregator"], "Google News")

    def test_licensed_news_collector_records_placeholder_status(self) -> None:
        source = {
            "source_id": "licensed_news_feeds",
            "source_tier": "A",
            "output_keys": ["events"],
        }

        result = LicensedNewsCollector().collect(self.context(source, ""))

        self.assertEqual(result.status, "licensed_required")
        self.assertEqual(result.record_group, "events")
        self.assertEqual(result.records, [])
        self.assertEqual(result.error_code, "licensed_required")

    def test_missing_secret_does_not_call_provider(self) -> None:
        source = {
            "source_id": "kis_market_quote",
            "source_tier": "A",
            "output_keys": ["market_snapshot"],
            "symbols": ["005930"],
        }

        result = KisMarketQuoteCollector().collect(self.context(source, ""))

        self.assertEqual(result.status, "missing_secret")
        self.assertEqual(result.record_group, "market_snapshot")
        self.assertEqual(result.records, [])

    def test_official_webpage_collector_keeps_snapshot_without_numbers(self) -> None:
        source = {
            "source_id": "nxt_after_hours_delayed",
            "name": "NXT delayed market page",
            "source_tier": "S",
            "access_method": "official_webpage",
            "url": "https://official.example/market",
            "output_keys": ["after_hours_snapshot"],
        }
        response = type(
            "Response",
            (),
            {"url": "https://official.example/market", "status_code": 200, "text": "<html>ok</html>"},
        )()

        with patch("market_briefing.collectors.http_get_text", return_value=response):
            result = OfficialWebpageCollector().collect(self.context(source, ""))

        self.assertEqual(result.status, "collected")
        self.assertEqual(result.record_group, "after_hours_snapshot")
        self.assertEqual(result.records[0]["record_type"], "official_webpage_snapshot")

    def test_official_webpage_collector_supports_multiple_ir_pages(self) -> None:
        source = {
            "source_id": "company_ir",
            "name": "Company IR pages",
            "source_tier": "S",
            "access_method": "official_webpage",
            "url": "company_official_ir_pages",
            "output_keys": ["events"],
            "urls": [
                {
                    "url": "https://ir.example/company-a",
                    "name": "Company A IR",
                    "company": "Company A",
                    "category": "ir_home",
                    "event_type": "company_ir",
                },
                {
                    "url": "https://ir.example/company-b",
                    "name": "Company B IR",
                    "company": "Company B",
                    "category": "earnings",
                    "event_type": "company_ir",
                },
            ],
        }

        def fake_get_text(url: str, **_: object) -> object:
            return type(
                "Response",
                (),
                {"url": url, "status_code": 200, "text": "<html>ok</html>"},
            )()

        with patch("market_briefing.collectors.http_get_text", side_effect=fake_get_text):
            result = OfficialWebpageCollector().collect(self.context(source, ""))

        self.assertEqual(result.status, "collected")
        self.assertEqual(result.record_group, "events")
        self.assertEqual(len(result.records), 2)
        self.assertEqual(result.records[0]["event_type"], "company_ir")
        self.assertEqual(result.records[0]["content_policy"], "availability_snapshot_only")

    def test_fred_collector_normalizes_macro_snapshot(self) -> None:
        source = {
            "source_id": "fred_macro",
            "source_tier": "S",
            "output_keys": ["macro_snapshot"],
            "series_ids": ["DGS10"],
        }
        payload = {"observations": [{"date": "2026-06-02", "value": "4.25"}]}

        with patch("market_briefing.collectors.http_get_json", return_value=payload):
            result = FredMacroCollector().collect(
                self.context(source, "FRED_API_KEY=fred-secret\n")
            )

        self.assertEqual(result.status, "collected")
        self.assertEqual(result.record_group, "macro_snapshot")
        self.assertEqual(result.records[0]["metric_id"], "DGS10")
        self.assertEqual(result.records[0]["value"], 4.25)
        self.assertNotIn("fred-secret", result.records[0]["url"])
        self.assertIn("api_key=%3Csecret%3E", result.records[0]["url"])

    def test_bls_collector_works_without_optional_key(self) -> None:
        source = {
            "source_id": "bls_macro",
            "source_tier": "S",
            "output_keys": ["macro_snapshot"],
            "series_ids": ["LNS14000000"],
        }
        payload = {
            "Results": {
                "series": [
                    {
                        "seriesID": "LNS14000000",
                        "data": [{"year": "2026", "period": "M05", "value": "4.0"}],
                    }
                ]
            }
        }

        with patch("market_briefing.collectors.http_post_json", return_value=payload):
            result = BlsMacroCollector().collect(self.context(source, ""))

        self.assertEqual(result.status, "collected")
        self.assertEqual(result.record_group, "macro_snapshot")
        self.assertEqual(result.records[0]["metric_id"], "LNS14000000")

    def test_alpha_vantage_collector_normalizes_quotes_and_fx(self) -> None:
        source = {
            "source_id": "alpha_vantage_global",
            "source_tier": "A",
            "output_keys": ["macro_snapshot"],
            "symbols": ["SPY"],
            "fx_pairs": [{"from_symbol": "USD", "to_symbol": "KRW"}],
        }

        def fake_get_json(url: str, **_: object) -> dict[str, object]:
            if "CURRENCY_EXCHANGE_RATE" in url:
                return {
                    "Realtime Currency Exchange Rate": {
                        "5. Exchange Rate": "1350.25",
                        "6. Last Refreshed": "2026-06-03 07:30:00",
                    }
                }
            return {
                "Global Quote": {
                    "05. price": "550.5",
                    "07. latest trading day": "2026-06-02",
                    "10. change percent": "0.5%",
                }
            }

        with patch("market_briefing.collectors.http_get_json", side_effect=fake_get_json):
            result = AlphaVantageCollector().collect(
                self.context(source, "ALPHA_VANTAGE_API_KEY=alpha-secret\n")
            )

        self.assertEqual(result.status, "collected")
        self.assertEqual(result.record_group, "macro_snapshot")
        self.assertEqual(len(result.records), 2)

    def test_alpha_vantage_uses_local_cache(self) -> None:
        with TemporaryDirectory() as temp_dir:
            source = {
                "source_id": "alpha_vantage_global",
                "source_tier": "A",
                "output_keys": ["macro_snapshot"],
                "symbols": ["SPY"],
                "fx_pairs": [],
                "alpha_cache_ttl_seconds": 3600,
            }
            payload = {
                "Global Quote": {
                    "05. price": "550.5",
                    "07. latest trading day": "2026-06-02",
                    "10. change percent": "0.5%",
                }
            }

            with patch("market_briefing.collectors.http_get_json", return_value=payload) as get_json:
                collector = AlphaVantageCollector()
                context = self.context(
                    source,
                    f"ALPHA_VANTAGE_API_KEY=alpha-secret\nOUTPUT_DIR={temp_dir}\n",
                )
                first = collector.collect(context)
                second = collector.collect(context)

        self.assertEqual(first.status, "collected")
        self.assertEqual(second.status, "collected")
        self.assertEqual(get_json.call_count, 1)

    def test_alpha_vantage_throttles_between_live_requests(self) -> None:
        source = {
            "source_id": "alpha_vantage_global",
            "source_tier": "A",
            "output_keys": ["macro_snapshot"],
            "symbols": ["SPY", "QQQ"],
            "fx_pairs": [],
            "request_interval_seconds": 0.5,
        }
        payload = {
            "Global Quote": {
                "05. price": "550.5",
                "07. latest trading day": "2026-06-02",
                "10. change percent": "0.5%",
            }
        }

        with patch("market_briefing.collectors.http_get_json", return_value=payload), patch(
            "market_briefing.collectors.time.sleep"
        ) as sleep:
            result = AlphaVantageCollector().collect(
                self.context(source, "ALPHA_VANTAGE_API_KEY=alpha-secret\n")
            )

        self.assertEqual(result.status, "collected")
        sleep.assert_called_once_with(0.5)

    def test_alpha_vantage_keeps_partial_records_on_rate_limit(self) -> None:
        source = {
            "source_id": "alpha_vantage_global",
            "source_tier": "A",
            "output_keys": ["macro_snapshot"],
            "symbols": ["SPY", "QQQ"],
            "fx_pairs": [],
        }
        payload = {
            "Global Quote": {
                "05. price": "550.5",
                "07. latest trading day": "2026-06-02",
                "10. change percent": "0.5%",
            }
        }

        with patch(
            "market_briefing.collectors.http_get_json",
            side_effect=[payload, {"Note": "rate limit"}],
        ):
            result = AlphaVantageCollector().collect(
                self.context(source, "ALPHA_VANTAGE_API_KEY=alpha-secret\n")
            )

        self.assertEqual(result.status, "collected")
        self.assertEqual(len(result.records), 1)
        self.assertTrue(any("rate-limited" in note for note in result.notes))

    def test_ecos_collector_normalizes_configured_series(self) -> None:
        source = {
            "source_id": "bok_ecos",
            "source_tier": "S",
            "output_keys": ["macro_snapshot"],
            "series": [
                {
                    "metric_id": "sample_rate",
                    "stat_code": "722Y001",
                    "cycle": "D",
                    "item_code1": "0101000",
                    "start": "20260603",
                }
            ],
        }
        payload = {
            "StatisticSearch": {
                "row": [
                    {
                        "TIME": "20260602",
                        "STAT_NAME": "sample table",
                        "ITEM_NAME1": "sample_rate",
                        "DATA_VALUE": "3.25",
                    },
                    {
                        "TIME": "20260603",
                        "STAT_NAME": "sample table",
                        "ITEM_NAME1": "sample_rate",
                        "DATA_VALUE": "3.50",
                    }
                ]
            }
        }

        with patch("market_briefing.collectors.http_get_json", return_value=payload):
            result = EcosCollector().collect(self.context(source, "ECOS_API_KEY=ecos-secret\n"))

        self.assertEqual(result.status, "collected")
        self.assertEqual(result.record_group, "macro_snapshot")
        self.assertEqual(result.records[0]["metric_id"], "sample_rate")
        self.assertEqual(result.records[0]["value"], 3.5)
        self.assertEqual(result.records[0]["published_at"], "20260603")
        self.assertNotIn("ecos-secret", result.records[0]["url"])
        self.assertIn("<secret>", result.records[0]["url"])

    def test_data_go_collector_normalizes_json_items(self) -> None:
        source = {
            "source_id": "data_go_kr_market_data",
            "source_tier": "A",
            "output_keys": ["market_snapshot"],
            "endpoints": [
                {
                    "url": "https://api.data.go.kr/sample",
                    "params": {"type": "json"},
                    "record_type": "market_public_data",
                }
            ],
        }
        response = type(
            "Response",
            (),
            {
                "text": json.dumps(
                    {"response": {"body": {"items": {"item": [{"name": "sample"}]}}}}
                )
            },
        )()

        with patch("market_briefing.collectors.http_get_text", return_value=response):
            result = DataGoKrCollector().collect(
                self.context(source, "DATA_GO_KR_SERVICE_KEY=data-secret\n")
            )

        self.assertEqual(result.status, "collected")
        self.assertEqual(result.record_group, "market_snapshot")
        self.assertEqual(result.records[0]["record_type"], "market_public_data")

    def test_sec_filings_collector_normalizes_recent_submission_metadata(self) -> None:
        source = {
            "source_id": "sec_filings",
            "source_tier": "S",
            "output_keys": ["events"],
            "forms": ["8-K", "10-K"],
            "lookback_days": 7,
            "max_filings_per_cik": 3,
            "ciks": [
                {
                    "ticker": "NVDA",
                    "name": "NVIDIA Corporation",
                    "cik": "1045810",
                }
            ],
        }
        payload = {
            "name": "NVIDIA CORP",
            "filings": {
                "recent": {
                    "accessionNumber": [
                        "0001045810-26-000123",
                        "0001045810-26-000111",
                        "0001045810-26-000099",
                    ],
                    "filingDate": ["2026-06-02", "2026-05-20", "2026-06-01"],
                    "reportDate": ["2026-06-02", "2026-05-20", "2026-06-01"],
                    "form": ["8-K", "10-Q", "10-K"],
                    "primaryDocument": ["nvda-20260602.htm", "nvda-20260520.htm", "nvda-20260601.htm"],
                    "primaryDocDescription": ["Current report", "Quarterly report", "Annual report"],
                }
            },
        }

        with patch("market_briefing.collectors.http_get_json", return_value=payload) as get_json:
            result = SecFilingsCollector().collect(self.context(source, ""))

        self.assertEqual(result.status, "collected")
        self.assertEqual(result.record_group, "events")
        self.assertEqual(len(result.records), 2)
        self.assertIn("CIK0001045810.json", get_json.call_args.args[0])
        self.assertEqual(result.records[0]["record_type"], "sec_filing")
        self.assertEqual(result.records[0]["verification_status"], "confirmed")
        self.assertEqual(result.records[0]["content_policy"], "filing_metadata_only")
        self.assertIn("Archives/edgar/data/1045810/000104581026000123", result.records[0]["url"])

    def test_kis_collector_uses_read_only_quote_endpoint(self) -> None:
        with TemporaryDirectory() as temp_dir:
            source = {
                "source_id": "kis_market_quote",
                "source_tier": "A",
                "output_keys": ["market_snapshot"],
                "symbols": ["005930"],
            }
            calls: list[str] = []

            def fake_post_json(url: str, payload: dict[str, object], **_: object) -> dict[str, object]:
                calls.append(url)
                return {"access_token": "kis-token"}

            def fake_get_json(url: str, **_: object) -> dict[str, object]:
                calls.append(url)
                return {
                    "output": {
                        "stck_prpr": "70000",
                        "prdy_ctrt": "1.23",
                        "stck_bsop_date": "20260603",
                        "stck_cntg_hour": "102030",
                    }
                }

            with patch("market_briefing.collectors.http_post_json", side_effect=fake_post_json), patch(
                "market_briefing.collectors.http_get_json",
                side_effect=fake_get_json,
            ):
                collector = KisMarketQuoteCollector()
                context = self.context(
                    source,
                    f"KIS_APP_KEY=app\nKIS_APP_SECRET=secret\nOUTPUT_DIR={temp_dir}\n",
                )
                result = collector.collect(context)
                second = collector.collect(context)

        self.assertEqual(result.status, "collected")
        self.assertEqual(second.status, "collected")
        self.assertTrue(any("quotations/inquire-price" in call for call in calls))
        self.assertFalse(any("order" in call.lower() for call in calls))
        self.assertEqual(result.records[0]["record_group"] if "record_group" in result.records[0] else result.record_group, "market_snapshot")
        self.assertEqual(result.records[0]["published_at"], "2026-06-03 10:20:30")
        self.assertEqual(sum("oauth2/tokenP" in call for call in calls), 1)


if __name__ == "__main__":
    unittest.main()
