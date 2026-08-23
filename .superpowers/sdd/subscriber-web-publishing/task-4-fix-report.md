# Task 4 Fix Report — Review Remediation

Date: 2026-08-01 KST

## I-1: Exact immutable manifest checksum

- `VerifiedPackage` now carries `manifest_checksum` and `package_checksum`.
- `DashboardSubscriberPublicationSource` reads the immutable manifest bytes,
  validates those bytes, and persists `sha256(manifest_bytes)` in the verified
  bundle. Approval sidecars use that exact digest; parsed-model reserialization
  is no longer used.
- The adapter continues through `DashboardPublicationRepository.load_detail()`
  before exposing a bundle, preserving the established validation path.
- Tests prove byte-level digest provenance and reject a source/package checksum
  mismatch.

## I-2: Atomic release pointer operations

- Replaced independent create/list/replace calls with storage-level
  `publish_release()` and `withdraw_release()` operations.
- In-memory storage uses one lock to atomically check idempotency, validate the
  one-current-release precondition, supersede a predecessor, and publish the
  new release. A failed operation leaves the prior current release unchanged.
- Withdrawal uses one atomic transition with a `PUBLISHED` precondition;
  repeat withdrawal is rejected.
- Concurrent corrections and injected publish/pointer-conflict paths are
  covered. The process-local implementation is deterministic; a later durable
  store must provide equivalent conditional transaction semantics.

## I-3 and minor remediation

- Added coverage for package checksum mismatch, immutable-prefix mismatch,
  source asset read failure, repeat withdrawal, injected pointer conflict,
  source model immutability on success, Dashboard adapter verification, exact
  manifest byte checksum, failure injection, and concurrent correction.
- Removed the unused `artifact_bytes` field; storage is metadata-only.
- No package/manifest/artifact/final briefing mutation and no external call,
  automatic publication, credential access, deployment, or Git action occurred.

## Verification

```text
python -m unittest tests.test_subscriber_publication -v
Ran 15 tests in 0.044s — OK

python -m unittest tests.test_dashboard_publications tests.test_dashboard_publication_routes tests.test_publication_builder -v
Ran 28 tests in 1.147s — OK
```

The existing FastAPI route test emitted two upstream Python 3.14 deprecation
warnings for `asyncio.iscoroutinefunction`; all tests passed.

`NO_GIT`
