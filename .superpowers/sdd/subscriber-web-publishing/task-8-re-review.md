# Task 8 scoped re-review — subscriber web publishing

## Release status

**PASS WITH MINOR FOLLOW-UP — the four prior Important release blockers are resolved.**

The current local implementation now has an explicit reader sanitization boundary,
does not put the invite token in a form control, obtains sitemap data from the
typed Core allowlist, and implements real 44px controls with focus colors that
meet the 3:1 indicator threshold on the declared light and dark surfaces.
No external-service path was invoked by the fake-only verification. The remaining
items are presentation/verification debt, not a public/protected content-boundary
or authorization bypass.

## Verification performed

- Re-read the Task 8 brief, initial independent review, re-review package,
  follow-up report, approved design, implementation plan, and current Core/Web
  route, client, template, static, and test wiring.
- Inspected the only reader `|safe` use, `subscriber_html.py`, invite markup and
  script, public sitemap Core endpoint and Web XML rendering, CSS focus/target
  rules, generic error routing, public social metadata, CSP, and browser smoke.
- Ran:

  ```text
  python -m unittest tests.test_subscriber_core tests.test_subscriber_web tests.test_subscriber_security_headers tests.test_subscriber_seo_accessibility -v
  python tests/subscriber_web_browser_smoke.py
  python -m py_compile market_briefing\subscriber_html.py market_briefing\subscriber_core_client.py market_briefing\subscriber_core_routes.py market_briefing\subscriber_web_app.py market_briefing\subscriber_web_routes.py tests\test_subscriber_seo_accessibility.py tests\subscriber_web_browser_smoke.py
  python -c "import importlib.util; print('playwright_installed='+str(importlib.util.find_spec('playwright') is not None))"
  ```

  Result: **36 tests passed**, `py_compile` passed, and Playwright is not
  installed. The smoke explicitly used its TestClient fallback and reported zero
  fake network/GCP/Telegram/email/payment calls. Known FastAPI/Starlette Python
  3.14 deprecation warnings occurred but did not fail verification.
- Independently calculated the CSS focus-outline contrast ratios from the actual
  declared color pairs: `#075985` on `#ffffff` is **7.56:1**, and `#fbbf24` on
  `#0f172a` is **10.69:1**.

## Important

**None observed.**

1. **Strict reader boundary — resolved.** `subscriber_web_routes.py` calls
   `sanitize_reader_html(payload.html)` immediately before the only reader
   template `|safe` use. `subscriber_html.py` creates the dedicated
   `SafeReaderHtml` result by allowing only a constrained semantic tag/attribute
   set; it escapes text/attribute values, strips event attributes, and permits
   only relative, `http`, `https`, or `mailto` anchor URLs. Scripts, styles,
   iframes, embeds, SVG/MathML, JavaScript URLs, data URLs, and unsupported
   markup are removed. The hostile-Core regression confirms the preserved safe
   paragraph and removal of script/event/JavaScript/data content.

2. **Invite DOM/token clearing — resolved.** The invite template has no hidden
   or named token input. The script takes the fragment into a closure, calls
   `history.replaceState` before exchange, sends it through `FormData` only on
   submit, and assigns `token = null` before awaiting the response. Neither the
   server-rendered invite page nor the clean redirect reflects the token.

3. **Typed, eligible sitemap — resolved.** Web calls the bounded
   `load_public_sitemap()` contract. Core's `/core/public-sitemap` enumerates
   its bounded recent list and includes only `PUBLISHED`, recent, supported
   weekly/monthly releases. The Web client validates every entry as a
   `PublicTeaser`; XML URL periods are escaped. The focused suite exercises
   weekly/monthly typed entries, while the Core endpoint implements the
   published/recent filtering rather than hard-coding an issue ID.

4. **Target size/focus contrast — resolved in implementation.** Links are
   `inline-flex` with `min-height: 44px`, and buttons/inputs/selects also have a
   44px minimum; the CSS establishes an actual minimum box size rather than the
   old inline-only declaration. The measured focus colors exceed 3:1 on their
   light/dark surfaces. See the Minor verification-coverage item for the absent
   automated computed-style assertion.

## Minor

1. **Withdrawal and generic error templates remain unwired.**
   `withdrawn.html` and `error.html` exist but `_generic_error()` still returns
   bare `not_found`/`invalid_request` text for public and protected failures.
   This is generic and does not create an existence oracle or leak Core details,
   but it does not provide the specified semantic/accessibility shell. Route
   generic failures through a safe template while preserving indistinguishable
   authorization/not-found behavior and the existing status codes.

2. **Public social metadata still lacks the approved cover image.**
   `public_teaser.html` uses `cover_url` for the visible image and JSON-LD but
   has neither `og:image` nor a Twitter image tag. Add escaped cover metadata
   only when a public teaser exists and add a field-allowlist regression test.

3. **Accessibility evidence is partly manual/static rather than deterministic
   test coverage.** The current CSS values do meet the measured contrast and
   controls have real 44px minimum sizes, but tests only search CSS strings;
   they do not calculate contrast or assert computed geometry. Add a small
   deterministic color/size regression (or an actual browser computed-style
   assertion) so a future color/rule change cannot silently regress this gate.

4. **Playwright fallback is candid but not a browser pass.** The smoke correctly
   says that Playwright is unavailable and that no-console/layout behavior is
   not browser-observable. If Playwright is installed, it still runs the same
   TestClient fallback because no listener is started. Retain the explicit
   fallback disclosure, but add a local ASGI-backed/listener-based Playwright
   path that checks fragment removal, computed target/focus styles, 375/768/1280
   overflow, color schemes, console errors, and external requests.

5. **CSP claim is now honest.** This is not a defect: the stale hash was removed
   and the security test now asserts the deliberate `script-src 'self'` policy.
   The policy accurately matches the external first-party invite script.

## None observed

- No remaining unconditional trust of arbitrary Core HTML reaches the reader;
  ordinary Jinja values remain escaped.
- Invite fragment handling leaves no token field in HTML/DOM markup and no token
  in the destination URL or server-rendered errors.
- The public sitemap is no longer a hard-coded publication. Core owns eligibility
  and the typed Web client preserves the narrow presentation contract.
- The public/protected host, cache, robots, referrer, nosniff, XFO,
  Permissions-Policy, HSTS (HTTPS setting), and CSP boundaries remain intact.
- Protected report/PDF/library/session/activity paths retain `private, no-store`
  and `noindex, nofollow, noarchive`; public teasers retain revalidation caching.
- No Telegram, payment, email, GCP, or other external side effect was initiated
  during deterministic fake verification.

`NO_GIT` retained. No production deployment, publication, secret access, or
external mutation was performed by this review.
