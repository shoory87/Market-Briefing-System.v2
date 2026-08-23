# Task 2 review — State-store protocol and deterministic local store

## Verdict

**CHANGES REQUESTED — release blocked.**

The reviewed store has the intended lock-protected one-time invite transition,
request-time fail-closed session checks, injected clock, subscriber-scoped
bounded session listing, and no process-local HMAC secret or logging.  The
focused test suite passes.  However, it does not enforce the approved
30-day absolute session lifetime at session creation, so an in-process caller
can create a valid session that remains usable for longer than 30 days.

## Verification performed

- Read the approved plan, Task 2 brief/report/review package, and Task 1
  `subscriber_models.py` / `subscriber_tokens.py` contracts.
- Inspected the three Task 2 implementation/test files directly.  No
  implementation changes were made during this review.
- Ran `python -m unittest tests.test_subscriber_store -v`: **7 tests passed**.
- Confirmed the lifetime gap with a read-only Python probe: a session with
  `created_at=2026-08-01T00:00:00Z` and
  `expires_at=2026-09-01T00:00:00Z` (31 days) is accepted and returned by
  `get_session` while the subscriber is active.

## Findings

### Important — release-blocking

1. **The local store does not enforce the required 30-day absolute session
   lifetime.**

   - **File/line:** `market_briefing/subscriber_local_store.py:82-90`
   - **Impact:** `create_session` accepts any timezone-aware `expires_at` in
     the immutable model.  A trusted-but-buggy Core path or later Firestore
     adapter integration can therefore persist a 31-day (or much longer)
     session.  `get_session` correctly respects the supplied expiry, but that
     merely turns the arbitrary expiry into the authorization boundary.  This
     violates the plan's mandatory 30-day absolute expiry policy and can
     extend protected-content access beyond the approved duration.
   - **Fix:** Validate the duration before storing: require the expiry to be
     exactly the approved 30-day absolute expiry derived from `created_at`
     (or have the Core pass an explicitly policy-derived expiry and reject any
     value later than `created_at + timedelta(days=30)`, if shorter server
     expiry is intentionally supported).  Add deterministic tests for a
     31-day session rejection and a 30-day boundary denial.
   - **Release-blocking:** **Yes.**

### Minor — not release-blocking

1. **The tests do not exercise several fail-closed branches that the code
   implements.**

   - **File/line:** `tests/test_subscriber_store.py:34-52,77-91,112-129`
   - **Impact:** The suite verifies wrong-HMAC, consumed and expired invites;
     session status suspension; session expiry; and basic listing bounds.
     It does not assert rejection of a pre-revoked invite, rejection when the
     subscriber's `access_expires_at` (rather than the session) has elapsed,
     rejection for `SUSPENDED`/`REVOKED` invite consumers, or filtering of
     revoked/epoch-stale entries from the subscriber-scoped list.  The present
     implementation covers these branches, but regressions would not be
     caught by the focused suite.
   - **Fix:** Add deterministic tests using the injected clock and immutable
     model copies for each branch above.  Also add the 30-day duration tests
     from the Important finding.
   - **Release-blocking:** No, once the lifetime enforcement defect is fixed.

### None — verified requirements

- **Protocol / Core / Firestore compatibility:** `StoredSession` keeps the
  HMAC alongside the private session record for Core verification, while the
  public-facing listing returns only `SubscriberSession` records.  The
  protocol contains only subscriber-scoped listing and bounded `limit` is
  enforced at `1..100` (`subscriber_store.py:14-44`,
  `subscriber_local_store.py:142-164`).
- **Invite safety:** creation requires a well-formed injected HMAC; consume
  compares HMAC, consumed/revoked state, expiry, and active/unexpired account
  under one `RLock`, then records `consumed_at` before unlocking
  (`subscriber_local_store.py:50-80`).  The concurrency test has exactly one
  successful consumer (`tests/test_subscriber_store.py:54-75`).
- **Session safety:** protected reads fail closed for missing session,
  explicit session revocation, expiry, stale epoch, missing subscriber,
  non-ACTIVE status, and elapsed account access (`subscriber_local_store.py:92-108`).
  The same current-time checks apply to listing (`142-164`).
- **Atomic revocation/epoch:** all-session revocation increments the epoch and
  stamps active records under the same lock; independent epoch invalidation is
  also lock-protected (`122-140,172-175`).
- **Durable HMAC/key contract and secret handling:** Task 2 stores only the
  caller-injected 64-hex HMAC and carries `key_id` in the Task 1 immutable
  invite/session records.  It creates no secret/key, uses no process-local
  durable secret, and emits no logs or raw secrets
  (`subscriber_local_store.py:18,25-31,50-56,82-90`; Task 1
  `subscriber_tokens.py:16-35,38-78`).
- **Scope:** The reviewed Task 2 files make no external API, Telegram,
  deployment, recommendation, `publication_package.v1`, or
  `final_briefing.parts` changes.  The supplied no-Git review package lists
  only the Task 2 store/test files as implementation changes.
