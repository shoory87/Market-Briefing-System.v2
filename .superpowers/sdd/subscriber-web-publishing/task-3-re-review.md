# Task 3 re-review — Firestore production adapter

## Verdict

**PASS WITH ONE MINOR TEST-COVERAGE GAP — release is not blocked.**

All three prior release blockers are resolved in the current implementation:
supported Google transient exceptions are classified and retried with a finite
three-attempt budget; bulk revocation changes only the subscriber epoch in one
transaction; and an injected client must disclose the requested database before
the adapter stores it or performs a document operation. The production factory
continues to construct the Google client with that same explicit database.

## Verification performed

- Read the approved Task 3 plan, Task 3 brief/report, prior review, re-review
  package, and fix report; inspected the current adapter and focused store tests.
- Confirmed the installed Firestore `BaseClient` records the explicit client
  database on `_database`, which is the production identity checked by the
  adapter. Confirmed all four required Google exception classes classify as
  retryable through the adapter.
- Ran `python -m unittest tests.test_subscriber_store -v`: **18 tests passed**.
- Ran `python -c "import market_briefing.subscriber_firestore; print('subscriber_firestore import ok')"`:
  passed without constructing a client.
- Ran `python -m py_compile market_briefing\\subscriber_firestore.py`: passed.
- All reviewed tests inject `_FakeFirestoreClient`; no credentials, network,
  GCP mutation, raw secret value, or external send was used. `NO_GIT` was
  respected.

## Findings

### Important — None

**Release-blocking: No.**

The prior Important findings are fixed:

- `run_transaction` uses a maximum of three attempts and explicitly recognizes
  `Aborted`, `ServiceUnavailable`, `DeadlineExceeded`, and
  `ResourceExhausted`, while retaining the fake client's `retryable` signal.
  The lazy exception import and lazy production-client construction preserve
  import safety.
- `revoke_all_sessions` performs only the subscriber `session_epoch` update.
  It neither queries nor writes session documents, and protected session reads
  and listing reject a stale epoch. The 150-session fake case proves this path
  has no per-session transaction fan-out.
- Construction rejects clients missing an explicit database identity and clients
  whose `database`/`_database` differs from the requested database, before
  collection/document access. `from_default_credentials` passes
  `database=database` to `firestore.Client`.

### Minor — Firestore test suite omits the expired-subscriber invite case

**Release-blocking: No.**

`tests/test_subscriber_store.py:349-369` proves wrong-HMAC, revoked invite,
expired invite, suspended subscriber, and naive timestamp rejection with the
Firestore fake. It does not create a Firestore-backed subscriber whose
`access_expires_at <= now` and assert `consume_invite` fails. The implementation
does enforce this through `_is_active_at` at
`market_briefing/subscriber_firestore.py:153-160`, and the local-store suite
covers the expired-access condition, so this is a coverage omission rather than
a demonstrated runtime defect. Add a narrow Firestore fake test before broader
test-suite expansion to fully meet the scoped re-review package.

### None — verified requirements

- Central collection constants and the validated `document_path` helper cover
  all five dedicated paths: `subscribers`, `invites`, `sessions`,
  `publication_releases`, and `activity_views`. Existing and reserved paths are
  exercised by the focused tests.
- HMACs remain in the private `_private_secret_hmac` field; no raw token or
  session-secret field is persisted, returned by session listing, or logged.
- Invite consumption remains transactional and fail-closed for malformed
  persisted state, a mismatched HMAC, prior consumption, revocation, expiry,
  and inactive subscriber status. Session reads remain fail-closed for revoked,
  expired, malformed, inactive/access-expired, and epoch-stale records.
- No regression from the prior implementation was found in deterministic IDs,
  one-time invite consumption, 30-day session bound, bounded session listing,
  or import safety.
