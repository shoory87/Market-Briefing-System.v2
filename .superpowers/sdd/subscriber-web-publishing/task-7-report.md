# Task 7 report — public Subscriber Web and host/cookie boundary

Status: local fake-only implementation complete.

## Changed files

- `market_briefing/subscriber_web_app.py`: dependency-injected FastAPI factory, explicit public/app host boundary, generic validation failures, security headers, cache/robots policy, and conditional HSTS.
- `market_briefing/subscriber_web_routes.py`: public teaser-only routes, fragment-based invite exchange, host-only secure session cookie, protected reader/library/session/activity routes, safe PDF response, and logout.
- `market_briefing/subscriber_core_client.py`: bounded Core transport contract with injected Core-audience service-token provider; browser session travels only in `X-Core-Session`.
- `market_briefing/subscriber_core_routes.py`: narrow Task 6 wire-compatibility amendment for cookie-only invite handoff metadata, typed teaser/library responses, and bounded own-session list/revoke routes.
- `tests/test_subscriber_web.py`: local fake Core coverage for host separation, exchange/cookie/clean redirect, protected reads, safe PDF, filter bounds, service-token separation, and zero external-call counters.
- `tests/test_subscriber_security_headers.py`: cache, robots, CSP, Referrer, frame, nosniff, permissions, HSTS, and fragment-script-hash coverage.

## TDD evidence

The initial focused test command was red because the Web factory module did not exist:

```text
ModuleNotFoundError: No module named 'market_briefing.subscriber_web_app'
```

The fragment CSP test was separately added and observed red before the narrowly scoped static-script hash was installed:

```text
AssertionError: "script-src 'sha256-Bd7TGD+7QORTA87WVC2hsyflpBUjKE2wv89ZJOrj/AI='" not found
```

## Verification

Commands run:

```text
python -m unittest tests.test_subscriber_web tests.test_subscriber_security_headers tests.test_subscriber_core tests.test_subscriber_failure_injection tests.test_subscriber_store tests.test_subscriber_audit tests.test_subscriber_publication -v
python -m py_compile market_briefing\subscriber_core_app.py market_briefing\subscriber_core_routes.py market_briefing\subscriber_web_app.py market_briefing\subscriber_web_routes.py market_briefing\subscriber_core_client.py
```

Exact final test result:

```text
Ran 80 tests in 0.872s

OK
```

The test command emitted known Python 3.14 FastAPI/Starlette `asyncio.iscoroutinefunction` deprecation warnings and one Starlette TestClient per-request-cookie deprecation warning; no test failed. `py_compile` exited 0.

## Core/Web wire amendment

- Core now returns only `session_expires_at` metadata alongside its `Set-Cookie`; it never returns a raw session token in JSON. The Web client reads the exact named Core cookie from response headers and then writes its own host cookie.
- Core teaser and library responses now satisfy the Web's strict `PublicTeaser` and `LibraryPage` contracts, including bounded filters/paging and URL-encoded client query handling.
- Core now exposes bounded current-subscriber session listing and same-subscriber named-session revocation. Tests prove one subscriber cannot list or revoke another subscriber's session.
- A local in-process `TestClient` transport verifies real Core cookie/header parsing and typed teaser/library parsing. It does not use a network connection, credentials, or external service.

## Read-state and expiry hardening amendment

- `SubscriberReadState` is an explicit Core dependency with subscriber-scoped `is_read` and `mark_read` operations. `kind=unread` now excludes only releases read by the current subscriber; a read-state failure returns unavailable rather than treating a release as unread.
- Core marks a release read only after `authorize_protected_delivery` returns authorized. A subsequent read-state write failure prevents bytes from being returned; no unaudited delivery is introduced.
- The Core HTTP client accepts session metadata only when it is timezone-aware, strictly in the future, and no more than 30 days ahead of its injected deterministic clock.
- In-process transport coverage now exercises own-session list/revoke success and cross-subscriber revoke rejection, in addition to typed cookie/teaser/library parsing and query encoding.

## Safety evidence

- Tests inject only `FakeCore`, fake service-token provider, and fake HTTP transport. They record zero network, GCP, Telegram, email, and payment counters.
- No default credentials, Google token endpoint, Core network request, GCS/Firestore/audit access, deployment, DNS, external send, or real subscriber data is used.
- `X-Core-Caller` receives the Core-audience service ID token and `X-Core-Session` receives the browser session independently; the session cannot become the service credential.
- The opaque `__Host-msn_subscriber_session` cookie is Secure, HttpOnly, SameSite=Strict, Path=/, expiry-bounded, never supplied a Domain attribute, and exchange is no-store.
- Public and protected hosts fail closed. Protected failures are generic and do not return reader/PDF bytes; PDF content disposition derives only from the bounded public-version route ID.
- The invite token is read from `location.hash`, is not placed in redirects or errors, and the only inline fragment reader script is covered by an exact CSP hash.

## Task 8 handoff

Task 7 uses intentionally minimal inline HTML renderers. Task 8 can replace those with Jinja templates/static assets without changing route paths, host separation, Core client contracts, cookie behavior, headers, or response cache policy.

NO_GIT
