# Subscriber Scheduler Production-Shaped Readiness Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a local typed readiness contract and redacted dry-run artifact for the future Subscriber freshness Scheduler/Pub/Sub gate.

**Architecture:** A small pure module validates a frozen `SchedulerReadinessPlan`, returns typed PASS/BLOCK categories, and builds a redacted JSON artifact from supplied read-only observations. It performs no network or resource operation. Existing scheduler route, OIDC, and GCS runner contracts remain the source of truth and are regression-tested unchanged.

**Tech Stack:** Python 3.14, Pydantic v2, unittest, existing Subscriber Core scheduler contracts.

## Global Constraints

- No Cloud Scheduler, IAM, GCS production, Pub/Sub, Cloud Run, DNS/LB/SSL/Cloud Armor mutation.
- No Telegram, email, payment, or social API call.
- Never persist or echo OIDC tokens, secret values, raw IAM payloads, full URLs, or subscriber data.
- Keep `external_delivery=disabled` and `api_call_performed=false` in every dry-run artifact.
- TDD: RED, minimal GREEN, then focused/full verification.

---

### Task 1: Add failing readiness-contract tests

**Files:**
- Create: `tests/test_subscriber_scheduler_readiness.py`

**Interfaces:**
- Tests will import `SchedulerReadinessPlan`, `SchedulerReadinessValidation`, `SchedulerReadinessArtifact`, and `build_readiness_artifact` from `market_briefing.subscriber_scheduler_readiness`.

- [x] **Step 1: Write the approved-plan PASS test.**

  Construct the exact recommended plan from the design and assert
  `plan.evaluate(now).status == "PASS"`, no failure categories, and artifact
  output contains only the redacted logical identity reference.

- [x] **Step 2: Write boundary BLOCK tests.**

  Parameterize wrong project/region, non-private route, deadline outside
  `1..180`, retry limit outside `0..5`, Telegram GCS prefix, Admin Alert topic
  reuse, Pub/Sub enabled, external delivery enabled, missing rollback owner,
  and expired pilot; assert stable category names and no raw values in output.

- [x] **Step 3: Write artifact redaction/no-side-effect tests.**

  Supply observed counts and an intentionally sensitive token-like value in the
  input observation mapping; assert the artifact excludes the value, records
  zero mutation/publish/send counters, and includes the next approval gate.

- [x] **Step 4: Run tests to capture RED.**

  Run `python -m unittest tests.test_subscriber_scheduler_readiness` and expect
  import/attribute failures before the module exists.

### Task 2: Implement the pure readiness contract

**Files:**
- Create: `market_briefing/subscriber_scheduler_readiness.py`
- Test: `tests/test_subscriber_scheduler_readiness.py`

**Interfaces:**
- `SchedulerReadinessPlan.evaluate(now: datetime) -> SchedulerReadinessValidation`.
- `build_readiness_artifact(plan, validation, observed_counts) -> SchedulerReadinessArtifact`.

- [x] **Step 1: Add frozen typed models and bounded constants.**

  Use `ConfigDict(extra="forbid", frozen=True)`; restrict status/categories to
  Literals; enforce the exact project, region, route, schedule key, timezone,
  prefix, and no-send booleans at the evaluation boundary.

- [x] **Step 2: Implement deterministic PASS/BLOCK evaluation.**

  Collect all violated categories in stable order, compare expiry as timezone-
  aware instants, and never include the offending raw value in the result.

- [x] **Step 3: Implement redacted artifact construction.**

  Copy only approved fields and bounded numeric/boolean observations; explicitly
  set all mutation/publish/send counters to zero and include the next approval
  gate text.

- [x] **Step 4: Run the readiness tests to verify GREEN.**

  Run `python -m unittest tests.test_subscriber_scheduler_readiness` and expect
  all tests PASS.

### Task 3: Produce dry-run evidence and regression validation

**Files:**
- Create: `output/subscriber-web/stage9d-production-shaped-readiness-20260803.json`
- Modify: `tests/test_subscriber_core.py` only if a contract regression is found.

- [x] **Step 1: Build the evidence artifact from the approved plan.**

  Use the pure builder with the Stage 9B observed counts, validate JSON, and
  confirm the artifact contains no token, email, full URL, or raw IAM payload.

- [x] **Step 2: Run focused scheduler/Core/runtime tests.**

  Run `python -m unittest tests.test_subscriber_scheduler_readiness tests.test_subscriber_core tests.test_subscriber_freshness_scheduled tests.test_subscriber_runtime tests.test_subscriber_runtime_adapters`.

- [x] **Step 3: Run compile, full discovery, and side-effect scans.**

  Run `python -m compileall -q market_briefing tests` and
  `python -m unittest discover -s tests -p "test_*.py"`; scan changed files for
  mutation/send commands and record unavailable basedpyright/Ruff/uv honestly.

- [x] **Step 4: Perform manual local rehearsal.**

  Call the builder and existing TestClient route locally; observe PASS/BLOCK,
  401 malformed/expired OIDC, completed/duplicate replay, and zero external
  counters without contacting GCP.

### Task 4: Synchronize docs and close the Goal

**Files:**
- Modify: `.superpowers/sdd/subscriber-web-publishing/progress.md`
- Modify: `.superpowers/sdd/subscriber-web-publishing/stage7-operations-readiness.md`
- Modify: `docs/PHASE23_SUBSCRIBER_WEB_PUBLISHING.md`

- [x] **Step 1: Add Stage 9D evidence and PASS boundary.**

  Link the design, plan, and artifact; state that readiness is local/read-only
  and that the production approval gate remains open.

- [x] **Step 2: Record the next approval gate.**

  Name the exact future changes requiring explicit approval: one Scheduler job,
  Core invoker binding, dedicated GCS prefix/IAM, and any later Pub/Sub/send.

- [x] **Step 3: Close the Goal only after fresh evidence.**

  Mark PASS after focused/full validation, manual rehearsal, redaction checks,
  and no-side-effect scans all pass. If any unsafe operation or secret appears,
  repair the artifact and repeat validation before closing.
