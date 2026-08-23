# Task 9 independent review — IAP Dashboard subscriber controls

## Release status: BLOCKED

Focused regression passed (`33` tests), and the optional route wiring, IAP
assertion/audience verification, actor forwarding, bounded invite expiry,
generic failure mapping, and CSP-compatible no-inline-script templates are
present.  The two Important findings below leave the invite-redaction and
publish-exact-hash contracts unproven/unenforced, so this task is not ready to
advance as a release-quality implementation.

## Important findings

### 1. Publish confirmation is not bound to the approved release checksum

- **Location:** `market_briefing/dashboard_subscriber_routes.py:107-117`,
  `market_briefing/dashboard_subscriber_client.py:31-33`,
  `market_briefing/subscriber_templates/admin_release.html:6`, and
  `tests/test_dashboard_subscriber_routes.py:135-143`.
- **Impact:** The route only proves that two browser-supplied strings are equal
  and syntactically lowercase SHA-256.  It neither loads nor receives a
  server-verified approval summary/checksum, and it does not pass the checksum
  to Core.  Therefore an operator can submit any 64-character lowercase hash
  twice (for example `b...b`) alongside `approval-1`; publish is still called.
  This is not the required *exact* checksum confirmation, nor does the UI
  render the verified issue/type/date/checksum summary before the irreversible
  action.
- **Fix:** Add a typed Core preview/approval-summary read boundary (or a
  short-lived server-issued confirmation bound to approval ID and checksum),
  render that verified summary, and require the confirmation to match it using
  constant-time comparison.  Keep the Core publish endpoint authoritative and
  add a test that a syntactically valid but different checksum makes zero
  publish calls.  Preserve single-release and idempotency behavior.

### 2. Raw invite token is retained in the fake Core state despite the stated redaction contract

- **Location:** `tests/test_dashboard_subscriber_routes.py:50, 58-64`.
- **Impact:** `FakeCore.create_subscriber_invite` appends the full
  `OneTimeInvite`, including `invite_link` and its raw fragment token, to
  `self.invites`.  The test then asserts only the separate `invite_tokens`
  list is redacted.  This contradicts the required proof that raw links are
  absent from fake/client/list/error state and makes the report's statement
  that fake persistence is redacted inaccurate.  A later fake inspection or
  diagnostic can expose the token.
- **Fix:** Have the fake retain only a safe invite ID/label/expiry/redacted
  marker and return the raw `OneTimeInvite` without storing it.  Assert all
  retained fake state, later HTML, and failure responses exclude the full raw
  link and token fragment.

## Minor findings

### 3. CSRF token/cookie is application-global and marked non-Secure

- **Location:** `market_briefing/dashboard_subscriber_routes.py:36, 52-65`.
- **Impact:** One token is shared by every administrator for the lifetime of
  the process, and `secure=False` allows the CSRF cookie to be sent over HTTP.
  IAP and `SameSite=Strict` reduce exposure, but this does not meet the usual
  per-session CSRF boundary expected for an HTTPS-only Dashboard.
- **Fix:** Issue a cryptographically random per-session (or per-form) token,
  bind it to an HTTPS Secure/HttpOnly cookie or server-side session, rotate it
  after a successful mutation, and add missing/mismatched/replay CSRF tests.

### 4. Required transition/audit tests are incomplete

- **Location:** `tests/test_dashboard_subscriber_routes.py:145-157`.
- **Impact:** The suite covers an empty withdrawal reason and a generic Core
  exception, but not malformed reason codes, a repeated withdrawal, an invalid
  release transition, or Core's audit-pending/fail-closed lifecycle outcome.
  The route intentionally delegates lifecycle semantics to Core, but these
  boundaries need deterministic adapter-level evidence before release.
- **Fix:** Extend the fake client to return/raise distinct repeat, invalid,
  and audit-pending outcomes; assert no second mutation, a safe bounded
  response, and that no raw exception/token leaks.  Add a publish idempotency
  replay assertion as well.

## Verified items

- Controls are not registered unless `subscriber_routes` is injected
  (`dashboard_app.py:123, 241-242`); existing dashboard/publication routes
  stayed green in the focused regression.
- Every registered control obtains an `IapIdentity` from the IAP assertion and
  configured audience; a supplied authenticated-email header mismatch is
  rejected before Core is invoked (`dashboard_subscriber_routes.py:38-50`).
- Invite labels/identifiers/reason codes are bounded; invite expiry is strictly
  future and no more than 24 hours, with naive dashboard-local values treated
  as KST (`dashboard_subscriber_routes.py:78-90, 124-140`).
- Templates have form labels, status regions, and no inline script.  They are
  compatible with Dashboard `script-src 'self'`; the copy control is a data
  hook rather than executable inline JS.
- Core exceptions are mapped to bounded 503 errors without propagating the
  exception text.  The focused fake-only suite reports no network/GCP/Telegram/
  email/payment calls.
- Focused verification run: `python -m unittest
  tests.test_dashboard_subscriber_routes tests.test_dashboard_app
  tests.test_dashboard_publication_routes -v` → `Ran 33 tests in 0.761s`,
  `OK` (two known upstream Python 3.14 deprecation warnings).

## Scope / external-state review

No deployment, GCP, Telegram, email, payment, credential, or Git action was
performed by this review.  The examined change remains opt-in and fake-only;
the missing production transport is appropriately left to a separately
authorized deployment task.
