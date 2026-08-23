# Task 8 final scoped re-review 2 — subscriber web presentation

## Release status

**BLOCKED — do not release Task 8 as complete.**

The prior Important security and accessibility fixes remain effective, and the
focused fake-only suite passes.  However, the requested error/withdrawal
presentation fix is incomplete: only the protected HTML reader supplies the
request object necessary to render the semantic error template.  Other generic
Web failures, including missing-cookie protected pages and invalid public IDs,
still return a bare text response; `withdrawn.html` has no reachable route.
This does not expose an identifier or Core error detail, but it fails the
approved Task 8 requirement that generic error/withdrawal views use the safe,
accessible presentation shell.

## Verification performed

- Re-read `task-8-review.md`, `task-8-re-review.md`,
  `task-8-re-review-package-2.md`, `task-8-fix-report.md`, the approved Task 8
  brief, and the Task 8 section of
  `docs/superpowers/plans/2026-08-01-subscriber-web-publishing.md`.
- Inspected current Web/Core wiring, reader sanitizer, all templates/static
  assets, security middleware, SEO/accessibility tests, and browser-smoke
  script.
- Ran:

  ```text
  python -m unittest tests.test_subscriber_seo_accessibility tests.test_subscriber_web tests.test_subscriber_security_headers tests.test_subscriber_core -v
  python tests/subscriber_web_browser_smoke.py
  python -c "import importlib.util; print('playwright_installed='+str(importlib.util.find_spec('playwright') is not None))"
  ```

  Result: **39 tests passed**.  Playwright is not installed; the smoke
  explicitly used the TestClient fallback and reported zero fake
  network/GCP/Telegram/email/payment calls.  Only existing FastAPI/Starlette
  Python 3.14 deprecation warnings were emitted.

## Important

1. **Generic error/withdrawal template wiring remains incomplete.**
   - `market_briefing/subscriber_web_routes.py:69-73` can render `error.html`
     or `withdrawn.html` only when passed a `Request`, but nearly every failure
     call site omits it.  The reader route is the sole repaired path
     (`:139-142`).  For example, `/app` without a session and
     `/reports/{id}/pdf` without a session still return the bare
     `not_found` text response; invalid public IDs do as well.  The global
     validation/host failures in `subscriber_web_app.py` are also bare text.
   - `withdrawn.html` is unreachable: no Web route invokes `_generic_error`
     with status 410, and Core intentionally maps withdrawn/unavailable
     releases to generic failure.  It is therefore still a dead presentation
     asset.
   - The responses remain generic and retain their protected `no-store` /
     `noindex` middleware boundary, so no existence oracle or internal-detail
     leak was observed.  Nevertheless, this is an approved Task 8 semantic
     accessibility requirement, not merely cosmetic.  Pass `request` to the
     relevant generic-render paths (and use a single safe exception/host
     handler), then define and test a safe reachable withdrawal presentation
     policy without distinguishing unauthorized/missing protected resources.

## Minor

1. **The deterministic accessibility test checks declarations, not rendered
   geometry.**  It correctly calculates contrast from the declared light
   (`#075985` on `#ffffff`) and dark (`#fbbf24` on `#0f172a`) color pairs and
   checks the `44px` rule.  The implementation is materially improved because
   anchors are `inline-flex`; nevertheless, no browser-computed target/focus
   assertion is possible in the current no-Playwright environment.

2. **The smoke fallback is candid but remains a fallback even if Playwright is
   installed.**  It explicitly reports that overflow/console behavior is not
   browser-observable, uses no listener, and performs no external calls.  Its
   optional-Playwright branch intentionally calls the same TestClient checks.
   This is honest and safe, but it is not the requested actual browser pass.

## None observed

- **Reader sanitizer:** the only `|safe` reader value is the dedicated
  `SafeReaderHtml` result from `sanitize_reader_html()`.  Its constrained tag
  and attribute allowlist escapes text/attributes and removes scripts, event
  attributes, JavaScript/data URLs, images, iframes, styles, SVG, and MathML.
  The hostile-Core regression passes.
- **Invite-token handling:** the invite page has no token field.  The fragment
  is copied to a closure, cleared with `history.replaceState`, supplied to
  `FormData` only at submission, and set to `null` before awaiting the
  same-origin POST/clean redirect.  No token is rendered in the page or
  redirect.
- **Sitemap:** Web calls the typed `load_public_sitemap()` Core contract; Core
  filters bounded recent entries to `PUBLISHED` supported weekly/monthly
  releases.  The client validates `PublicTeaser` entries and Web escapes XML
  URL periods.  No hard-coded issue ID remains.
- **Cover metadata:** the public teaser emits escaped `og:image` and
  `twitter:image` only when the typed public teaser has its approved
  `cover_url`; both use that approved-field value and no protected/internal
  fields are placed in the tags.
- **Focus/targets:** links are `inline-flex` and `a, button, input, select`
  declare `min-height: 44px`.  The deterministic contrast calculation passes
  at >=3:1 for the declared light/dark focus colors.
- **Security/publication boundary:** public/protected host routing, cache and
  robots directives, CSP/referrer/nosniff/XFO/permissions/HSTS behavior,
  ordinary Jinja escaping, and fake-only zero-external-call behavior remain
  intact.

`NO_GIT` retained.  No deployment, external call, secret access, or production
state mutation was performed.
