from __future__ import annotations

import email.utils
import html
import hashlib
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

from .config import RuntimeConfig


LIVE_COLLECTION_STAGE = "phase6_live_collectors"
USER_AGENT = "market-briefing-system-v2/phase6"
KST = timezone(timedelta(hours=9), name="KST")

NEWS_RECENCY_HOURS_BY_BRIEFING = {
    "morning_briefing": 20,
    "morning_intraday_briefing": 4,
    "afternoon_briefing": 8,
    "closing_briefing": 12,
    "after_hours_briefing": 6,
    "weekend_news_briefing": 96,
    "weekly_strategy_report": 10 * 24,
    "monthly_strategy_report": 45 * 24,
}


@dataclass(frozen=True)
class CollectorContext:
    source: dict[str, Any]
    briefing_type: str
    as_of_kst: str
    runtime: RuntimeConfig


@dataclass(frozen=True)
class CollectorResult:
    status: str
    record_group: str
    records: list[dict[str, Any]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    error_code: str | None = None
    error_message: str | None = None


@dataclass(frozen=True)
class HttpResponse:
    url: str
    status_code: int
    headers: dict[str, str]
    text: str


class CollectorHttpError(Exception):
    """Raised for HTTP failures while collecting official data."""


class BaseCollector:
    required_env: tuple[str, ...] = ()

    def collect(self, context: CollectorContext) -> CollectorResult:
        missing = [
            key for key in self.required_env if not context.runtime.value(key).strip()
        ]
        if missing:
            return CollectorResult(
                status="missing_secret",
                record_group=record_group_for_source(context.source),
                notes=[f"Missing required secret(s): {', '.join(missing)}"],
                error_code="missing_secret",
            )
        try:
            return self._collect(context)
        except (CollectorHttpError, urllib.error.URLError, TimeoutError, OSError) as exc:
            return CollectorResult(
                status="source_error",
                record_group=record_group_for_source(context.source),
                notes=["Official source collection failed; no facts or numbers were inferred."],
                error_code="source_error",
                error_message=_safe_error_message(exc),
            )
        except (ValueError, KeyError, TypeError, json.JSONDecodeError, ET.ParseError) as exc:
            return CollectorResult(
                status="source_error",
                record_group=record_group_for_source(context.source),
                notes=["Official source response could not be normalized; no facts or numbers were inferred."],
                error_code="normalization_error",
                error_message=_safe_error_message(exc),
            )

    def _collect(self, context: CollectorContext) -> CollectorResult:
        return planned_result(context, "Collector is not implemented for this source yet.")


class OfficialWebpageCollector(BaseCollector):
    def _collect(self, context: CollectorContext) -> CollectorResult:
        pages = _webpage_configs(context.source)
        if not pages:
            return planned_result(context, "Official webpage URL is not configured.")

        records: list[dict[str, Any]] = []
        errors: list[str] = []
        for page in pages:
            url = str(page.get("url", "")).strip()
            try:
                response = http_get_text(url, timeout=_collector_timeout(context.runtime))
            except (CollectorHttpError, urllib.error.URLError, TimeoutError, OSError) as exc:
                errors.append(f"{page.get('name', url)}: {_safe_error_message(exc)}")
                continue

            record = base_record(context, url=response.url)
            record.update(
                {
                    "record_id": f"{context.source['source_id']}:webpage:{stable_id(response.url)}",
                    "record_type": str(page.get("record_type", "official_webpage_snapshot")),
                    "event_type": str(page.get("event_type", "official_webpage")),
                    "headline": str(page.get("name") or context.source.get("name", context.source["source_id"])),
                    "company": str(page.get("company", "")).strip(),
                    "category": str(page.get("category", "")).strip(),
                    "published_at": None,
                    "verification_status": "confirmed",
                    "http_status": response.status_code,
                    "content_length": len(response.text),
                    "content_policy": str(page.get("content_policy", "availability_snapshot_only")),
                }
            )
            records.append(record)

        if not records and errors:
            return CollectorResult(
                status="source_error",
                record_group=record_group_for_source(context.source),
                records=[],
                notes=[
                    "Configured official webpages could not be collected; no facts or numbers were inferred.",
                    *errors[:5],
                ],
                error_code="source_error",
                error_message="; ".join(errors)[:500],
            )

        return CollectorResult(
            status="collected",
            record_group=record_group_for_source(context.source),
            records=records,
            notes=[
                "Official webpage was fetched as a source availability snapshot; numeric data was not inferred.",
                *([f"Some official webpages failed without stopping collection: {len(errors)}"] if errors else []),
            ],
        )


class DartDisclosureCollector(BaseCollector):
    required_env = ("DART_API_KEY",)

    def _collect(self, context: CollectorContext) -> CollectorResult:
        as_of = parse_as_of(context.as_of_kst)
        lookback_days = int(context.source.get("lookback_days", 1))
        start = (as_of - timedelta(days=lookback_days)).strftime("%Y%m%d")
        end = as_of.strftime("%Y%m%d")
        query = {
            "crtfc_key": context.runtime.value("DART_API_KEY"),
            "bgn_de": start,
            "end_de": end,
            "page_count": int(context.source.get("page_count", 20)),
            "page_no": 1,
        }
        url = "https://opendart.fss.or.kr/api/list.json?" + urllib.parse.urlencode(query)
        payload = http_get_json(url, timeout=_collector_timeout(context.runtime))
        items = payload.get("list", [])
        if not isinstance(items, list):
            items = []

        records = []
        for item in items:
            if not isinstance(item, dict):
                continue
            receipt_no = str(item.get("rcept_no", "")).strip()
            records.append(
                {
                    **base_record(
                        context,
                        url=(
                            "https://dart.fss.or.kr/dsaf001/main.do?rcpNo="
                            + urllib.parse.quote(receipt_no)
                        ),
                    ),
                    "record_id": f"dart:{receipt_no or stable_id(item)}",
                    "record_type": "disclosure",
                    "event_type": "disclosure",
                    "headline": str(item.get("report_nm", "")).strip(),
                    "company": str(item.get("corp_name", "")).strip(),
                    "corp_code": str(item.get("corp_code", "")).strip(),
                    "stock_code": str(item.get("stock_code", "")).strip(),
                    "published_at": _date_yyyymmdd(str(item.get("rcept_dt", ""))),
                    "verification_status": "confirmed",
                }
            )

        return CollectorResult(
            status="collected",
            record_group="events",
            records=records,
            notes=["DART disclosure list API response normalized to raw_data.events."],
        )


class NaverNewsCollector(BaseCollector):
    required_env = ("NAVER_CLIENT_ID", "NAVER_CLIENT_SECRET")

    def _collect(self, context: CollectorContext) -> CollectorResult:
        query = str(context.source.get("query", "증시 OR 코스피 OR 코스닥"))
        params = {
            "query": query,
            "display": int(context.source.get("display", 10)),
            "sort": str(context.source.get("sort", "date")),
        }
        url = "https://openapi.naver.com/v1/search/news.json?" + urllib.parse.urlencode(params)
        payload = http_get_json(
            url,
            headers={
                "X-Naver-Client-Id": context.runtime.value("NAVER_CLIENT_ID"),
                "X-Naver-Client-Secret": context.runtime.value("NAVER_CLIENT_SECRET"),
            },
            timeout=_collector_timeout(context.runtime),
        )
        items = payload.get("items", [])
        if not isinstance(items, list):
            items = []

        records = []
        for item in items:
            if not isinstance(item, dict):
                continue
            link = str(item.get("originallink") or item.get("link") or "").strip()
            records.append(
                {
                    **base_record(context, url=link),
                    "record_id": f"naver_news:{stable_id(link or item)}",
                    "record_type": "news",
                    "event_type": "news",
                    "headline": clean_html(str(item.get("title", ""))),
                    "summary": clean_html(str(item.get("description", ""))),
                    "published_at": _parse_rfc2822(str(item.get("pubDate", ""))),
                    "verification_status": "needs_confirmation",
                    "canonical_event_key": _normalise_event_key(clean_html(str(item.get("title", "")))),
                }
            )

        records, recency_note = _filter_news_records_for_recency(context, records)
        return CollectorResult(
            status="collected",
            record_group="events",
            records=records,
            notes=[
                "Naver official Search News API records are normalized as news events, not official confirmations.",
                *([recency_note] if recency_note else []),
            ],
        )


class RssCollector(BaseCollector):
    def _collect(self, context: CollectorContext) -> CollectorResult:
        feeds = _feed_configs(context.source)
        if not feeds:
            return planned_result(context, "RSS feed URLs are not configured.")

        records: list[dict[str, Any]] = []
        errors: list[str] = []
        for feed in feeds:
            feed_url = str(feed.get("url", "")).strip()
            if not _is_fetchable_url(feed_url):
                errors.append(f"{feed.get('publisher', feed_url) or 'unknown_feed'}: feed URL is not fetchable")
                continue
            try:
                response = http_get_text(feed_url, timeout=_collector_timeout(context.runtime))
                records.extend(_parse_feed_items(context, feed_url, response.text, feed))
            except (CollectorHttpError, urllib.error.URLError, TimeoutError, OSError, ET.ParseError) as exc:
                errors.append(f"{feed.get('publisher', feed_url)}: {_safe_error_message(exc)}")

        if not records and errors:
            return CollectorResult(
                status="source_error",
                record_group="events",
                records=[],
                notes=[
                    "Configured RSS feeds could not be collected; no facts or numbers were inferred.",
                    *errors[:5],
                ],
                error_code="source_error",
                error_message="; ".join(errors)[:500],
            )

        records, recency_note = _filter_news_records_for_recency(context, records)
        return CollectorResult(
            status="collected",
            record_group="events",
            records=records,
            notes=[
                "Configured RSS feeds normalized to raw_data.events using headline, summary, link, and published time only.",
                *([f"Some feeds failed without stopping collection: {len(errors)}"] if errors else []),
                *([recency_note] if recency_note else []),
            ],
        )


class GoogleNewsRssCollector(BaseCollector):
    def _collect(self, context: CollectorContext) -> CollectorResult:
        feeds = _google_news_feed_configs(context.source)
        if not feeds:
            return planned_result(context, "Google News RSS search queries are not configured.")

        allowlist = _lower_string_set(context.source.get("publisher_allowlist"))
        records: list[dict[str, Any]] = []
        errors: list[str] = []
        for feed in feeds:
            feed_url = str(feed.get("url", "")).strip()
            try:
                response = http_get_text(feed_url, timeout=_collector_timeout(context.runtime))
                parsed = _parse_feed_items(context, feed_url, response.text, feed)
            except (CollectorHttpError, urllib.error.URLError, TimeoutError, OSError, ET.ParseError) as exc:
                errors.append(f"{feed.get('publisher', feed_url)}: {_safe_error_message(exc)}")
                continue

            for record in parsed:
                publisher = str(record.get("publisher", "")).strip()
                if allowlist and publisher.lower() not in allowlist:
                    continue
                record["record_type"] = "google_news_rss_item"
                record["aggregator"] = "Google News"
                record["verification_status"] = "needs_confirmation"
                records.append(record)

        if not records and errors:
            return CollectorResult(
                status="source_error",
                record_group="events",
                records=[],
                notes=[
                    "Google News RSS collection failed; no facts or numbers were inferred.",
                    *errors[:5],
                ],
                error_code="source_error",
                error_message="; ".join(errors)[:500],
            )

        records, recency_note = _filter_news_records_for_recency(context, records)
        return CollectorResult(
            status="collected",
            record_group="events",
            records=records,
            notes=[
                "Google News RSS is used for event discovery and clustering only; records require confirmation before final subscriber wording.",
                *([f"Some Google News RSS queries failed without stopping collection: {len(errors)}"] if errors else []),
                *([recency_note] if recency_note else []),
            ],
        )


class LicensedNewsCollector(BaseCollector):
    def _collect(self, context: CollectorContext) -> CollectorResult:
        return CollectorResult(
            status="licensed_required",
            record_group="events",
            records=[],
            notes=[
                "Licensed premium news feeds are registered as future high-trust sources.",
                "Reuters/Bloomberg/FT/WSJ licensed feeds are not collected without a valid contract or official API access.",
                "No article text, facts, or numbers were inferred from this placeholder.",
            ],
            error_code="licensed_required",
        )


class FredMacroCollector(BaseCollector):
    required_env = ("FRED_API_KEY",)

    def _collect(self, context: CollectorContext) -> CollectorResult:
        series_ids = _string_list(context.source.get("series_ids")) or ["DGS10", "DFF", "DEXKOUS", "DCOILWTICO"]
        records: list[dict[str, Any]] = []
        for series_id in series_ids:
            query = {
                "series_id": series_id,
                "api_key": context.runtime.value("FRED_API_KEY"),
                "file_type": "json",
                "sort_order": "desc",
                "limit": 1,
            }
            url = "https://api.stlouisfed.org/fred/series/observations?" + urllib.parse.urlencode(query)
            payload = http_get_json(url, timeout=_collector_timeout(context.runtime))
            observations = payload.get("observations", [])
            if not isinstance(observations, list) or not observations:
                continue
            latest = observations[0]
            if not isinstance(latest, dict):
                continue
            records.append(
                {
                    **base_record(context, url=url),
                    "record_id": f"fred:{series_id}:{latest.get('date', '')}",
                    "record_type": "macro_observation",
                    "metric_id": series_id,
                    "value": _json_number_or_text(latest.get("value")),
                    "published_at": str(latest.get("date", "")),
                    "verification_status": "confirmed",
                }
            )
        return CollectorResult(
            status="collected",
            record_group="macro_snapshot",
            records=records,
            notes=["FRED observations normalized to raw_data.macro_snapshot."],
        )


class BlsMacroCollector(BaseCollector):
    def _collect(self, context: CollectorContext) -> CollectorResult:
        series_ids = _string_list(context.source.get("series_ids")) or ["LNS14000000", "CES0500000003"]
        payload: dict[str, Any] = {
            "seriesid": series_ids,
            "latest": "true",
        }
        registration_key = context.runtime.value("BLS_API_KEY")
        if registration_key:
            payload["registrationkey"] = registration_key

        response = http_post_json(
            "https://api.bls.gov/publicAPI/v2/timeseries/data/",
            payload,
            timeout=_collector_timeout(context.runtime),
        )
        records: list[dict[str, Any]] = []
        series = response.get("Results", {}).get("series", [])
        if not isinstance(series, list):
            series = []
        for series_item in series:
            if not isinstance(series_item, dict):
                continue
            series_id = str(series_item.get("seriesID", ""))
            points = series_item.get("data", [])
            if not isinstance(points, list):
                points = []
            for point in points[:1]:
                if not isinstance(point, dict):
                    continue
                year = str(point.get("year", ""))
                period = str(point.get("period", ""))
                records.append(
                    {
                        **base_record(context, url="https://www.bls.gov/developers/"),
                        "record_id": f"bls:{series_id}:{year}:{period}",
                        "record_type": "macro_observation",
                        "metric_id": series_id,
                        "value": _json_number_or_text(point.get("value")),
                        "published_at": f"{year}-{period}",
                        "verification_status": "confirmed",
                    }
                )
        return CollectorResult(
            status="collected",
            record_group="macro_snapshot",
            records=records,
            notes=["BLS public API records normalized to raw_data.macro_snapshot. BLS_API_KEY is optional."],
        )


class AlphaVantageCollector(BaseCollector):
    required_env = ("ALPHA_VANTAGE_API_KEY",)

    def _collect(self, context: CollectorContext) -> CollectorResult:
        api_key = context.runtime.value("ALPHA_VANTAGE_API_KEY")
        records: list[dict[str, Any]] = []
        errors: list[str] = []
        request_index = 0
        max_requests = _optional_positive_int(context.source.get("max_requests_per_run"))
        for symbol in _string_list(context.source.get("symbols")) or ["SPY", "QQQ", "SOXX"]:
            if max_requests is not None and request_index >= max_requests:
                errors.append("Alpha Vantage per-run request budget exhausted before all symbols were queried.")
                break
            query = {
                "function": "GLOBAL_QUOTE",
                "symbol": symbol,
                "apikey": api_key,
            }
            url = "https://www.alphavantage.co/query?" + urllib.parse.urlencode(query)
            payload = self._alpha_get_json(context, url, request_index=request_index)
            request_index += 1
            try:
                _raise_on_alpha_limit(payload)
            except CollectorHttpError as exc:
                errors.append(_safe_error_message(exc))
                break
            quote = payload.get("Global Quote", {})
            if not isinstance(quote, dict) or not quote:
                continue
            records.append(
                {
                    **base_record(context, url=url),
                    "record_id": f"alpha_vantage:quote:{symbol}",
                    "record_type": "global_quote",
                    "metric_id": symbol,
                    "value": _json_number_or_text(quote.get("05. price")),
                    "change_percent": str(quote.get("10. change percent", "")),
                    "published_at": str(quote.get("07. latest trading day", "")),
                    "verification_status": "confirmed",
                }
            )
        for pair in context.source.get("fx_pairs", []):
            if max_requests is not None and request_index >= max_requests:
                errors.append("Alpha Vantage per-run request budget exhausted before all FX pairs were queried.")
                break
            if not isinstance(pair, dict):
                continue
            from_symbol = str(pair.get("from_symbol", "")).strip()
            to_symbol = str(pair.get("to_symbol", "")).strip()
            if not from_symbol or not to_symbol:
                continue
            query = {
                "function": "CURRENCY_EXCHANGE_RATE",
                "from_currency": from_symbol,
                "to_currency": to_symbol,
                "apikey": api_key,
            }
            url = "https://www.alphavantage.co/query?" + urllib.parse.urlencode(query)
            payload = self._alpha_get_json(context, url, request_index=request_index)
            request_index += 1
            try:
                _raise_on_alpha_limit(payload)
            except CollectorHttpError as exc:
                errors.append(_safe_error_message(exc))
                break
            rate = payload.get("Realtime Currency Exchange Rate", {})
            if not isinstance(rate, dict) or not rate:
                continue
            metric_id = f"{from_symbol}{to_symbol}"
            records.append(
                {
                    **base_record(context, url=url),
                    "record_id": f"alpha_vantage:fx:{metric_id}",
                    "record_type": "fx_rate",
                    "metric_id": metric_id,
                    "value": _json_number_or_text(rate.get("5. Exchange Rate")),
                    "published_at": str(rate.get("6. Last Refreshed", "")),
                    "verification_status": "confirmed",
                }
            )
        if not records and errors:
            raise CollectorHttpError("; ".join(errors))
        return CollectorResult(
            status="collected",
            record_group="macro_snapshot",
            records=records,
            notes=[
                "Alpha Vantage records normalized to raw_data.macro_snapshot.",
                *([f"Some Alpha Vantage requests were skipped or rate-limited: {len(errors)}"] if errors else []),
            ],
        )

    def _alpha_get_json(
        self,
        context: CollectorContext,
        url: str,
        *,
        request_index: int,
    ) -> dict[str, Any]:
        cached = _alpha_cache_get(context, url)
        if cached is not None:
            return cached

        interval = _alpha_request_interval_seconds(context)
        if request_index > 0 and interval > 0:
            time.sleep(interval)
        payload = http_get_json(url, timeout=_collector_timeout(context.runtime))
        _alpha_cache_put(context, url, payload)
        return payload


class EcosCollector(BaseCollector):
    required_env = ("ECOS_API_KEY",)

    def _collect(self, context: CollectorContext) -> CollectorResult:
        series = [item for item in context.source.get("series", []) if isinstance(item, dict)]
        if not series:
            return planned_result(context, "ECOS series configuration is not set.")

        api_key = context.runtime.value("ECOS_API_KEY")
        as_of = parse_as_of(context.as_of_kst)
        records: list[dict[str, Any]] = []
        for item in series:
            cycle = str(item.get("cycle", "D"))
            end = _ecos_period(as_of, cycle)
            start = str(
                item.get("start")
                or _ecos_start_period(
                    as_of,
                    cycle,
                    lookback_days=int(item.get("lookback_days", 14)),
                )
            )
            stat_code = str(item.get("stat_code", "")).strip()
            item_code1 = str(item.get("item_code1", "")).strip()
            if not stat_code or not item_code1:
                continue
            max_rows = int(item.get("max_rows", 100))
            path = "/".join(
                [
                    "https://ecos.bok.or.kr/api/StatisticSearch",
                    urllib.parse.quote(api_key),
                    "json",
                    "kr",
                    "1",
                    urllib.parse.quote(str(max_rows)),
                    urllib.parse.quote(stat_code),
                    urllib.parse.quote(cycle),
                    urllib.parse.quote(start),
                    urllib.parse.quote(end),
                    urllib.parse.quote(item_code1),
                ]
            )
            payload = http_get_json(path, timeout=_collector_timeout(context.runtime))
            rows = payload.get("StatisticSearch", {}).get("row", [])
            if not isinstance(rows, list):
                rows = []
            row_candidates = [row for row in rows if isinstance(row, dict)]
            if not row_candidates:
                continue
            row = max(row_candidates, key=lambda value: str(value.get("TIME", "")))
            metric_id = str(item.get("metric_id") or row.get("ITEM_NAME1") or item_code1)
            records.append(
                {
                    **base_record(context, url=path),
                    "record_id": f"ecos:{stat_code}:{item_code1}:{row.get('TIME', '')}",
                    "record_type": "macro_observation",
                    "metric_id": metric_id,
                    "metric_label": str(item.get("label") or row.get("ITEM_NAME1") or metric_id),
                    "stat_code": stat_code,
                    "stat_name": str(row.get("STAT_NAME", "")),
                    "item_code1": item_code1,
                    "item_name1": str(row.get("ITEM_NAME1", "")),
                    "cycle": cycle,
                    "unit": str(item.get("unit", "")),
                    "value": _json_number_or_text(row.get("DATA_VALUE")),
                    "published_at": str(row.get("TIME", "")),
                    "verification_status": "confirmed",
                }
            )
        return CollectorResult(
            status="collected",
            record_group="macro_snapshot",
            records=records,
            notes=["ECOS StatisticSearch records normalized to raw_data.macro_snapshot."],
        )


class DataGoKrCollector(BaseCollector):
    required_env = ("DATA_GO_KR_SERVICE_KEY",)

    def _collect(self, context: CollectorContext) -> CollectorResult:
        endpoints = [item for item in context.source.get("endpoints", []) if isinstance(item, dict)]
        if not endpoints:
            return planned_result(context, "data.go.kr endpoint configuration is not set.")

        records: list[dict[str, Any]] = []
        for endpoint in endpoints:
            base_url = str(endpoint.get("url", "")).strip()
            if not _is_fetchable_url(base_url):
                continue
            params = {
                str(key): value
                for key, value in endpoint.get("params", {}).items()
                if isinstance(key, str)
            }
            date_param = str(endpoint.get("date_param", "")).strip()
            if date_param and date_param not in params:
                offset_days = int(endpoint.get("date_offset_days", 0))
                params[date_param] = (parse_as_of(context.as_of_kst) + timedelta(days=offset_days)).strftime("%Y%m%d")
            params.setdefault("serviceKey", context.runtime.value("DATA_GO_KR_SERVICE_KEY"))
            params.setdefault("pageNo", 1)
            params.setdefault("numOfRows", int(endpoint.get("num_of_rows", 10)))
            url = base_url + ("&" if "?" in base_url else "?") + urllib.parse.urlencode(params)
            response = http_get_text(url, timeout=_collector_timeout(context.runtime))
            records.extend(_normalize_data_go_response(context, endpoint, response.text, url))

        return CollectorResult(
            status="collected",
            record_group=record_group_for_source(context.source),
            records=records,
            notes=["Configured data.go.kr OpenAPI responses normalized without inferred facts."],
        )


class SecFilingsCollector(BaseCollector):
    def _collect(self, context: CollectorContext) -> CollectorResult:
        companies = _sec_cik_configs(context.source)
        if not companies:
            return planned_result(context, "SEC CIK configuration is not set.")

        allowed_forms = set(_string_list(context.source.get("forms")))
        max_filings_per_cik = int(context.source.get("max_filings_per_cik", 5))
        lookback_days = _source_lookback_days(context)
        records: list[dict[str, Any]] = []
        errors: list[str] = []
        user_agent = context.runtime.value("SEC_USER_AGENT") or USER_AGENT

        for company in companies:
            cik = str(company.get("cik", "")).strip()
            cik10 = _normalise_cik(cik)
            if not cik10:
                continue
            url = f"https://data.sec.gov/submissions/CIK{cik10}.json"
            try:
                payload = http_get_json(
                    url,
                    headers={"User-Agent": user_agent},
                    timeout=_collector_timeout(context.runtime),
                )
            except (CollectorHttpError, urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError, ValueError) as exc:
                errors.append(f"{company.get('ticker', cik10)}: {_safe_error_message(exc)}")
                continue
            records.extend(
                _normalize_sec_submissions(
                    context=context,
                    company=company,
                    payload=payload,
                    source_url=url,
                    allowed_forms=allowed_forms,
                    max_filings=max_filings_per_cik,
                    lookback_days=lookback_days,
                )
            )

        if not records and errors:
            return CollectorResult(
                status="source_error",
                record_group="events",
                records=[],
                notes=[
                    "SEC submissions could not be collected; no facts or numbers were inferred.",
                    *errors[:5],
                ],
                error_code="source_error",
                error_message="; ".join(errors)[:500],
            )

        return CollectorResult(
            status="collected",
            record_group="events",
            records=records,
            notes=[
                "SEC submissions API metadata normalized to raw_data.events; filing documents were not scraped.",
                *([f"Some SEC CIK requests failed without stopping collection: {len(errors)}"] if errors else []),
            ],
        )


class KisMarketQuoteCollector(BaseCollector):
    required_env = ("KIS_APP_KEY", "KIS_APP_SECRET")

    def _collect(self, context: CollectorContext) -> CollectorResult:
        access_token = kis_access_token(context)

        records: list[dict[str, Any]] = []
        app_key = context.runtime.value("KIS_APP_KEY")
        app_secret = context.runtime.value("KIS_APP_SECRET")
        for symbol in _string_list(context.source.get("symbols")) or ["005930", "000660"]:
            query = {"FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": symbol}
            url = (
                "https://openapi.koreainvestment.com:9443/uapi/domestic-stock/v1/"
                "quotations/inquire-price?"
                + urllib.parse.urlencode(query)
            )
            payload = http_get_json(
                url,
                headers={
                    "authorization": f"Bearer {access_token}",
                    "appkey": app_key,
                    "appsecret": app_secret,
                    "tr_id": "FHKST01010100",
                },
                timeout=_collector_timeout(context.runtime),
            )
            output = payload.get("output", {})
            if not isinstance(output, dict):
                output = {}
            records.append(
                {
                    **base_record(context, url=url),
                    "record_id": f"kis:quote:{symbol}",
                    "record_type": "market_quote",
                    "symbol": symbol,
                    "value": _json_number_or_text(output.get("stck_prpr")),
                    "change_percent": _json_number_or_text(output.get("prdy_ctrt")),
                    "published_at": _kis_quote_published_at(output, context.as_of_kst),
                    "verification_status": "confirmed",
                }
            )
        return CollectorResult(
            status="collected",
            record_group="market_snapshot",
            records=records,
            notes=["KIS collector uses read-only quotation endpoints only. Orders, accounts, and auto-trading endpoints are excluded."],
        )

def collector_for_source(source: dict[str, Any]) -> BaseCollector:
    source_id = str(source.get("source_id", ""))
    if source_id == "dart_disclosures":
        return DartDisclosureCollector()
    if source_id == "naver_news_search":
        return NaverNewsCollector()
    if source_id == "google_news_rss":
        return GoogleNewsRssCollector()
    if source_id == "licensed_news_feeds":
        return LicensedNewsCollector()
    if source_id in {"official_news_rss", "domestic_major_news_rss", "global_high_trust_news_rss"}:
        return RssCollector()
    if source.get("access_method") == "rss":
        return RssCollector()
    if source_id.startswith("krx_") or source_id.startswith("nxt_"):
        return OfficialWebpageCollector()
    if source_id == "fred_macro":
        return FredMacroCollector()
    if source_id == "bls_macro":
        return BlsMacroCollector()
    if source_id == "alpha_vantage_global":
        return AlphaVantageCollector()
    if source_id == "bok_ecos":
        return EcosCollector()
    if source_id == "kis_market_quote":
        return KisMarketQuoteCollector()
    if source_id == "kis_market_liquidity":
        from .kis_liquidity_collector import KisMarketLiquidityCollector

        return KisMarketLiquidityCollector()
    if source_id == "data_go_kr_market_data":
        return DataGoKrCollector()
    if source_id == "sec_filings":
        return SecFilingsCollector()
    if source.get("access_method") == "official_webpage":
        return OfficialWebpageCollector()
    return BaseCollector()


def planned_result(context: CollectorContext, note: str) -> CollectorResult:
    return CollectorResult(
        status="planned",
        record_group=record_group_for_source(context.source),
        notes=[
            note,
            "No facts or numbers were inferred from this planned collector placeholder.",
        ],
    )


def record_group_for_source(source: dict[str, Any]) -> str:
    output_keys = source.get("output_keys", [])
    if isinstance(output_keys, list):
        for key in output_keys:
            text = str(key)
            if text.startswith("events"):
                return "events"
            if text.startswith("after_hours_snapshot"):
                return "after_hours_snapshot"
            if text.startswith("macro_snapshot"):
                return "macro_snapshot"
            if text.startswith("liquidity_snapshot"):
                return "liquidity_snapshot"
            if text.startswith("market_snapshot"):
                return "market_snapshot"
    return "records"


def base_record(context: CollectorContext, *, url: str) -> dict[str, Any]:
    return {
        "source_id": str(context.source["source_id"]),
        "source_tier": str(context.source.get("source_tier", "unrated")),
        "retrieved_at": context.as_of_kst,
        "published_at": None,
        "url": _safe_record_url(url),
        "verification_status": "confirmed",
    }


def http_get_json(
    url: str,
    *,
    headers: dict[str, str] | None = None,
    timeout: int = 20,
) -> dict[str, Any]:
    text = http_get_text(url, headers=headers, timeout=timeout).text
    payload = json.loads(text)
    if not isinstance(payload, dict):
        raise ValueError("Expected JSON object response")
    return payload


def http_post_json(
    url: str,
    payload: dict[str, Any],
    *,
    headers: dict[str, str] | None = None,
    timeout: int = 20,
) -> dict[str, Any]:
    request_headers = {
        "Accept": "application/json",
        "Content-Type": "application/json",
        "User-Agent": USER_AGENT,
    }
    if headers:
        request_headers.update(headers)
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(url, data=data, headers=request_headers, method="POST")
    text = _open_text(request, timeout=timeout)
    result = json.loads(text.text)
    if not isinstance(result, dict):
        raise ValueError("Expected JSON object response")
    return result


def http_get_text(
    url: str,
    *,
    headers: dict[str, str] | None = None,
    timeout: int = 20,
) -> HttpResponse:
    request_headers = {"Accept": "*/*", "User-Agent": USER_AGENT}
    if headers:
        request_headers.update(headers)
    request = urllib.request.Request(url, headers=request_headers, method="GET")
    return _open_text(request, timeout=timeout)


def _open_text(request: urllib.request.Request, *, timeout: int) -> HttpResponse:
    attempts = 2
    last_error: Exception | None = None
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                status_code = int(getattr(response, "status", 200))
                raw = response.read()
                if status_code >= 400:
                    raise CollectorHttpError(f"HTTP {status_code}")
                charset = response.headers.get_content_charset() or "utf-8"
                return HttpResponse(
                    url=str(response.geturl()),
                    status_code=status_code,
                    headers={key: value for key, value in response.headers.items()},
                    text=raw.decode(charset, errors="replace"),
                )
        except urllib.error.HTTPError as exc:
            last_error = exc
            if exc.code in {429, 500, 502, 503, 504} and attempt + 1 < attempts:
                time.sleep(0.2)
                continue
            raise CollectorHttpError(f"HTTP {exc.code}") from exc
        except urllib.error.URLError as exc:
            last_error = exc
            if attempt + 1 < attempts:
                time.sleep(0.2)
                continue
            raise
    raise CollectorHttpError(str(last_error or "unknown HTTP error"))


def parse_as_of(value: str) -> datetime:
    text = value.strip()
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        pass
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return datetime.now(UTC).replace(tzinfo=None)


def _as_kst_aware(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=KST)
    return value.astimezone(KST)


def _parse_record_datetime(value: Any) -> datetime | None:
    text = str(value or "").strip()
    if not text:
        return None
    normalized = text.replace("Z", "+00:00")
    try:
        return _as_kst_aware(datetime.fromisoformat(normalized))
    except ValueError:
        pass
    try:
        return _as_kst_aware(email.utils.parsedate_to_datetime(text))
    except (TypeError, ValueError):
        return None


def _filter_news_records_for_recency(
    context: CollectorContext,
    records: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], str | None]:
    window_hours = _news_recency_window_hours(context)
    if window_hours <= 0:
        return records, None

    as_of = _as_kst_aware(parse_as_of(context.as_of_kst))
    lower_bound = as_of - timedelta(hours=window_hours)
    kept: list[dict[str, Any]] = []
    dropped_stale = 0
    dropped_future = 0
    undated = 0
    for record in records:
        published_at = _parse_record_datetime(record.get("published_at"))
        if published_at is None:
            undated += 1
            kept.append(record)
            continue
        if published_at > as_of:
            dropped_future += 1
            continue
        if published_at < lower_bound:
            dropped_stale += 1
            continue
        kept.append(record)

    if not dropped_stale and not dropped_future:
        return kept, None
    note = (
        "News recency filter applied: "
        f"kept={len(kept)}, dropped_stale={dropped_stale}, "
        f"dropped_future={dropped_future}, undated_kept={undated}, "
        f"window_hours={window_hours}."
    )
    return kept, note


def _news_recency_window_hours(context: CollectorContext) -> int:
    by_briefing = context.source.get("recency_window_hours_by_briefing")
    if isinstance(by_briefing, dict):
        value = by_briefing.get(context.briefing_type)
        parsed = _optional_positive_int(value)
        if parsed is not None:
            return parsed
    parsed = _optional_positive_int(context.source.get("recency_window_hours"))
    if parsed is not None:
        return parsed
    return NEWS_RECENCY_HOURS_BY_BRIEFING.get(context.briefing_type, 24)


def clean_html(value: str) -> str:
    text = re.sub(r"<[^>]+>", "", value)
    for _ in range(2):
        text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def stable_id(value: Any) -> str:
    text = json.dumps(value, ensure_ascii=False, sort_keys=True) if not isinstance(value, str) else value
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]


def _feed_configs(source: dict[str, Any]) -> list[dict[str, Any]]:
    feeds = source.get("feed_urls") or source.get("rss_urls") or source.get("feeds")
    if not isinstance(feeds, list):
        return []

    result: list[dict[str, Any]] = []
    for feed in feeds:
        if isinstance(feed, str):
            result.append(
                {
                    "url": feed.strip(),
                    "source_tier": source.get("source_tier", "unrated"),
                    "verification_policy": source.get("verification_policy", "confirmed"),
                    "record_type": "rss_item",
                }
            )
        elif isinstance(feed, dict):
            url = str(feed.get("url", "")).strip()
            if not url:
                continue
            result.append(
                {
                    **feed,
                    "url": url,
                    "source_tier": feed.get("source_tier", source.get("source_tier", "unrated")),
                    "verification_policy": feed.get(
                        "verification_policy",
                        source.get("verification_policy", "confirmed"),
                    ),
                    "record_type": feed.get("record_type", "rss_item"),
                }
            )
    return result


def _webpage_configs(source: dict[str, Any]) -> list[dict[str, Any]]:
    pages = source.get("urls") or source.get("webpage_urls") or source.get("pages")
    if not isinstance(pages, list):
        url = str(source.get("url", "")).strip()
        if not _is_fetchable_url(url):
            return []
        return [
            {
                "url": url,
                "name": source.get("name", source.get("source_id", "")),
                "source_tier": source.get("source_tier", "unrated"),
                "record_type": "official_webpage_snapshot",
            }
        ]

    result: list[dict[str, Any]] = []
    for page in pages:
        if isinstance(page, str):
            url = page.strip()
            if not url:
                continue
            result.append(
                {
                    "url": url,
                    "name": source.get("name", source.get("source_id", "")),
                    "source_tier": source.get("source_tier", "unrated"),
                    "record_type": "official_webpage_snapshot",
                }
            )
        elif isinstance(page, dict):
            url = str(page.get("url", "")).strip()
            if not url:
                continue
            result.append(
                {
                    **page,
                    "url": url,
                    "source_tier": page.get("source_tier", source.get("source_tier", "unrated")),
                    "record_type": page.get("record_type", "official_webpage_snapshot"),
                }
            )
    return result


def _google_news_feed_configs(source: dict[str, Any]) -> list[dict[str, Any]]:
    queries = source.get("search_queries")
    if not isinstance(queries, list):
        return []

    result: list[dict[str, Any]] = []
    for item in queries:
        if isinstance(item, str):
            feed: dict[str, Any] = {"query": item}
        elif isinstance(item, dict):
            feed = dict(item)
        else:
            continue
        query = str(feed.get("query", "")).strip()
        if not query:
            continue
        feed["url"] = _google_news_search_url(
            query=query,
            hl=str(feed.get("hl", source.get("hl", "en-US"))),
            gl=str(feed.get("gl", source.get("gl", "US"))),
            ceid=str(feed.get("ceid", source.get("ceid", "US:en"))),
        )
        feed.setdefault("source_tier", feed.get("media_tier", "B"))
        feed["verification_policy"] = "needs_confirmation"
        feed["record_type"] = "google_news_rss_item"
        feed["prefer_item_publisher"] = True
        feed.setdefault("category", "market_news")
        result.append(feed)
    return result


def _google_news_search_url(*, query: str, hl: str, gl: str, ceid: str) -> str:
    params = {"q": query, "hl": hl, "gl": gl, "ceid": ceid}
    return "https://news.google.com/rss/search?" + urllib.parse.urlencode(params)


def _parse_feed_items(
    context: CollectorContext,
    feed_url: str,
    text: str,
    feed_meta: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    feed_meta = feed_meta or {}
    root = ET.fromstring(text)
    items = list(root.findall(".//item"))
    if not items:
        items = list(root.findall(".//{http://www.w3.org/2005/Atom}entry"))
    records: list[dict[str, Any]] = []
    for item in items[: int(context.source.get("max_items", 20))]:
        title = _xml_text(item, "title") or _xml_text(item, "{http://www.w3.org/2005/Atom}title")
        link = _xml_text(item, "link")
        if not link:
            atom_link = item.find("{http://www.w3.org/2005/Atom}link")
            link = atom_link.get("href", "") if atom_link is not None else ""
        published = (
            _parse_rfc2822(_xml_text(item, "pubDate"))
            or _xml_text(item, "published")
            or _xml_text(item, "{http://www.w3.org/2005/Atom}updated")
        )
        item_publisher = _xml_text(item, "source") or _xml_text(item, "{http://www.w3.org/2005/Atom}source")
        meta_publisher = str(feed_meta.get("publisher", "")).strip()
        publisher = (
            (item_publisher or meta_publisher)
            if feed_meta.get("prefer_item_publisher")
            else (meta_publisher or item_publisher)
        )
        headline = clean_html(title)
        record_type = str(feed_meta.get("record_type", "rss_item"))
        records.append(
            {
                **base_record(context, url=link or feed_url),
                "record_id": f"{context.source['source_id']}:{record_type}:{stable_id(link or title)}",
                "record_type": record_type,
                "event_type": "news",
                "headline": headline,
                "summary": clean_html(_xml_text(item, "description") or _xml_text(item, "summary")),
                "published_at": published,
                "verification_status": str(feed_meta.get("verification_policy", "confirmed")),
                "publisher": publisher,
                "country": str(feed_meta.get("country", "")).strip(),
                "category": str(feed_meta.get("category", "")).strip(),
                "feed_url": feed_url,
                "content_policy": str(feed_meta.get("content_policy", "headline_summary_link_only")),
                "canonical_event_key": _normalise_event_key(headline),
            }
        )
        if feed_meta.get("source_tier"):
            records[-1]["source_tier"] = str(feed_meta["source_tier"])
    return records


def _sec_cik_configs(source: dict[str, Any]) -> list[dict[str, Any]]:
    companies = source.get("ciks") or source.get("companies")
    if not isinstance(companies, list):
        return []

    result: list[dict[str, Any]] = []
    for company in companies:
        if isinstance(company, str):
            cik = _normalise_cik(company)
            if cik:
                result.append({"cik": cik})
        elif isinstance(company, dict):
            cik = _normalise_cik(str(company.get("cik", "")))
            if not cik:
                continue
            item = dict(company)
            item["cik"] = cik
            result.append(item)
    return result


def _normalize_sec_submissions(
    *,
    context: CollectorContext,
    company: dict[str, Any],
    payload: dict[str, Any],
    source_url: str,
    allowed_forms: set[str],
    max_filings: int,
    lookback_days: int,
) -> list[dict[str, Any]]:
    recent = payload.get("filings", {}).get("recent", {})
    if not isinstance(recent, dict):
        return []
    forms = recent.get("form", [])
    if not isinstance(forms, list):
        return []

    as_of = _as_kst_aware(parse_as_of(context.as_of_kst)).replace(tzinfo=None)
    lower_bound = as_of - timedelta(days=lookback_days)
    company_name = str(company.get("name") or payload.get("name") or "").strip()
    ticker = str(company.get("ticker") or "").strip()
    cik10 = _normalise_cik(str(company.get("cik", "")))
    records: list[dict[str, Any]] = []

    for index in range(len(forms)):
        form = str(_column_value(recent, "form", index) or "").strip()
        if allowed_forms and form not in allowed_forms:
            continue
        filing_date = str(_column_value(recent, "filingDate", index) or "").strip()
        filed_at = _parse_record_datetime(filing_date)
        if filed_at is not None:
            filed_at_naive = filed_at.replace(tzinfo=None)
            if filed_at_naive > as_of or filed_at_naive < lower_bound:
                continue
        accession_no = str(_column_value(recent, "accessionNumber", index) or "").strip()
        primary_doc = str(_column_value(recent, "primaryDocument", index) or "").strip()
        description = str(_column_value(recent, "primaryDocDescription", index) or "").strip()
        filing_url = _sec_filing_url(cik10, accession_no, primary_doc) or source_url
        record = {
            **base_record(context, url=filing_url),
            "record_id": f"sec:{cik10}:{accession_no or stable_id({'cik': cik10, 'index': index})}",
            "record_type": "sec_filing",
            "event_type": "disclosure",
            "headline": " ".join(part for part in (ticker or company_name, form, description or "filing") if part),
            "company": company_name,
            "ticker": ticker,
            "cik": cik10,
            "form": form,
            "accession_number": accession_no,
            "primary_document": primary_doc,
            "description": description,
            "published_at": filing_date,
            "verification_status": "confirmed",
            "content_policy": "filing_metadata_only",
            "canonical_event_key": _normalise_event_key(
                " ".join(part for part in (ticker, form, filing_date, description) if part)
            ),
        }
        records.append(record)
        if len(records) >= max_filings:
            break
    return records


def _normalize_data_go_response(
    context: CollectorContext,
    endpoint: dict[str, Any],
    text: str,
    url: str,
) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    try:
        payload: Any = json.loads(text)
        items = _find_items(payload)
        for index, item in enumerate(items[: int(endpoint.get("max_items", 20))]):
            records.append(
                {
                    **base_record(context, url=url),
                    "record_id": f"data_go_kr:{stable_id(item)}",
                    "record_type": str(endpoint.get("record_type", "public_data_item")),
                    "published_at": None,
                    "verification_status": "confirmed",
                    "payload": item if isinstance(item, dict) else {"value": item, "index": index},
                }
            )
        return records
    except json.JSONDecodeError:
        root = ET.fromstring(text)
        for item in root.findall(".//item")[: int(endpoint.get("max_items", 20))]:
            payload = {child.tag: child.text for child in list(item)}
            records.append(
                {
                    **base_record(context, url=url),
                    "record_id": f"data_go_kr:{stable_id(payload)}",
                    "record_type": str(endpoint.get("record_type", "public_data_item")),
                    "published_at": None,
                    "verification_status": "confirmed",
                    "payload": payload,
                }
            )
        return records


def _find_items(payload: Any) -> list[Any]:
    if isinstance(payload, list):
        return payload
    if not isinstance(payload, dict):
        return []
    for path in (
        ("response", "body", "items", "item"),
        ("response", "body", "items"),
        ("items", "item"),
        ("items",),
        ("data",),
    ):
        value: Any = payload
        for key in path:
            if not isinstance(value, dict):
                value = None
                break
            value = value.get(key)
        if isinstance(value, list):
            return value
        if isinstance(value, dict):
            return [value]
    return [payload]


def _column_value(columns: dict[str, Any], key: str, index: int) -> Any:
    values = columns.get(key, [])
    if not isinstance(values, list) or index >= len(values):
        return None
    return values[index]


def _normalise_cik(value: str) -> str:
    digits = re.sub(r"\D", "", value)
    if not digits:
        return ""
    return digits.zfill(10)


def _sec_filing_url(cik10: str, accession_no: str, primary_doc: str) -> str:
    if not cik10 or not accession_no or not primary_doc:
        return ""
    cik_int = str(int(cik10))
    accession_path = accession_no.replace("-", "")
    return (
        "https://www.sec.gov/Archives/edgar/data/"
        + urllib.parse.quote(cik_int)
        + "/"
        + urllib.parse.quote(accession_path)
        + "/"
        + urllib.parse.quote(primary_doc)
    )


def _xml_text(item: ET.Element, tag: str) -> str:
    child = item.find(tag)
    return "" if child is None or child.text is None else child.text.strip()


def _parse_rfc2822(value: str) -> str:
    if not value:
        return ""
    try:
        parsed = email.utils.parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return value
    return parsed.isoformat()


def _date_yyyymmdd(value: str) -> str:
    if len(value) == 8 and value.isdigit():
        return f"{value[:4]}-{value[4:6]}-{value[6:8]}"
    return value


def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


def _lower_string_set(value: Any) -> set[str]:
    if not isinstance(value, list):
        return set()
    return {str(item).strip().lower() for item in value if str(item).strip()}


def _normalise_event_key(value: str) -> str:
    text = re.sub(r"\s+", " ", clean_html(value)).strip().lower()
    text = re.sub(r"\s+-\s+[^-]{2,80}$", "", text)
    return re.sub(r"[^0-9a-z가-힣 ]+", "", text).strip()


def _json_number_or_text(value: Any) -> Any:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return value
    text = str(value).strip()
    if not text or text == ".":
        return text
    try:
        return float(text)
    except ValueError:
        return text


def _kis_quote_published_at(output: dict[str, Any], fallback: str) -> str:
    date_text = str(
        output.get("stck_bsop_date")
        or output.get("bsop_date")
        or output.get("business_date")
        or ""
    ).strip()
    time_text = str(
        output.get("stck_cntg_hour")
        or output.get("cntg_hour")
        or output.get("quote_time")
        or ""
    ).strip()
    if len(date_text) == 8 and date_text.isdigit():
        date = f"{date_text[:4]}-{date_text[4:6]}-{date_text[6:8]}"
        digits = re.sub(r"\D", "", time_text)
        if len(digits) >= 6:
            return f"{date} {digits[:2]}:{digits[2:4]}:{digits[4:6]}"
        return date
    return fallback


def _kis_token_cache_get(context: CollectorContext) -> str:
    path = _kis_token_cache_path(context)
    ttl = _kis_token_cache_ttl_seconds(context)
    try:
        if not path.exists():
            return ""
        payload = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            return ""
        cached_at = float(payload.get("cached_at_epoch", 0))
        if time.time() - cached_at > ttl:
            return ""
        token = str(payload.get("access_token", "")).strip()
        return token
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        return ""


def kis_access_token(context: CollectorContext) -> str:
    access_token = context.runtime.value("KIS_ACCESS_TOKEN") or _kis_token_cache_get(
        context
    )
    if access_token:
        return access_token
    payload = {
        "grant_type": "client_credentials",
        "appkey": context.runtime.value("KIS_APP_KEY"),
        "appsecret": context.runtime.value("KIS_APP_SECRET"),
    }
    response = http_post_json(
        "https://openapi.koreainvestment.com:9443/oauth2/tokenP",
        payload,
        timeout=_collector_timeout(context.runtime),
    )
    access_token = str(response.get("access_token", "")).strip()
    if not access_token:
        raise ValueError("KIS access token response is missing access_token")
    _kis_token_cache_put(context, access_token)
    return access_token


def _kis_token_cache_put(context: CollectorContext, access_token: str) -> None:
    token = access_token.strip()
    if not token:
        return
    path = _kis_token_cache_path(context)
    payload = {
        "cached_at_epoch": time.time(),
        "access_token": token,
    }
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    except OSError:
        return


def _kis_token_cache_path(context: CollectorContext):
    app_key = context.runtime.value("KIS_APP_KEY")
    app_hash = hashlib.sha1(app_key.encode("utf-8")).hexdigest()[:16]
    return context.runtime.output_dir / ".collector_cache" / "kis" / f"{app_hash}.json"


def _kis_token_cache_ttl_seconds(context: CollectorContext) -> int:
    parsed = _optional_positive_int(context.runtime.value("KIS_ACCESS_TOKEN_CACHE_TTL_SECONDS"))
    return parsed or 23 * 60 * 60


def _alpha_request_interval_seconds(context: CollectorContext) -> float:
    value = context.source.get("request_interval_seconds")
    if value is None:
        value = context.runtime.value("ALPHA_VANTAGE_REQUEST_INTERVAL_SECONDS")
    try:
        return max(0.0, float(value or 0))
    except (TypeError, ValueError):
        return 0.0


def _alpha_cache_ttl_seconds(context: CollectorContext) -> int:
    parsed = _optional_positive_int(context.source.get("alpha_cache_ttl_seconds"))
    if parsed is not None:
        return parsed
    parsed = _optional_positive_int(context.runtime.value("ALPHA_VANTAGE_CACHE_TTL_SECONDS"))
    return parsed or 0


def _alpha_cache_path(context: CollectorContext, url: str):
    cache_dir = context.runtime.output_dir / ".collector_cache" / "alpha_vantage"
    cache_key = hashlib.sha1(_safe_record_url(url).encode("utf-8")).hexdigest()
    return cache_dir / f"{cache_key}.json"


def _alpha_cache_get(context: CollectorContext, url: str) -> dict[str, Any] | None:
    ttl = _alpha_cache_ttl_seconds(context)
    if ttl <= 0:
        return None
    path = _alpha_cache_path(context, url)
    try:
        if not path.exists():
            return None
        age = time.time() - path.stat().st_mtime
        if age > ttl:
            return None
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, json.JSONDecodeError):
        return None
    return payload if isinstance(payload, dict) else None


def _alpha_cache_put(context: CollectorContext, url: str, payload: dict[str, Any]) -> None:
    if _alpha_cache_ttl_seconds(context) <= 0:
        return
    path = _alpha_cache_path(context, url)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    except OSError:
        return


def _optional_positive_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return None
    return parsed if parsed > 0 else None


def _source_lookback_days(context: CollectorContext) -> int:
    by_briefing = context.source.get("lookback_days_by_briefing")
    if isinstance(by_briefing, dict):
        parsed = _optional_positive_int(by_briefing.get(context.briefing_type))
        if parsed is not None:
            return parsed
    parsed = _optional_positive_int(context.source.get("lookback_days"))
    return parsed or 7


def _ecos_period(as_of: datetime, cycle: str) -> str:
    if cycle == "M":
        return as_of.strftime("%Y%m")
    if cycle == "Q":
        quarter = ((as_of.month - 1) // 3) + 1
        return f"{as_of.year}Q{quarter}"
    if cycle == "A":
        return as_of.strftime("%Y")
    return as_of.strftime("%Y%m%d")


def _ecos_start_period(as_of: datetime, cycle: str, *, lookback_days: int) -> str:
    if cycle == "D":
        return (as_of - timedelta(days=max(0, lookback_days))).strftime("%Y%m%d")
    if cycle == "M":
        return (as_of - timedelta(days=max(31, lookback_days))).strftime("%Y%m")
    if cycle == "Q":
        start = as_of - timedelta(days=max(100, lookback_days))
        quarter = ((start.month - 1) // 3) + 1
        return f"{start.year}Q{quarter}"
    if cycle == "A":
        return str(as_of.year - max(1, lookback_days // 365))
    return (as_of - timedelta(days=max(0, lookback_days))).strftime("%Y%m%d")


def _raise_on_alpha_limit(payload: dict[str, Any]) -> None:
    if "Note" in payload or "Information" in payload:
        raise CollectorHttpError(str(payload.get("Note") or payload.get("Information")))


def _is_fetchable_url(url: str) -> bool:
    return url.startswith("https://") or url.startswith("http://")


def _collector_timeout(runtime: RuntimeConfig) -> int:
    raw = runtime.value("COLLECTOR_TIMEOUT_SECONDS")
    if raw:
        try:
            return max(1, int(raw))
        except ValueError:
            pass
    return 20


def _safe_error_message(exc: Exception) -> str:
    message = str(exc)
    message = re.sub(
        r"(https?://ecos\.bok\.or\.kr/api/StatisticSearch/)[^/\s]+",
        r"\1<secret>",
        message,
        flags=re.IGNORECASE,
    )
    for param in (
        "crtfc_key",
        "api_key",
        "apikey",
        "serviceKey",
        "registrationkey",
        "appkey",
        "appsecret",
        "authorization",
        "access_token",
    ):
        message = re.sub(
            rf"({param}=)[^&\s]+",
            rf"\1<secret>",
            message,
            flags=re.IGNORECASE,
        )
    for secret_name in (
        "DART_API_KEY",
        "NAVER_CLIENT_ID",
        "NAVER_CLIENT_SECRET",
        "KRX_API_KEY",
        "FRED_API_KEY",
        "BLS_API_KEY",
        "ALPHA_VANTAGE_API_KEY",
        "ECOS_API_KEY",
        "KIS_APP_KEY",
        "KIS_APP_SECRET",
        "KIS_ACCESS_TOKEN",
        "DATA_GO_KR_SERVICE_KEY",
    ):
        message = message.replace(secret_name, "<secret>")
    return message[:500]


def _safe_record_url(url: str) -> str:
    if not url:
        return url
    url = re.sub(
        r"(https?://ecos\.bok\.or\.kr/api/StatisticSearch/)[^/]+",
        r"\1<secret>",
        url,
        flags=re.IGNORECASE,
    )
    try:
        parsed = urllib.parse.urlsplit(url)
    except ValueError:
        return _safe_error_message(ValueError(url))
    if not parsed.query:
        return url

    secret_params = {
        "crtfc_key",
        "api_key",
        "apikey",
        "servicekey",
        "registrationkey",
        "appkey",
        "appsecret",
        "authorization",
        "access_token",
    }
    query = urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)
    masked_query = [
        (key, "<secret>" if key.lower() in secret_params else value)
        for key, value in query
    ]
    return urllib.parse.urlunsplit(
        (
            parsed.scheme,
            parsed.netloc,
            parsed.path,
            urllib.parse.urlencode(masked_query),
            parsed.fragment,
        )
    )
