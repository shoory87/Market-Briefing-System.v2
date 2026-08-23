# Subscriber Freshness Pilot Final Proposal

## Verdict

`READY_FOR_EXPLICIT_OPERATOR_APPROVAL`

This is a preflight result, not a production deployment. All observed cloud
commands were read-only.

## What the preflight confirmed

- Project/region: `marketsignalnote-v2` / `asia-northeast3`.
- Scheduler: 9 jobs, all enabled, 0 Subscriber Core freshness targets.
- Core: service and ready revision present; run.app URI present but not stored;
  2 service-account invoker bindings; no Scheduler invoker.
- Pub/Sub: 1 existing Admin Alert Telegram pair; no freshness topic; publish
  count 0. The existing pair must not be reused.
- Monitoring: 5 policies, all enabled. Notification-channel listing is still a
  validation gap because the local beta component is unavailable.
- Storage: 2 buckets visible by count; no production write attempted.

## Recommended pilot, after explicit approval

1. Create exactly one weekday Scheduler job at `08:05 Asia/Seoul` with a
   180-second deadline and at most three retries.
2. POST the existing `both` request to
   `/core/ops/publication-freshness/scheduled` using the current Core audience
   and the dedicated `subscriber_scheduler` identity.
3. Add `roles/run.invoker` only on `subscriber-core` for that identity.
4. Configure only `subscriber_freshness_idempotency`; never reuse
   `telegram_idempotency/admin_alert`.
5. Keep Pub/Sub publication and Telegram disabled for this pilot.

Pilot subject and rollback owner: `슈리`  
Expiry: `2026-08-10 18:00 KST`  
Allowed presentation channels: webpage, PDF; Telegram remains disabled.

## Rollback

- Disable/remove only the new Scheduler job.
- Remove only the new Core invoker binding.
- Remove only the new freshness GCS prefix/IAM configuration.
- Leave the existing Admin Alert Telegram topic/subscription untouched.

Evidence: `stage9e-production-pilot-preflight-20260803.json`.
