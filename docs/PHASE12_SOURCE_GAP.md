# Phase 12 Source Gap

This document fixes the remaining live data source gaps after Phase 11.

## Goal

Phase 12 does not change briefing writing rules. It improves the official-source input layer so live collected data can support analyst-quality interpretation with fewer source gaps.

The scope is:

- keep official API, official webpage, and RSS-only collection
- keep news as event discovery unless confirmed by official data
- never infer missing facts, prices, rates, volumes, or filing details
- keep `licensed_news_feeds` as `licensed_required` until a valid contract exists
- treat `licensed_news_feeds:licensed_required` as a non-blocking policy status for default operation

## Sources Upgraded

| source_id | Phase 12 change |
|---|---|
| `official_news_rss` | configured BOK and FSC official RSS feeds |
| `bok_ecos` | configured BOK ECOS series for base rate, call rate, Korea 5Y yield, and USD/KRW |
| `data_go_kr_market_data` | configured FSC stock price and KRX listed item OpenAPI endpoints |
| `company_ir` | configured official IR webpage registry for major companies |
| `sec_filings` | added SEC `data.sec.gov/submissions/CIK##########.json` collector |
| `licensed_news_feeds` | kept as a non-blocking contract placeholder until licensed access exists |

## Collector Rules

`company_ir` official pages are source availability snapshots only. The collector records URL, page identity, HTTP status, and content length. It does not parse page text into earnings numbers or claims.

`sec_filings` collects metadata from the SEC submissions API:

- CIK
- ticker
- company
- form
- filing date
- accession number
- primary document URL

It does not scrape filing bodies.

`bok_ecos` uses configured `StatisticSearch` series and selects the latest returned row inside a lookback window. If no row exists, no value is created.

`data_go_kr_market_data` stores provider payloads and only promotes explicit fields through `source_dataset_mapping`.

`licensed_news_feeds` is intentionally not collected before a valid contract exists. Its `licensed_required` status does not count as a Phase 10/11 source gap, does not set `phase12_required=true`, and does not lower a report to `NEEDS_REVIEW`. It is still recorded in `source_status_counts` so the operator can see that premium feeds are not onboarded.

This non-blocking rule is narrow. Other non-collected statuses such as `planned`, `missing_secret`, `source_error`, and provider failures remain source gaps.

## Validation

Run:

```powershell
python -m unittest
python -m market_briefing validate-samples
python -m market_briefing eval-report
python -m market_briefing collector-secrets --env-file .env
```

Optional live smoke after provider quotas are acceptable:

```powershell
python -m market_briefing collect-sources --briefing-type morning_briefing --collector-mode live --env-file .env --output-dir outputs\phase12_source_gap
```

## Handoff

Phase 12 reduces source gaps but does not replace Phase 11 quality review. With the licensed-feed policy clarified, default operation can proceed without a premium Reuters/Bloomberg/FT/WSJ contract. Next work can move to Phase 13 Telegram sending, Cloud Run/Scheduler preparation, or a separate licensed-feed onboarding phase if a contract is acquired.
