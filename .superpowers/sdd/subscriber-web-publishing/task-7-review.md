# Task 7 independent review — Subscriber Web

## Release status

**BLOCKED — Important findings must be resolved before Task 7 can be released or handed to Task 8.**

The focused Web tests pass locally (10 tests), and the host middleware, cookie attributes, generic failures, response security headers, and fake-only test setup are sound in isolation.  However, the injected `FakeCore` implements a different wire contract from the current Task 6 Core.  Consequently, the production-shaped `SubscriberCoreHttpClient` cannot complete login or serve several required Web routes against the Core that exists in this workspace.

## Important findings

### I1 — Invite exchange cannot consume the current Core's cookie-only response

- **Locations:** `market_briefing/subscriber_core_client.py:52-57`; `market_briefing/subscriber_core_routes.py:187-206`; `market_briefing/subscriber_web_routes.py:109-118`
- **Impact:** The Core's `POST /core/invites/consume` returns only `{"consent_version": ...}` and supplies the opaque session through `Set-Cookie`.  The Web client instead requires JSON `session_token` and `expires_at`; `CoreHttpResponse` does not expose response headers, so it cannot read the Core cookie either.  A real exchange therefore raises `CoreClientError`, returns the generic Web error, and never establishes a session.  The Core cookie currently also has no expiry/max-age for Web to preserve the required bounded expiry.
- **Fix:** Establish one explicit Core/Web handoff contract and test it end-to-end with the actual Core app.  For example, have Core return a bounded `SessionCookie` JSON payload (including expiry) over the authenticated private call, or extend the transport to expose headers and parse a strict, named Core handoff cookie plus bounded expiry metadata.  The Web must set its own `__Host-msn_subscriber_session` only after validating that contract, with no raw token in a URL or error.

### I2 — Public teaser and library payloads do not match the typed Web contracts

- **Locations:** `market_briefing/subscriber_core_client.py:59-71`; `market_briefing/subscriber_core_routes.py:232-247`; `market_briefing/subscriber_web_routes.py:31-46`
- **Impact:** `load_public_teaser()` validates the Core JSON as `PublicTeaser`, which requires `issue_id`, `public_version_id`, `briefing_type`, `date_kst`, and `cover_url`.  The actual Core emits `title`, `date`, `summary`, `cover`, and `disclosure`, so every production teaser request fails validation.  Similarly, Core `/core/library` emits only `items` containing `issue_id`, `title`, `date`, and `summary`; it omits required `LibraryPage.page`, `has_next`, and required `PublicTeaser` fields, and it does not implement the `kind`, `page`, or `query` filter sent by the client.  This makes public teaser pages and the protected library unusable in production.
- **Fix:** Version and align the Core response schemas with the approved Task 7 `PublicTeaser` and `LibraryPage` contracts (including bounded filtering/pagination), or add a narrowly specified translation layer whose source data contains all approved fields.  Add actual Core-to-Web transport tests for teaser and library, including invalid Core payloads and URL-encoded query values.

### I3 — Required sessions routes use nonexistent/wrong Core endpoints

- **Locations:** `market_briefing/subscriber_core_client.py:83-87`; `market_briefing/subscriber_core_routes.py:249-267`; `market_briefing/subscriber_web_routes.py:154-168`
- **Impact:** `load_sessions()` calls `GET /core/sessions`, but Task 6 registers no such route.  `revoke_session()` calls `POST /core/sessions/{session_id}/revoke`, while Core only registers `POST /core/sessions/revoke` and revokes the current session; it does not accept a path session ID.  Thus the Web's required `/sessions` and `/sessions/{session_id}/revoke` routes fail with generic errors rather than delivering the intended self-service behavior.
- **Fix:** Decide the approved subscriber session model and make both sides match it.  Either add bounded own-session listing and an authorized per-session revoke route to Core, or change the Web route/UI contract to the existing current-session revoke endpoint.  Test the real Core paths with Web's HTTP client and prove another subscriber's session cannot be listed or revoked.

## Minor findings

### M1 — The Web tests verify only a bespoke fake contract, not the Task 6 integration boundary

- **Locations:** `tests/test_subscriber_web.py:14-55, 126-143`; `tests/test_subscriber_security_headers.py:1-27`
- **Impact:** The fake returns precisely the session, teaser, library, and session-management shapes expected by Web, masking I1–I3.  The transport test covers only PDF headers and does not exercise invite `Set-Cookie`, teaser/library parsing, session routes, or actual registered Core paths.  Header tests are otherwise meaningful and the fragment CSP hash is correct.
- **Fix:** Add local-only integration tests using `create_subscriber_core_app` behind a fake in-process transport, with deterministic Core services.  Assert response schema/path compatibility, parsed cookie expiry/attributes, service-token separation, generic failures without protected bytes, and zero external counters.  Keep the existing fake unit tests for isolated route behavior.

## Verified positive controls

- The middleware explicitly allows only the configured public or app host and returns safe 400/404 responses for other host/path combinations (`subscriber_web_app.py:28-55`).  Public host routes do not expose protected app routes.
- Web cookies are host-only (`__Host-` name with no `Domain`), `Secure`, `HttpOnly`, `SameSite=Strict`, and `Path=/`; the exchange redirect is the clean relative `/app` route (`subscriber_web_routes.py:109-118`).
- The invite token is obtained from `location.hash`; neither the source response nor redirect contains a token.  The inline script CSP hash matches the actual script bytes.
- Protected routes require the cookie before calling Core, return generic failures, set `private, no-store` plus noindex directives, and use a bounded route ID to derive the PDF filename.  The Web preserves the PDF bytes received from its client and ignores an untrusted Core-supplied filename.
- CSP, Referrer-Policy, X-Frame-Options, nosniff, Permissions-Policy, conditional HSTS, cache, and robots headers are applied in the middleware.  Focused tests passed locally: `Ran 10 tests ... OK` (known FastAPI/Starlette Python 3.14 deprecation warnings only).
- Reviewed changes are confined to Task 7's allowed Web/client/test files; no deployment, external service, publication, Telegram, email, payment, or Git operation was observed.

## Resolution gate

After the three Important contract fixes, rerun the focused test command and add a local fake-only Core/Web integration suite.  Release remains blocked until invite exchange, teaser/library, and sessions routes execute successfully against the current Core contract with no external calls.
