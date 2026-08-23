# Task 3 Fix Round 1 Re-review

## Verdict

**PASS**

Both original POST-boundary findings are addressed. No new Critical or
Important breakage was found within the Task 3 fix scope.

## Scope

- Original review:
  `.superpowers/sdd/2026-08-22-channel-release-queue/task-3-review.md`
- Updated implementation report:
  `.superpowers/sdd/2026-08-22-channel-release-queue/task-3-report.md`
- Task 3 plan and channel-release design contract.
- Current fix-round production surfaces:
  - `market_briefing/dashboard_channel_release_routes.py`
  - `market_briefing/dashboard_channel_release_route_views.py`
  - `market_briefing/dashboard_channel_release_confirmation.py`
  - shared parser/IAP boundary in
    `market_briefing/dashboard_publication_routes.py`
- Current Task 3 and adjacent fix-round tests:
  - `tests/test_dashboard_channel_release_route_security.py`
  - `tests/test_dashboard_channel_release_routes.py`
  - `tests/test_dashboard_channel_release_confirmation.py`
  - `tests/test_dashboard_channel_release_audit.py`
  - `tests/test_dashboard_channel_release_storage.py`

The workspace is not a Git repository, so `git diff` is unavailable. The
updated Task 3 report and current file contents were used as the fix-round
change ledger. This re-review is limited to the two original findings and new
Critical/Important regressions introduced by their repair.

## Original Findings Re-verified

### 1. Confirmation intent is bound to the typed URL identity before service reload or persistence

**Resolved.**

- All three transition entry points now require an
  `expected_identity: DashboardPublicationIdentity` and forward it into the
  shared transition path
  (`dashboard_channel_release_confirmation.py:139-169`).
- The confirmation store consumes the actor-bound token once at
  `dashboard_channel_release_confirmation.py:231-235`.
- The shared service then verifies the requested transition and compares
  `intent.identity` with the typed URL-derived `expected_identity` at
  `dashboard_channel_release_confirmation.py:236-239`.
- The first service-side publication reload occurs only after that comparison,
  at `dashboard_channel_release_confirmation.py:240`. Release-state loading is
  later at lines 170-171, record creation is reached through line 223 and
  lines 257-266, and audit append is at lines 267-283.
- The three release execution routes pass only `path.identity` into the service
  at `dashboard_channel_release_routes.py:178-190`.

The direct security regression proves a mismatched consumed intent performs
zero service publication reloads, release writes, or audit appends
(`tests/test_dashboard_channel_release_route_security.py:78-112`). The
two-publication route regression proves that a weekly token submitted through
the monthly URL returns generic `409`, has no redirect, consumes the token, and
leaves both release storage and audit storage unchanged
(`tests/test_dashboard_channel_release_route_security.py:114-141`).

An additional read-only execution probe exercised `REQUEST_REVIEW`, `APPROVE`,
and `RESET` individually. Each returned
`confirmation_identity_mismatch` with `(reloads, writes, audits) = (0, 0, 0)`.

### 2. Every release POST verifies trusted server-audience IAP before typed path validation

**Resolved.**

- All four POST handlers now accept raw string path components instead of the
  typed FastAPI path dependency
  (`dashboard_channel_release_routes.py:67-153`).
- Both confirmation and all transition execution routes enter
  `_authenticated_path()` first (`dashboard_channel_release_routes.py:75` and
  `:165`).
- `_authenticated_path()` calls `_actor()` before calling the shared
  `parse_publication_path()` boundary
  (`dashboard_channel_release_routes.py:205-222`).
- `_actor()` reuses `verify_publication_actor()` and converts failures to the
  fixed generic HTML `403` page (`dashboard_channel_release_routes.py:225-232`).
- `verify_publication_actor()` reads only the IAP assertion from the request,
  obtains the trusted audience from server-side `DASHBOARD_IAP_AUDIENCE`, and
  passes that pair to the configured verifier
  (`dashboard_publication_routes.py:313-324`). Browser-supplied audience input
  is not used.
- Only after successful authentication does the route invoke the shared typed
  identity parser; parse failures become the fixed generic HTML `409` page
  (`dashboard_channel_release_routes.py:216-221`).

The committed regression covers unauthenticated malformed date/type/hash input
returning generic `403` after verifier execution and authenticated malformed
input returning generic `409` with no release or audit write
(`tests/test_dashboard_channel_release_route_security.py:143-188`). An
additional read-only route probe exercised all four endpoints (`confirm`,
`request-review`, `approve`, and `reset`): each unauthenticated malformed path
returned `403`, each authenticated malformed path returned `409`, every case
made exactly one verifier call, and every case left release and audit stores
empty.

## New Critical/Important Findings

- CRITICAL: 0
- IMPORTANT: 0

No fallback or workaround masks either original failure. The fixes tighten the
shared primary boundaries: one identity comparison in the transition service
and one authentication-before-parser path shared by the release POST routes.

## Verification Evidence

Focused security regression:

```text
python -m unittest tests.test_dashboard_channel_release_route_security -v

Ran 4 tests in 0.113s
OK
```

Scoped Task 3 plus adjacent regression suite:

```text
python -m unittest tests.test_dashboard_channel_release_route_security \
  tests.test_dashboard_channel_release_routes \
  tests.test_dashboard_publication_routes \
  tests.test_dashboard_instagram_routes \
  tests.test_dashboard_youtube_routes \
  tests.test_dashboard_app \
  tests.test_dashboard_channel_release_confirmation \
  tests.test_dashboard_channel_release_audit \
  tests.test_dashboard_channel_release_storage \
  tests.test_dashboard_channel_releases \
  tests.test_dashboard_gcs_audit -q

Ran 89 tests in 1.815s
OK
```

Additional validation:

- `py_compile` passed for all eight fix-round production/test Python files.
- AST-aware exception-clause inspection found only specifically typed catches
  in the scoped fix files; no broad or silent catch was introduced.
- AST-aware hardcoded API-key and debug-print scans returned no matches.
- LSP diagnostics were invoked for every scoped Python file. Basedpyright is
  not installed and the prior installation decision is recorded as declined,
  so no language-server diagnostic result is available. This remains an
  explicit tooling gap, not a Critical/Important defect in the reviewed fix.
- The only runtime output beyond passing tests was the already documented
  Starlette/FastAPI Python 3.16-targeted `asyncio.iscoroutinefunction`
  deprecation warning.

## Recommendation

**PASS.** Task 3 Fix Round 1 closes both original findings and is clear to
proceed to the next review/verification stage within this scoped gate.
