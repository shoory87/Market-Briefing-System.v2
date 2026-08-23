# Task 3 Independent Code Review

## Verdict

**NEEDS_FIX / REQUEST CHANGES**

Task 3 is not spec-compliant yet. The normal-path implementation is strongly
fail-closed and the required regression suites pass, but two POST identity
boundary defects remain. The first permits a confirmation issued for one
publication to be submitted through another publication's transition URL; the
second lets malformed URL input bypass the required IAP-first handling and the
fixed generic error page.

## Scope Reviewed

- Plan Task 3 and the channel-release design spec.
- Task 1, Task 2, and Task 3 implementation reports.
- All ten files whose modification timestamps fall within the Task 3 work
  window:
  - `market_briefing/dashboard_channel_release_routes.py`
  - `market_briefing/dashboard_app.py`
  - `market_briefing/dashboard_app_factory.py`
  - `market_briefing/dashboard_publication_routes.py`
  - `market_briefing/dashboard_templates/library.html`
  - `market_briefing/dashboard_templates/publication_detail.html`
  - `market_briefing/dashboard_static/dashboard.css`
  - `market_briefing/dashboard_channel_releases.py`
  - `market_briefing/dashboard_channel_release_audit.py`
  - `tests/test_dashboard_channel_release_routes.py`
- Adjacent unchanged download regression file:
  `tests/test_dashboard_publication_routes.py`.
- The Task 2 transition/confirmation service was traced where Task 3 calls it.

## Findings

### [HIGH] Final POST URL identity is not bound to the confirmation intent

**Files:**

- `market_briefing/dashboard_channel_release_routes.py:143`
- `market_briefing/dashboard_channel_release_routes.py:154`
- `market_briefing/dashboard_channel_release_routes.py:169`
- `market_briefing/dashboard_channel_release_confirmation.py:222`
- `market_briefing/dashboard_channel_release_confirmation.py:229`

**Issue:** `_execute()` loads and validates the publication derived from the
typed URL path, but then passes only the raw token to the transition service.
The service consumes the token and reloads `intent.identity`; it never compares
that identity with the URL identity. The route subsequently redirects using
the URL-derived publication. A token confirmed for package A can therefore be
POSTed to package B's `/release/request-review`, `/approve`, or `/reset` URL.
The write and audit target A while the HTTP response redirects to B.

This violates the Task 3 contract that the state-changing POST identity comes
from the validated URL path and creates a confused-deputy boundary where the
requested resource, mutated resource, audit resource, and redirect resource
can disagree.

**Reproduction:** A local two-publication route harness issued a
`REQUEST_REVIEW` token at weekly package A, then submitted it to monthly package
B. The response was `303` to package B, while the created record contained
package A's date, briefing type, and content hash.

```text
confirm_status=200
execute_status=303
redirect=/publications/2026-08-04/monthly_strategy_report/.../dddd...?release_updated=true
stored identity=2026-08-03/weekly_strategy_report/.../cccc...
```

**Fix:** Bind the expected URL identity at the service boundary. Pass
`path.identity` into `request_review()`, `approve()`, and `reset()` (or one
typed execution command), consume the token once, and compare
`intent.identity` with that expected identity before any publication reload,
release create, or audit append. A mismatch should return the fixed generic
`409` and write nothing. Add a route regression with two eligible
publications proving that a token for A cannot be consumed through B's URL and
that neither package receives a new record.

### [MEDIUM] Typed path parsing runs before IAP verification on every POST

**Files:**

- `market_briefing/dashboard_channel_release_routes.py:67`
- `market_briefing/dashboard_channel_release_routes.py:69`
- `market_briefing/dashboard_channel_release_routes.py:115`
- `market_briefing/dashboard_channel_release_routes.py:122`
- `market_briefing/dashboard_channel_release_routes.py:129`
- `tests/test_dashboard_channel_release_routes.py:180`

**Issue:** `PublicationPath` is declared as a FastAPI dependency on each POST
handler. FastAPI resolves and validates that dependency before entering the
handler, so `_actor()` is not actually the first operation for malformed
paths. The existing IAP test covers only a valid path.

Fresh reproduction without IAP headers showed:

```text
malformed date -> 422 application/json, verifier calls=0
invalid briefing type -> 404 application/json, verifier calls=0
```

This contradicts the explicit requirement that every POST first verifies the
actor through the trusted server-side IAP audience. It also bypasses the fixed
generic `403/409/503` HTML boundary for these invalid identities.

**Fix:** Make IAP verification an earlier route dependency than path parsing,
or accept raw path components and invoke the shared typed parser only after
`verify_publication_actor()` succeeds. Preserve the shared
`DashboardPublicationIdentity` parser rather than duplicating its validation.
Add unauthenticated malformed-date/type/hash tests expecting the generic `403`,
plus authenticated malformed-path tests expecting the generic safe conflict
boundary and no release/audit write.

## Requirements Verified

- Route registration is opt-in. `dashboard_app.py:206-239` requires a
  publication reader, release repository, release service, and the existing
  publication IAP/audit services before exposing the release panel or POST
  routes.
- Factory construction is capability-gated.
  `dashboard_app_factory.py:112-135` requires the existing artifact store to
  satisfy the create-only release-store protocol and the existing audit store
  to satisfy the release-audit protocol. The current
  `GcsDashboardArtifactStore` lacks `list_objects()`/`create_text()`, so the
  default deployed read-only route inventory remains unchanged.
- For valid URL paths, all four POSTs use the existing
  `verify_publication_actor()` implementation and its server-side
  `DASHBOARD_IAP_AUDIENCE`; browser-supplied audience headers are ignored.
- Confirmation tokens are unique, actor-bound, digest-only in server storage,
  capped at 120 seconds, and consumed once. Each transition requires its own
  token.
- Initial channel selection is checked against the repository-derived
  `available_release_channels`; approval/reset channels come from the current
  server-side release snapshot. Form fields cannot supply identity, checksum,
  expected release ID, asset bytes, or approval/reset channel identity.
- Normal authentication, stale-state, confirmation, create, and audit failures
  render the fixed generic error template. Error pages contain neither tokens,
  internal error codes, provider detail, nor notes.
- The raw confirmation token appears only in the required successful hidden
  confirmation form. It is absent from release records, audit events, replay
  errors, and persistence errors. Review notes are length-limited and Jinja
  auto-escaped; the script-tag regression renders escaped text.
- The detail UI contains the exact literal `외부 자동 게시 없음` and presents
  only manual review/request/approve/reset state controls.
- Existing HTML/PDF, Instagram, and YouTube preview/download routes, object
  allowlists, MIME types, checksums, and response behavior remain intact.
- Static scans found no external channel client, direct external POST, publish,
  upload, or scheduling implementation in the Task 3 route/app/factory
  surfaces.
- The Task 3 modification-time inventory contains only the ten scoped files
  listed above; no GCP, IAM, Scheduler, Cloud Run, deployment, environment,
  Telegram, DNS, SSL, URL-map, or Cloud Armor configuration file changed.

## Verification Evidence

- Focused and adjacent regression command: **85/85 passed**.

```text
python -m unittest tests.test_dashboard_channel_release_routes \
  tests.test_dashboard_publication_routes \
  tests.test_dashboard_instagram_routes \
  tests.test_dashboard_youtube_routes \
  tests.test_dashboard_app \
  tests.test_dashboard_channel_release_confirmation \
  tests.test_dashboard_channel_release_audit \
  tests.test_dashboard_channel_release_storage \
  tests.test_dashboard_channel_releases \
  tests.test_dashboard_gcs_audit -v
```

- Python AST parsing passed for all eight reviewed Python production/test
  files in the scoped review command.
- The programming no-excuse audit reported no violations in the five new or
  below-limit Task 3 Python files. Its findings in `dashboard_app.py` and
  `dashboard_publication_routes.py` are pre-existing broad-catch/object/size
  issues outside the Task 3 additions.
- Ruff is unavailable (`No module named ruff`).
- LSP diagnostics were invoked for every reviewed changed Python, HTML, and CSS
  file. Basedpyright and Biome are not installed and were previously declined,
  so no LSP diagnostic result is available; this is a validation gap, not an
  approval claim.

## Severity Summary

- CRITICAL: 0
- HIGH: 1
- MEDIUM: 1
- LOW: 0

## Recommendation

**NEEDS_FIX.** Bind the consumed confirmation intent to the typed URL identity,
make IAP verification precede all path parsing/validation on release POSTs, and
add the two missing regression classes. Re-run the 85-test scoped suite plus
the new cross-publication and malformed-path cases before re-review.
