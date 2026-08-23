# Subscriber Publication Freshness Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. This workspace is not a Git repository, so record evidence instead of committing.

**Goal:** Add a read-only weekly/monthly publication freshness monitor, a redacted incident contract, and a private Core operator route without any external channel send.

**Architecture:** A focused `subscriber_freshness` module evaluates the existing typed publication reader with an injected KST date and explicit 14/45-day policies. `SubscriberCoreServices` receives an optional evaluator and exposes it only through a dashboard-admin-authenticated `/core/ops/publication-freshness` route; the Web/public surface remains unchanged. Evidence and incident data contain only safe dates, bounded statuses, counts, and a deterministic digest.

**Tech Stack:** Python 3.11/3.14-compatible code, FastAPI, Pydantic v2, `unittest`, existing `SubscriberPublicationReader`, Cloud Run immutable image.

## Global Constraints

- Weekly freshness threshold is 14 calendar days; monthly threshold is 45 calendar days.
- Statuses are `fresh`, `stale`, `missing`, `future`, and `dependency_error`; aggregate status is `fresh` or `attention_required`.
- Do not include titles, summaries, public version IDs, URLs, checksums, tokens, secrets, or raw adapter errors in evidence/events.
- Do not call Telegram, email, payment, social, Pub/Sub, Scheduler, IAM, DNS, Load Balancer, SSL, or Cloud Armor APIs in this stage.
- Keep `/readyz` dependency semantics separate from freshness status.
- Follow TDD: each production change has a failing test observed before implementation.
- No new dependency and no Git commit/PR.

---

### Task 1: Freshness policy and typed report contract

**Files:**
- Create: `market_briefing/subscriber_freshness.py`
- Create: `tests/test_subscriber_freshness.py`

**Interfaces:**
- `FreshnessPolicy(weekly_max_age_days: int = 14, monthly_max_age_days: int = 45)`
- `FreshnessCheck`, `SubscriberFreshnessReport`, and `SubscriberFreshnessIncident` are frozen Pydantic models with JSON-safe fields.
- `SubscriberPublicationFreshnessMonitor(reader, clock, policy=FreshnessPolicy()).evaluate() -> SubscriberFreshnessReport`.

- [ ] **Step 1: Write failing tests** for fresh weekly/monthly releases, stale age boundaries, missing release, future release, dependency error redaction, stable digest, and no transport/callable field.
- [ ] **Step 2: Run the focused test file** with `python -m unittest tests.test_subscriber_freshness`; expect import failure because `subscriber_freshness` does not exist.
- [ ] **Step 3: Implement the minimum contract**: read `recent(now, 100)` once, select latest `weekly-`/`monthly-` issue dates, classify each status, catch only `GoogleAPICallError`, `OSError`, `RuntimeError`, and `ValueError` as `dependency_error`, and hash only redacted report fields.
- [ ] **Step 4: Run the focused tests** again and confirm all contract cases pass.
- [ ] **Step 5: Refactor only after green** to keep model serialization deterministic and public types small.

### Task 2: Private Core operator route and runtime wiring

**Files:**
- Modify: `market_briefing/subscriber_core_app.py`
- Modify: `market_briefing/subscriber_core_routes.py`
- Modify: `market_briefing/subscriber_runtime.py`
- Modify: `tests/test_subscriber_core.py`
- Modify: `tests/test_subscriber_runtime.py`

**Interfaces:**
- Add `freshness_monitor: Callable[[], SubscriberFreshnessReport] | None = None` to `SubscriberCoreServices` after its defaulted readiness field.
- Add dashboard-admin-only `GET /core/ops/publication-freshness`; return `report.model_dump(mode="json")`, or generic 503 `freshness_unavailable` when no monitor is wired.
- Runtime constructs `SubscriberPublicationFreshnessMonitor(publication, lambda: _now_kst().date())` and passes `monitor.evaluate` to Core services.

- [ ] **Step 1: Write failing route/wiring tests**: admin caller receives the redacted report; subscriber-web caller gets 403; no monitor returns generic 503; report never contains a release ID or summary.
- [ ] **Step 2: Run the focused route tests** and observe failure because the service field/route/wiring are absent.
- [ ] **Step 3: Implement the field, route, and production-shaped runtime wiring** without adding the path to Web/public allowlists.
- [ ] **Step 4: Run `python -m unittest tests.test_subscriber_freshness tests.test_subscriber_core tests.test_subscriber_runtime` and confirm PASS.
- [ ] **Step 5: Compile changed modules** with `python -m compileall -q market_briefing`.

### Task 3: Evidence artifact and operations documentation

**Files:**
- Create: `output/subscriber-web/stage8-publication-freshness-20260803.json`
- Modify: `.superpowers/sdd/subscriber-web-publishing/stage7-operations-readiness.md`
- Modify: `.superpowers/sdd/subscriber-web-publishing/progress.md`
- Modify: `docs/PHASE23_SUBSCRIBER_WEB_PUBLISHING.md`

**Interfaces:**
- Evidence records policy, safe status schema, local test command/count, route boundary, and zero external-send counters.
- Documentation marks the freshness contract PASS and leaves Scheduler/Pub/Sub/alert-policy/channel delivery as the next stage.

- [ ] **Step 1: Generate the redacted evidence JSON** from deterministic fake releases and the focused test result; do not include raw release metadata.
- [ ] **Step 2: Validate evidence** with `python -m json.tool` and a redaction scan for `public_version_id`, `summary`, `title`, `checksum`, `token`, and `secret`.
- [ ] **Step 3: Update Stage 7/Phase 23 docs** with exact policy, route, non-send boundary, and next-stage acceptance.
- [ ] **Step 4: Review the plan/doc diff** for stale counts or contradictions.

### Task 4: Full verification and Goal PASS gate

**Files:**
- Verify: all changed Python/tests/docs/evidence files.

- [ ] **Step 1: Run the full suite** with `python -m unittest discover -s tests -p "test_*.py" -q`.
- [ ] **Step 2: Run `python -m compileall -q market_briefing` and validate every Stage 8 JSON artifact.
- [ ] **Step 3: Perform read-only route smoke locally**: admin report is 200, Web caller is 403, no-monitor route is 503, and public Web has no freshness route.
- [ ] **Step 4: Confirm zero external sends and no cloud resource mutations beyond the already-approved immutable Cloud Run deployment path.**
- [ ] **Step 5: Mark Goal PASS only when all four tasks and evidence checks are complete; otherwise record the exact block and continue the fix loop.**
