# Subscriber Scheduler Request Rehearsal Design

## Goal

Make the private freshness route match the request shape Cloud Scheduler will use: an OIDC `Authorization: Bearer scheduler-oidc-token` header plus the typed JSON schedule request, while preserving the existing internal `X-Core-Caller` compatibility path.

## Boundary and precedence

- The route accepts either `Authorization` or `X-Core-Caller` for local and existing service-client compatibility.
- When `Authorization` is present, it must use the case-insensitive `Bearer` scheme and its token takes precedence over `X-Core-Caller`. This prevents a valid legacy header from bypassing an invalid or conflicting OIDC header.
- Empty, malformed, or multi-part bearer values fail closed with `401 unauthorized`; raw header values are never reflected.
- Only the scheduled freshness route accepts `subscriber_scheduler`; lifecycle mutation routes remain dashboard-admin-only.

## Data flow

```text
Cloud Scheduler OIDC Authorization header
  -> extract bearer token at Core boundary
  -> GoogleServiceIdentityVerifier
  -> VerifiedCaller(subscriber_scheduler)
  -> typed schedule request
  -> idempotent freshness runner
```

The rehearsal uses an in-memory/file idempotency adapter and a fake verifier. It does not contact Google certificates, Cloud Scheduler, GCS production, Pub/Sub, Telegram, or any external provider.

## PASS criteria

- A scheduler bearer request returns `completed`, and replay returns `duplicate` without a second monitor evaluation.
- The same request using `X-Core-Caller` remains compatible.
- Authorization takes precedence when both headers are present.
- Non-Bearer or empty Authorization is rejected without falling back to `X-Core-Caller`.
- Scheduler lifecycle mutation remains `403`; dashboard/web behavior remains green.
- Targeted/full tests, compile, JSON evidence validation, and no-side-effect scans pass.
