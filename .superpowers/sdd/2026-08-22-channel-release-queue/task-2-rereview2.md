# Task 2 Fix Round 2 Final Re-Review

## Verdict

**NEEDS_FIX / REQUEST CHANGES**

Fix round 2 corrects the specific equal-timestamp UUID-v5 ordering failure: a
service-created legal predecessor chain now resolves to its child even when the
child UUID sorts before its parent. The broader required invariant is still not
met, however. Reconstruction greedily commits to the minimum eligible child at
each edge, so a parseable fork can divert traversal and hide a complete valid
chain. Nodes left on the hidden valid branch are then incorrectly redacted.

## Scope

- Prior re-review:
  `.superpowers/sdd/2026-08-22-channel-release-queue/task-2-rereview.md`
- Updated implementation report:
  `.superpowers/sdd/2026-08-22-channel-release-queue/task-2-report.md`
- Governing design and plan:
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

This final re-review is limited to the equal-timestamp repair, preservation of
a valid chain in the presence of invalid/forked nodes, and new
Critical/Important breakage within Task 2 scope.

## Required Equal-Timestamp Behavior

### Legal parent/child chain with opposite UUID ordering — ADDRESSED

**Evidence:**

- `market_briefing/dashboard_channel_releases.py:178-194` no longer sorts the
  whole payload set before testing lineage. It filters pending records by
  `_valid_lineage_edge(previous, release)` first, so a child cannot be tested
  before its named predecessor merely because its UUID sorts lower.
- `tests/test_dashboard_channel_release_audit.py:103-149` creates the full
  `NEEDS_REVIEW -> APPROVED -> REVIEW_RESET -> NEEDS_REVIEW` chain through
  `ChannelReleaseTransitionService` at one shared aware KST timestamp, uses the
  production UUID-v5 generator, independently asserts that the final child UUID
  sorts below its reset predecessor, and expects all four records with no load
  issues.
- The reviewer reran that focused test as part of the 37-test Task 2 suite. It
  passed, and the loaded current record was the final `NEEDS_REVIEW` child.

The original equal-timestamp defect from fix round 1 is therefore closed.

## Finding

### [HIGH / Important] Greedy eligible-child selection lets a fork hide a valid chain

**Files:**

- `market_briefing/dashboard_channel_releases.py:178-197`
- `tests/test_dashboard_channel_release_audit.py:103-149`
- `tests/test_dashboard_channel_releases.py:50-147`

**Issue:**

The reconstruction loop chooses exactly one eligible record with:

```python
selected = min(
    eligible,
    key=lambda release: (release.requested_at_kst, release.release_id),
)
```

and permanently appends it before considering whether that branch can resolve
to the valid terminal chain. If two parseable records claim the same legal
edge, an earlier/lower dead-end fork wins. The loop does not backtrack or
compare complete candidate chains. Once the fork is selected, the genuine
successor and all of its descendants become ineligible, are left in `pending`,
and are reported as `invalid_release_record`.

This contradicts the fix-round report's claim that a fork cannot poison a valid
older chain and violates the required behavior that invalid nodes remain
redacted without hiding a legal chain.

**Reviewer reproduction:**

1. Create the four-record legal chain through the real transition service at
   the single timestamp used by the new regression. The production IDs are:

```text
NEEDS_REVIEW  3ad4d91c-8f06-50c2-9f29-ce4c36d7621d
APPROVED      ad37a656-917f-5667-b072-61f48177bc67
REVIEW_RESET  cfdc6173-0774-5d95-90b7-fb82897d307c
NEEDS_REVIEW  43132f1e-5bb7-5b10-b6de-ee71f45cdf0b
```

2. Add one individually model-valid but conflicting `APPROVED` record with ID
   `00000000-0000-0000-0000-000000000001`, the same channels/timestamp, and
   predecessor `3ad4d91c-8f06-50c2-9f29-ce4c36d7621d`.
3. Reload the repository.

Observed result:

```text
legal_terminal NEEDS_REVIEW 43132f1e-5bb7-5b10-b6de-ee71f45cdf0b
current APPROVED 00000000-0000-0000-0000-000000000001
records 2
issues ['invalid_release_record', 'invalid_release_record', 'invalid_release_record']
loaded_ids [
  '00000000-0000-0000-0000-000000000001',
  '3ad4d91c-8f06-50c2-9f29-ce4c36d7621d'
]
```

The invalid fork becomes current while three records from the genuine legal
chain are hidden and redacted. A later confirmation using the genuine terminal
release ID will consequently fail stale-state validation.

**Fix:**

Reconstruct and compare complete candidate chains instead of committing to the
first minimum eligible child. Prefer the complete legal chain and apply
timestamp/release-ID ordering only after candidate-chain validity is known;
redact records outside the selected chain. Because service-created edges also
have a deterministic UUID-v5 contract, validate or otherwise bind each stored
payload's release ID to its identity/predecessor/transition where compatibility
permits, so an arbitrary UUID cannot masquerade as the atomic edge claim. Add
an adversarial regression containing the production equal-timestamp chain plus
a parseable dead-end fork whose UUID sorts first, and assert that the four legal
records remain current/history while only the fork is redacted.

## New Critical/Important Breakage in Fix Scope

No separate Critical or Important finding was identified. The fork-poisoning
failure above is the remaining Important blocker within Task 2 scope.

## Verification Evidence

- Focused Task 2 command:
  `python -m unittest tests.test_dashboard_channel_release_confirmation tests.test_dashboard_channel_release_audit tests.test_dashboard_channel_releases tests.test_dashboard_gcs_audit -v`
  - Exit code `0`; 37 tests passed in 0.277 seconds.
- Equal-timestamp production-ID regression:
  - Passed within the focused suite; the final child whose UUID sorts below its
    parent was selected with four records and no issue.
- Adversarial fork reproduction:
  - Exit code `0`; demonstrated the incorrect `APPROVED` fork as current, only
    two retained records, and three redacted genuine-chain records.
- Adjacent immutable-publication command:
  `python -m unittest tests.test_dashboard_publications tests.test_dashboard_publication_routes -v`
  - Exit code `0`; 18 tests passed in 0.241 seconds, with only the two previously
    documented Starlette/FastAPI asyncio deprecation warnings.
- `py_compile` passed for all eight scoped Python implementation/test files.
- Programming no-excuse audit: `no violations in 8 file(s)`.
- AST structural scans found no hardcoded `api_key`, broad
  `except Exception`, empty exception handler, or debug `print` in the eight
  scoped files. The supporting text scan also found no secret/default-return
  pattern.
- LSP diagnostics were invoked for all eight scoped files. The configured
  `basedpyright` server is not installed and the user previously declined
  installation, so no LSP diagnostic result is available.
- The workspace is not a Git repository, so `git diff` is unavailable; the
  review used the prior review artifacts, updated report, governing design/plan,
  current files, and fresh execution evidence.

## Code Review Summary

**Files Reviewed:** 8  
**Total Issues:** 1

### By Severity

- CRITICAL: 0
- HIGH / Important: 1

## Recommendation

**REQUEST CHANGES.** Keep the isolated equal-timestamp ordering fix, but replace
greedy branch commitment with reconstruction that cannot let an invalid fork
hide the complete valid predecessor chain, and add the adversarial fork
regression before Task 2 is approved.
