# Subscriber Freshness Pilot Approval Pack - 2026-08-18

## Status

`AWAITING_RENEWED_OPERATOR_APPROVAL`

This pack is non-executable. It replaces neither the expired 2026-08-10 pilot
authority nor the project-side pre-execution verification.

## Verified starting boundary

- Project/region: `marketsignalnote-v2` / `asia-northeast3`.
- Legacy briefing Schedulers: 9 enabled; 0 targets Subscriber Core.
- Subscriber Core: ready revision present; no Scheduler invoker member.
- Existing Admin Alert Pub/Sub pair: present and excluded from this pilot.
- Subscriber freshness topic: absent.
- Storage: no pilot prefix has been written.

Evidence: `stage9e-production-pilot-preflight-20260818.json`.

## Exact mutation scope requiring renewed approval

| Resource | One permitted change | Fixed boundary |
| --- | --- | --- |
| Cloud Scheduler | Create `scheduler-subscriber-freshness` | Weekdays `08:05 Asia/Seoul`; `180` second deadline; max `3` retries; private Core freshness route only |
| Subscriber Core IAM | Add one `roles/run.invoker` member | Dedicated Scheduler identity on `subscriber-core` only; no project-wide role |
| GCS | Configure one idempotency namespace | `subscriber_freshness_idempotency` only; no Telegram or Admin Alert namespace reuse |

The request remains the existing typed `both` schedule request to
`/core/ops/publication-freshness/scheduled`. It must use the Core audience
verified immediately before execution. Raw URLs, OIDC tokens, and identity
values are not recorded in this pack.

## Explicit exclusions

- No legacy briefing Scheduler change or reuse.
- No Pub/Sub topic, subscription, publish, or Admin Alert change.
- No Telegram, email, payment, social, or other external delivery.
- No DNS, SSL, URL-map, Cloud Armor, custom-domain, Secret, or image change.
- No second Scheduler, IAM binding, or storage namespace.

## Required renewed approval record

The operator must supply and approve all fields below together. Until then,
this pack remains blocked.

| Field | Current state |
| --- | --- |
| Pilot subject | `슈리` proposed; reconfirm before execution |
| Rollback owner | `슈리` proposed; reconfirm before execution |
| Execution date/window | not set |
| Fixed expiry in KST | not set |
| Scheduler creation | awaiting explicit approval |
| Core invoker binding | awaiting explicit approval |
| GCS prefix/IAM configuration | awaiting explicit approval |
| Pub/Sub and every external channel | explicitly excluded |

## Pre-execution and rollback contract

Before the first mutation, repeat the redacted inventory and confirm the
approved Core revision, OIDC audience, exact dedicated identity, absent pilot
Scheduler, absent dedicated prefix, fixed expiry, and rollback owner. Any
mismatch blocks execution.

At expiry or on failure, in this order:

1. disable or remove only `scheduler-subscriber-freshness`;
2. remove only its new `subscriber-core` invoker binding; and
3. remove only its dedicated freshness GCS prefix/IAM configuration.

The existing Admin Alert Telegram topic and subscription remain untouched.
