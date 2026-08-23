# Subscriber Freshness Scheduled Run Design

## Scope

Stage 9A adds a channel-neutral, operator-only scheduled invocation contract for the Stage 8 publication-freshness monitor. It evaluates freshness once, records a redacted result behind an idempotency key, and returns the same safe evidence on duplicate scheduler delivery.

This stage does not create or modify Cloud Scheduler, Pub/Sub, IAM, Secret Manager, DNS, Load Balancer, SSL, or Cloud Armor resources. It never calls Telegram, email, payment, or social-delivery providers. Cloud Scheduler/Pub/Sub wiring is a separate Stage 9B Goal after this stage passes.

## Recommended approach

Use a small `SubscriberFreshnessScheduledRunner` around the existing `SubscriberPublicationFreshnessMonitor` and `DurableIdempotencyStore` contracts:

1. Parse a Pydantic `SubscriberFreshnessScheduleRequest` at the HTTP boundary. The request contains a bounded schedule key (`weekly`, `monthly`, or `both`) and a scheduler-supplied idempotency key.
2. Hash the key with a fixed namespace before persistence or response. Raw scheduler keys never appear in evidence.
3. Atomically claim the execution through the existing idempotency store. A first delivery evaluates freshness; a duplicate returns the previously persisted safe result without re-reading publications or sending anything.
4. Persist only a typed, redacted run record: schema version, schedule key, execution-key digest, status, evaluated date, aggregate freshness status, report digest, and `external_delivery: "disabled"`.
5. Expose the runner through an optional private Core route. Dashboard-admin identity is required; subscriber-web identity is rejected. If production wiring has no configured runner, the route returns the existing generic 503 shape.

## Safety and idempotency

- A `pending` claim blocks retries after a process interruption, preventing duplicate side effects if Stage 9B later adds an external delivery adapter.
- A terminal `completed` claim is also blocking, so repeated Cloud Scheduler deliveries return `duplicate` and never re-evaluate or dispatch.
- The runner has no channel adapter. `api_call_performed` is always `false` and `external_delivery` is always `disabled`.
- Evidence contains no token, URL with credentials, subscriber identifier, raw scheduler key, or publication body.

## PASS criteria

- Valid request evaluates the monitor exactly once, returns `completed`, and persists only the redacted record.
- Replaying the same request returns `duplicate`, the same execution-key digest, and makes zero additional monitor calls.
- Invalid schedule key and malformed idempotency key are rejected without touching the monitor or store.
- Core route is dashboard-admin-only, generic on unavailable runner, and does not expose raw input.
- Targeted tests, full suite, compile, JSON/evidence validation, and changed-file no-excuse audit pass.
- No Cloud resource mutation and zero Telegram API calls are observed.

## Follow-on boundary

Stage 9B may add a Cloud Scheduler/Pub/Sub trigger and a durable GCS idempotency store only after a separate approval that names the resource, service account, IAM bindings, rollback owner, and expiry. It must reuse this runner and keep external delivery disabled until a distinct send approval is recorded.
