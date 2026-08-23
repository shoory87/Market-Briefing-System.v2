# Subscriber Freshness Pilot Refresh - 2026-08-18

## Verdict

`BLOCKED_EXPIRED_REAPPROVAL_REQUIRED`

This is a redacted read-only refresh, not a deployment or renewal of the
previous production-pilot authority.

## What remains safely separated

- The approved project and region were queried explicitly: `marketsignalnote-v2`
  and `asia-northeast3`.
- All 9 legacy Scheduler jobs are enabled; 0 targets Subscriber Core.
- Subscriber Core is present with a ready revision and run.app URI, neither of
  which is recorded. Its invoker policy has 1 role binding with 2 service-account
  members and no Scheduler-named member.
- The one existing Pub/Sub topic/subscription pair remains Admin Alert/Telegram
  infrastructure. No Subscriber freshness topic exists and no publish occurred.
- Monitoring reports 5 enabled policies. Notification-channel listing remains a
  validation gap; absence is not inferred.
- Two storage buckets are visible by count only; no production storage write was
  attempted.

## Why execution is blocked

The earlier pilot authority expired at `2026-08-10 18:00 KST`. This refresh
does not select a new expiry or recreate authority. A later pilot needs a new,
separate explicit approval that fixes its Scheduler identity, Core invoker
binding, dedicated GCS prefix, expiry, and rollback owner immediately before
execution.

Pub/Sub, Telegram, all other external delivery, legacy briefing Scheduler
reuse, and edge changes (DNS, SSL, URL-map, Cloud Armor, custom host) remain
outside that future pilot scope.

Evidence: `stage9e-production-pilot-preflight-20260818.json`.
