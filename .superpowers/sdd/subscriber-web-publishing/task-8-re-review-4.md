# Task 8 final scoped re-review 4 -- Core/Web disposition fixes

## Release status

**READY for the Task 8 scoped release.** No Important release blocker was
found in the requested Core/Web disposition changes. The two blockers recorded
in re-review 3 are resolved: request-validation failures now use the safe
semantic error page, and the authenticated known-withdrawn outcome now crosses
the Core HTTP client and reaches the Web 410 withdrawal page. `NO_GIT` remains
in effect.

## Verification performed

- Re-read the approved Task 8 brief and subscriber-web implementation plan,
  the original review, re-reviews 2 and 3, re-review package 4, and the fix
  report.
- Inspected the current Web app/routes, Core routes, HTTP client, reader
  sanitizer, templates/static assets, and focused Web/Core/SEO/security tests.
- Ran:

  ```text
  python -m unittest tests.test_subscriber_seo_accessibility tests.test_subscriber_web tests.test_subscriber_security_headers tests.test_subscriber_core -v
  python tests/subscriber_web_browser_smoke.py
  python -m py_compile market_briefing\subscriber_html.py market_briefing\subscriber_core_routes.py market_briefing\subscriber_core_client.py market_briefing\subscriber_web_app.py market_briefing\subscriber_web_routes.py
  ```

  Result: **41 tests passed**, browser smoke passed through its declared
  TestClient fallback, and compilation succeeded. Playwright is not installed.
  The only emitted messages were existing FastAPI/Starlette Python 3.14 and
  TestClient cookie deprecation warnings.
- Ran an additional local in-process Core -> HTTP client -> Web proof using a
  valid session and a known `WITHDRAWN` release. It verified the bounded Core
  JSON disposition has no protected HTML bytes, the HTTP client maps it to the
  typed withdrawn payload, Web returns `withdrawn.html` with HTTP 410 and
  protected cache/robots headers, and missing/unauthenticated reads remain
  generic 404. The same proof exercised a malformed app query and confirmed
  `error.html` at HTTP 400 with no reflected rejected input and preserved CSP
  and private-cache headers.

## Important

None.

## Minor

1. Playwright is unavailable in this environment, so the browser smoke uses
   its documented TestClient fallback. It cannot observe rendered geometry,
   focus behavior, or browser console output. The fallback passes its declared
   375/768/1280, light/dark, CSS-marker, and zero-external-call checks. This is
   not a release blocker under the approved fallback policy; run the actual
   browser assertions when Playwright is available.

## None observed

- `RequestValidationError` is handled in `subscriber_web_app.py` by rendering
  `error.html` with HTTP 400. The handler ignores exception details, so invalid
  query/form values are not reflected. App-host middleware still supplies CSP,
  referrer, nosniff, XFO, permissions, HSTS, `private, no-store`, and
  `noindex, nofollow, noarchive` headers.
- Core authenticates the service caller and session before checking release
  state. Only known recent `WITHDRAWN`/`WITHDRAWING` releases return the exact
  bounded disposition `{\"public_version_id\": version, \"withdrawn\": true}`;
  this path does not read the protected asset or create an access audit.
  Missing, invalid, unauthorized, expired, or non-published cases remain
  generic 404 failures.
- The HTTP client accepts only the exact authenticated withdrawn disposition
  for the requested version; malformed JSON responses fail closed. The Web
  report and PDF routes render the generic withdrawal template at 410 only for
  that typed result, without putting the version identifier in the page.
- The reader remains limited to `SafeReaderHtml` from the strict allowlist
  sanitizer; hostile markup regression passes. Invite handling retains
  fragment-only acquisition, immediate fragment clearing, closure-only token
  storage, and a same-origin clean redirect.
- Typed public sitemap filtering, public-only SEO/OG fields, accessibility
  landmarks/contrast/44px declarations, protected cache/robots policy, and
  CSP/referrer/nosniff/XFO/permissions/HSTS boundaries remain intact.
- The focused fake/local verification made no GCP, Telegram, email, payment,
  or other external calls. No deployment, real-data access, Git operation, or
  source edit was performed by this review.
