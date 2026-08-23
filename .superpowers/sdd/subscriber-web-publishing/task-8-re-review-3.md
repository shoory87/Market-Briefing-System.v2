# Task 8 final scoped re-review 3 — subscriber web presentation

## Release status

**BLOCKED — do not release Task 8 as complete.**

The ordinary Web-route failures fixed in the follow-up now use the generic
semantic error shell, and the fake typed-reader test proves that the Web route
can render `withdrawn.html` with HTTP 410.  Two production-contract gaps
remain: FastAPI request-validation failures still bypass the error shell, and
the real Core/Core-HTTP-client path cannot produce the typed withdrawn reader
outcome.  Consequently the required “all request-bound failures” and
“typed Core withdrawn outcome reaches the Web” claims are not yet met.

## Verification performed

- Re-read the Task 8 brief, approved subscriber-web plan, prior review and
  re-review packages, and the error/withdrawal fix report.
- Inspected the current Web routes/app, Core routes, Core HTTP client, reader
  sanitizer, templates/static assets, and focused Web/Core/SEO/security tests.
- Confirmed directly that an app-host request-validation failure (`GET /app?page=not-an-int`)
  returns HTTP 400, `text/plain`, body `invalid_request`, and no semantic error
  document.
- Ran:

  ```text
  python -m unittest tests.test_subscriber_seo_accessibility tests.test_subscriber_web tests.test_subscriber_security_headers tests.test_subscriber_core -v
  python tests/subscriber_web_browser_smoke.py
  python -m py_compile market_briefing\subscriber_html.py market_briefing\subscriber_core_routes.py market_briefing\subscriber_core_client.py market_briefing\subscriber_web_app.py market_briefing\subscriber_web_routes.py
  ```

  Result: **40 tests passed** and compilation passed. Playwright is unavailable;
  the smoke explicitly used the TestClient fallback and reported zero fake
  external calls. Only existing FastAPI/Starlette Python 3.14 deprecation
  warnings were emitted.

## Important

1. **Request-validation failures still bypass `error.html`.**
   - Location: `market_briefing/subscriber_web_app.py:30-32`.
   - The `RequestValidationError` handler returns a bare `invalid_request`
     text response. This is a request-bound Web failure, not the deliberate
     host-boundary fallback in the middleware. For example, a malformed
     `/app?page=` value reaches this handler and lacks the required Korean,
     landmarked, `aria-live` error shell.
   - The response is safe and generic; the app-host middleware continues to
     add `private, no-store` and `noindex, nofollow, noarchive`. Nevertheless,
     it fails the package requirement that all request-bound failures render
     the safe error template.
   - Fix: render `error.html` from the validation exception handler using the
     supplied `Request`, preserving HTTP 400 and existing middleware headers;
     add a regression test for invalid query/form input that asserts the safe
     shell and no reflected rejected input. Keep unknown/incorrect-host
     middleware responses as generic boundary fallbacks.

2. **The typed withdrawn view is reachable only through a fake Core, not the real Core contract.**
   - Locations: `market_briefing/subscriber_core_routes.py:142-147,
     230-232`; `market_briefing/subscriber_core_client.py:42-47,100-104`.
   - Core's protected release resolver rejects every state other than
     `PUBLISHED` as generic HTTP 404. The HTTP client treats every non-2xx
     response as `CoreClientError`, and its successful HTML response is always
     wrapped as `ReaderPayload(..., withdrawn=False)`. It neither receives nor
     decodes a typed withdrawal disposition. Therefore a real withdrawn
     release becomes generic 404; it can never reach the Web route's
     `payload.withdrawn` branch and `withdrawn.html`/410.
   - This correctly keeps missing and unauthorized protected resources
     indistinguishable generic 404s, but it does not fulfil the required typed
     Core-withdrawn outcome. The present test subclasses `FakeCore` and
     directly returns `ReaderPayload(withdrawn=True)`, so it does not exercise
     the production Core/Web boundary.
   - Fix: define a narrow authenticated Core-to-Web typed withdrawn outcome
     that is distinguishable only after successful session authorization; have
     `SubscriberCoreHttpClient.read_report()` validate and map it to the typed
     `ReaderPayload`, while retaining generic 404 for missing/unauthorized.
     Add an in-process Core-to-HTTP-client-to-Web regression proving 410 for a
     withdrawn release and matching generic 404 bodies/statuses for missing
     and unauthorized reads.

## Minor

1. The optional browser path still intentionally invokes the TestClient
   fallback even if Playwright is installed, so computed geometry, actual focus
   rendering, and console checks remain unverified. This is accurately reported
   and does not affect the two contract blockers above.

## None observed

- All ordinary Web route failure call sites that have a `Request` now pass it
  to `_generic_error`; their generic response uses `error.html` without
  reflecting IDs or Core exception details. Protected cache/robots headers are
  retained by middleware.
- The route-level `ReaderPayload.withdrawn` branch selects `withdrawn.html`
  and HTTP 410, while its missing session, invalid ID, Core failure, and
  mismatched version paths remain generic 404 error pages.
- The only `|safe` reader value is the `SafeReaderHtml` result of the strict
  sanitizer. Its hostile-markup regression remains passing.
- Invite handling retains fragment-only acquisition, immediate URL-fragment
  clearing, closure-only token storage, and same-origin POST/clean redirect;
  no token input is present in the template.
- Typed sitemap filtering, approved-cover-only OG/Twitter image metadata,
  44px inline-flex targets, contrast declarations, and existing CSP/referrer/
  nosniff/XFO/permissions/HSTS/cache/robots boundaries remain intact.
- The focused fake-only checks made no GCP, Telegram, email, payment, or other
  external calls. `NO_GIT` retained; no deployment or production mutation was
  performed.
