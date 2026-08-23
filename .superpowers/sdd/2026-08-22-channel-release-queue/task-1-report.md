# Task 1 Report: Immutable Channel-Release Domain and Read Repository

## Outcome

Implemented the Task 1-only immutable `channel_release.v1` domain and read
repository. The repository accepts only validated weekly/monthly Dashboard
publications, reads only the exact hash-bound `channel_releases/` identity
prefix, ignores malformed records through redacted load issues, and selects the
newest valid record by `(requested_at_kst, release_id)`.

No route, template, GCP, configuration, scheduler, Telegram, IAM, external API,
or write-store surface was added.

## Changed Files

- `market_briefing/dashboard_channel_releases.py`
  - Added frozen/strict `ChannelRelease` and `ChannelReleaseState` models.
  - Added non-empty allowlisted channel validation and duplicate rejection.
  - Added immutable `ChannelReleaseSnapshot` and redacted load issues.
  - Added read-only `ChannelReleaseStore.list_text()` protocol.
  - Added weekly/monthly eligibility checks and exact identity-prefix loading.
  - Added safe malformed-record handling and deterministic newest-record
    selection.
- `market_briefing/dashboard_publications.py`
  - Added optional `release_snapshot: ChannelReleaseSnapshot | None = None`.
  - Added only the forward-model rebuild required for the mutually referenced
    Pydantic read models; publication asset/status/checksum behavior is
    unchanged.
- `tests/test_dashboard_channel_releases.py`
  - Added 10 unittest cases covering weekly/monthly eligibility, daily and
    unsafe rejection, exact prefix selection, timestamp/UUID ordering,
    malformed JSON, duplicate channels, identity mismatch, empty history, and
    the publication snapshot default.

## TDD Evidence

### RED

Command:

```text
python -m unittest tests.test_dashboard_channel_releases -v
```

Observed result: exit code `1`. The test module failed to import with:

```text
ModuleNotFoundError: No module named 'market_briefing.dashboard_channel_releases'
Ran 1 test in 0.001s
FAILED (errors=1)
```

This was the expected RED reason: the requested production module did not yet
exist.

### GREEN

Focused command required by the plan:

```text
python -m unittest tests.test_dashboard_channel_releases tests.test_dashboard_publications -v
```

Observed result: exit code `0`; `18` tests ran and all passed in `0.011s`.

Adjacent publication-route regression:

```text
python -m unittest tests.test_dashboard_publication_routes -v
```

Observed result: exit code `0`; `10` tests ran and all passed in `0.282s`.
FastAPI/Starlette emitted two existing Python 3.16-targeted asyncio deprecation
warnings; there were no test failures.

Import-order smoke checks both passed:

```text
import-order-publications-first: OK
import-order-releases-first: OK
```

## Static and Syntax Verification

- `python -m py_compile market_briefing/dashboard_channel_releases.py market_briefing/dashboard_publications.py tests/test_dashboard_channel_releases.py`
  - Exit code `0`.
- Programming-guidance no-excuse audit on the two new files:
  - `no violations in 2 file(s)`.
- `basedpyright` diagnostics were not run because the configured LSP server is
  not installed and installation was previously declined.
- Ruff was not run because `python -m ruff` reported `No module named ruff`.

## Tests Not Run

- The full repository unittest suite was not run; Task 1's focused repository,
  existing publication, and adjacent publication-route suites were run.
- No browser/E2E, GCP, external service, scheduler, Telegram, Instagram API, or
  YouTube API test was run because Task 1 adds no such surface and those actions
  are explicitly out of scope.

## Self-Review and Line Counts

- `market_briefing/dashboard_channel_releases.py`: `156` total lines, `124`
  pure lines.
- `tests/test_dashboard_channel_releases.py`: `256` total lines, `215` pure
  lines.
- `market_briefing/dashboard_publications.py`: `472` total lines, `415` pure
  lines; this was already an oversized module, and Task 1 added only the
  optional snapshot field plus forward-model resolution. No unrelated split or
  cleanup was attempted.
- Search found no `TODO`, `FIXME`, write method, or external social/video/HTTP
  client import in the new Task 1 files.
- The release repository exposes only `eligibility()` and `load_latest()`;
  create-only transitions remain intentionally deferred to Task 2.
- Malformed issue objects contain only fixed codes and do not retain payload,
  identity, note, actor, or channel data.
- No files assigned to Task 2 or later were changed.

## Fix Round 1

### Reviewer Findings Addressed

1. **Package checksum binding**
   - `DashboardPublication` now exposes the validated manifest
     `package_checksum`; `_load_group()` is the production source that
     populates it.
   - Release records whose checksum differs from that trusted value become a
     fixed `invalid_release_record` issue and cannot hide an older valid
     release.
   - Happy-path release fixtures now use the publication's actual validated
     manifest checksum rather than a synthetic checksum.
2. **Selected-channel availability**
   - `DashboardPublication.available_release_channels` is derived while the
     publication repository holds the validated package boundary.
   - `html_pdf` requires both validated `report_html` and `report_pdf` assets.
   - `instagram` and `youtube` require candidate artifacts plus a successful
     load through the existing `DashboardInstagramRepository` and
     `DashboardYouTubeRepository` contracts.
   - A release record is accepted only when its non-empty selected channels
     are a subset of this trusted availability; missing PDF, Instagram, and
     YouTube selections are redacted as invalid records.
3. **Timezone-aware KST timestamps**
   - Release timestamps now parse as Pydantic `AwareDatetime` values and must
     have the KST `+09:00` offset.
   - A naive timestamp fails at the record boundary, becomes a redacted issue,
     and no longer reaches mixed-aware sorting; the older valid state remains
     current.

### Fix-Round TDD Evidence

RED command:

```text
python -m unittest tests.test_dashboard_channel_releases.DashboardChannelReleaseRepositoryTests.test_checksum_mismatch_is_redacted_and_keeps_older_valid_state tests.test_dashboard_channel_releases.DashboardChannelReleaseRepositoryTests.test_unavailable_selected_channel_is_redacted tests.test_dashboard_channel_releases.DashboardChannelReleaseRepositoryTests.test_valid_html_pdf_subset_is_selected tests.test_dashboard_channel_releases.DashboardChannelReleaseRepositoryTests.test_naive_timestamp_is_redacted_and_keeps_older_valid_state -v
```

Observed RED: exit code `1`. The stale checksum was selected, missing PDF /
Instagram / YouTube channels were accepted, the trusted availability field did
not exist, and mixed naive/aware timestamps raised the reproduced unhandled
`TypeError`.

Targeted GREEN for those four tests: exit code `0`; `4` tests passed.

Fresh combined regression command:

```text
python -m unittest tests.test_dashboard_channel_releases tests.test_dashboard_publications tests.test_dashboard_publication_routes tests.test_dashboard_instagram tests.test_dashboard_youtube -v
```

Observed result: exit code `0`; `57` tests passed in `1.519s`. The publication
route suite emitted only the two previously observed FastAPI/Starlette Python
3.16-targeted asyncio deprecation warnings.

An in-memory positive contract smoke built real Instagram and YouTube packages
through their existing workers and loaded the resulting publication through
`DashboardPublicationRepository`. It observed:

```text
available_release_channels=html_pdf,instagram,youtube
package_checksum_bound=True
```

### Fix-Round Static and Scope Evidence

- `python -m py_compile` on the three modified Python files: exit code `0`.
- Programming no-excuse audit on the new production/test modules:
  `no violations in 2 file(s)`.
- Scope scan found no write method, external HTTP/social client, Google Cloud,
  Telegram, Scheduler, or route action in the Task 1 module/tests.
- Current line counts:
  - `market_briefing/dashboard_channel_releases.py`: `178` total / `145` pure.
  - `tests/test_dashboard_channel_releases.py`: `389` total / `330` pure. The
    assigned single Task 1 test module carries a documented `SIZE_OK` waiver so
    the full boundary matrix remains together without creating an unassigned
    Task 2+ test file.
  - `market_briefing/dashboard_publications.py`: `521` total / `463` pure; the
    pre-existing oversized module was not refactored outside Task 1 scope.
- `basedpyright` remains unavailable because the configured LSP is not
  installed and installation was previously declined. Ruff remains unavailable
  in the current Python environment.
- The full repository suite and browser/GCP/external-service suites were not
  run; the five directly affected and adjacent suites above were run.

## Fix Round 2

### Finding Addressed

`html_pdf` availability no longer trusts manifest asset IDs alone.
`DashboardPublicationRepository` now factors the existing fixed-key object
read, MIME contract, and SHA-256 verification into a non-recursive private
helper. Both the public `read_asset()` path and the trusted release-channel
projection use that same helper. `html_pdf` is included only after both
`report.html` and `report.pdf` bytes are readable and match their manifested
checksums.

A missing object reported through either the normal `KeyError`/`OSError`
boundary or the existing typed publication storage error fails closed without
making the base publication unreadable; it simply removes `html_pdf` from the
trusted availability tuple. Consequently, a release selecting it becomes the
fixed redacted `invalid_release_record` issue.

### TDD Evidence

RED command:

```text
python -m unittest tests.test_dashboard_channel_releases.DashboardChannelReleaseRepositoryTests.test_missing_manifested_pdf_redacts_newer_record_and_keeps_older -v
```

Observed RED: exit code `1`; the newer `html_pdf` release was selected even
though only the already-manifested `report.pdf` object had been removed. The
expected older Instagram release ID did not survive.

After extracting the shared byte/checksum helper, the same focused command
passed: `1/1` test in `0.170s`.

Fresh focused and adjacent regression command:

```text
python -m unittest tests.test_dashboard_channel_releases tests.test_dashboard_publications tests.test_dashboard_publication_routes tests.test_dashboard_instagram tests.test_dashboard_youtube -v
```

Observed result: exit code `0`; `58/58` tests passed in `1.591s`. The only
output beyond passing tests was the same two pre-existing FastAPI/Starlette
Python 3.16-targeted asyncio deprecation warnings.

### Static and Scope Evidence

- `python -m py_compile` on the three modified Python files: exit code `0`.
- Programming no-excuse audit: `no violations in 2 file(s)` for the new Task 1
  production/test modules.
- The regression uses a real validated Instagram package as the older release
  channel, deletes only the manifested PDF object, and proves:
  - `available_release_channels == ("instagram",)`;
  - the older release remains current;
  - the newer `html_pdf` record produces one redacted load issue.
- No route, write, GCP, scheduler, Telegram, external HTTP, Instagram API, or
  YouTube API surface was added or changed.
- No Task 2+ file was changed.
