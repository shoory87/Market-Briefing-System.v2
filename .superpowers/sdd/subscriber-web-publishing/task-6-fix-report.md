# Task 6 release-blocker remediation

## Remediated boundaries

### Re-review addendum

- `VerifiedAsset` now binds returned bytes to the requested public version, asset id, exact MIME type, declared checksum, and the release checksum. The Core recomputes SHA-256 before audit; mismatches and reader failures return no HTML/PDF bytes.
- Protected access audit now includes the verified asset checksum.
- Lifecycle audit success is appended only after its state/coordinator operation succeeds. Rejected duplicate, validation, replay, revoke, publish, and withdrawal attempts use a redacted `failure` event and never claim successful mutation.
- Added deterministic Firestore fake coverage for atomic consume/session success, replay rejection, and forced commit rollback.

### Final re-review addendum

- `release()` now verifies that the reader's release object carries exactly the requested `public_version_id`; HTML and PDF cross-version objects are rejected before any artifact read or audit.
- Added `LifecycleCommandResult`. If a mutation commits but the create-only success audit cannot be appended, the Core returns deterministic `202 AUDIT_PENDING` with command and stable command/idempotency references instead of ambiguous `503` success/failure. Invite consumption preserves its secure cookie on this response.
- Withdrawal attempts the explicitly permitted `withdrawal`/`AUDIT_PENDING` emergency audit record after a failed success audit. The already-committed withdrawal stays blocked by the release state; protected bytes are never authorized by a pending audit event.

### Outcome-store addendum

- Added injected `LifecycleOutcomeStore` and deterministic `InMemoryLifecycleOutcomeStore`. A committed command whose success audit fails is first recorded under `(action, command_id, idempotency_key)` and only then returns `202 AUDIT_PENDING`.
- Every lifecycle route checks this outcome store before performing its mutation, so retry returns the same stored pending outcome and cannot duplicate the previously committed command.
- Outcome-store read/write failures are fail-closed. The pending-response test proves the subscriber record exists after the first 202 and the repeat receives byte-for-byte equivalent pending command metadata rather than a duplicate create.

### Invite idempotency addendum

- `InviteCreate` now requires a bounded, safe request-known `idempotency_key`. The exact tuple `(invite_created, subscriber_id, idempotency_key)` is used for both pending lookup and recording; no raw invite token appears in an outcome identity.
- Failure injection confirms that an invite committed before audit failure creates one stored invite, records a 202 pending outcome, and returns the identical pending response on retry without issuing a second invite.

- Replaced the hard-coded release lookup with typed `VerifiedRelease` / `SubscriberPublicationReader` contracts: `current(issue, now)`, bounded `recent(now, limit)`, `get(version, now)`, and `read_verified_asset(release, asset)`.
- Protected HTML/PDF routes obtain bytes through that reader and recompute SHA-256 against the typed release asset checksum before Task 5 audit can authorize delivery. Non-published, stale, read, and checksum failures are fail-closed.
- Added a Core-wide `RequestValidationError` handler that returns fixed `400 {"detail":"invalid_request"}` without FastAPI's rejected `input` detail.
- Added `VerifiedCaller` with caller kind, actor reference, audience, service account, and expiry. Every request is checked against the injected expected audience and per-kind service-account allowlist before the route operates.
- Added redacted, create-only audit gates before subscriber/invite creation, invite consume, session revoke/revoke-all, and publish/withdraw. Audit failures stop the state/lifecycle operation.
- Added backward-compatible `consume_invite_and_create_session` on the state protocol and both local/Firestore stores. It performs HMAC/invite/account/epoch verification, consent update, invite consumption, and 30-day session creation inside one lock/transaction; no raw secret is persisted.
- Removed the private session token from the consume JSON response. The only handoff is the Secure/HttpOnly/SameSite=Strict host cookie.

## Focused tests added/updated

- caller audience, service-account allowlist, expiry, and missing admin actor rejection;
- malformed long opaque token response redaction;
- cookie-only session consumption and replay handling;
- atomic local consent/session transition with replay rollback evidence;
- typed release reader fake and protected checksum path;
- existing audit failure non-delivery and zero external-counter checks retained.

## Fresh verification

```text
python -m py_compile market_briefing\subscriber_core_app.py market_briefing\subscriber_core_routes.py market_briefing\subscriber_store.py market_briefing\subscriber_local_store.py market_briefing\subscriber_firestore.py
python -m unittest tests.test_subscriber_core tests.test_subscriber_failure_injection tests.test_subscriber_store -v

Ran 63 tests in 1.130s
OK
```

FastAPI/Starlette emitted two existing Python 3.14 `asyncio.iscoroutinefunction` deprecation warnings; there were no test failures.

## Scope and safety

All tests inject local state, a deterministic caller verifier, a typed publication fake, and an audit fake. Network/GCP/Firestore/GCS/Telegram/email/payment/deployment counters remain zero; no credentials, external API calls, or Git commands were used.

The production publication reader and Google ID-token verifier remain intentionally injected integration adapters. They must supply the already-defined typed contracts and perform no route-level implicit network work.

NO_GIT
