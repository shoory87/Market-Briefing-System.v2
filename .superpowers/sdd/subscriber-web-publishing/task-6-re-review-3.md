# Task 6 final scoped re-review 3 — outcome-store remediation

## Release status

**RELEASE BLOCKED.** The release-object/path binding, typed asset validation,
injected outcome-store boundary, and the subscriber-create pending/retry path
are now present.  However, the outcome-store identity is inconsistent for
invite creation, so a committed invite whose success audit fails can be
repeated and create a second invite instead of returning its original pending
outcome. This violates the required deterministic retry/no-duplicate
guarantee for lifecycle commands.

## Important findings

1. **`invite_created` looks up pending state under a different command ID
   than it records.**
   - Before the mutation, `create_invite()` calls
     `prior_pending("invite_created", subscriber_id)` in
     `market_briefing/subscriber_core_routes.py:166`. After it has committed
     the generated invite, `lifecycle_audit()` records the pending result with
     `issued.token_id` at line 182. These identifiers are necessarily
     different.
   - Direct fake-only reproduction with `append_create_only` forced to fail:
     the first request returned `202 AUDIT_PENDING` for
     `subscriber-web-initial_login-F7xaMoSb3TtdxRA-X1-4zw`; the retry returned
     a different `202 AUDIT_PENDING` for
     `subscriber-web-initial_login-mPuVfp0LhYwN6FpXB83bbg`. The local store
     contained two invites (`1 -> 2`) and two distinct pending outcomes.
   - Use one stable, request-known command identity for both lookup and
     record (or require an idempotency key for invite creation), and add a
     failure-injection regression that proves retry returns byte-for-byte the
     same pending metadata without creating another invite. Apply equivalent
     identity scrutiny to every lifecycle route.

## Minor findings

1. **The outcome/failure test evidence remains narrow.** The new pending
   regression covers only subscriber creation. It does not exercise invite
   creation, invite consumption, session revocation, publish, withdrawal, or
   an outcome-store read/write failure. The external-call test still reads
   absent-attribute defaults rather than real fake counters. This is not the
   source of the blocker above, but leaves the stated all-lifecycle coverage
   unproven.

## None / verified areas

- `release()` now rejects a `VerifiedRelease` whose `public_version_id` does
  not exactly match the requested path ID before artifact access
  (`subscriber_core_routes.py:141-147`). The Core regression executes this
  for both HTML and PDF.
- `VerifiedAsset` is typed and protected delivery checks the requested public
  version, asset ID, exact MIME type, declared/release checksum, and
  recomputed SHA-256 before appending access audit or returning bytes
  (`subscriber_core_routes.py:207-221`).
- A `LifecycleOutcomeStore` is explicitly injected; its `record_pending()` is
  invoked before the `202 AUDIT_PENDING` response. Store lookup/write errors
  return 503 and do not claim success.
- Subscriber creation has a deterministic pending outcome after post-commit
  audit failure; retry returns the stored response and does not create a
  second subscriber.
- Withdrawal first delegates to the release coordinator, then, if success
  audit fails, attempts the explicitly allowed `withdrawal`/
  `AUDIT_PENDING` audit event. A pending event cannot authorize protected
  bytes; the withdrawal release state remains non-`PUBLISHED` and protected
  delivery is blocked.
- Explicit invalid/duplicate/replay route paths call the redacted `failure`
  audit helper rather than a false success event. Firestore consume/consent/
  session transitions are atomically covered for success, replay, and forced
  rollback. No external services, credentials, deployment, or Git operations
  were used.

## Verification

```text
python -m unittest tests.test_subscriber_core tests.test_subscriber_failure_injection tests.test_subscriber_store tests.test_subscriber_audit tests.test_subscriber_publication -v

Ran 62 tests in 0.967s
OK
```

The suite emitted only the known FastAPI/Starlette Python 3.14
`asyncio.iscoroutinefunction` deprecation warnings.

Additional direct fake-only reproduction confirmed the invite pending-retry
duplicate described above. No network/GCP/Firestore/GCS/Telegram/email/payment
calls occurred; all inputs were local fakes.

`NO_GIT`
