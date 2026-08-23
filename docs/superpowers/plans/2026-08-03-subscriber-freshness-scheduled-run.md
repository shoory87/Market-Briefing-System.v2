# Subscriber Freshness Scheduled Run Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add an idempotent, channel-neutral scheduled freshness execution contract and private Core route without external scheduler resources or outbound sends.

**Architecture:** A new runner parses a bounded request, hashes the scheduler key, claims the existing durable idempotency store, evaluates the Stage 8 monitor once, and persists a typed redacted record. Core receives the runner as an optional dependency and exposes a dashboard-admin-only POST route; runtime deployment remains disabled until Stage 9B.

**Tech Stack:** Python 3.12, Pydantic v2, FastAPI, existing `DurableIdempotencyStore`, unittest-compatible project tests.

## Global Constraints

- No Telegram, email, payment, or social API calls.
- No Cloud Scheduler, Pub/Sub, IAM, Secret Manager, DNS, LB, SSL, or Cloud Armor mutation.
- Raw scheduler keys, credentials, subscriber identifiers, and publication bodies never persist or echo.
- TDD: write and run failing tests before implementation.
- Preserve the existing Stage 8 freshness report contract and private Core caller policy.

---

### Task 1: Add the red scheduled-run contract tests

**Files:**
- Create: `tests/test_subscriber_freshness_scheduled.py`
- Modify: `tests/test_subscriber_core.py`

**Interfaces:**
- Tests will target `SubscriberFreshnessScheduleRequest`, `SubscriberFreshnessScheduledRunner`, and `SubscriberFreshnessRunResult` from `market_briefing.subscriber_freshness_scheduled`.
- Core tests will provide the optional `freshness_scheduler` callable through `SubscriberCoreServices`.

- [ ] **Step 1: Write tests for valid first run, duplicate replay, invalid input, and safe persistence.**

  Use a real `FileIdempotencyStore` under `TemporaryDirectory`, a deterministic freshness report, and a monitor probe that counts calls. Assert first status `completed`, second status `duplicate`, one monitor call, a 64-character digest, `external_delivery == "disabled"`, and no raw key in the stored record or result representation.

- [ ] **Step 2: Write Core route tests.**

  Assert dashboard-admin POST succeeds, subscriber-web POST returns 403, unavailable runner returns 503 with `{"detail":"freshness_schedule_unavailable"}`, and malformed input returns generic `invalid_request` without reflecting the raw key.

- [ ] **Step 3: Run the new tests before implementation.**

  Run: `python -m unittest tests.test_subscriber_freshness_scheduled tests.test_subscriber_core`

  Expected: FAIL because the new module, service field, and route do not exist yet.

### Task 2: Implement the typed scheduled runner

**Files:**
- Create: `market_briefing/subscriber_freshness_scheduled.py`
- Modify: `market_briefing/durable_idempotency.py`

**Interfaces:**
- `SubscriberFreshnessScheduleRequest`: frozen Pydantic request with `schedule_key: Literal["weekly", "monthly", "both"]` and a bounded scheduler idempotency key.
- `SubscriberFreshnessRunResult`: frozen Pydantic response with status, schedule key, execution-key digest, safe report fields, and `external_delivery`.
- `SubscriberFreshnessScheduledRunner.run(request) -> SubscriberFreshnessRunResult`.

- [ ] **Step 1: Add `completed` to the generic blocking idempotency statuses.**

  Keep `pending`, `sent`, and `partial_sent` behavior unchanged; adding `completed` makes a successful evidence-only run replay-safe.

- [ ] **Step 2: Implement the minimum runner.**

  Use a namespace hash for the execution key. Claim a record with `dispatch_status: "pending"`; on duplicate return the stored safe result; on first claim call the injected monitor once, update the record to `completed`, and return the typed result. Convert only known store failures to the safe `failed` category.

- [ ] **Step 3: Run the focused runner tests.**

  Run: `python -m unittest tests.test_subscriber_freshness_scheduled`

  Expected: PASS.

### Task 3: Add the private Core integration surface

**Files:**
- Modify: `market_briefing/subscriber_core_app.py`
- Modify: `market_briefing/subscriber_core_routes.py`

**Interfaces:**
- `SubscriberCoreServices.freshness_scheduler` is an optional callable taking `SubscriberFreshnessScheduleRequest` and returning `SubscriberFreshnessRunResult`.
- `POST /core/ops/publication-freshness/scheduled` requires `dashboard_admin` and delegates to that callable.

- [ ] **Step 1: Add the optional service field with a TYPE_CHECKING import.**

  Keep the existing Stage 8 `freshness_monitor` route untouched and preserve import-cycle safety.

- [ ] **Step 2: Add the private POST route and safe validation behavior.**

  Reuse `require("dashboard_admin", x_core_caller)`. Parse the body through Pydantic, return the result JSON, return generic 503 when the runner is absent, and rely on the existing validation handler so raw malformed values are never reflected.

- [ ] **Step 3: Run Core route tests.**

  Run: `python -m unittest tests.test_subscriber_core`

  Expected: PASS.

### Task 4: Produce evidence and synchronize operational docs

**Files:**
- Create: `output/subscriber-web/stage9a-scheduled-freshness-20260803.json`
- Modify: `.superpowers/sdd/subscriber-web-publishing/progress.md`
- Modify: `docs/PHASE23_SUBSCRIBER_WEB_PUBLISHING.md`
- Modify: `.superpowers/sdd/subscriber-web-publishing/stage8-operations-readiness.md`

- [ ] **Step 1: Run targeted tests, compile, and no-excuse audit.**

  Run the focused tests, `python -m compileall market_briefing tests`, JSON validation, and `scripts/python/check-no-excuse-rules.py` for changed Python files.

- [ ] **Step 2: Run the full suite once.**

  Run: `python -m unittest discover -s tests -p "test_*.py"`

  Expected: all tests pass with no Telegram API calls.

- [ ] **Step 3: Write the evidence artifact and update docs.**

  Record test counts, route status matrix, idempotency replay result, no-send boundary, and the explicit Stage 9B approval gate. Do not include raw scheduler keys or secrets.

- [ ] **Step 4: Reconcile the plan and mark the Stage 9A Goal PASS.**

  Only after fresh verification evidence exists, mark all plan items complete and close the Goal.
