# Subscriber Scheduler/Pub/Sub Readiness Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Produce a redacted, read-only approval pack for the next Subscriber freshness scheduler and private alert integration without changing GCP or sending any message.

**Architecture:** Reuse the Stage 9A Core route and runner contract, inventory the existing 9 Scheduler jobs and Admin Alert Pub/Sub path, and document a future one-job OIDC call with a dedicated scheduler caller kind and GCS idempotency prefix. Existing Telegram-coupled resources remain unchanged.

**Tech Stack:** gcloud read-only inventory, JSON evidence, Markdown design/approval documents, existing Stage 9A Python contracts.

## Global Constraints

- Read-only GCP commands only; no create/update/delete/enable/disable/publish/send operation.
- No Telegram, email, payment, or social API calls.
- Never persist tokens, secret values, raw Pub/Sub bodies, or full IAM payloads.
- Existing Admin Alert topic/subscription cannot be reused for a new freshness payload in this Goal.
- Pilot expiry is `2026-08-10 18:00 KST`, owner and rollback owner are 슈리, pilot subject is 슈리 only.

---

### Task 1: Freeze the readiness design

**Files:**
- Create: `docs/superpowers/specs/2026-08-03-subscriber-scheduler-pubsub-readiness-design.md`
- Create: `docs/superpowers/plans/2026-08-03-subscriber-scheduler-pubsub-readiness.md`

- [ ] **Step 1: Record the observed-versus-proposed boundary.**

  State that the current 9 Scheduler jobs target existing Cloud Run Jobs, the current Pub/Sub pair is Telegram-coupled, and the current Core invoker policy excludes the Scheduler identity.

- [ ] **Step 2: Record the future approval matrix.**

  Name the proposed one-job OIDC call, dedicated scheduler caller kind, GCS prefix, explicit no-Pub/Sub/no-send boundary, rollback steps, pilot owner, and expiry.

### Task 2: Capture redacted read-only GCP evidence

**Files:**
- Create: `output/subscriber-web/stage9b-readiness-20260803.json`

- [ ] **Step 1: Run read-only project and identity probes.**

  Capture project/region, active account presence without persisting the email, Scheduler job count/state/target class, Pub/Sub topic/subscription count and target class, Core invoker member classes, service-account role names, and Monitoring policy count/enabled state.

- [ ] **Step 2: Redact evidence at the boundary.**

  Store counts, booleans, role names, resource classes, and safe logical names only. Exclude raw OAuth tokens, secret values, IAM etags, full URLs, policy IDs, Pub/Sub bodies, and subscriber data.

- [ ] **Step 3: Record tool limitations honestly.**

  Mark the unavailable gcloud beta notification-channel command as `validation_gap`; do not infer channel absence.

### Task 3: Verify read-only and no-send guarantees

**Files:**
- Modify: `tests/test_subscriber_freshness_scheduled.py` only if a missing local contract is discovered.

- [ ] **Step 1: Validate evidence JSON and design consistency.**

  Run `python -m json.tool output/subscriber-web/stage9b-readiness-20260803.json` and assert the artifact says `mutation_count=0`, `telegram_api_calls=0`, and `pubsub_publish_count=0`.

- [ ] **Step 2: Re-run Stage 9A route and idempotency tests.**

  Run the 37-test focused Stage 9A/Core set. Expected: PASS, confirming this readiness work did not alter the runner boundary.

- [ ] **Step 3: Run an independent read-only resource snapshot.**

  Re-run Scheduler, Pub/Sub, Core IAM, and Monitoring list/get commands without mutation verbs. Record exit codes and compare counts to the evidence artifact.

### Task 4: Synchronize project documentation and close the Goal

**Files:**
- Modify: `.superpowers/sdd/subscriber-web-publishing/progress.md`
- Modify: `.superpowers/sdd/subscriber-web-publishing/stage7-operations-readiness.md`
- Modify: `docs/PHASE23_SUBSCRIBER_WEB_PUBLISHING.md`

- [ ] **Step 1: Add the Stage 9B-readiness PASS row and evidence link.**

  State that the approval pack is complete, while Scheduler/IAM/GCS/Pub/Sub production mutations remain pending explicit approval.

- [ ] **Step 2: Mark validation gaps and next Goal.**

  Preserve the missing beta notification-channel probe as a gap and identify the next Goal as local Core scheduler identity/durable wiring before any cloud mutation.

- [ ] **Step 3: Close only after evidence is fresh.**

  Mark the Goal PASS when all read-only probes, evidence validation, Stage 9A regression tests, and documentation synchronization are complete. If a mutation or secret leak is detected, mark BLOCK and repair the artifact before retrying.
