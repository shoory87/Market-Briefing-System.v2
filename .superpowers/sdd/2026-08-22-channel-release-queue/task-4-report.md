# Task 4 Report: End-to-End Channel-Release Safety Verification

## Outcome

Completed the local/manual-distribution-only Task 4 verification. A real
FastAPI `TestClient` flow drove one seeded immutable weekly package through
`NEEDS_REVIEW -> APPROVED -> REVIEW_RESET`, reloaded each state through the
release repository, and observed each state on the Dashboard detail surface.

The package's two existing HTML/PDF asset checksums remained unchanged. The
flow created three immutable release records and three release audit events,
made zero external-channel/network calls, and performed zero Scheduler
mutations. No production route, template, domain, GCP, IAM, deployment,
Scheduler, Telegram, or external-channel behavior was changed.

## TDD Evidence

### RED

Command:

```text
python -m unittest tests.test_dashboard_app -v
```

Observed: exit code `1`; the new end-to-end test failed with
`ImportError: cannot import name 'exercise_release_queue'`. The expected Task 4
test harness did not yet exist, while the other 16 Dashboard app tests passed.

### GREEN

The same command after the minimal harness implementation passed `17/17`
tests, exit code `0`, in `0.648s`. The end-to-end assertion proved the exact
three-state sequence, unchanged asset checksums, zero external-channel calls,
zero Scheduler mutations, and absence of sensitive audit values.

## Verification

### Required focused suite

```text
python -m unittest tests.test_dashboard_channel_releases tests.test_dashboard_channel_release_confirmation tests.test_dashboard_channel_release_audit tests.test_dashboard_channel_release_routes tests.test_dashboard_publications tests.test_dashboard_publication_routes tests.test_dashboard_instagram_routes tests.test_dashboard_youtube_routes tests.test_dashboard_gcs_audit tests.test_dashboard_app -v
```

Result after the final integrated-review fixes: exit code `0`; `101/101` tests
passed in `2.207s`.

### Full unittest discovery

```text
python -m unittest discover -s tests -p "test_*.py" -q
```

Result after the final integrated-review fixes: exit code `0`;
`1,237/1,237` tests passed in `35.535s`.
The suite emitted the previously documented FastAPI/Starlette Python 3.16
asyncio deprecation warnings, one Starlette per-request-cookie deprecation
warning, and existing fake-only diagnostic output. No test failed.

### Static external boundary scan

The plan's wildcard form is not expanded by native Windows PowerShell, so the
equivalent `rg --glob` command was used:

```text
rg -n -i --glob "dashboard_channel_release*.py" --glob "dashboard_app*.py" "instagram.*(api|client)|youtube.*(api|client)|telegram.*(api|client)|requests\.post|httpx\.post" market_briefing
```

Result: zero matches; native `rg` exit code `1`, which is the expected
no-match result. The first literal PowerShell wildcard attempt exited `2`
because Windows passed the wildcard path directly to `rg`; the corrected
`--glob` command above is the reproducible scan and retains its native exit
code rather than normalizing it.

### Syntax and programming audit

- `python -m py_compile tests/dashboard_publications_preview_app.py tests/test_channel_release_queue_end_to_end.py tests/test_dashboard_app.py` passed.
- The programming no-excuse audit passed the new 239-pure-LOC end-to-end
  harness and 57-pure-LOC preview seed/wrapper with no violations.
- `tests/test_dashboard_app.py` remains a pre-existing oversized test module
  and retains two pre-existing `object` test annotations; Task 4 added only
  the required end-to-end assertion and did not broaden into unrelated cleanup.
- basedpyright diagnostics were unavailable because the configured language
  server is not installed and installation was previously declined.

## Evidence Schema Check

Artifact:
`output/channel-release-queue/channel-release-queue-verification.json`

The artifact records only:

- schema/result and release statuses;
- HTTP status-class counts;
- package/release/audit counts;
- checksum-preservation and zero-boundary booleans/counts.

It contains no IAP assertion, confirmation token, review-note content,
actor/email, secret, raw package JSON, asset checksum value, or object payload.
Observed values include three state transitions, three `2xx` confirmations,
three `3xx` transitions, three `2xx` detail renders, two immutable assets,
three release records, three audit events, zero sensitive audit fields, zero
external-channel calls, and zero Scheduler mutations.

## Changed Files

- `tests/dashboard_publications_preview_app.py` - retained the weekly package
  seed and exposed the reusable release-queue verification wrapper.
- `tests/test_channel_release_queue_end_to_end.py` - added the bounded
  fake-store HTTP harness and redacted evidence writer.
- `tests/test_dashboard_app.py` - added the required end-to-end safety test and
  evidence allowlist assertion.
- `output/channel-release-queue/channel-release-queue-verification.json` -
  added the redacted status/count evidence.
- `docs/PLANS.md` - recorded local completion and the separate approval gate.
- `docs/PHASE23_SUBSCRIBER_WEB_PUBLISHING.md` - documented the manual-only
  boundary and exact verification counts.
- `.superpowers/sdd/2026-08-22-channel-release-queue/task-4-report.md` - this
  report.

## Self-Review

- The flow uses the real Task 1-3 repository, transition service, confirmation
  store, audit model, routes, templates, and immutable publication repository.
- Each transition consumes a distinct actor-bound token and returns a `303`.
- State assertions are repository-backed and UI-observable after each POST.
- Network connection creation is fail-closed and counted during the flow;
  count remained zero. No Scheduler collaborator is constructed or invoked.
- Audit rows are inspected before evidence emission for forbidden fields and
  sentinel token/note values; only the resulting zero count/boolean is emitted.
- Package manifests/assets are not written by the harness; before/after asset
  checksum tuples are equal.
- No Git action was performed.

## Fix Round 1

The independent review found one Important documentation/evidence accuracy
issue: the report incorrectly stated that the displayed no-match `rg` command
exited `0`. A native `rg` no-match result exits `1`.

### Correction

- The static-scan section now records `exit code 1 (expected no-match)` and
  zero matches for the displayed reproducible `--glob` command.
- The evidence schema now records `static_scan_exit_code: 1`,
  `static_scan_match_count: 0`, and
  `static_scan_status: EXPECTED_NO_MATCH`.
- `docs/PLANS.md` and `docs/PHASE23_SUBSCRIBER_WEB_PUBLISHING.md` now state the
  same native exit-code semantics.

### Fix-Round TDD and Validation

RED command:

```text
python -m unittest tests.test_dashboard_app.DashboardAppTests.test_release_queue_end_to_end_preserves_assets_and_external_boundaries -v
```

Observed RED: exit code `1`; the evidence allowlist reported all three new
static-scan fields missing.

GREEN: the same command passed `1/1`, exit code `0`. The final scan returned
zero output lines and native exit code `1`. Regenerated evidence passed the
status/count allowlist and secret-like-data scan. Syntax and programming
no-excuse checks remained clean for the Task 4 harness/wrapper.

## Fix Round 2 — Final Integrated Review

The three Important final-review findings are repaired:

- Instagram and YouTube availability now loads one validated bundle snapshot
  and nonmutatingly reads every exact manifested asset through the existing
  checksum/MIME/format/content validators. Missing and corrupt objects fail the
  channel closed; complete bundles remain available.
- Lineage selection now binds every eligible edge to its deterministic UUID-v5
  claim, including a sole candidate. Legal fixtures now derive IDs through the
  production helper; arbitrary IDs remain only in rejection regressions.
- If the accepted audit append fails after the create-only release write, the
  service writes one distinct create-only `failed` audit outcome and raises a
  redacted typed error. It never retries the release or any external action.

TDD RED: the eight focused final-fix regressions ran with exit `1`; four
missing/corrupt bundle cases, the sole arbitrary-ID case, and the absent failed
audit outcome failed for the expected reasons, while both complete-bundle
positive controls passed. GREEN: all eight passed after the seam fixes.

Fresh final-fix verification:

- required focused suite: `101/101`, exit `0`, `2.207s`;
- expanded release/dashboard scope: `130/130`, exit `0`, `4.570s`;
- full discovery: `1,237/1,237`, exit `0`, `35.535s`;
- scoped `py_compile`: exit `0`;
- programming no-excuse audit on nine changed release/audit/test files:
  zero violations;
- external-client/direct-POST scan: zero matches, native `rg` exit `1`;
- `output/channel-release-queue/channel-release-queue-verification.json` was
  regenerated through the real local FastAPI/fake-store scenario and retained
  its redacted allowlisted status/count/boolean shape.

The strict boundary remains `manual_distribution_only`: no social/video API,
network publication, Scheduler, Telegram, GCP, IAM, deployment, or Git action
was performed.
