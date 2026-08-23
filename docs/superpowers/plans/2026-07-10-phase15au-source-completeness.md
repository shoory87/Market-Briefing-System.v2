# Phase 15AU Source Completeness Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Supply `closing_briefing` with verified Korean-market investor and program direction from an official read-only API, then extend source-lock coverage to detailed investor and ETF-flow claims.

**Architecture:** Keep the KRX public Open API collector conservative because its public catalog does not expose investor/program flow. Add a separate KIS read-only liquidity collector that emits the existing normalized `investor_flow` and `program_trade` record contracts. Promote only explicit response fields, create evidence facts only from confirmed structured values, and block unsupported closing claims before Telegram readiness.

**Tech Stack:** Python standard library HTTP boundary already used by the project, JSON registry/config, `unittest`, existing source collection and Quality Gate pipeline.

## Global Constraints

- Do not call order, account, portfolio, or auto-trading endpoints.
- Do not scrape or reverse-engineer private KRX endpoints.
- Do not infer missing numbers, units, investor categories, or directions.
- Keep `KIS_ACCESS_TOKEN` runtime-generated and out of Secret Manager requirements.
- Do not call live KIS, LLM, Telegram, or Cloud APIs during implementation tests.
- Keep all Cloud Run Jobs at `TELEGRAM_MODE=dry_run`, `LLM_RUN_CALL_BUDGET=2`.
- Treat ETF price/volume activity as different from ETF net fund flow.
- A closing claim unsupported by matching verified facts must remain `BLOCK` and `repair_then_send`.

---

### Task 1: Lock the KIS Read-only Collector Contract

**Files:**
- Create: `tests/test_phase15au_kis_liquidity.py`
- Create: `market_briefing/kis_liquidity_collector.py`
- Modify: `market_briefing/collectors.py`

**Interfaces:**
- Consumes: `CollectorContext`, in-memory KIS access token cache, existing `http_get_json` and `http_post_json` boundaries.
- Produces: `KisMarketLiquidityCollector.collect(context) -> CollectorResult` with only `investor_flow` and `program_trade` records.

- [ ] Write mocked tests proving the collector calls only the official KIS quotation endpoints, converts explicitly configured amount units to KRW, and emits confirmed records for KOSPI/KOSDAQ.
- [ ] Run `python -m unittest tests.test_phase15au_kis_liquidity` and confirm failure because the collector is absent.
- [ ] Extract shared KIS token acquisition into a package helper without changing token persistence behavior.
- [ ] Implement the minimal read-only collector and lazy factory registration.
- [ ] Re-run the focused test and existing KIS quote tests.

### Task 2: Route and Promote the Structured Records

**Files:**
- Modify: `configs/source_registry.example.json`
- Modify: `configs/source_dataset_mapping.example.json`
- Modify: `market_briefing/collection_promotion.py`
- Modify: `tests/test_source_registry.py`
- Modify: `tests/test_source_dataset_mapping.py`

**Interfaces:**
- Consumes: `kis_market_liquidity` records with `market`, `investor`, and `net_buy_krw`.
- Produces: `raw_data.liquidity_snapshot.{foreign,institution,individual,financial_investment,fund}_flow` and `program_trade` objects with source metadata.

- [ ] Add failing tests for source routing, aliases, and preservation through briefing-input promotion.
- [ ] Confirm the focused tests fail for the missing source and aliases.
- [ ] Add the closing-only registry entry and explicit amount multiplier configuration.
- [ ] Add detailed investor aliases and source mapping.
- [ ] Preserve the added liquidity objects during collection promotion.
- [ ] Re-run registry, mapping, and promotion tests.

### Task 3: Expand Verified Facts and Source-lock

**Files:**
- Modify: `market_briefing/evidence_pack.py`
- Modify: `market_briefing/quality_gate.py`
- Modify: `tests/test_evidence_pack.py`
- Modify: `tests/test_quality_gate.py`

**Interfaces:**
- Consumes: confirmed structured liquidity objects with numeric KRW values and source IDs.
- Produces: detailed-investor and explicit ETF net-flow `verified_facts`, plus `unsupported_liquidity_direction` blocks for unsupported or opposite claims.

- [ ] Add failing evidence tests for individual, financial-investment, fund, and confirmed ETF net-flow facts.
- [ ] Add failing Quality Gate tests for unsupported detailed-investor and ETF claims and opposite-direction claims.
- [ ] Confirm failures are caused by missing Phase 15AU behavior.
- [ ] Generate facts only from explicit confirmed values; availability snapshots remain non-evidence.
- [ ] Extend closing source-lock axes without weakening existing foreign/institution/program checks.
- [ ] Re-run focused evidence and Quality Gate tests.

### Task 4: Verify and Record the Operational Boundary

**Files:**
- Create: `docs/PHASE15AU_SOURCE_COMPLETENESS.md`
- Modify: `docs/ROADMAP.md`
- Modify: `docs/PLANS.md`
- Modify: `docs/PROJECT_HANDOFF.md`

**Interfaces:**
- Produces: an implementation status and a controlled source-smoke gate that does not authorize Telegram live.

- [ ] Run `python -m unittest`.
- [ ] Run `python -m market_briefing validate-samples`.
- [ ] Run `python -m market_briefing eval-report`.
- [ ] Run `python -m market_briefing collector-secrets --env-file .env` without printing secret values.
- [ ] Scan the changed collector for order/account endpoints and credential leakage.
- [ ] Record that the next action is a single `closing_briefing` source-only smoke, followed by a provider-stable LLM dry-run only if structured KIS facts are present.
- [ ] Keep closing live canary and broad scheduled live at NO-GO.

## Self-review

- The plan uses only official KIS read-only quotation APIs and does not change the KRX availability-snapshot policy.
- The normalized records reuse the existing Phase 8 mapping contract instead of adding a parallel raw-data format.
- ETF net-flow claims require explicit net-flow records; ETF price or volume cannot satisfy them.
- No implementation step requires a live credential or provider call.
- Git commit steps are omitted because this workspace is not a Git repository and Git actions require a separate user request.
