# Task 4 Review — immutable approval and release coordinator

Date: 2026-08-01 KST  
Review base: `NO_GIT` (current workspace inspected directly)

## Verdict

**Release-blocking: YES.** The focused implementation has the intended no-network,
no-auto-publish shape and preserves the existing Dashboard tests, but the approval
sidecar does not retain an exact immutable-manifest artifact checksum and the
storage boundary cannot preserve the required one-current-release invariant under
concurrent persistent workers. The test suite also omits several explicitly
required fail-closed cases.

## Important findings

### I-1 — Approval records a model-derived manifest digest, not the immutable manifest artifact checksum

- **Location:** `market_briefing/subscriber_publication.py:158-167`, especially
  `:162`; `market_briefing/subscriber_publication.py:253-255`.
- **Impact:** The required `subscriber_web_approval.v1` sidecar must persist the
  exact checksum of the verified immutable manifest. `_model_checksum()` hashes a
  parsed Pydantic model after JSON normalization. It therefore loses the original
  manifest bytes (including valid representation differences such as whitespace,
  escaping, and field ordering), and it cannot prove that the sidecar refers to
  the immutable manifest object that was actually verified. The source protocol
  does not expose verified manifest bytes/checksum either.
- **Concrete fix:** Extend the verified-source result to carry the SHA-256 of the
  exact `publication_manifest.json` bytes (or an immutable object generation plus
  its verified SHA-256). Have `DashboardSubscriberPublicationSource` calculate it
  from the bytes it validates, persist that value as `manifest_checksum`, and add
  a test showing that a byte-level manifest checksum mismatch is rejected.
- **Release-blocking:** **Yes.** This violates the explicit immutable-sidecar
  checksum requirement.

### I-2 — The release storage contract provides no atomic current-pointer / compare-and-set operation

- **Location:** `market_briefing/subscriber_publication_storage.py:7-18`,
  `:49-52`; `market_briefing/subscriber_publication.py:191-205`.
- **Impact:** Publishing is a sequence of independent `create_release`,
  `list_releases`, and `replace_release` operations. Two workers can both create
  different pending corrections, both observe no published current version, and
  both transition to `PUBLISHED`, leaving two current releases. A failure after
  line 203 can also leave the former current release `SUPERSEDED` while the new
  release remains `PENDING`. The protocol exposes neither an issue-scoped
  conditional current-pointer update nor versioned/CAS replacement, so a later
  persistent implementation cannot safely preserve the invariant simply by
  implementing these methods atomically one at a time.
- **Concrete fix:** Make publication a single storage transaction/conditional
  operation, keyed by `(issue_id, idempotency_key)`, that creates or returns the
  release and atomically swaps the issue's current pointer while superseding the
  predecessor. Include expected-state/version preconditions for withdrawal and
  define an all-or-nothing outcome for correction failures. Add deterministic
  concurrency/failure-injection tests.
- **Release-blocking:** **Yes.** The brief requires both one current published
  version and atomicity assumptions suitable for a future persistent store.

### I-3 — Required fail-closed behavior is not covered by the Task 4 tests

- **Location:** `tests/test_subscriber_publication.py:67-185`.
- **Impact:** The eight tests pass, but they do not cover several cases required
  by the approved brief: package-checksum mismatch, immutable-prefix mismatch,
  invalid manifest checksum provenance, source asset-read failure, direct invalid
  transition/second withdrawal, injected current-pointer conflict, normal-path
  source immutability, and the Dashboard adapter's verification path. Consequently
  the tests would not detect I-1 or I-2, nor regression of those required
  boundaries.
- **Concrete fix:** Add focused tests for every listed case, including a fake
  storage that interleaves two publishes and one that fails during a correction
  state update. Assert no two `PUBLISHED` releases, no lost current release, and
  that source package/manifest dumps remain unchanged after a successful approval.
- **Release-blocking:** **Yes.** The Task 4 acceptance criteria explicitly call
  for this minimum coverage.

## Minor findings

### M-1 — The metadata-only storage declares an artifact-byte container

- **Location:** `market_briefing/subscriber_publication_storage.py:30-37`.
- **Impact:** `artifact_bytes: dict[str, bytes]` is empty in the current code and
  no artifact bytes are copied, so it is not an active data leak. However, a class
  described as metadata-only should not own an artifact-byte field; it invites a
  future caller to bypass `read_verified_asset`.
- **Concrete fix:** Remove the field and change the test to assert the storage's
  serialized/stateful records contain only approval/release/idempotency metadata.
- **Release-blocking:** No, once the Important items are resolved.

### M-2 — The adapter relies on Dashboard verification before re-reading source objects through private members

- **Location:** `market_briefing/subscriber_publication.py:56-70`.
- **Impact:** `load_detail()` verifies one read, then the adapter directly uses
  private repository fields to re-read the manifest/package. Immutable storage
  makes this low risk today, but it weakens the claimed single verification
  boundary and contributes to the missing exact-manifest-byte checksum.
- **Concrete fix:** Add a public Dashboard repository method returning one
  verified immutable bundle with raw checksum metadata, or have the adapter fully
  validate the same bytes it returns without private-member access.
- **Release-blocking:** No by itself; address with I-1.

## None / confirmed boundaries

- Eligible types are restricted to weekly/monthly strategy reports; the coordinator
  requires `QA_PASS`, package safety, both generated/QA_PASS HTML/PDF assets,
  expected MIME/path suffixes, and SHA-256-matching asset bytes.
- Approval is a separate frozen sidecar, and the implementation does not mutate
  the supplied package/manifest or store artifact bytes in approval/release
  records during the covered path.
- Publish, correction, withdrawal, and archive resolution are explicit; there is
  no scheduler/automatic publication or external-service call in the reviewed
  files. `resolve_current()` uses supplied `date` values and calendar-month
  subtraction, so it does not depend on host-local time zones.
- No secrets, credentials, API/deployment/IAM changes, or edits to existing
  Dashboard/publication modules were found.

## Verification performed

```text
python -m unittest tests.test_subscriber_publication -v
Ran 8 tests in 0.012s — OK

python -m unittest tests.test_dashboard_publications tests.test_dashboard_publication_routes tests.test_publication_builder -v
Ran 28 tests in 2.416s — OK
```

The existing FastAPI/Starlette route tests emitted two upstream Python 3.14
`asyncio.iscoroutinefunction` deprecation warnings; no test failed.
