# Task 6 final scoped re-review 4 — invite idempotency remediation

## Release status

**TASK 6 SCOPE: RELEASE READY.** The prior invite retry blocker is resolved.
This finding applies only to the reviewed local/fake-only Subscriber Core scope;
it does not authorize deployment, external publication, or any non-Task-6
release action.

## Important findings

**None.**

## Minor findings

**None.**

## Verified

- `InviteCreate.idempotency_key` is required and bounded to 1–256 characters
  (`market_briefing/subscriber_core_routes.py:42-45`). Omission and a 257-byte
  value return the Core's redacted `400 invalid_request` response.
- Invite pending-outcome lookup and recording now use the same request-known
  identity: `(invite_created, subscriber_id, idempotency_key)` at
  `subscriber_core_routes.py:167` and `:183`. The generated invite token ID is
  not used as an outcome identity.
- With create-only audit forced to fail after invite creation, a first request
  returns `202 AUDIT_PENDING`; retrying the exact request returns identical
  response bytes and `Content-Type`, leaves exactly one stored invite, and
  exposes no opaque invite token. The response is stable command metadata only:
  `invite_created`, `sub-1`, and the request idempotency key.
- The focused regression now covers this failure-injection path
  (`tests/test_subscriber_failure_injection.py:32-45`). Independent direct
  fake-only verification additionally compared raw response bytes rather than
  only decoded JSON.
- Other lifecycle outcome identities remain stable before/after their mutation:
  subscriber creation uses subscriber ID; invite consume uses presented token
  ID; per-session revoke uses session ID; revoke-all uses subscriber ID;
  publish uses `(approval_id, idempotency_key)`; and withdrawal uses public
  version ID. Each lookup matches the command ID passed to `lifecycle_audit`.
  Store read/write errors remain fail-closed as `503` and never claim success.
- The prior verified security semantics remain intact: release/path binding is
  checked before artifact access; `VerifiedAsset` binds version, asset, MIME,
  checksum, and recomputed bytes before access audit/delivery; failed audit
  cannot return protected bytes; withdrawal uses its permitted pending audit
  fallback without restoring protected delivery.

## Verification

```text
python -m unittest tests.test_subscriber_core tests.test_subscriber_failure_injection tests.test_subscriber_store tests.test_subscriber_audit tests.test_subscriber_publication -v

Ran 63 tests in 0.511s
OK
```

Direct local fake-only check passed:

```text
invite pending retry: exact body/content-type; one invite; no token;
required/max validation: PASS
```

The suite emitted only existing FastAPI/Starlette Python 3.14
`asyncio.iscoroutinefunction` deprecation warnings. No network, GCP,
Firestore, GCS, Telegram, email, payment, deployment, credential, or Git
operation was used.

`NO_GIT`
