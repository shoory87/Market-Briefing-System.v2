# Subscriber Scheduler Production-Shaped Readiness Design

## Goal

Freeze the exact approval boundary for a future Subscriber freshness Scheduler
call without creating or changing any cloud resource. The stage produces a
typed local contract, redacted dry-run evidence, and tests that prove unsafe
resource, IAM, expiry, delivery, and rollback combinations are rejected.

## Scope boundary

The contract is local and side-effect free. It does not call gcloud or Google
APIs and it does not create, update, pause, resume, publish to, or delete Cloud
Scheduler, IAM, GCS production, Pub/Sub, Cloud Run, DNS, Load Balancer, SSL, or
Cloud Armor resources. Telegram, email, payment, and social delivery remain
disabled.

## Proposed readiness contract

`SchedulerReadinessPlan` is a frozen, extra-forbidden Pydantic model containing:

- `project_id=marketsignalnote-v2` and `region=asia-northeast3`;
- proposed job `scheduler-subscriber-freshness`, weekday `08:05`, timezone
  `Asia/Seoul`, 180-second deadline, and a bounded retry limit;
- exact target route `/core/ops/publication-freshness/scheduled`, schedule key
  `both`, OIDC audience reference, and a logical scheduler identity reference;
- dedicated `subscriber_freshness_idempotency` GCS prefix, never the existing
  `telegram_idempotency/admin_alert` namespace;
- explicit `reuse_admin_alert_topic=false`, `pubsub_publish_enabled=false`,
  `external_delivery=disabled`, and `api_call_performed=false`;
- pilot subject/owner `슈리`, rollback owner `슈리`, expiry
  `2026-08-10 18:00 KST`, and the allowed presentation channels.

`evaluate(now)` returns a typed PASS/BLOCK result. It blocks expired pilots,
wrong project/region, non-private route, unbounded retry/deadline values,
Telegram-coupled GCS prefixes, Admin Alert topic reuse, Pub/Sub publication,
enabled external delivery, missing rollback ownership, and missing expiry.
It never includes raw tokens, full IAM payloads, email addresses, URLs, or
exception text.

## Evidence and next gate

`build_readiness_artifact(...)` serializes only the redacted plan, observed
read-only inventory counts/booleans, validation status, zero side-effect
counters, and a next approval gate. It does not execute a probe. The artifact
records that production Scheduler creation, `roles/run.invoker`, GCS prefix/IAM
configuration, any Pub/Sub publication, and any outbound send require a fresh
explicit approval.

## PASS criteria

- Valid approved plan evaluates to PASS and produces JSON-safe redacted evidence.
- Every listed unsafe boundary evaluates to BLOCK with stable categories.
- Route/request/OIDC and optional durable-runner contracts remain covered by the
  existing 9B/9C tests; Stage 9D adds only readiness-specific tests.
- Focused/full tests, compile, JSON validation, and no-side-effect scans pass.
- No cloud command, network mutation, Pub/Sub publish, or outbound send runs.
