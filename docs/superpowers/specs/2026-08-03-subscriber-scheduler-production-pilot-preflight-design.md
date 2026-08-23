# Subscriber Scheduler Production Pilot Preflight Design

## Goal

Re-check the production-shaped Subscriber freshness pilot boundary using only
redacted read-only GCP/run.app observations, then present a final approval
matrix. This stage does not execute the pilot.

## Observed preflight state

- `marketsignalnote-v2` / `asia-northeast3` and an active gcloud account are
  configured.
- Nine Scheduler jobs are enabled and zero target the Subscriber Core freshness
  route.
- Subscriber Core exists with a ready revision and a run.app URL; the URL is
  checked for presence only and is not recorded.
- Core has two service-account invoker bindings and no Scheduler invoker.
- One existing Admin Alert Telegram topic/subscription pair exists; no dedicated
  Subscriber freshness topic exists and no publish occurred.
- Five Monitoring policies are enabled. Notification-channel listing remains a
  validation gap because the local beta component is unavailable; absence is
  not inferred.
- Two storage buckets are visible by count only. No GCS production write was
  attempted; the Stage 9D dedicated-prefix guard remains the source of truth.

## Final pilot proposal

The proposal is one weekday Scheduler HTTP job at `08:05 Asia/Seoul`, with a
180-second deadline, at most three retries, OIDC to the current Core audience,
and the dedicated `subscriber_scheduler` identity. It posts the existing typed
`both` schedule request to the private freshness route and uses the dedicated
`subscriber_freshness_idempotency` namespace. External delivery remains
disabled.

Pilot subject and rollback owner are `슈리`; expiry is `2026-08-10 18:00 KST`.
Webpage and PDF remain allowed presentation channels. Telegram stays disabled
until a separate send approval.

## Approval and rollback matrix

| Change | Current preflight | Approval required | Rollback |
| --- | --- | --- | --- |
| Create one Scheduler job | absent; 0 Core targets | explicit Scheduler approval | disable/delete only the new job |
| Add Core `roles/run.invoker` | absent for Scheduler | exact service-account binding approval | remove only the new binding |
| Configure GCS prefix/IAM | dedicated prefix contract PASS; no write attempted | bucket/prefix/IAM approval | remove only the new prefix binding/config |
| Pub/Sub | existing topic is Telegram-coupled; no freshness topic | separate topic/relay approval | no action in this pilot; never reuse Admin Alert |
| Telegram/email/payment/social | disabled and zero counters | separate send approval | keep disabled |

The final state is `READY_FOR_EXPLICIT_OPERATOR_APPROVAL`, not production
deployed. Any mismatch in project, region, Core revision/audience, service
account, expiry, or rollback owner blocks execution.

## PASS criteria

- All available read-only probes succeed and are summarized without raw
  identities, tokens, URLs, IAM payloads, or Pub/Sub bodies.
- The known notification-channel tool gap is explicit.
- The proposal has exact resource scope, expiry, owner, rollback, and channel
  boundaries.
- Dry-run evidence shows zero cloud mutation, publish, or external sends.
