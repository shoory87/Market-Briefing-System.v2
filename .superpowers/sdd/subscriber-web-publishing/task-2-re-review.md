# Task 2 scoped re-review — State-store protocol and deterministic local store

## Verdict

**APPROVED — release not blocked for the scoped Task 2 findings.**

The prior 30-day-session-lifetime release blocker is resolved.  `create_session`
rejects an expiry strictly later than `session.created_at + timedelta(days=30)`
and accepts the exact boundary; shorter expiries are also allowed.  The policy is
calculated from the immutable, frozen `SubscriberSession.created_at`, not from
the injected store clock, so an advanced/delayed clock cannot extend the
absolute lifetime.

## Verification performed

- Read the approved subscriber-web-publishing plan, Task 2 brief, prior review,
  scoped re-review package, and fix report.
- Inspected the current local store, Task 2 focused tests, protocol, and frozen
  subscriber-session model.  No product implementation files were edited.
- Ran `python -m unittest tests.test_subscriber_store -v`: **9 tests passed**.
- Ran a separate read-only probe with a store clock 365 days after the session's
  `created_at`: exact-30-day and shorter sessions were accepted, while a
  30-days-plus-one-microsecond session raised
  `session_expiry_exceeds_maximum`.

## Findings

### Important — None

**Release-blocking: No.**

The former maximum-lifetime defect is corrected at
`market_briefing/subscriber_local_store.py:83-86`.  The strict `>` comparison
allows the exact 30-day boundary and rejects every later expiry before the
session is persisted.  `SubscriberSession` is frozen in
`market_briefing/subscriber_models.py`, so the value used for this calculation
cannot be mutated after construction.

### Minor — None

**Release-blocking: No.**

The new focused coverage includes the prior fail-closed gaps: pre-revoked
invites, suspended subscribers, elapsed subscriber access, revoked sessions in
the listing, and epoch-stale sessions in the listing.  The existing tests also
retain coverage for wrong HMAC, one-time and concurrent invite consumption,
invite/session expiry, status checks, individual/all-session revocation, epoch
invalidation, subscriber scope, and listing bounds.

### None — verified scoped requirements

- The exact 30-day boundary is tested and accepted; an expiry one microsecond
  later is tested and rejected.
- The lifetime enforcement uses the session record's immutable `created_at`,
  not `self._clock()`, and occurs before the state-store write.  The independent
  advanced-clock probe confirms this cannot be bypassed by injected clock time
  or delayed persistence.
- `get_session` and `list_subscriber_sessions` remain fail closed for inactive
  or access-expired subscribers, revoked/expired sessions, and stale epochs.
- The lock-protected invite transition, bounded subscriber-scoped listing,
  caller-injected HMAC validation, key-ID-compatible session/invite records,
  and absence of process-local secrets/logging remain unchanged.
- No out-of-scope API, delivery, deployment, credential, or publication-data
  changes were introduced in the reviewed Task 2 files.
