# Task 9 final scoped re-review 2 — publish retry evidence

## Release status: APPROVED

## Important findings

None.

## Minor findings

None.

## Verified scope

- The accepted publish obtains a Core-verified preview and sends
  `approval-1` with `idempotency-1` to `FakeCore.publish_release()` only
  after the exact lower-case content hash matches.
- Reusing the consumed CSRF token is separately rejected with `403`, leaving
  the one effective Core mutation unchanged.
- A new `/releases?approval_id=approval-1` render supplies a fresh valid CSRF
  token.  Resubmitting the same approval, verified hash, and idempotency key
  returns the saved `PUBLISHED` release.  The fake's
  `(approval_id, idempotency_key)` result store returns the same release and
  the asserted mutation count remains exactly one.
- Existing exact-hash confirmation, one-time invite redaction, per-page CSRF
  rotation, safe withdrawal and `AUDIT_PENDING` rendering, and opt-in
  subscriber-route wiring remain covered.

## Verification

Executed:

```text
python -m unittest tests.test_dashboard_subscriber_routes tests.test_dashboard_app tests.test_dashboard_publication_routes -v
```

Result: `Ran 35 tests in 0.720s` — `OK`.  Only the existing FastAPI/Starlette
Python 3.14 `asyncio.iscoroutinefunction` deprecation warnings were emitted.
The focused tests use deterministic fakes and make no external calls.
