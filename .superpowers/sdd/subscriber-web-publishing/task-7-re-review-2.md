# Task 7 final scoped re-review -- read-state and expiry hardening

## Release status

**PASS -- Task 7 is releasable for the Task 8 handoff.**  No Important
functional, authorization, protected-byte, host/cookie, or external-boundary
regression was found in the current `NO_GIT` working tree.

## Important findings

**None.**

The prior unread mismatch is resolved.  `SubscriberReadState` is an explicit
Core dependency, and `GET /core/library?kind=unread` looks up each eligible
weekly/monthly release using the authenticated session's subscriber ID.  It
excludes only that subscriber's previously read issues, preserves another
subscriber's unread set, and returns 503 when the read-state dependency is
unavailable.

Protected HTML/PDF delivery builds and authorizes the audit event before
`mark_read`.  A read-state write failure returns 503 before the response is
constructed, so protected bytes are not returned.  This preserves the required
fail-closed behavior after the audit authorization boundary.

`SubscriberCoreHttpClient.exchange_invite()` parses only the named Core
handoff cookie and rejects absent, past, naive, or more-than-30-day expiry
metadata against its injected clock before yielding `SessionCookie` to Web.

The actual in-process Core transport covers the cookie handoff, typed teaser
and library responses, URL encoding, own-session listing, named same-subscriber
revocation, and cross-subscriber revoke rejection.  Core still scopes session
enumeration to the authenticated subscriber and limits it to 100 entries.

## Minor findings

### M1 -- Add an explicit naive-expiry regression vector

The client implementation explicitly rejects a naive `session_expires_at`, but
`test_exchange_rejects_invalid_past_and_over_limit_expiry_metadata` currently
tests malformed, past, and over-30-day strings rather than a parseable naive
timestamp.  This is a non-blocking test-evidence gap; the production check is
present and fail-closed.  Add a value such as `NOW.replace(tzinfo=None).isoformat()`
to make that contract durable.

## None / retained controls

- Cookie-only invite handoff contains no raw session-token JSON field; Web
  writes its own host-only Secure, HttpOnly, SameSite=Strict cookie after
  validation.
- Service ID token and browser session remain separate in `X-Core-Caller` and
  `X-Core-Session`.
- Public/app host separation, protected no-store/noindex responses, generic
  protected failures, safe PDF filename handling, fragment-only invite token
  capture, and response security headers remain intact.
- Focused tests use FastAPI/TestClient and deterministic fake services only;
  no network, GCP, Telegram, email, payment, publication, or Git action was
  performed.

## Verification

Executed locally:

```text
python -m unittest tests.test_subscriber_web tests.test_subscriber_security_headers tests.test_subscriber_core tests.test_subscriber_failure_injection tests.test_subscriber_store -v
Ran 53 tests in 1.056s
OK
```

Only known FastAPI/Starlette Python 3.14 deprecation warnings were emitted.

NO_GIT
