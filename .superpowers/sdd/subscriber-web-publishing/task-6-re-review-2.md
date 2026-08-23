# Task 6 final scoped re-review — Subscriber Core

## Release status

**RELEASE BLOCKED.** The previous typed-asset and post-mutation-success-audit
remediations are partly present, and the focused suites pass, but two
release-blocking Core boundary failures remain: the requested public-version
ID is not bound to the returned release object, and lifecycle audit-write
failure can report a failed command after its mutation has already persisted.

## Important findings

1. **The requested `public_version_id` is not enforced on `VerifiedRelease`.**
   - `release(version)` checks only state and recency after
     `publication.get(version, ...)`; it never requires
     `item.public_version_id == version`
     ([subscriber_core_routes.py](../../../market_briefing/subscriber_core_routes.py),
     lines 113-119). `protected()` correctly checks the returned
     `VerifiedAsset.public_version_id`, asset ID, exact MIME, declared/release
     checksum, and recomputed payload checksum (lines 168-181), but that does
     not bind the release object itself.
   - Direct fake-only reproduction: for a request to `/core/reports/release-1`,
     `get()` returned a current `PUBLISHED` release named `different-release`,
     while `read_verified_asset()` returned otherwise valid bytes and metadata
     labelled `release-1`. The Core returned **200** with the protected HTML.
   - Require `item.public_version_id == version` before deriving expected
     checksums or reading an asset. Add both HTML and PDF regressions where
     the release object differs from the path version, alongside the existing
     asset-version mismatch test.

2. **Lifecycle mutations are not fail-closed with respect to their required
   create-only audit record, and withdrawal has no explicit emergency-pending
   path.**
   - Success events are now appended after their state/coordinator operation
     (for example, subscriber creation at lines 121-130 and invite consumption
     at lines 152-166), so rejected duplicate/invalid/replay operations no
     longer produce a false *success* event. However, if that subsequent
     append fails, `audit()` raises 503 after the mutation has committed. A
     direct fake-only check with `append_create_only` forced to fail returned
     **503** from `POST /core/subscribers`, while
     `get_subscriber("audit-state")` confirmed the subscriber had been
     persisted.
   - This creates an ambiguous retry/evidence outcome: the caller sees failure
     although the command succeeded, and no durable success/pending record is
     guaranteed. The same post-mutation pattern applies to invite creation,
     invite consume, session revocations, publish, and withdrawal. The
     `failure_audit()` helper suppresses an audit-write failure, and the
     withdrawal route has no `withdrawal` / `pending` /
     `AUDIT_PENDING` handling despite the Task 5 emergency contract.
   - Define an explicit durable command/audit protocol: either atomically bind
     the command outcome and create-only audit, or return an unambiguous
     accepted/pending state with deterministic retry semantics. For emergency
     withdrawal, block bytes first and record the allowed `withdrawal`
     `AUDIT_PENDING` event when the normal audit path is unavailable. Add
     failure-injection/order tests for every lifecycle mutation, including
     idempotent publish and withdrawal.

## Minor findings

1. **Core failure coverage remains materially narrower than the final
   re-review package.** `tests/test_subscriber_core.py` covers one PDF
   `VerifiedAsset.public_version_id` mismatch (lines 128-139), and
   `tests/test_subscriber_failure_injection.py` covers only protected-HTML
   audit failure (lines 10-22). There are no Core route tests for HTML MIME,
   asset-ID, declared checksum, recomputed-payload checksum, reader exception,
   release exception/state race, cross-version release object, lifecycle audit
   failure/pending behavior, or the specified zero counters as real fake
   counters rather than absent-attribute defaults. The Firestore atomic
   consent/session success, replay, and forced rollback test is present and
   useful (`tests/test_subscriber_store.py`, lines 266-284).

## None / verified areas

- `VerifiedAsset` is typed and the protected route verifies asset ID, exact
  HTML/PDF MIME, asset public-version ID, release checksum, and recomputed
  SHA-256 before constructing the access audit or returning bytes.
- Successful lifecycle events are emitted only after the corresponding
  operation returns; explicit failed duplicate/invalid/replay paths invoke a
  redacted failure event rather than a false success event.
- The Core-wide validation handler redacts rejected body input. Verified
  callers enforce audience, service-account allowlists, expiry, and the admin
  actor reference. Session, revoke, epoch, consent, and reader-facing cookie
  checks remain fail-closed in their exercised paths.
- Local and fake-Firestore consent/invite/session transitions are atomic in
  the covered success, replay, and forced-rollback cases. No external service
  calls, credentials, deployment, Git operations, or production mutations were
  used in this review.

## Verification

```text
python -m unittest tests.test_subscriber_core tests.test_subscriber_failure_injection tests.test_subscriber_store tests.test_subscriber_audit tests.test_subscriber_publication -v

Ran 60 tests in 0.552s
OK
```

The run produced the known FastAPI/Starlette Python 3.14
`asyncio.iscoroutinefunction` deprecation warnings only. Additional direct
fake-only checks reproduced (1) cross-release-object protected delivery with
HTTP 200 and (2) persisted subscriber creation after forced lifecycle-audit
failure with HTTP 503.

`NO_GIT`
