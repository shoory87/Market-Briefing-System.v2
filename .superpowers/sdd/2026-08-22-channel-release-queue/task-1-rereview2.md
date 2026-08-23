# Task 1 Fix Round 2 Re-Review

## Verdict

**PASS / APPROVE**

The remaining Important finding is addressed. `html_pdf` is now derived only
after both manifested `report.html` and `report.pdf` objects are read through
the same fixed-key, MIME, and SHA-256 verification contract used by the public
asset read path. A missing manifested PDF removes `html_pdf` from trusted
availability, causing a newer release selecting that channel to become a fixed
redacted load issue without hiding an older valid release.

No new Critical or Important issue was found within the Task 1 fix-round-2
scope.

## Scope

- Original review:
  `.superpowers/sdd/2026-08-22-channel-release-queue/task-1-review.md`
- Fix-round-1 re-review:
  `.superpowers/sdd/2026-08-22-channel-release-queue/task-1-rereview.md`
- Current implementer report:
  `.superpowers/sdd/2026-08-22-channel-release-queue/task-1-report.md`
- Current shared files:
  - `market_briefing/dashboard_channel_releases.py`
  - `market_briefing/dashboard_publications.py`
  - `tests/test_dashboard_channel_releases.py`
- Governing Task 1 plan and eligibility contract:
  - `docs/superpowers/plans/2026-08-22-channel-release-queue.md`
  - `docs/superpowers/specs/2026-08-22-channel-release-queue-design.md`

This re-review is limited to the unresolved `html_pdf` object-validation
finding and new Critical/Important breakage introduced by its fix.

## Remaining Finding Status

### Manifested HTML/PDF objects must both exist and satisfy the existing checksum contract — ADDRESSED

**Evidence:**

- `market_briefing/dashboard_publications.py:277-305` factors the existing
  allowlisted asset read into `_read_validated_asset()`. The helper:
  - resolves only the manifested `report_html` or `report_pdf` asset;
  - uses the fixed `report.html` / `report.pdf` object key under the validated
    publication identity prefix;
  - enforces the expected MIME contract; and
  - rejects missing/read-failed objects and SHA-256 mismatches with typed,
    fixed publication errors.
- `market_briefing/dashboard_publications.py:261-275` routes the public
  `read_asset()` operation through that helper, preserving the established
  download checksum contract rather than creating an alternate validation
  path.
- `market_briefing/dashboard_publications.py:367-381` calls the same helper for
  both HTML and PDF before appending `html_pdf`. Either object's read,
  contract, or checksum failure therefore fails the availability projection
  closed.
- `market_briefing/dashboard_channel_releases.py:136-146` rejects each release
  whose selected channels are not a subset of the repository-derived trusted
  availability and records only the fixed `invalid_release_record` issue.
- `market_briefing/dashboard_channel_releases.py:149-158` sorts and selects
  only records that survived validation, so an invalid newer record cannot
  displace an older valid one.
- `tests/test_dashboard_channel_releases.py:199-225` builds a real validated
  Instagram package, deletes only the already-manifested `report.pdf` object,
  and proves all required outcomes:
  - trusted availability becomes `("instagram",)`;
  - the older Instagram release remains current; and
  - the newer `html_pdf` record produces one redacted load issue.
- `tests/test_dashboard_channel_releases.py:188-197` retains the positive
  complete-object case, proving a fully verified HTML/PDF pair remains
  selectable.

This is a root-cause repair at the shared asset-verification seam. It does not
mask the missing object with a silent default release state or create a second
unchecked asset path.

## New Critical/Important Findings

None.

## Verification Evidence

- `python -m unittest tests.test_dashboard_channel_releases tests.test_dashboard_publications tests.test_dashboard_publication_routes tests.test_dashboard_instagram tests.test_dashboard_youtube -v`
  - Exit code `0`; 58 tests passed in 1.590 seconds.
  - Only the two previously known FastAPI/Starlette Python 3.16-targeted
    asyncio deprecation warnings appeared.
- `python -m py_compile market_briefing/dashboard_channel_releases.py market_briefing/dashboard_publications.py tests/test_dashboard_channel_releases.py`
  - Exit code `0`.
- Additional read-only corrupt-object smoke:
  - replaced only the manifested `report.pdf` bytes without updating its
    checksum;
  - observed `available_release_channels == ()`;
  - observed no accepted `html_pdf` current release; and
  - observed exactly one `invalid_release_record` issue.
- AST structural scan across the three scoped files found no `print()` calls.
- Text security/error-boundary scan found no hardcoded API-key/password/token
  assignment, external POST call, broad `except Exception` /
  `except BaseException`, or bare `except` in the scoped files.
- LSP diagnostics were invoked for all three scoped Python files. The
  configured `basedpyright` server is not installed and was previously
  declined, so no LSP diagnostic result was available; syntax and focused
  regression validation above are clean.
- The workspace is intentionally not a Git repository, so `git diff` is not
  available. The review used the prior review artifacts, current files,
  governing plan/spec, and fresh execution evidence.

## Code Review Summary

**Files Reviewed:** 3  
**Total Issues:** 0

### By Severity

- CRITICAL: 0
- HIGH / Important: 0

### Recommendation

**APPROVE.** The fix-round-2 implementation closes the remaining Task 1
finding, and the scoped re-review stops with no new Critical or Important issue.
