# Task 8 report — templates, library UX, SEO, and accessibility checks

Status: local fake-only implementation complete.

## Changed files

- Added the eight reviewable Jinja templates in `market_briefing/subscriber_templates/` for the public teaser, library, reader, invite, withdrawal, generic error, sessions, and activity pages.
- Added `subscriber.css`, `subscriber_auth.js`, and `brand-cover.svg` in `market_briefing/subscriber_static/`.
- Updated only Task 7 Web presentation wiring in `subscriber_web_app.py` and `subscriber_web_routes.py`: static mount, package-local Jinja lookup, semantic template responses, and the existing host/cache/robots/CSP boundary retained.
- Added `tests/test_subscriber_seo_accessibility.py` and `tests/subscriber_web_browser_smoke.py`.

## TDD evidence

The new accessibility/SEO suite was added before renderer/static implementation and was observed red because the minimal inline renderers had no static asset, sitemap entry, semantic landmark structure, skip link, or Jinja document metadata.

Initial result: `Ran 4 tests ... FAILED (failures=4)`.

The initial failures were the expected missing feature signals:

```text
AssertionError: 'history.replaceState' not found in 'not_found'
AssertionError: 'href="#main-content"' not found in '<!doctype html><main>...'
AssertionError: 'briefings/weekly/2026-08-01' not found in "<?xml version='1.0'?><urlset></urlset>"
AssertionError: ('html', {'lang': 'ko'}) not found in [('main', {}), ...]
```

## Verification

Command:

```text
python -m unittest tests.test_subscriber_web tests.test_subscriber_security_headers tests.test_subscriber_seo_accessibility -v
python tests/subscriber_web_browser_smoke.py
python -m py_compile market_briefing\subscriber_web_app.py market_briefing\subscriber_web_routes.py tests\test_subscriber_seo_accessibility.py tests\subscriber_web_browser_smoke.py
```

Exact final command outcome:

```text
Ran 17 tests in 0.482s

OK
Playwright unavailable; TestClient fallback passed: 375/768/1280, light/dark, no-overflow CSS markers, no-console contract not browser-observable, zero external calls.
```

`py_compile` exited 0. The unittest run emitted only known Python 3.14 FastAPI/Starlette `asyncio.iscoroutinefunction` deprecation warnings and Starlette per-request-cookie deprecation warnings; no test failed.

## Safety and handoff notes

- Tests use only the existing deterministic `FakeCore` and `TestClient`; fake network, GCP, Telegram, email, and payment counters remain zero.
- Public metadata is allowlisted to title, summary, KST date, type, cover, canonical URL, and Article JSON-LD fields. Tests reject internal hash/QA/manifest/session labels and investment-instruction text.
- Protected templates retain `private, no-store` and `noindex, nofollow, noarchive`; no canonical is rendered there. The reader offers accessible HTML first and a bounded PDF link.
- Invite JavaScript reads the URL fragment, populates the form-only hidden token, clears the fragment with `history.replaceState`, and the established POST endpoint retains its clean server redirect.
- No screenshot/output path was generated. Playwright is not installed, so actual browser layout/console inspection remains a later environment handoff risk; the local fallback explicitly covers CSS responsive/reduced-motion markers, route results, themes as request variants, and zero external calls.

NO_GIT

## Review follow-up verification

- Added the `SafeReaderHtml` sanitizer boundary; hostile Core markup regression proves script tags, event attributes, JavaScript URLs, and data URLs are removed before the only template `|safe` use.
- Invite exchange now holds the fragment token only in a JavaScript closure, clears the fragment, uses `fetch` plus `FormData`, then discards the closure value before clean redirect. CSP now honestly permits only same-origin scripts.
- Sitemap now requests typed recent public entries from Core and emits only weekly/monthly entries returned by that bounded Core method.
- Added real 44px inline-flex link targets and light/dark focus color rules.

Follow-up command output:

```text
Ran 36 tests in 1.915s

OK
Playwright unavailable; TestClient fallback passed: 375/768/1280, light/dark, no-overflow CSS markers, no-console contract not browser-observable, zero external calls.
```

The same known Python 3.14 FastAPI/Starlette deprecation warnings were emitted; `py_compile` exited 0.
