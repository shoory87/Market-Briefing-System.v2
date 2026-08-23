# Task 4 Re-review — immutable approval and release coordinator

Date: 2026-08-01 KST  
Review base: `NO_GIT` (current workspace inspected directly)

## Verdict

**Release-blocking: YES.** The two prior implementation blockers are resolved in
the current production path: the Dashboard adapter derives and carries SHA-256
values from the raw immutable manifest/package bytes, and publication and
withdrawal are each a single storage-boundary operation. The in-memory storage
uses one lock and makes no mutation before its injected publish failure, so the
one-current-release invariant holds for the covered concurrent correction and
withdrawal cases.

One required acceptance-test boundary remains unproven: the suite does not
actually snapshot and compare the direct source package/manifest around a
*successful* approval. The similarly named Dashboard-adapter test compares
models from a separate `FakeVerifiedSource` which is not passed to that
coordinator. This is a test/evidence gap against the approved Task 4 minimum
coverage, not evidence that the reviewed read-only implementation mutates the
models.

## Important findings

### I-1 — Normal-path source immutability is not covered by the required tests

- **Location:** `tests/test_subscriber_publication.py:99-120` and `:140-151`.
- **Impact:** The brief expressly requires proof that source manifests/packages
  are not mutated. `test_dashboard_adapter_reuses_verified_bytes_and_preserves_source_models`
  creates its adapter from `ByteStore`; the `source` snapshots it later compares
  belong to a different object and are never supplied to `approve()`. The other
  source-model check exercises unsupported-type rejection before source loading.
  Thus a later normal-path mutation in `approve()` would not be detected.
- **Required remediation:** In the successful `FakeVerifiedSource` approval
  test, snapshot `source.verified.package` and `source.verified.manifest`
  before `approve()` and assert both JSON dumps are identical afterwards. Keep
  the Dashboard adapter test separately for its raw-byte checksum path.
- **Release-blocking:** **Yes.** The Task 4 brief lists no source-manifest/package
  mutation as a minimum required test; the re-review package repeats it as a
  required coverage item.

## Minor findings

None.

## None / confirmed boundaries

- `VerifiedPackage` now carries `manifest_checksum` and `package_checksum`.
  `DashboardSubscriberPublicationSource` reads the raw immutable manifest and
  package bytes, validates package SHA-256 against the manifest, and derives
  both persisted digests from those raw byte sequences. `approve()` preserves
  `manifest_checksum` directly; it no longer reserializes the parsed manifest.
- Approval remains a frozen `subscriber_web_approval.v1` sidecar. It records
  content, manifest, package, HTML, and PDF checksums without retaining any
  artifact bytes. `InMemorySubscriberPublicationStorage` has no artifact-byte
  container.
- `SubscriberPublicationStorage` exposes `publish_release()` and
  `withdraw_release()` as whole release-state operations. The coordinator no
  longer composes independent create/list/replace calls for publication.
  In-memory publish checks idempotency and current-state preconditions before
  superseding exactly one predecessor and installing the new `PUBLISHED`
  release under the same lock. The injected failure is raised before mutation;
  repeat withdrawal is rejected from its `PUBLISHED` precondition.
- The focused suite covers package-checksum and immutable-prefix mismatch,
  source asset-read failure, raw manifest checksum persistence through the
  Dashboard adapter, repeat withdrawal, pointer conflict, publish failure, and
  concurrent corrections. The concurrency test leaves exactly one `PUBLISHED`
  release. No automatic publication, external call, credentials, artifact
  copying, or existing Dashboard-module change was found in the reviewed scope.
- The durable implementation still must honor the documented atomic method
  semantics as one conditional transaction; the protocol now supplies the
  required boundary rather than forcing a multi-call coordinator sequence.

## Verification performed

```text
python -m unittest tests.test_subscriber_publication -v
Ran 15 tests in 0.071s — OK

python -m unittest tests.test_dashboard_publications tests.test_dashboard_publication_routes tests.test_publication_builder -v
Ran 28 tests in 1.841s — OK
```

The existing FastAPI/Starlette route tests emitted two upstream Python 3.14
`asyncio.iscoroutinefunction` deprecation warnings; no test failed.
