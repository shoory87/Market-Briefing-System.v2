# Task 3 review — Firestore production adapter

## Verdict

**CHANGES REQUIRED — release blocked.**

The adapter preserves the Task 1 keyed-HMAC model and is import-safe, and the
focused fake-client suite passes.  However, the claimed production transaction
retry behavior does not handle the Google client library's retryable exceptions,
and `revoke_all_sessions` cannot preserve its atomic guarantee for the explicitly
unbounded-session policy.  The supplied `database` also does not constrain an
injected client, so the adapter can silently write to the default database.

## Verification performed

- Read the approved Task 3 plan, Task 3 brief/report/review package, and Task 1/2
  contracts and re-review material.
- Inspected `pyproject.toml`, `market_briefing/subscriber_firestore.py`,
  `tests/test_subscriber_store.py`, and `docs/RUNTIME_AND_SECRETS.md` directly.
- Ran `python -c "import market_briefing.subscriber_firestore; print('subscriber_firestore import ok')"`:
  `subscriber_firestore import ok` (no client is created during module import).
- Ran `python -m unittest tests.test_subscriber_store -v`: **13 tests passed**.
- Ran `python -m py_compile market_briefing\\subscriber_firestore.py`: exit 0.
- Read-only installed-library probe showed `google.api_core.exceptions.Aborted`
  and `ServiceUnavailable` have no `retryable` attribute; `firestore.Client`
  accepts the `database` parameter and `Transaction.get` supports a query.

The tests inject `_FakeFirestoreClient`; no tested path constructs a Google
client or performs a credential lookup, network request, GCP mutation, or
external send. `NO_GIT` was respected.

## Findings

### Important — production retry detection does not handle Firestore exceptions

**Release-blocking: Yes.**

`market_briefing/subscriber_firestore.py:66-78` retries only an exception with a
truthy custom `retryable` attribute. The installed Google API exceptions used for
normal Firestore contention/transient failures (`Aborted` and
`ServiceUnavailable`) do not expose that attribute, so real one-time invite and
epoch/revocation transactions raise immediately instead of taking the required
retry path. The fake test at `tests/test_subscriber_store.py:250-260` only proves
the adapter retries its bespoke `_RetryableTransactionError`, not the production
failure types.

Use the Firestore library's supported transactional retry wrapper or explicitly
classify the relevant `google.api_core.exceptions` retryable classes/statuses.
Add fake/typed tests that exercise the production classification while retaining
the no-network guarantee.

### Important — revoke-all is unbounded inside one Firestore transaction

**Release-blocking: Yes.**

`market_briefing/subscriber_firestore.py:208-231` queries and updates every
session document for a subscriber in the same transaction. Task 2 explicitly has
no device/session limit, while Firestore has finite transaction read/write limits.
Once a subscriber has enough sessions, the transaction cannot commit, meaning the
epoch update is rolled back too and existing sessions remain valid. The two-session
test at `tests/test_subscriber_store.py:298-303` cannot reveal this boundary.

Make the atomic security transition only the subscriber epoch increment. If
per-session `revoked_at` markers are required for records, process them separately
as bounded best-effort cleanup after the committed epoch change; protected reads
must continue to reject stale epochs. Add a high-cardinality fake test proving the
epoch transition remains successful without any per-session write fan-out.

### Important — the constructor's database argument does not scope its client

**Release-blocking: Yes.**

`market_briefing/subscriber_firestore.py:39-50,277-278` stores `database` but
never uses it to select or validate the injected client's database. A caller can
pass a default-database `firestore.Client` together with
`database='subscriber-state'`; all collection calls then target the default
database despite the adapter reporting the dedicated name. The factory at
`lines 52-64` scopes the client correctly, but the public constructor does not
enforce the same invariant, and the fake has no database identity assertion.

Accept a database-scoped client abstraction and verify its configured database
against `database` at construction (with an explicit fake-compatible identity),
or construct the client internally only through the database parameter. Add a
test that mismatched client/database inputs fail before any document operation.

### Minor — required future collection reservation is absent

**Release-blocking: No.**

The plan requires deterministic placement for `publication_releases` and
`activity_views` as well as subscribers, invites, and sessions
(`docs/superpowers/plans/2026-08-01-subscriber-web-publishing.md:259-261`).
`market_briefing/subscriber_firestore.py` has no collection constants, reserved
path helpers, or documentation for either future collection, and the test at
`tests/test_subscriber_store.py:230-248` verifies only three collections.

Declare the five collection names centrally and expose or document deterministic
path construction for the two reserved collections; add a narrow fake-path test.

### Minor — Firestore-specific negative coverage is incomplete

**Release-blocking: No.**

The Firestore tests cover HMAC field isolation, retry using the bespoke fake,
concurrent consumption, session lifetime, epoch/revoke-all, invalid persisted
session shape, and listing bounds. They do not independently exercise Firestore
wrong-HMAC, revoked/expired invite, inactive/expired subscriber, or naive-time
rejection; those cases appear only in the local-store tests
(`tests/test_subscriber_store.py:35-123`). Because mapping and transaction code
are separate implementations, adapter coverage should prove these fail-closed
cases directly.

Add narrowly targeted fake-client cases for each stated Firestore invariant.

### None — verified requirements

- `pyproject.toml:6-17` uses the required bounded dependency
  `google-cloud-firestore>=2.20,<3`.
- `market_briefing/subscriber_firestore.py:1-64` does not import or create a
  Firestore client at module import; only the explicitly invoked factory imports
  and constructs it with `database=database`.
- Subscriber/invite/session document IDs are deterministic; model validation
  preserves Task 1 `key_id`, and HMAC values are in the separate
  `_private_secret_hmac` field. No logging exists in the adapter, and HMAC input
  validation prevents persisting a raw opaque token as that field.
- Invite consumption reads the invite and subscriber and writes `consumed_at`
  through a transaction; it rejects malformed state, HMAC mismatch, consumption,
  revocation, expiry, and inactive/expired access fail closed.
- Session lookup/listing reject malformed, revoked, expired, inactive,
  access-expired, and epoch-stale records; session creation accepts the exact
  30-day boundary and rejects a later expiry. Listing is subscriber-filtered,
  bounded to 1–100, and returns `SubscriberSession`, not HMACs.
- `docs/RUNTIME_AND_SECRETS.md:5-18` keeps IAM/secrets value-free, states that
  only Core receives dedicated-database access and managed HMAC injection, and
  denies public Subscriber Web Firestore IAM.
