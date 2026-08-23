# Subscriber Scheduler Request Rehearsal Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended; inline execution is used in this session). Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Verify and implement the Cloud Scheduler OIDC request shape for the private Subscriber freshness route without external changes.

**Architecture:** Add a small boundary extractor that gives a valid `Authorization: Bearer` token precedence over `X-Core-Caller`, rejects malformed Authorization instead of falling back, and passes the resulting token to the existing identity verifier. Tests exercise the real FastAPI route with a local runner and file idempotency store.

**Tech Stack:** Python 3.14, FastAPI Header parsing, Pydantic v2, existing subscriber identity/runner contracts, unittest.

## Global Constraints

- No Cloud Scheduler, IAM, GCS production, Pub/Sub, Cloud Run, or DNS/LB/SSL/Cloud Armor changes.
- No Telegram/email/payment/social calls.
- Never persist or echo Authorization tokens or raw header values.
- Preserve existing `X-Core-Caller` behavior for Dashboard/Web clients.
- TDD: RED, GREEN, refactor, then full verification.

---

### Task 1: Add failing production-shaped request tests

**Files:**
- Modify: `tests/test_subscriber_core.py`

- [ ] **Step 1: Add a scheduler Authorization-header replay test.**

  Send the real route with `Authorization: Bearer scheduler-token`, no `X-Core-Caller`, and a local idempotent runner. Assert `200 completed`, replay `200 duplicate`, and one monitor evaluation.

- [ ] **Step 2: Add precedence and fail-closed tests.**

  Send both headers with a valid Authorization token and an invalid legacy token; assert success. Send malformed `Authorization: Basic ...` or an empty bearer with a valid legacy header; assert `401` and no fallback.

- [ ] **Step 3: Run the Core tests before implementation.**

  Run: `python -m unittest tests.test_subscriber_core`

  Expected: FAIL because route handlers do not accept or extract Authorization yet.

### Task 2: Implement the Authorization boundary

**Files:**
- Modify: `market_briefing/subscriber_core_routes.py`

- [ ] **Step 1: Add a typed bearer extractor.**

  Implement `_presented_caller(x_core_caller: str | None, authorization: str | None) -> str | None`. If Authorization is absent, return the legacy header. If present, require exactly two whitespace-separated parts, case-insensitive `Bearer`, and a non-empty token; otherwise return `None`.

- [ ] **Step 2: Pass both headers only to the freshness routes.**

  Add `authorization: str | None = Header(default=None)` to the read-only and scheduled freshness handlers, and call `require`/`require_any` with `_presented_caller(...)`. Leave subscriber mutation routes unchanged.

- [ ] **Step 3: Run the Core tests.**

  Run: `python -m unittest tests.test_subscriber_core`

  Expected: PASS.

### Task 3: Rehearse and verify the full boundary

**Files:**
- Create: `output/subscriber-web/stage9b-scheduler-request-rehearsal-20260803.json`
- Modify: `.superpowers/sdd/subscriber-web-publishing/progress.md`
- Modify: `.superpowers/sdd/subscriber-web-publishing/stage7-operations-readiness.md`
- Modify: `docs/PHASE23_SUBSCRIBER_WEB_PUBLISHING.md`

- [ ] **Step 1: Run targeted and full suites.**

  Run the Core/freshness/runtime focused modules, then `python -m unittest discover -s tests -p "test_*.py"` once. Record fresh counts.

- [ ] **Step 2: Run manual route rehearsal.**

  Use `TestClient`, a fake scheduler verifier, `SubscriberFreshnessScheduledRunner`, and `FileIdempotencyStore` to observe `completed -> duplicate`, lifecycle `403`, and zero external calls.

- [ ] **Step 3: Run compile, JSON, placeholder, and side-effect scans.**

  Validate changed Python with compileall, validate the evidence JSON, scan new docs for placeholders, and confirm no deployment/mutation/send command executed.

- [ ] **Step 4: Synchronize docs and close the Goal.**

  Record the Authorization precedence contract and evidence link, keep production rollout separately approval-gated, and mark Stage 9B-rehearsal PASS only after fresh evidence exists.
