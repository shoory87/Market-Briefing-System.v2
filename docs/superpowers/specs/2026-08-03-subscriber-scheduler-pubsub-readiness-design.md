# Subscriber Scheduler/Pub/Sub Readiness Design

## Scope

Stage 9B-readiness prepares the next approved change for scheduled Subscriber freshness checks. It inventories the real GCP project and records the exact future Scheduler, Core identity, GCS idempotency, and alert boundaries. It does not create, update, pause, resume, publish to, or delete any GCP resource and it does not call Telegram, email, payment, or social providers.

## Observed current state

- Project: `marketsignalnote-v2`; region: `asia-northeast3`.
- Nine existing Cloud Scheduler jobs are `ENABLED` and target the existing Cloud Run Job `:run` API. None targets the Subscriber Core freshness route.
- One Pub/Sub topic/subscription pair exists for the Admin Alert Telegram relay: `market-briefing-admin-alerts` and `market-briefing-admin-alerts-push`. Its push endpoint is the existing admin-alert relay, so reusing it for a new freshness payload would cross the Telegram boundary.
- Subscriber Core is ready on the approved immutable revision and its invoker policy currently allows only Dashboard and Subscriber Web identities. The existing scheduler identity is not allowed to invoke Core.
- Five existing Monitoring policies are enabled for the legacy Cloud Run Job metrics. The beta notification-channel listing could not run because the local gcloud beta component is unavailable; this is recorded as a validation gap, not inferred as absence.

## Recommended future architecture

1. Add one new weekday Cloud Scheduler HTTP job (proposed name `scheduler-subscriber-freshness`) that POSTs `{"schedule_key":"both","idempotency_key":"scheduler-subscriber-freshness-20260803"}` to `POST /core/ops/publication-freshness/scheduled`; each delivery uses its own deterministic scheduler key.
2. Authenticate the request with an OIDC token for the current Core audience using the existing scheduler service account, but grant `roles/run.invoker` on Subscriber Core only after explicit approval.
3. Add a dedicated scheduler identity allowlist entry in Core (`subscriber_scheduler` caller kind) rather than reclassifying the scheduler as a dashboard administrator.
4. Configure a separate GCS idempotency prefix for Subscriber freshness. Do not reuse `telegram_idempotency/admin_alert`; the runner must remain `external_delivery=disabled`.
5. Emit a redacted structured freshness event for future Monitoring policy work. Do not publish directly to the existing Admin Alert topic; that path is Telegram-coupled. A separate alert topic/relay is a later, separately approved delivery stage.

## Proposed approval boundary

| Change | Exact proposed scope | Current stage |
| --- | --- | --- |
| Cloud Scheduler | One new weekday job in `asia-northeast3`, Core POST route, OIDC, 180-second deadline, bounded retry | Not executed |
| Cloud Run IAM | Scheduler service account gets `roles/run.invoker` on `subscriber-core` only | Not executed |
| Core image/config | Add scheduler caller kind and durable runner wiring; preserve current Web/Admin allowlists | Not executed |
| GCS | Dedicated freshness idempotency prefix in the existing private artifact bucket | Not executed |
| Pub/Sub | No publish and no topic/subscription change in this readiness stage | Not executed |
| Telegram | Zero API calls; no send approval consumed | Not executed |
| Rollback | Disable the new Scheduler job, remove only the new invoker binding, and restore the previous Core image | Defined |
| Pilot | 슈리 본인 only; expiry `2026-08-10 18:00 KST`; channels remain web/PDF/Telegram but Telegram is disabled here | Defined |

## PASS criteria

- Read-only inventory captures Scheduler, Pub/Sub, Core IAM, Monitoring, and service-account state with raw payloads and secrets excluded.
- The approval matrix distinguishes existing resources from proposed mutations and names the rollback owner and expiry.
- Existing Admin Alert Telegram resources are explicitly protected from reuse.
- The beta notification-channel command failure is recorded as a validation gap rather than a false PASS.
- Read-only commands exit successfully where available, the artifact validates as JSON, and mutation/send counters remain zero.

## BLOCK criteria and recovery

- BLOCK if any command mutates resources, a proposed scope cannot be tied to a concrete resource, or a secret/raw payload appears in evidence. Recover by removing the unsafe artifact and rerunning only redacted read-only probes.
- BLOCK if Core cannot distinguish scheduler identity from dashboard admin. Recover by keeping Stage 9B-readiness design-only and adding the caller-kind change to the next implementation plan.

## Next Goal boundary

The next Goal may implement the Core scheduler caller kind and durable runner wiring locally first. A separate approval is still required before Cloud Scheduler creation, IAM binding, GCS production configuration, Pub/Sub publication, or any Telegram send.
