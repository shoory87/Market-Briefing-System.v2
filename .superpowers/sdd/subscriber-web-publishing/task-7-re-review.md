# Task 7 scoped re-review — Core/Web wire fixes

## Release status

**BLOCKED — one Important functional mismatch remains.**

The prior Core/Web wire incompatibilities are resolved in the current working
tree: the invite handoff is cookie-only with expiry metadata, teaser/library
payloads match the Web models, and Core now has bounded own-session list and
named-revoke endpoints.  The `unread` library filter, however, deterministically
removes every item and has no read-state source.  It therefore cannot implement
the approved unread filter and should not be released as complete.

## Important findings

### I1 — `unread` always returns an empty library

- **Location:** `market_briefing/subscriber_core_routes.py:253-259`
- **Evidence:** The candidate loop executes `continue` whenever
  `kind == "unread"`, independently of the release, subscriber, or activity
  state.  The route has no read-state lookup at all.
- **Impact:** `GET /core/library?kind=unread` can never return an unread
  briefing.  This violates the required weekly/monthly/unread filtering
  contract and makes the corresponding Web UX non-functional.
- **Required resolution:** Define the approved per-subscriber read-state
  boundary (or explicitly remove/defer this filter in the approved contract),
  implement it in Core, and add tests showing a subscriber's unread set is
  correctly included while read items and another subscriber's state are not.

## Minor findings

### M1 — Handoff/client boundary lacks negative expiry-bound tests

- **Locations:** `market_briefing/subscriber_core_client.py:52-61`,
  `tests/test_subscriber_web.py:137-165`
- **Evidence:** Core currently issues an exactly 30-day expiry and the
  in-process test accepts it, but the HTTP client accepts any timezone-aware
  `session_expires_at` from a successful Core response and does not test past
  or over-maximum metadata.  Web derives its browser cookie lifetime directly
  from that value.
- **Recommendation:** Validate the explicit 30-day maximum and a future
  expiry at the handoff boundary, then add malformed/past/over-limit response
  tests.  This is defense in depth rather than a mismatch with the current
  Core implementation.

### M2 — The real-transport integration test omits session list/named revoke

- **Locations:** `tests/test_subscriber_web.py:137-165`,
  `tests/test_subscriber_core.py:189-200`
- **Evidence:** Core unit coverage proves same-subscriber scoping and named
  revoke.  The in-process `SubscriberCoreHttpClient` test exercises exchange,
  teaser, library, and query encoding, but not `load_sessions()` or
  `revoke_session()` through the actual HTTP client path.
- **Recommendation:** Extend that local-only transport test to list and revoke
  a same-subscriber session, reject a cross-subscriber target, and retain zero
  external-call counters.

## None / verified controls

- Invite exchange reads only the named `__Host-msn_subscriber_session` from
  `Set-Cookie`; Core returns only `session_expires_at` metadata, never a raw
  token JSON field.  The Web writes its own host-only Secure, HttpOnly,
  SameSite=Strict, `Path=/` cookie with bounded expiry and redirects cleanly to
  `/app`.
- Core teaser and library outputs satisfy the strict `PublicTeaser` and
  `LibraryPage` shapes.  Core bounds `kind`, `page`, and `query`; the HTTP
  client URL-encodes query text.  Invalid typed teaser payloads become generic
  client/Web-safe failures.
- `GET /core/sessions` is limited to 100 current-subscriber sessions, and
  `POST /core/sessions/{session_id}/revoke` verifies that the target belongs to
  the caller's subscriber.  Cross-subscriber revocation returns a generic 404.
- Browser session material is forwarded only in `X-Core-Session`; the injected
  Core-audience service credential is independently supplied in
  `X-Core-Caller`.
- Host separation, cookie authentication for protected routes, generic failure
  behavior, protected no-store/noindex headers, secure PDF filename derivation,
  fragment-only invite token handling, and security headers remain intact.

## Verification

Executed locally with deterministic fakes/TestClient only:

```text
python -m unittest tests.test_subscriber_web tests.test_subscriber_security_headers tests.test_subscriber_core tests.test_subscriber_failure_injection tests.test_subscriber_store -v
Ran 50 tests in 2.773s
OK
```

Only known FastAPI/Starlette Python 3.14 deprecation warnings were emitted.
The reviewed tests use in-process transports and fake services; no network,
GCP, Telegram, email, payment, or other external call was made.

NO_GIT
