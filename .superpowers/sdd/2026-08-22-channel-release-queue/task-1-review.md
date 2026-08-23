# Task 1 Code Review: Immutable Channel-Release Domain and Repository

## Verdict

**NEEDS_FIX**

Task 1 is correctly limited to a read-only weekly/monthly repository, uses the
exact hash-addressed release prefix, keeps malformed issue reporting redacted,
and adds no external-channel or GCP surface. However, three HIGH-severity
contract failures prevent approval: valid-looking release records are not bound
to the validated publication checksum or available assets, and a malformed
naive timestamp can abort the whole snapshot load instead of being redacted.

## Scope Reviewed

- `docs/superpowers/plans/2026-08-22-channel-release-queue.md`, Task 1
- `docs/superpowers/specs/2026-08-22-channel-release-queue-design.md`
- `.superpowers/sdd/2026-08-22-channel-release-queue/task-1-report.md`
- `market_briefing/dashboard_channel_releases.py`
- `market_briefing/dashboard_publications.py`
- `tests/test_dashboard_channel_releases.py`

## Severity Summary

- CRITICAL: 0
- HIGH: 3
- MEDIUM: 0
- LOW: 0

## Findings

### [HIGH] Release records are not bound to the validated package checksum

**Files:**

- `market_briefing/dashboard_publications.py:103`
- `market_briefing/dashboard_publications.py:323`
- `market_briefing/dashboard_channel_releases.py:119`
- `tests/test_dashboard_channel_releases.py:243`

`DashboardPublication` does not expose the manifest's validated
`package_checksum`, and `_load_group()` drops `manifest.package_checksum` when
constructing the publication read model. `load_latest()` therefore checks only
record identity and accepts any syntactically valid 64-character checksum. The
happy-path test fixture hard-codes `"a" * 64`, which differs from the loaded
manifest checksum, yet the record is selected with no issue.

This violates the design requirement that `package_checksum` be the exact
checksum from the validated manifest and the Task 1 constraint to derive it
from `DashboardPublication`. A stale or forged record can consequently be
presented as the current release decision for package bytes it was never bound
to.

**Fix:** Add the validated manifest checksum to `DashboardPublication`, populate
it only inside `_load_group()`, and require every loaded release record's
`package_checksum` to equal it. Redact mismatches as `invalid_release_record`.
Add one passing test using the actual manifest checksum and one regression test
proving a checksum mismatch is ignored without hiding an older valid record.

### [HIGH] Selected release channels are not checked against validated available assets

**Files:**

- `market_briefing/dashboard_channel_releases.py:84`
- `market_briefing/dashboard_channel_releases.py:95`
- `market_briefing/dashboard_channel_releases.py:119`
- `tests/test_dashboard_channel_releases.py:243`

Eligibility verifies that every asset already present on the publication has
`QA_PASS`, but neither `eligibility()` nor `load_latest()` proves that every
selected `ChannelRelease.channels` entry has the required validated assets.
The current fixture publication contains only an HTML asset, while the accepted
release claims both `html_pdf` and `instagram`; the repository returns it as
current with an empty issue list.

This violates the spec's requirement that all chosen channel assets exist and
validate through their current repositories and the Task 1 constraint to derive
available assets from the validated publication. It can show an approved manual
distribution state for assets that do not exist or were never validated.

**Fix:** Represent release-channel availability as trusted data derived during
publication/repository validation, including the complete HTML+PDF requirement
and the existing Instagram/YouTube repository contracts. Reject/redact any
release whose channels are not a non-empty subset of that derived availability.
Add regression cases for missing PDF, missing Instagram, missing YouTube, and a
valid subset.

### [HIGH] A naive release timestamp crashes snapshot loading instead of becoming a redacted issue

**Files:**

- `market_briefing/dashboard_channel_releases.py:44`
- `market_briefing/dashboard_channel_releases.py:119`
- `market_briefing/dashboard_channel_releases.py:127`

`requested_at_kst` uses unconstrained `datetime`, so Pydantic accepts both aware
and naive timestamps. If the store contains one of each, both records pass
validation and sorting raises `TypeError: can't compare offset-naive and
offset-aware datetimes`. This escapes `load_latest()` and prevents an older
valid record from being selected.

That directly violates the failure contract that malformed records are ignored
and cannot hide older valid state. It also contradicts the field's KST/server
timestamp contract.

**Fix:** Parse release timestamps as timezone-aware values at the model boundary
(and normalize or validate the required KST offset before comparison). A naive
timestamp must become a redacted invalid-record issue. Add a mixed aware/naive
regression test proving the aware valid record remains current.

## Passing Contract Checks

- Read-only Task 1 boundary: `ChannelReleaseStore` exposes only
  `list_text()`; no write/transition surface was added.
- Weekly/monthly restriction and safety/download checks are present.
- The queried prefix is exactly
  `channel_releases/{date}/{briefing_type}/{namespace}/{content_hash}/` and is
  built from the validated identity model.
- Invalid JSON, duplicate channels, and identity mismatches are reported using
  fixed redacted issue codes.
- No external social/video client, HTTP POST, GCP, IAM, Scheduler, Telegram, or
  route implementation appears in the Task 1 module.
- `DashboardPublication.release_snapshot` is optional and defaults to `None`,
  preserving existing callers.

## Verification Evidence

- `python -m unittest tests.test_dashboard_channel_releases tests.test_dashboard_publications tests.test_dashboard_publication_routes -v`
  - 28 tests passed.
- `python -m py_compile market_briefing/dashboard_channel_releases.py market_briefing/dashboard_publications.py tests/test_dashboard_channel_releases.py`
  - Passed.
- Programming no-excuse audit on the new production/test module
  - No violations.
- AST structural scan found two explicit `try/except` blocks and no `print()`;
  manual inspection found no broad or silent exception handler.
- LSP diagnostics were requested for all three modified Python files, but the
  configured `basedpyright` server is not installed and was previously declined,
  so no LSP result was available.
- Adversarial checksum/asset check reproduced acceptance of a release checksum
  different from the manifest checksum and acceptance of
  `('html_pdf', 'instagram')` for a publication whose only asset channel is
  `('html',)`.
- Adversarial timestamp check reproduced an unhandled `TypeError` for mixed
  aware and naive `requested_at_kst` values.

## Recommendation

**REQUEST CHANGES.** Resolve all three HIGH findings and add the specified
regression coverage before Task 1 is treated as complete.
