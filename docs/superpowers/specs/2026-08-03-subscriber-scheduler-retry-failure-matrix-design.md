# Subscriber Scheduler Retry/Failure Matrix Design

## Goal

Exercise the local scheduled freshness runner and private route across duplicate,
malformed-record, idempotency-store, monitor-error, and malformed OIDC inputs.
The matrix must fail closed, keep responses secret-free, avoid repeated monitor
evaluation, and keep all external delivery disabled.

## Failure contract

- A claim failure returns `failed` with `idempotency_store_error`; the monitor is
  not called.
- An update failure returns `failed` with `idempotency_store_error`; the claimed
  record remains pending so a retry cannot silently re-evaluate it.
- A duplicate record is returned as `duplicate` without monitor evaluation.
- A missing or malformed duplicate record returns a generic `failed` result and
  never reflects stored values.
- A monitor `OSError`/`RuntimeError`/`ValueError` (including timeout) returns
  `failed` with `freshness_monitor_error`; the pending claim remains the retry
  barrier and no external delivery is attempted.
- Non-Bearer, empty, or conflicting malformed Authorization input remains `401`
  at the Core boundary and cannot fall back to `X-Core-Caller`.

## Scope boundary

This is a local test and code-contract stage only. It does not create or modify
Cloud Scheduler, IAM, GCS production, Pub/Sub, Cloud Run, DNS/LB/SSL/Cloud
Armor, Telegram, email, payment, or social resources.

## PASS criteria

- Focused runner/Core/runtime tests pass, including every matrix branch.
- A full test discovery pass and compile check pass.
- Manual `TestClient` rehearsal observes safe status/error shapes and zero
  monitor re-evaluation after duplicate/failure replay.
- Evidence JSON and synchronized SDD/Phase 23 docs contain no credentials or
  production mutation claim.
