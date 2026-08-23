# Task 3 Report: Opt-in Dashboard Channel-Release Routes

## Outcome

Implemented Task 3 only. The authenticated Dashboard can now render a
manual-distribution release state for eligible weekly/monthly immutable
publication packages and record only the sequence `검토 요청 -> 수동 배포 승인
-> 승인 철회`. The page states the exact boundary `외부 자동 게시 없음`.

The four release POST routes are registered only when all of these are present:

- an existing publication reader,
- the existing publication IAP/audit services,
- a channel-release repository, and
- a channel-release transition service.

The default factory creates those release dependencies only when its configured
artifact store structurally supplies the existing create-only
`ChannelReleaseStore` adapter. The current read-only GCS Dashboard artifact
store does not supply that adapter, so the default deployed read-only behavior
and route inventory remain unchanged. No environment variable, GCP/IAM,
deployment, public/subscriber route, external client, or automatic action was
added.

## TDD RED Evidence

### Route and template surface

Command:

```text
python -m unittest tests.test_dashboard_channel_release_routes tests.test_dashboard_publication_routes -v
```

Observed RED: exit code `1`. All 8 new route tests errored with
`TypeError: create_dashboard_app() got an unexpected keyword argument
'channel_release_repository'`. The 10 existing publication route tests stayed
green. This proved the opt-in dependency and route/template surface did not yet
exist.

### Factory capability injection

Command:

```text
python -m unittest tests.test_dashboard_channel_release_routes.DashboardChannelReleaseRouteTests.test_factory_injects_release_services_only_for_create_capable_store -v
```

Observed RED: exit code `1`; the factory supplied 6 dependencies instead of
the expected release-capable 8. After initial wiring, a stricter regression
also failed with `8 != 6`, proving release dependencies were incorrectly
positional and could occupy `subscriber_routes`. The final contract passes the
two release dependencies by explicit keywords.

## Changes

- `market_briefing/dashboard_channel_release_routes.py`
  - Added the four identity-nested POST routes.
  - Reused `verify_publication_actor()` and its server-side IAP audience.
  - Reloaded URL-derived publication identity before confirmation and before
    transition execution.
  - Derived approval/reset channels from the current server release state;
    checked initial selected channels against the validated publication
    allowlist.
  - Issued one actor-bound 120-second confirmation, consumed it at exactly one
    transition endpoint, returned 303 after acceptance, and rendered fixed
    generic 403/409/503 pages on safe boundaries.
- `market_briefing/dashboard_publication_routes.py`
  - Exposed the validated `PublicationPath` dependency as the shared typed
    route boundary.
  - Optionally attached immutable release snapshots to library/detail view
    models without changing asset reads or responses.
- `market_briefing/dashboard_app.py`
  - Added fail-closed opt-in registration requiring repository, service, and
    existing IAP/audit services together.
- `market_briefing/dashboard_app_factory.py`
  - Added structural create-capability gating and keyword-only release
    dependency injection.
- `market_briefing/dashboard_channel_releases.py`
  - Marked the existing `ChannelReleaseStore` protocol runtime-checkable as the
    necessary typed consumer interface; domain/state/persistence semantics are
    unchanged.
- `market_briefing/dashboard_channel_release_audit.py`
  - Marked the existing release audit-store protocol runtime-checkable so the
    factory can preserve its typed current-audit-service gate.
- `market_briefing/dashboard_templates/library.html`
  - Added a compact `Release` status label only when the feature is enabled.
- `market_briefing/dashboard_templates/publication_detail.html`
  - Added manual review/request/approve/reset UI, selected channel/status actor
    timestamp/checksum/note rendering, escaped note output, and the exact copy
    `외부 자동 게시 없음`.
- `market_briefing/dashboard_static/dashboard.css`
  - Added token-based release badge, compact checkbox group, responsive metadata
    grid, and existing 44px control sizing patterns.
- `tests/test_dashboard_channel_release_routes.py`
  - Added route absence, factory gating, safe IAP failure, confirmation,
    replay, persistence failure, escaped note, state flow, release label, and
    unchanged download-link coverage.

`tests/test_dashboard_publication_routes.py` required no change; its existing
HTML/PDF contract tests were retained and rerun.

## GREEN Verification

Focused route/browser-surface command:

```text
python -m unittest tests.test_dashboard_channel_release_routes tests.test_dashboard_publication_routes tests.test_dashboard_instagram_routes tests.test_dashboard_youtube_routes -v
```

Observed: exit code `0`; `31/31` passed in `1.228s`.

Final scoped regression command:

```text
python -m unittest tests.test_dashboard_channel_release_routes tests.test_dashboard_publication_routes tests.test_dashboard_instagram_routes tests.test_dashboard_youtube_routes tests.test_dashboard_app tests.test_dashboard_channel_release_confirmation tests.test_dashboard_channel_release_audit tests.test_dashboard_channel_release_storage tests.test_dashboard_channel_releases tests.test_dashboard_gcs_audit -q
```

Observed: exit code `0`; `85/85` passed in `1.818s`. Output contained only the
two previously documented Starlette/FastAPI Python 3.16-targeted asyncio
deprecation warnings.

Syntax verification:

```text
python -m py_compile market_briefing/dashboard_channel_release_routes.py market_briefing/dashboard_app.py market_briefing/dashboard_app_factory.py market_briefing/dashboard_publication_routes.py market_briefing/dashboard_channel_releases.py tests/test_dashboard_channel_release_routes.py
```

Observed: exit code `0`.

Programming no-excuse audit on the new modules plus changed below-limit
factory/domain modules: `no violations in 5 file(s)`.

- `dashboard_channel_release_routes.py`: 249 pure LOC.
- `test_dashboard_channel_release_routes.py`: 250 pure LOC.

The pre-existing `dashboard_app.py` and `dashboard_publication_routes.py` remain
above the 250-line audit threshold; this task added only the required opt-in
wiring/view seam and did not broaden into an unrelated module split.

## Manual Browser QA

Ran the real local FastAPI app in the in-app Chromium browser against the new
release-enabled fixture.

- 375px: release panel present, Korean copy and checksum wrap safely,
  horizontal overflow `0`, visible release button height `44px`.
- 768px: horizontal overflow `0`, release panel width `720.67px`, button height
  `44px`.
- 1280px: horizontal overflow `0`, release panel width `944.67px`, button
  height `44px`, console errors `0`.
- DOM verification found exactly one preview/download heading and one asset
  integrity heading. A duplicated region in one full-page mobile screenshot
  was a capture-stitch artifact, not duplicated DOM; normal viewport capture
  and DOM counts were clean.
- The page visibly retained existing HTML/PDF actions and displayed only the
  manual release controls. No external action control was present.

Independent visual subagents were not run because the assigned Task 3 contract
explicitly prohibited spawning agents.

## Static / No-External Evidence

The required scan for Instagram/YouTube/Telegram API clients and direct
`requests.post`/`httpx.post` calls across the new route and app/factory wiring
returned no matches. A separate scan of the new release route for `publish`,
`upload`, or `schedule` also returned no matches.

The implementation imports no external channel client, performs no network
request, and adds no posting, upload, scheduling, automatic publication,
public link, subscriber, Telegram, GCP, IAM, config, or deployment behavior.

## Self-review / Known Gaps

- Confirmation tokens appear only as the one required hidden form value on the
  confirmation response. Tests prove replay fails with generic 409 and the raw
  token is absent from error pages, release records, and audit events.
- Review notes are stored as typed text and Jinja auto-escaped on render; the
  `<script>` regression renders as escaped text.
- All POSTs validate IAP before body-driven transition work or release writes.
- Approval/reset channels are not accepted from browser fields.
- Existing immutable package checksums, manifests, HTML/PDF bytes, Instagram
  bundles, and YouTube bundles are untouched.
- Basedpyright and Biome diagnostics could not run because those language
  servers are not installed and installation was previously declined. Fresh
  syntax, no-excuse, unit/integration route, and browser evidence were used
  instead.
- No Git action was performed.

## Fix Round 1

### Findings Addressed

1. **The transition service now binds every consumed confirmation to the typed
   URL publication identity.** `request_review()`, `approve()`, and `reset()`
   require `expected_identity`. The service consumes the actor-bound token,
   verifies transition and identity, and raises the typed
   `confirmation_identity_mismatch` before publication reload, release-state
   read, release create, or audit append. Routes pass only the identity parsed
   from their own URL. A token for weekly package A submitted to monthly package
   B now returns the generic 409 page, produces no redirect, consumes the token,
   and cannot mutate either package.
2. **Every release POST now verifies IAP before typed path parsing.** POST
   handlers accept raw string path components, call the existing
   `verify_publication_actor()` server-audience flow first, and only then invoke
   the shared `parse_publication_path()` boundary. Unauthenticated malformed
   date/type/hash requests return generic HTML 403 after verifier execution;
   authenticated malformed paths return generic HTML 409. Both paths create no
   release or audit record.

The confirmation page rendering helpers moved to the focused 67-pure-LOC
`dashboard_channel_release_route_views.py` module so both the route module and
the necessary Task 2 service boundary remain within the 250-pure-LOC limit.
No UI copy, visual behavior, asset route, factory gate, GCP, config, deployment,
or external-channel behavior changed.

### Fix-Round TDD RED Evidence

Command:

```text
python -m unittest tests.test_dashboard_channel_release_route_security -v
```

Observed RED: exit code `1`; all four new security scenarios demonstrated the
missing boundaries:

- service call errored because `expected_identity` did not exist,
- a weekly token submitted through the monthly URL returned `303`,
- unauthenticated malformed paths returned `(422, 404, 404)` without the
  required IAP-first boundary, and
- authenticated malformed paths returned `(422, 404, 404)` instead of safe
  conflicts.

### Fix-Round GREEN Evidence

Focused security command:

```text
python -m unittest tests.test_dashboard_channel_release_route_security -q
```

Observed: exit code `0`; `4/4` passed in `0.111s`.

The two-publication regression proves:

- mismatch and replay responses are `(409, 409)`,
- the mismatch has no `Location` redirect,
- release objects remain `{}` and release audit events remain `[]`,
- direct service mismatch performs zero publication reloads, and
- the route scenario records exactly its two expected route-level loads (B
  then A), with no hidden service reload of token-bound A.

Final scoped command:

```text
python -m unittest tests.test_dashboard_channel_release_route_security tests.test_dashboard_channel_release_routes tests.test_dashboard_publication_routes tests.test_dashboard_instagram_routes tests.test_dashboard_youtube_routes tests.test_dashboard_app tests.test_dashboard_channel_release_confirmation tests.test_dashboard_channel_release_audit tests.test_dashboard_channel_release_storage tests.test_dashboard_channel_releases tests.test_dashboard_gcs_audit -q
```

Observed final: exit code `0`; `89/89` passed in `1.732s`,
with only the two previously documented Starlette/FastAPI deprecation warnings.

Programming no-excuse audit: `no violations in 8 file(s)`.

- release routes: 249 pure LOC,
- release route views: 67 pure LOC,
- transition/confirmation service: 250 pure LOC,
- new security regressions: 169 pure LOC,
- existing touched Task 2 route callers/tests: 250/250/127 pure LOC.

`py_compile` passed for all changed Fix Round 1 production and test modules.
Static external-client/direct-POST and publish/upload/schedule scans returned no
matches. No Git, Task 4, GCP, IAM, config, deployment, scheduler, Telegram, or
external-channel action was performed.
