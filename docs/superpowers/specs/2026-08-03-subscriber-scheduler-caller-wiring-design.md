# Subscriber Scheduler Caller Wiring Design

## Goal

Add a dedicated `subscriber_scheduler` identity path for the Stage 9A freshness route and wire the runner to a durable GCS idempotency store only when the runtime explicitly supplies both a Scheduler service account and a freshness idempotency bucket.

## Boundaries

- `dashboard_admin` and `subscriber_web` behavior remains unchanged.
- Scheduler identity is never treated as a dashboard administrator and cannot invoke subscriber lifecycle mutations.
- Missing scheduler identity or missing freshness bucket disables the scheduled runner and returns the existing generic 503 response.
- The production Cloud Run image is not built or deployed in this Goal. No IAM binding, Scheduler job, GCS write, Pub/Sub publish, or outbound send is performed.

## Components

1. `VerifiedCaller.kind` gains `subscriber_scheduler`.
2. `GoogleServiceIdentityVerifier` receives a separate scheduler allowlist and classifies only matching service-account email claims as `subscriber_scheduler`.
3. `SubscriberCoreServices` receives `scheduler_service_accounts`; the scheduled freshness route accepts `dashboard_admin` or `subscriber_scheduler`, while all mutation routes still require `dashboard_admin`.
4. `SubscriberRuntimeConfig` reads optional `SUBSCRIBER_SCHEDULER_SERVICE_ACCOUNT`, `SUBSCRIBER_FRESHNESS_IDEMPOTENCY_BUCKET`, and `SUBSCRIBER_FRESHNESS_IDEMPOTENCY_PREFIX`. Runtime wiring creates `GcsIdempotencyStore` and `SubscriberFreshnessScheduledRunner` only when the account and bucket are both non-empty.

## Data flow

```text
OIDC Scheduler token -> GoogleServiceIdentityVerifier
  -> VerifiedCaller(subscriber_scheduler)
  -> POST /core/ops/publication-freshness/scheduled
  -> SubscriberFreshnessScheduledRunner
  -> GcsIdempotencyStore (future configured runtime only)
```

The existing Admin Alert Pub/Sub topic remains Telegram-coupled and is not used by this path.

## PASS criteria

- Scheduler identity can call only the scheduled freshness route when explicitly allowlisted.
- Scheduler identity receives 403 on subscriber lifecycle mutation routes.
- Admin and Web route behavior remains green.
- Runtime config accepts optional scheduler fields without requiring them for existing deployments.
- Runner wiring is absent when either required production setting is missing.
- Targeted and full tests pass; no external API, GCP mutation, Pub/Sub publish, or Telegram call occurs.
