# Subscriber Scheduler Caller Wiring Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement a dedicated scheduler identity path and optional durable freshness-runner wiring locally without cloud or outbound side effects.

**Architecture:** Extend the typed caller kind and allowlist independently from Dashboard/Web, make the scheduled freshness route accept only the two intended operator identities, and construct the existing GCS idempotency-backed runner only when optional runtime settings are complete. Existing deployments with no new settings remain fail-closed and unchanged.

**Tech Stack:** Python 3.14, FastAPI, Pydantic v2, existing Google identity verifier, `GcsIdempotencyStore`, `SubscriberFreshnessScheduledRunner`, unittest.

## Global Constraints

- No Cloud Run deploy, Cloud Scheduler mutation, IAM mutation, GCS production write, Pub/Sub publish, or external message send.
- Never persist or echo OIDC tokens, secret values, raw request bodies, or subscriber identifiers.
- Preserve `dashboard_admin` and `subscriber_web` authorization behavior.
- Tests first: RED, minimal GREEN, then refactor and full verification.

---

### Task 1: Add failing identity and runtime-config tests

**Files:**
- Modify: `tests/test_subscriber_core.py`
- Modify: `tests/test_subscriber_runtime.py`
- Modify: `tests/test_subscriber_runtime_adapters.py`

- [ ] **Step 1: Add Core tests for scheduler authorization.**

  Extend the fake caller with a `scheduler` token and assert that a service configured with `scheduler_service_accounts={"scheduler-sa"}` can POST the scheduled freshness route, cannot POST `/core/subscribers`, and does not change existing admin/web outcomes.

- [ ] **Step 2: Add runtime-config tests for optional settings.**

  Assert that the existing required environment fixture produces `None` scheduler account and bucket, while adding `SUBSCRIBER_SCHEDULER_SERVICE_ACCOUNT` and `SUBSCRIBER_FRESHNESS_IDEMPOTENCY_BUCKET` yields the exact parsed values and the default prefix.

- [ ] **Step 3: Add verifier tests for scheduler classification.**

  Use the existing verifier test seam or a narrow fake identity result to prove a scheduler email is classified as `subscriber_scheduler`, an unknown email is rejected, and dashboard/web classifications are unchanged.

- [ ] **Step 4: Run the new tests before implementation.**

  Run: `python -m unittest tests.test_subscriber_core tests.test_subscriber_runtime tests.test_subscriber_runtime_adapters`

  Expected: FAIL because the new caller kind, service field, optional config, and verifier allowlist do not exist.

### Task 2: Implement typed scheduler identity separation

**Files:**
- Modify: `market_briefing/subscriber_core_app.py`
- Modify: `market_briefing/subscriber_core_routes.py`
- Modify: `market_briefing/subscriber_runtime_adapters.py`

- [ ] **Step 1: Add `subscriber_scheduler` to the `VerifiedCaller.kind` literal.**

  Add `scheduler_service_accounts` to `SubscriberCoreServices` with an empty default and preserve cloud rate-limit validation.

- [ ] **Step 2: Extend `GoogleServiceIdentityVerifier`.**

  Accept a separate scheduler allowlist and classify matching emails as `subscriber_scheduler` after issuer/audience/expiry validation. Keep dashboard and web branches intact.

- [ ] **Step 3: Update Core route authorization.**

  Allow `dashboard_admin` or `subscriber_scheduler` only on `/core/ops/publication-freshness/scheduled`. Keep subscriber lifecycle and publication mutation routes dashboard-admin-only.

- [ ] **Step 4: Run identity and Core tests.**

  Run: `python -m unittest tests.test_subscriber_core tests.test_subscriber_runtime_adapters`

  Expected: PASS.

### Task 3: Implement optional durable runner wiring

**Files:**
- Modify: `market_briefing/subscriber_runtime.py`
- Modify: `tests/test_subscriber_runtime.py`

- [ ] **Step 1: Parse optional runtime settings.**

  Add optional scheduler account and freshness bucket fields. Use prefix `subscriber_freshness_idempotency` when the optional prefix is empty. Existing deployments must parse successfully without these fields.

- [ ] **Step 2: Construct the runner only for complete configuration.**

  Instantiate `GcsIdempotencyStore` and `SubscriberFreshnessScheduledRunner` only when both the scheduler account and bucket are present. Otherwise pass `freshness_scheduler=None` and an empty scheduler allowlist.

- [ ] **Step 3: Run runtime-config tests and compile.**

  Run: `python -m unittest tests.test_subscriber_runtime`; then `python -m compileall -q market_briefing tests`.

  Expected: PASS.

### Task 4: Verify and close the Goal

**Files:**
- Create: `output/subscriber-web/stage9b-local-caller-wiring-20260803.json`
- Modify: `.superpowers/sdd/subscriber-web-publishing/progress.md`
- Modify: `.superpowers/sdd/subscriber-web-publishing/stage7-operations-readiness.md`
- Modify: `docs/PHASE23_SUBSCRIBER_WEB_PUBLISHING.md`

- [ ] **Step 1: Run focused and full regression tests.**

  Run the changed test modules and `python -m unittest discover -s tests -p "test_*.py"` once. Record fresh counts and warnings without changing unrelated code.

- [ ] **Step 2: Run changed-surface scans.**

  Run compileall, JSON validation, banned-pattern scan for new code, and pure-LOC measurement. Record basedpyright/ruff/uv as unavailable if they remain absent.

- [ ] **Step 3: Prove no-side-effect boundary.**

  Confirm no `gcloud run deploy`, Scheduler create/update, IAM binding, Pub/Sub publish, GCS production write, or Telegram call was executed. Add those booleans to the evidence artifact.

- [ ] **Step 4: Synchronize docs and mark Stage 9B-local PASS.**

  Link the evidence and design, state that cloud execution remains a later approval gate, then close the Goal only after all verification evidence is fresh.
