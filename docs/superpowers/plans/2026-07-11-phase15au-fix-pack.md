# Phase 15AU Fix Pack Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Prevent unconfirmed, stale, ambiguous, or empty KIS liquidity data from becoming trusted closing-briefing evidence.

**Architecture:** Keep the existing collector and evidence schemas, but strengthen their trust boundaries. Evidence promotion requires attributed confirmed data, the today-only program endpoint is guarded against historical execution, direction checks compare claims with market-specific evidence, and incomplete collection is surfaced explicitly instead of being marked healthy.

**Tech Stack:** Python 3.11 standard library, `unittest`, existing JSON contracts and CLI validation.

## Global Constraints

- KIS access remains read-only; no order, account, portfolio, or auto-trading endpoints.
- No new numbers or facts may be inferred.
- Existing JSON schemas remain compatible.
- Telegram remains `dry_run`; no live send is authorized.
- Git operations are excluded because this workspace is not a Git repository.

---

### Task 1: Confirmed Evidence Boundary

**Files:**
- Modify: `tests/test_evidence_pack.py`
- Modify: `market_briefing/evidence_pack.py`

**Interfaces:**
- Consumes: normalized liquidity mappings with `source_id` and `verification_status`.
- Produces: `verified_facts` containing only attributed, confirmed facts.

- [ ] Add a regression test proving unconfirmed foreign, institution, and program values are excluded.
- [ ] Run the focused test and confirm it fails because `fact_002`, `fact_003`, and `fact_004` are still emitted.
- [ ] Apply the same attributed-confirmed predicate used by detailed liquidity evidence.
- [ ] Run evidence-pack tests and confirm they pass.

### Task 2: Today-only Program Time Guard

**Files:**
- Modify: `tests/test_phase15au_kis_liquidity.py`
- Modify: `market_briefing/kis_liquidity_collector.py`

**Interfaces:**
- Consumes: `CollectorContext.as_of_kst` and the actual current KST date.
- Produces: a source error before provider calls when the today-only program endpoint would be backdated.

- [ ] Add a regression test with a historical `as_of_kst` and assert that no KIS request occurs.
- [ ] Run the test and confirm it fails because current program data is accepted.
- [ ] Add an injectable current-KST date boundary and reject historical/future live collection.
- [ ] Preserve provider observation metadata instead of presenting the cutoff as retrieval time where available.
- [ ] Run KIS collector tests and confirm they pass.

### Task 3: Market-specific Liquidity Source Lock

**Files:**
- Modify: `tests/test_quality_gate.py`
- Modify: `market_briefing/liquidity_source_lock.py`

**Interfaces:**
- Consumes: final delivery text and evidence `data_refs`/`numeric_values`.
- Produces: `unsupported_liquidity_direction` for unsupported or opposite market/entity claims.

- [ ] Add regression tests for mixed KOSPI/KOSDAQ direction, multiple actors in one sentence, different ETF directions, and asserted text containing `경우`.
- [ ] Run focused tests and confirm the unsafe claims currently pass.
- [ ] Match market and theme-qualified claims to the corresponding evidence value rather than one axis-wide aggregate.
- [ ] Restrict conditional exemption to genuinely forward-looking clauses instead of skipping an entire sentence.
- [ ] Run quality-gate and repair tests and confirm they pass.

### Task 4: Empty and Partial Collection Status

**Files:**
- Modify: `tests/test_phase15au_kis_liquidity.py`
- Modify: `market_briefing/kis_liquidity_collector.py`
- Modify: `market_briefing/source_registry.py`

**Interfaces:**
- Consumes: KIS market configuration and normalized records.
- Produces: `collected` only for complete configured market coverage; otherwise a visible source error.

- [ ] Add tests for missing markets, missing request parameters, and partial provider fields.
- [ ] Run focused tests and confirm malformed/partial input is incorrectly marked collected.
- [ ] Validate the KIS registry shape and required market request parameters.
- [ ] Reject empty or incomplete expected record sets without inventing zero values.
- [ ] Run source-registry and collection tests and confirm they pass.

### Task 5: Full Verification and Phase 15AV Gate

**Files:**
- Modify: `docs/PHASE15AU_SOURCE_COMPLETENESS.md`
- Modify: `docs/PROJECT_HANDOFF.md`
- Modify: `docs/PLANS.md`

**Interfaces:**
- Consumes: all focused test results.
- Produces: an explicit GO/NO-GO decision for dry-run-only Phase 15AV deployment.

- [ ] Run `python -m unittest` and require all tests to pass.
- [ ] Run `python -m market_briefing validate-samples`.
- [ ] Run `python -m market_briefing eval-report` and require 70/70.
- [ ] Run `python -m market_briefing collector-secrets --env-file .env` without printing secret values.
- [ ] Run changed-file size and safety scans.
- [ ] Record that Phase 15AV may deploy only with `TELEGRAM_MODE=dry_run`, `LLM_RUN_CALL_BUDGET=2`, and no live Telegram confirmation.
