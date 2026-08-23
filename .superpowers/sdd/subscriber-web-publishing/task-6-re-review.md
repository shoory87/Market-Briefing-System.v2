# Task 6 scoped re-review — Subscriber Core

## Release status

**RELEASE BLOCKED.** The prior hard-coded-release, opaque-validation,
caller-context, and atomic local/Firestore consent-session fixes are present,
but the current implementation still fails the required verified-asset/MIME
gate and records successful lifecycle audits for mutations that did not occur.

## Important findings

1. **The protected-asset contract has no MIME or returned-asset identity gate,
   and the route accepts a release object for a different requested version.**
   - `VerifiedRelease` carries only the two checksum strings; the
     `SubscriberPublicationReader.read_verified_asset()` protocol returns bare
     `bytes` ([subscriber_core_app.py](../../../market_briefing/subscriber_core_app.py),
     lines 32-50). Consequently, `protected()` can recompute SHA-256 but
     cannot verify the returned asset's declared MIME type or identity before
     it responds with the route-selected MIME type. Its audit event also omits
     `asset_checksum`.
   - `release()` verifies state and age but never requires
     `item.public_version_id == version`
     ([subscriber_core_routes.py](../../../market_briefing/subscriber_core_routes.py),
     lines 107-113). A deterministic injected reader that returned a
     `PUBLISHED` `different-release` for `/core/reports/release-1` was served
     successfully (`HTTP 200`).
   - This leaves the required typed verified release/artifact/checksum/**MIME**
     and allowlisted-release gate incomplete for both HTML and PDF. Make the
     reader return a typed verified asset containing public-version identity,
     asset ID, MIME, and checksum; require all of those to match the requested
     release/asset and record the verified checksum in the access audit before
     bytes are returned. Add HTML and PDF mismatch tests.

2. **Lifecycle audits are emitted as `success` before validation/state work,
   so failed mutations produce a false create-only success record.**
   - `create_subscriber`, `create_invite`, `consume_invite`, session revokes,
     publish, and withdraw call `audit(... result="success")` before the
     subsequent operation ([subscriber_core_routes.py](../../../market_briefing/subscriber_core_routes.py),
     lines 115-148 and 193-223). For example, an invalid invite purpose is
     audited before its validation, and an invalid/replayed invite is audited
     as `invite_consumed` before the atomic state transition.
   - Direct negative check: creating `dup-1` twice returned `201`, then `400`,
     while the in-memory create-only sink contained **two** successful
     `subscriber_created` events. The second subscriber was not created.
   - This violates the required audit ordering/accurate fail-closed lifecycle
     evidence and is especially problematic for withdrawal/publish and invite
     consumption. Validate/preflight first where safe, then use a command/audit
     protocol that records an unambiguous pending/success/failure lifecycle
     outcome without allowing audit failure to mutate state; explicitly model
     the withdrawal emergency path. Add failure and replay order assertions for
     every mutation and idempotent publish retry.

## Minor findings

1. **Firestore atomic-consume behavior is implemented but not directly covered
   by the new atomic-consent test.** The Firestore method performs invite,
   consent, and session updates in one transaction
   ([subscriber_firestore.py](../../../market_briefing/subscriber_firestore.py),
   lines 191-224), but the added `atomic_consume_persists_consent...` test only
   exercises the local store. Add Firestore success, replay, and forced-commit
   rollback assertions to satisfy the stated focused coverage.

2. **Failure injection remains narrow.** The focused failure suite tests audit
   failure on HTML delivery, but not reader release exception, read exception,
   MIME/identity mismatch, checksum mismatch, withdrawn race, or PDF. These
   cases are required regression coverage once the typed asset boundary is
   completed.

## None / verified areas

- No literal release ID appears in production Core routes. Teaser uses
  `current(issue_id, now)` and library uses bounded `recent(now, 100)`;
  state and 12-month eligibility are checked.
- The app-wide `RequestValidationError` handler returns fixed
  `400 {"detail":"invalid_request"}` without rejected input. The long-token
  regression test passes, and no session token is returned in the consume JSON
  response.
- `VerifiedCaller` models kind, actor reference, audience, service account,
  and expiry. Core enforces expected audience, per-kind allowlists, expiry,
  and a non-empty admin actor before routing.
- Local and Firestore stores implement the consent/invite/session transition
  under one lock/transaction; local replay and consent persistence are covered.
- Protected read recomputes the configured SHA-256 and does not return bytes
  when the Task 5 audit append fails. Existing session status/expiry/epoch
  checks remain fail-closed.
- Reviewed tests use only injected fakes/local stores. No network, GCP,
  Firestore service, GCS, Telegram, email, payment, credential, or deployment
  path was invoked.

## Verification

```text
python -m py_compile market_briefing\\subscriber_core_app.py market_briefing\\subscriber_core_routes.py market_briefing\\subscriber_store.py market_briefing\\subscriber_local_store.py market_briefing\\subscriber_firestore.py
python -m unittest tests.test_subscriber_core tests.test_subscriber_failure_injection tests.test_subscriber_store -v

Ran 31 tests in 0.681s
OK
```

The run emitted two known FastAPI/Starlette Python 3.14 deprecation warnings
for `asyncio.iscoroutinefunction`; no test failed. A separate direct fake-only
negative check reproduced the false duplicate success audit and cross-version
release acceptance above. `NO_GIT`.
