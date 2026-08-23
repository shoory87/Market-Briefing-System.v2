# Task 1 Fix Round 1 Re-Review

## Verdict

**NEEDS_FIX / REQUEST CHANGES**

Fix round 1 fully addresses the validated package-checksum binding and the
naive-timestamp failure. The selected-channel availability finding remains
open: `html_pdf` is derived from manifest asset IDs without proving the
referenced HTML/PDF objects exist and match their validated checksums. A missing
PDF object is therefore still presented as available and a release selecting
`html_pdf` is accepted with no issue.

## Scope

- Original review:
  `.superpowers/sdd/2026-08-22-channel-release-queue/task-1-review.md`
- Updated implementer report:
  `.superpowers/sdd/2026-08-22-channel-release-queue/task-1-report.md`
- Current shared files:
  - `market_briefing/dashboard_channel_releases.py`
  - `market_briefing/dashboard_publications.py`
  - `tests/test_dashboard_channel_releases.py`

This re-review is limited to the three original HIGH findings and new
Critical/Important breakage introduced within their fix scope.

## Original HIGH Finding Status

### 1. Validated package checksum binding — ADDRESSED

**Evidence:**

- `market_briefing/dashboard_publications.py:311-312` verifies the package bytes
  against the manifest's `package_checksum` before constructing a publication.
- `market_briefing/dashboard_publications.py:343` carries that validated
  manifest checksum into `DashboardPublication.package_checksum`.
- `market_briefing/dashboard_channel_releases.py:136-143` rejects a release
  whose checksum differs from the eligible publication checksum; the failure is
  handled as the fixed redacted `invalid_release_record` issue at lines 144-146.
- `tests/test_dashboard_channel_releases.py:137-160` proves a newer mismatched
  record is redacted while the older checksum-bound record remains current.
- `tests/test_dashboard_channel_releases.py:353-368` makes normal fixtures use
  the repository-derived publication checksum.

The release read path is now bound to the exact checksum that already validated
the publication package bytes.

### 2. Selected channels bounded by validated asset availability — NOT ADDRESSED

**Severity:** HIGH / Important

**Files:**

- `market_briefing/dashboard_publications.py:261-289`
- `market_briefing/dashboard_publications.py:352-384`
- `market_briefing/dashboard_channel_releases.py:136-143`
- `tests/test_dashboard_channel_releases.py:162-191`

**Issue:**

`_available_release_channels()` marks `html_pdf` available solely when the
validated manifest contains the `report_html` and `report_pdf` asset IDs
(`dashboard_publications.py:358-360`). It does not read either referenced object
or verify its bytes against the manifest checksum. The repository's actual
existence/checksum validation lives in `read_asset()`
(`dashboard_publications.py:261-289`), but that contract is not used when
availability is derived. `load_latest()` then trusts the incomplete availability
tuple at `dashboard_channel_releases.py:139-141`.

The new tests cover a PDF entry missing from the manifest and absent
Instagram/YouTube package candidates, but they do not cover a manifest-approved
asset whose referenced object is missing or corrupt. The following read-only
adversarial smoke deleted only the already-manifested `report.pdf` object and
observed:

```text
{'available': ('html_pdf',), 'selected': ('html_pdf',), 'issues': ()}
```

Thus a selected channel can still be approved when a required asset does not
exist, contrary to the design requirement that all chosen channel assets exist
and validate through their current repositories. The same boundary should be
checked for every required Instagram and YouTube artifact, because their
availability probes currently load package/manifest contracts but do not prove
all referenced asset bytes are readable and checksum-valid.

**Fix:** Factor a non-recursive asset-byte verification helper from the existing
publication read path and derive `html_pdf` only after both HTML and PDF objects
are readable and checksum-valid. For Instagram and YouTube, derive availability
through repository operations that validate every required allowlisted asset,
not only the package/manifest bundle. Keep failures fail-closed. Add regression
tests for missing and checksum-corrupt referenced objects for HTML/PDF,
Instagram, and YouTube, plus a positive complete-asset case.

### 3. Naive timestamp redacted while valid state survives — ADDRESSED

**Evidence:**

- `market_briefing/dashboard_channel_releases.py:52-55` uses Pydantic
  `AwareDatetime` for both release timestamps.
- `market_briefing/dashboard_channel_releases.py:65-70` additionally requires
  the KST `+09:00` offset.
- Validation occurs inside the per-record guarded load path at
  `market_briefing/dashboard_channel_releases.py:133-146`, so a naive timestamp
  becomes `invalid_release_record` before sorting.
- `tests/test_dashboard_channel_releases.py:193-215` proves the naive newer
  record is redacted and the older valid aware record remains current.

Mixed naive/aware values can no longer reach the ordering operation.

## New Critical/Important Breakage in Fix Scope

No separate new Critical/Important finding was identified. The asset-object
validation gap above is the unresolved portion of the original selected-channel
HIGH finding.

## Verification Evidence

- `python -m unittest tests.test_dashboard_channel_releases tests.test_dashboard_publications tests.test_dashboard_instagram tests.test_dashboard_youtube -v`
  - Exit code `0`; 47 tests passed.
- `python -m py_compile market_briefing/dashboard_channel_releases.py market_briefing/dashboard_publications.py tests/test_dashboard_channel_releases.py`
  - Exit code `0`.
- LSP diagnostics were requested for all three scoped Python files.
  - The configured `basedpyright` server is not installed and was previously
    declined, so no LSP diagnostic result is available.
- AST scan across the three scoped files:
  - No broad `except Exception` handler.
  - No `print()` call.
  - Two narrow fail-closed optional-channel probes use
    `except DashboardInstagramError/DashboardYouTubeError: pass`; these were
    inspected in the selected-channel path above.
- Secret/external POST text scan found no hardcoded credential assignment,
  `requests.post`, or `httpx.post` in the scoped files.
- The workspace is intentionally not a Git repository, so `git diff` is not
  available; review evidence is based on the original review, updated report,
  current shared files, and fresh execution.

## Recommendation

**REQUEST CHANGES.** Keep findings 1 and 3 closed. Complete finding 2 by proving
the existence and checksum validity of every required selected-channel object,
then add object-missing/object-corruption regression coverage before Task 1 is
approved.
