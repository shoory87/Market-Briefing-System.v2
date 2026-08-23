# Subscriber Scheduler Production Pilot Preflight Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Re-run redacted read-only GCP/run.app checks and produce a final approval-gated Scheduler pilot proposal without external mutation.

**Architecture:** Use gcloud read-only commands only, summarize responses in memory, reuse the Stage 9D typed readiness contract, and write a redacted JSON/Markdown proposal. No new cloud client or production writer is introduced.

**Tech Stack:** gcloud read-only CLI, PowerShell summaries, existing Stage 9B/9D contracts, JSON/Markdown evidence.

## Global Constraints

- No Cloud Scheduler, IAM, GCS production, Pub/Sub, Cloud Run, DNS/LB/SSL/Cloud Armor mutation.
- No Telegram, email, payment, or social API call.
- Do not persist active account emails, OIDC tokens, service-account emails, full URLs, IAM payloads, or Pub/Sub bodies.
- Pilot expiry is `2026-08-10 18:00 KST`; subject and rollback owner are `슈리`.

---

### Task 1: Capture redacted read-only state

**Files:**
- Create: `output/subscriber-web/stage9e-production-pilot-preflight-20260803.json`

- [x] Run project/account, Scheduler, Core service, Core IAM, Pub/Sub,
  Monitoring, and storage-bucket list/describe commands with read-only verbs.
- [x] Summarize counts, booleans, member classes, and probe statuses only.
- [x] Record the notification-channel beta component gap without inferring
  channel absence.

### Task 2: Review the pilot and rollback matrix

**Files:**
- Create: `docs/superpowers/specs/2026-08-03-subscriber-scheduler-production-pilot-preflight-design.md`
- Create: `docs/superpowers/plans/2026-08-03-subscriber-scheduler-production-pilot-preflight.md`

- [x] Reconcile observed state with the Stage 9D typed proposal.
- [x] Verify exact Scheduler, IAM, GCS, Pub/Sub isolation, expiry, owner,
  rollback, and channel boundaries.
- [x] State the final outcome as `READY_FOR_EXPLICIT_OPERATOR_APPROVAL`, not a
  production deployment.

### Task 3: Produce and verify the final proposal

**Files:**
- Create: `docs/superpowers/plans/2026-08-03-subscriber-scheduler-production-pilot-preflight.md`
- Modify: `.superpowers/sdd/subscriber-web-publishing/progress.md`
- Modify: `.superpowers/sdd/subscriber-web-publishing/stage7-operations-readiness.md`
- Modify: `docs/PHASE23_SUBSCRIBER_WEB_PUBLISHING.md`

- [x] Validate JSON, scan for secrets/template markers, and confirm all side-effect
  counters remain zero.
- [x] Run the existing scheduler/Core/freshness regression set and compileall.
- [x] Synchronize the SDD ledger and Phase 23 with the final approval gate.

### Task 4: Close the Goal

- [x] Mark Stage 9E PASS only when the read-only evidence, final proposal,
  regression checks, and documentation are fresh and consistent.
- [x] Keep production execution as the next separately approved Goal.
