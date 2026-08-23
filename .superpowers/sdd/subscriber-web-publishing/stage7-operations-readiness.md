# Stage 7 Subscriber Web operations readiness

Status: `PASS_CORE_OPERATIONS_WITH_READINESS_AND_FRESHNESS_CONTRACT` (2026-08-03 KST)

## PASS boundaries

- One-time invite, bounded session expiry, KST cookie serialization, session
  revocation, subscriber-scoped library/activity, CSRF, and rate limits pass in
  the focused Core/Web contracts.
- HTML/PDF checksum-bound delivery and fail-closed local failure paths pass.
- The approved run.app-only public Web/Core-private pilot passes real Chromium
  at 375/768/1280px with zero page errors.
- Dependency-aware `/readyz` is implemented and deployed. Core checks Firestore,
  publication storage, and both HMAC key rings; Web checks Core through its
  private IAM-authenticated client. The run.app response is 200 with an empty
  bounded failure list; root and weekly briefing remain 200.
- Telegram, email, payment, and social sends remain zero.
- Stage 8 adds the redacted weekly/monthly freshness contract and the private
  dashboard-admin Core route. Its evidence is recorded in
  `output/subscriber-web/stage8-publication-freshness-20260803.json`.
- Stage 9A adds a bounded private scheduled-freshness POST contract with
  namespaced idempotency and redacted completion evidence. First delivery
  evaluates once; duplicate delivery returns `duplicate` without re-evaluation.
  Its evidence is recorded in
  `output/subscriber-web/stage9a-scheduled-freshness-20260803.json`.
- Stage 9B-readiness is PASS for the redacted inventory and approval matrix.
  Nine legacy Scheduler jobs and the existing Admin Alert Pub/Sub pair are
  present, but no Scheduler job targets Core and no Scheduler invoker binding
  exists. The current Admin Alert topic remains Telegram-coupled and is not
  reused. Evidence is recorded in
  `output/subscriber-web/stage9b-readiness-20260803.json`.
- Stage 9B-local is PASS for separate `subscriber_scheduler` identity
  classification, scheduled-route authorization, lifecycle mutation denial,
  and optional GCS idempotency wiring. Missing optional settings keep the
  runner disabled. Evidence is recorded in
  `output/subscriber-web/stage9b-local-caller-wiring-20260803.json`.
- Stage 9B-rehearsal is PASS for the standard Cloud Scheduler OIDC header
  shape. Core now gives a valid Bearer token precedence over `X-Core-Caller`,
  rejects malformed Authorization without fallback, and preserves the local
  idempotent `completed -> duplicate` behavior. Evidence is recorded in
  `output/subscriber-web/stage9b-scheduler-request-rehearsal-20260803.json`.
- Stage 9C is PASS for the local retry/failure matrix. Store claim/update
  failures, malformed duplicate records, pending replay, monitor timeout or
  provider errors, expired Scheduler identity, and secret-free failed results
  are covered. Pending claims prevent repeated evaluation, and all delivery
  remains disabled. Evidence is recorded in
  `output/subscriber-web/stage9c-retry-failure-matrix-20260803.json`.
- Stage 9D is PASS for the local production-shaped readiness contract. It
  validates the proposed Scheduler resource/request/IAM/GCS/rollback/expiry
  boundaries and produces redacted dry-run evidence from the Stage 9B snapshot;
  all Pub/Sub and external delivery controls remain disabled. Evidence is
  recorded in
  `output/subscriber-web/stage9d-production-shaped-readiness-20260803.json`.
- Stage 9E is PASS for the fresh read-only production pilot preflight. It
  reconfirms the current Scheduler/Core/IAM/Pub/Sub/Monitoring state, preserves
  the beta notification-channel gap, and records the final proposal as
  `READY_FOR_EXPLICIT_OPERATOR_APPROVAL`; no production change is implied.
  Evidence is recorded in
  `output/subscriber-web/stage9e-production-pilot-preflight-20260803.json`.

Evidence is recorded in
`output/subscriber-web/stage7-operations-readiness-20260803.json`.

## Open operational gaps

1. Cloud Scheduler/Pub/Sub invocation, durable GCS idempotency, and bounded
   retention for the freshness evidence are not yet wired.
2. Incident telemetry is structured and redacted, but a dedicated private
   operator alert channel remains a separate approval-gated stage.

## Next gate

The next Goal is the separately approved production Scheduler/Pub/Sub pilot
execution gate. The exact future changes are one Scheduler job, the Core
`roles/run.invoker` binding, dedicated GCS prefix/IAM configuration, and any
later Pub/Sub or outbound send. The current freshness routes remain private and
must never trigger Telegram or another external send by themselves.
