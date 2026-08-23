# Task 8 independent review — subscriber web publishing

## Release status

**BLOCKED — do not release Task 8 as reviewed.** The local deterministic checks pass, but the implementation does not yet meet the approved public/protected output boundary, WCAG 2.2 AA focus/target requirements, or the data-driven sitemap requirement.

## Verification performed

- Read the Task 8 brief, implementation report, review package, approved design and plan, AGENTS.md requirements, output/compliance disclosure contracts, and Task 7 Web routes/Core client.
- Inspected every file in `market_briefing/subscriber_templates/` and `market_briefing/subscriber_static/`, plus Task 7 renderer/header wiring and the two Task 8 tests/smoke script.
- Ran:

  ```text
  python -m unittest tests.test_subscriber_web tests.test_subscriber_security_headers tests.test_subscriber_seo_accessibility -v
  python tests/subscriber_web_browser_smoke.py
  python -c "import importlib.util; print('playwright_installed='+str(importlib.util.find_spec('playwright') is not None))"
  ```

  Result: 17 tests passed. The smoke used its declared TestClient fallback; Playwright is not installed. The fallback reported zero fake external-call counters. Known FastAPI/Starlette Python 3.14 deprecation warnings were emitted but did not fail the suite.

## Important

1. **Protected reader renders a dynamic Core response with unconditional `|safe`.**
   - Location: `market_briefing/subscriber_templates/reader.html:1`; provenance boundary: `market_briefing/subscriber_core_client.py:82-86` and `market_briefing/subscriber_web_routes.py:131-138`.
   - Impact: the Web layer accepts an arbitrary decoded Core response as trusted document markup rather than rendering an allowlisted presentation model. This conflicts with the Task 8 requirement to escape dynamic values/use allowlisted structured fields. A local injected payload such as `<img src=x onerror=alert(1)><a href="https://evil.example">x</a>` is emitted verbatim. Current CSP mitigates inline script execution, but it does not make arbitrary stored markup a safe Web presentation boundary or guarantee valid semantic reader markup.
   - Fix: have Core return a validated/typed, allowlisted reader model (sections, scenarios, checkpoints, source links, disclosure) and render it with normal Jinja escaping; alternatively, provide an explicitly reviewed/sanitized immutable HTML type with a strict sanitizer and a test covering hostile markup. Preserve HTML-first reading without treating an untyped string as safe.

2. **Invite secret remains in the live DOM after the URL fragment is cleared.**
   - Location: `market_briefing/subscriber_static/subscriber_auth.js:5-6`.
   - Impact: `history.replaceState` removes the fragment, but the secret is copied into the hidden `token` input and persists there until navigation/submission. This fails the Task 8 review condition of no token in URL/DOM/comment/error after clearing and increases exposure to same-origin DOM inspection or accidental UI diagnostics.
   - Fix: keep the fragment value only in a short-lived closure, POST it via an explicit submit/fetch flow, immediately discard it, then follow the clean server redirect. Add a browser-level assertion that, after initialization, the visible URL and DOM contain no invite token.

3. **The public sitemap is a hard-coded issue ID, not an eligible-release allowlist.**
   - Location: `market_briefing/subscriber_web_routes.py:181-183`.
   - Impact: it always advertises `weekly/2026-08-01`, irrespective of release state, type, recency, or Core authorization. The approved requirement permits sitemap membership only for recent eligible weekly/monthly releases; a fixed route can become stale or expose a non-eligible release identifier.
   - Fix: expose a narrowly typed Core method for recent, approved public sitemap entries and generate escaped XML from that allowlist. Include both eligible weekly and monthly entries, omit missing/withdrawn/expired ones, and test the zero-, mixed-, and stale-entry cases.

4. **The claimed 44 px interactive target and WCAG focus contrast are not actually satisfied for links/focus rings.**
   - Location: `market_briefing/subscriber_static/subscriber.css:6-13`.
   - Impact: anchors remain inline, so `min-height: 44px` does not establish a 44 px touch target; their effective height is based on line height/padding. The `#f59e0b` focus outline has about 2.15:1 contrast against the white surface, below the 3:1 focus-indicator contrast target. The tests merely look for CSS strings and do not verify computed styles/contrast.
   - Fix: make actionable links/buttons an inline-flex/inline-grid or block-level 44-by-44 px target with adequate inline padding, and select a focus color with at least 3:1 contrast against both approved surfaces. Add computed-style/contrast checks to the Playwright path and a deterministic fallback calculation where browser tooling is absent.

## Minor

1. **The withdrawal and error templates are dead presentation assets.**
   - Location: `market_briefing/subscriber_templates/withdrawn.html:1`, `market_briefing/subscriber_templates/error.html:1`; `market_briefing/subscriber_web_routes.py:67-68, 84-89, 121-138, 154-176`.
   - Impact: failures return bare `not_found`/`invalid_request` text rather than the requested accessible, generic withdrawal/error views. The response is safely generic and preserves no existence oracle, but the implemented templates are never used and failure pages do not carry the stated semantic/accessibility shell.
   - Fix: route generic public/protected failures through the appropriate safe template while retaining indistinguishable authorization/not-found status and no internal detail.

2. **Public social metadata omits the approved cover image.**
   - Location: `market_briefing/subscriber_templates/public_teaser.html:1`.
   - Impact: `cover_url` is present in the visible image and JSON-LD but not in `og:image` (nor a Twitter image field), so social previews cannot reliably display the approved brand cover.
   - Fix: add escaped `og:image` and the matching Twitter image metadata only when a public teaser is present; test that no other fields enter those tags.

3. **The auth CSP test asserts a stale/non-enforcing hash claim.**
   - Location: `market_briefing/subscriber_web_app.py:47-48`, `tests/test_subscriber_security_headers.py:25-28`.
   - Impact: the declared hash (`sha256-Bd7T...`) does not match the current `subscriber_auth.js` bytes (`sha256-5P3jZi2JS81M5LoXZMFo1mNmvFvNkhaBfItrvGXcv58=`), and `'self'` is also allowed. The script still loads because of `'self'`, but the test name/claim “only its hashed script” is inaccurate.
   - Fix: either remove the meaningless hash and test the deliberate first-party external-script policy, or inline and hash the exact script bytes; do not claim hash pinning while allowing all same-origin scripts.

4. **The browser smoke is an honest fallback in this environment, but has limited behavioral coverage.**
   - Location: `tests/subscriber_web_browser_smoke.py:12-37`.
   - Impact: it only inspects response text and CSS markers. Request headers do not create actual light/dark viewport layouts, it does not inspect DOM geometry/focus/console, and if Playwright becomes installed it still intentionally executes the same fallback. The report accurately discloses the present limitation, but the test does not fulfil the specified browser assertions when browser tooling is available.
   - Fix: retain the fallback for no-Playwright environments, but execute a local ASGI-backed Playwright browser test when installed and assert viewport overflow, computed focus/target styles, theme rendering, fragment removal, and console/network behavior.

## None observed

- Public routes use a constrained `PublicTeaser` Pydantic model and the inspected teaser template does not render content hashes, QA labels, manifests/object paths, sessions, raw source JSON, or investment-instruction wording.
- Protected app/report/session/activity responses receive `private, no-store` and `noindex, nofollow, noarchive`; public teaser routes receive the required revalidation cache directive.
- Host routing, no-referrer, nosniff, XFO, Permissions-Policy, HSTS (when HTTPS-enabled), and the baseline CSP are retained by the Task 7 middleware.
- Dynamic ordinary Jinja fields are autoescaped; public title and summary are JSON-encoded in JSON-LD. PDF access is session-protected and uses a constrained filename. Generic failures do not echo Core exception text.
- All eight template files include Korean language metadata, skip links, header/nav/main/footer landmarks, an h1, and an aria-live status region. The reader clearly states HTML-first access and offers the session-protected PDF action.
- No Task 8 code path initiates Telegram, payment, email, GCP, or other external state in the deterministic fake verification.

## Required release gate

Resolve every **Important** item, add regression tests that fail on the identified conditions, then rerun the full Task 8 verification suite and an actual browser pass when Playwright is available. `NO_GIT` retained; no edits, deployment, or external calls were performed by this review.
