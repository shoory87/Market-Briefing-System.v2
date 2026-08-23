# Task 2 Fix Round 1 Re-Review

## Verdict

**NEEDS_FIX / REQUEST CHANGES**

Fix round 1 closes the release-state read failure and competing-confirmation
race. It also adds the required typed predecessor and per-state/edge checks,
but the lineage repair is incomplete: repository reconstruction orders records
by `(requested_at_kst, release_id)` before checking predecessor links. UUID v5
values do not encode lineage order, so a valid chain whose server timestamps
tie can be reordered, causing an accepted and audited successor to be redacted
while an older state remains current.

## Scope

- Original review:
  `.superpowers/sdd/2026-08-22-channel-release-queue/task-2-review.md`
- Updated implementation/fix report:
  `.superpowers/sdd/2026-08-22-channel-release-queue/task-2-report.md`
- Governing design and Task 2 plan:
  - `docs/superpowers/specs/2026-08-22-channel-release-queue-design.md`
  - `docs/superpowers/plans/2026-08-22-channel-release-queue.md`
- Current Task 2 implementation/test files:
  - `market_briefing/dashboard_channel_release_confirmation.py`
  - `market_briefing/dashboard_channel_release_audit.py`
  - `market_briefing/dashboard_channel_releases.py`
  - `market_briefing/dashboard_channel_release_storage.py`
  - `market_briefing/dashboard_gcs_audit.py`
  - `tests/test_dashboard_channel_release_confirmation.py`
  - `tests/test_dashboard_channel_release_audit.py`
  - `tests/test_dashboard_channel_releases.py`

This re-review is limited to the three original HIGH findings and new
Critical/Important breakage within their fix scope.

## Original HIGH Finding Status

### 1. Release-state read failure must fail closed before create/audit — ADDRESSED

**Evidence:**

- `market_briefing/dashboard_channel_releases.py:151-158` converts the storage
  read failure into the fixed redacted `release_list_failed` issue.
- `market_briefing/dashboard_channel_release_confirmation.py:162-168` checks
  that issue immediately after the fresh history read and raises the typed
  `release_state_read_failed` error before release construction, create, or
  audit.
- `tests/test_dashboard_channel_release_audit.py:98-111` proves the failure
  path performs only `load -> list`, creates no release object, and appends no
  audit event.

This is a fail-closed guard on the mutation path and does not replace the
existing redacted read-only snapshot behavior.

### 2. Competing valid confirmations must produce one create-only release/audit — ADDRESSED

**Evidence:**

- `market_briefing/dashboard_channel_releases.py:217-233` derives one UUID v5
  claim from publication identity, predecessor release ID, and transition.
- `market_briefing/dashboard_channel_release_confirmation.py:195-214` uses
  that deterministic ID for the release created after the expected-state
  check.
- `market_briefing/dashboard_channel_release_storage.py:89-108` writes with
  `if_generation_match=0` and maps a GCS precondition failure to the typed
  `ChannelReleaseStoreConflictError`.
- `market_briefing/dashboard_channel_release_confirmation.py:246-255` maps the
  losing create-only claim to the typed `stale_release_conflict` outcome and
  reaches audit construction only after a successful create.
- `tests/test_dashboard_channel_release_audit.py:130-171` barrier-synchronizes
  two approvals that read the same predecessor and proves outcomes are exactly
  `APPROVED` and `stale_release_conflict`, with one successor object and one
  audit event. The reviewer reran this regression 25 times with zero failures.

The deterministic key is the atomic storage claim; the loser cannot append an
accepted audit event.

### 3. Typed predecessor plus state/lineage invariants — NOT FULLY ADDRESSED

**Severity:** HIGH / Important

**Files:**

- `market_briefing/dashboard_channel_releases.py:62-90`
- `market_briefing/dashboard_channel_releases.py:178-193`
- `market_briefing/dashboard_channel_releases.py:236-261`
- `tests/test_dashboard_channel_releases.py:50-114`
- `tests/test_dashboard_channel_releases.py:180-201`

**What is fixed:**

- `predecessor_release_id` is typed on the model.
- State validation rejects unconfirmed approvals and enforces reset
  supersession fields.
- `_valid_lineage_edge()` enforces the legal predecessor state, exact release
  ID, and channel continuity while skipping invalid records so older valid
  records can survive.

**Remaining Important issue:**

`load_latest()` sorts records by `(requested_at_kst, release_id)` at lines
178-180 and then validates each record only against the last accepted record at
lines 181-187. The release ID is now a UUID v5 hash, not a monotonic sequence,
so its ordering is unrelated to predecessor order. Equal server timestamps can
therefore place a child before its parent. The child is marked
`invalid_release_record`, even though its typed predecessor edge is valid.

The current equal-timestamp regression uses fabricated ascending UUIDs
(`000...001`, `000...002`) and therefore cannot detect this interaction with
the production UUID v5 generator. A read-only reviewer reproduction executed
the complete service-created chain at one aware KST timestamp:

```text
NEEDS_REVIEW  3ad4d91c-8f06-50c2-9f29-ce4c36d7621d
APPROVED      ad37a656-917f-5667-b072-61f48177bc67
REVIEW_RESET  cfdc6173-0774-5d95-90b7-fb82897d307c
NEEDS_REVIEW  43132f1e-5bb7-5b10-b6de-ee71f45cdf0b
```

All four transitions returned successfully and appended four accepted audit
events. A fresh repository load then returned:

```text
current REVIEW_RESET cfdc6173-0774-5d95-90b7-fb82897d307c
record_count 3
issues ['invalid_release_record']
accepted_audits 4
```

The accepted final review request is thus hidden, and a subsequent approval
using its returned release ID fails stale-state validation against the older
reset. This violates the legal-chain/read-current contract and means valid
history is not preserved reliably.

**Fix:** Reconstruct legal history from `predecessor_release_id` links rather
than assuming timestamp/UUID sort order is topological. Keep timestamp and
release ID only for deterministic selection between complete valid candidate
chains or terminal records, and redact forks/broken edges without allowing
them to poison a valid older chain. Add a regression that creates the full
chain through `ChannelReleaseTransitionService` with one shared timestamp and
the actual UUID v5 generator, then asserts four records, final
`NEEDS_REVIEW` current state, and no load issue. Include at least one
equal-timestamp two-record identity whose child UUID sorts before its parent.

## New Critical/Important Breakage in Fix Scope

No separate Critical finding was identified. The UUID-v5/timestamp ordering
failure above is the Important blocker introduced by combining the atomic-key
fix with sequential timestamp/ID lineage reconstruction.

## Verification Evidence

- Focused Task 2 command:
  `python -m unittest tests.test_dashboard_channel_release_confirmation tests.test_dashboard_channel_release_audit tests.test_dashboard_channel_releases tests.test_dashboard_gcs_audit -v`
  - Exit code `0`; 36 tests passed in 0.296 seconds.
- Concurrency regression repeated 25 times:
  - 25 runs, zero failures.
- Read-only equal-timestamp production-ID reproduction:
  - four transitions and four accepted audits succeeded;
  - repository reload retained only three records, reported one
    `invalid_release_record`, and exposed the older `REVIEW_RESET` as current.
- `py_compile` passed for all eight scoped Python implementation/test files.
- Programming no-excuse audit: `no violations in 8 file(s)`.
- AST structural scans found no broad `except Exception` handler and no empty
  exception handler in the eight scoped files.
- Secret/log/default-return text scan found no hardcoded credential assignment,
  `console.log`, or silent `return None` path in the scoped files.
- LSP diagnostics were invoked for all eight scoped Python files. The configured
  `basedpyright` server is not installed and was previously declined, so no LSP
  diagnostic result is available.
- The workspace is intentionally not a Git repository, so `git diff` is not
  available; review evidence uses the original review, updated report, current
  files, governing spec/plan, and fresh execution.

## Code Review Summary

**Files Reviewed:** 8  
**Total Issues:** 1

### By Severity

- CRITICAL: 0
- HIGH / Important: 1

## Recommendation

**REQUEST CHANGES.** Keep findings 1 and 2 closed. Repair lineage
reconstruction so predecessor links, not arbitrary UUID v5 order, determine
the legal chain; add production-ID equal-timestamp regressions before Task 2 is
approved.
