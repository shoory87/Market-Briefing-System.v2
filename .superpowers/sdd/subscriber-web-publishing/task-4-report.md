# Task 4 Report — Immutable Approval and Release State

Date: 2026-08-01 KST

## Delivered

- Added `subscriber_web_approval.v1` sidecars with verified identity and exact
  content, manifest, package, HTML, and PDF checksum metadata.
- Added deterministic in-memory metadata-only approval/release storage; no
  artifact bytes are copied into approval or release records.
- Added fail-closed eligibility checks for the allowed weekly/monthly report
  types, `QA_PASS` manifest/assets, immutable paths, package safety, and
  verified HTML/PDF checksums.
- Added explicit publish, correction/supersession, withdrawal, idempotency,
  and KST-date twelve-month resolution behavior. No automatic publication or
  external call is present.
- Added a Dashboard repository adapter that preserves the existing immutable
  package/manifest verification boundary. Existing Dashboard behavior was not
  modified.

## Verification

```text
python -m unittest tests.test_subscriber_publication -v
Ran 8 tests in 0.012s — OK

python -m unittest tests.test_dashboard_publications tests.test_dashboard_publication_routes tests.test_publication_builder -v
Ran 28 tests in 1.576s — OK
```

The existing FastAPI route test emitted two upstream Python 3.14 deprecation
warnings for `asyncio.iscoroutinefunction`; all tests passed.

## Safety and Scope

- No GCP, GCS, Firestore, IAM, Scheduler, Telegram, or other network/API call.
- No package, manifest, HTML/PDF artifact, or `final_briefing.parts` mutation.
- No deployment, commit, or PR.

`NO_GIT`

## Remaining Boundary

The in-memory storage is intentionally deterministic and process-local. A
later persistent store must implement its conditional create/replace operations
atomically to preserve the same idempotency and one-current-release invariant
under concurrent workers.
