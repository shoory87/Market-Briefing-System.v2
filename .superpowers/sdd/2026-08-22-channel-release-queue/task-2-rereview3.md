# Task 2 Fix Round 3 Re-Review

## Verdict

**NEEDS_FIX / REQUEST CHANGES**

Fix round 3 closes the exact lower-arbitrary-UUID fork reproduction from round
2 and keeps equal-timestamp traversal dependency-first. The broader history
invariant is still incomplete at the storage boundary: release listing drops
the object name before validation, so a second parseable object can reuse the
genuine deterministic payload `release_id`. The lineage resolver then sees two
deterministically bound candidates, stops at the older terminal, and rejects
the complete independent valid chain along with the fork.

## Scope

- Original review and prior re-reviews:
  - `.superpowers/sdd/2026-08-22-channel-release-queue/task-2-review.md`
  - `.superpowers/sdd/2026-08-22-channel-release-queue/task-2-rereview.md`
  - `.superpowers/sdd/2026-08-22-channel-release-queue/task-2-rereview2.md`
- Updated implementation report:
  `.superpowers/sdd/2026-08-22-channel-release-queue/task-2-report.md`
- Governing design and plan:
  - `docs/superpowers/specs/2026-08-22-channel-release-queue-design.md`
  - `docs/superpowers/plans/2026-08-22-channel-release-queue.md`
- Current Task 2 implementation/test files:
  - `market_briefing/dashboard_channel_release_confirmation.py`
  - `market_briefing/dashboard_channel_release_audit.py`
  - `market_briefing/dashboard_channel_releases.py`
  - `market_briefing/dashboard_channel_release_lineage.py`
  - `market_briefing/dashboard_channel_release_storage.py`
  - `market_briefing/dashboard_gcs_audit.py`
  - `tests/test_dashboard_channel_release_confirmation.py`
  - `tests/test_dashboard_channel_release_audit.py`
  - `tests/test_dashboard_channel_releases.py`

This review flags only Critical/Important defects in the Task 2 fix scope.

## Required History Behavior

### Ordinary parseable lower-UUID fork — ADDRESSED

`market_briefing/dashboard_channel_release_lineage.py:27-32` first filters by
the exact legal predecessor edge. When more than one payload claims that edge,
`market_briefing/dashboard_channel_release_lineage.py:51-60` selects the one
whose UUID matches the deterministic identity/predecessor/transition claim.
The arbitrary UUID fork from round 2 is therefore left in `rejected` while the
service-created chain remains accepted.

`tests/test_dashboard_channel_release_audit.py:101-157` exercises the real
four-record service chain at one timestamp, injects the lower arbitrary UUID
approval fork, and proves that only the fork becomes one redacted issue. The
focused suite rerun passed this test.

### Equal timestamps resolve predecessors before tie-break — ADDRESSED

The resolver does not globally sort records by timestamp or UUID. It computes
eligible children from `_valid_lineage_edge(previous, release)` before any
deterministic-claim selection. The service-created equal-timestamp regression
also independently proves that the final child UUID sorts below its reset
predecessor while the full chain remains current. This closes the round-1
timestamp/UUID topological-order defect.

## Finding

### [HIGH / Important] A mis-keyed duplicate deterministic claim still suppresses the complete valid chain

**Files:**

- `market_briefing/dashboard_channel_release_storage.py:76-85`
- `market_briefing/dashboard_channel_releases.py:118-121`
- `market_briefing/dashboard_channel_releases.py:160-180`
- `market_briefing/dashboard_channel_release_lineage.py:43-60`
- `tests/test_dashboard_channel_release_audit.py:101-157`

**Issue:**

The storage contract returns only payload text. `GcsChannelReleaseStore` knows
each blob name but discards it at lines 80-85, and the repository consequently
cannot verify the design contract
`.../{release_id}.json` against the parsed payload's `release_id`.

This defeats round 3's deterministic disambiguation. A second object under a
different UUID filename can contain a parseable payload that copies the
genuine deterministic release ID but changes another valid field such as
`requested_by` or `review_note`. Both payloads pass repository parsing and
edge validation. `_select_unambiguous_edge()` finds two candidates whose
`release_id` equals `expected_id`, so `len(bound) == 2` and it returns `None`.
Because traversal stops immediately, the genuine `NEEDS_REVIEW -> APPROVED ->
REVIEW_RESET` chain is also left pending and redacted.

This is not a hypothetical state excluded by the current adapter: GCS object
names are distinct, and the adapter deliberately erases the only evidence that
identifies the mis-keyed payload. The create-only key contract makes the
canonical object unambiguous if its name is preserved.

**Reviewer reproduction:**

1. Create a genuine deterministic `NEEDS_REVIEW -> APPROVED -> REVIEW_RESET`
   chain through `ChannelReleaseTransitionService`, using one shared aware KST
   timestamp.
2. Add a fourth GCS blob under
   `ffffffff-ffff-ffff-ffff-ffffffffffff.json` whose parseable JSON copies the
   genuine root release ID but changes `requested_by` and `review_note`.
3. Load the repository through the real `GcsChannelReleaseStore` adapter.

Observed:

```text
valid_terminal REVIEW_RESET cfdc6173-0774-5d95-90b7-fb82897d307c
current None
record_count 0
issues [invalid_release_record, invalid_release_record,
        invalid_release_record, invalid_release_record]
```

The same result was reproduced with both forward and reverse payload order, so
it is not an iteration-order artifact. One parseable conflicting fork hides
all three genuine records instead of being the sole redacted node.

**Why this is Important:**

The failure violates the design's immutable object layout and explicit rule
that malformed/newer records cannot hide older valid history. On the mutation
path it also turns the snapshot into empty/older state and prevents the valid
edge from progressing, because recreating its already-existing deterministic
object key conflicts. One bad object can therefore deny the release queue's
history and future transitions.

**Fix:**

Preserve storage identity across the read boundary. Return a typed keyed object
(for example, object key plus payload) from `ChannelReleaseStore`, validate
that the filename UUID exactly equals the parsed payload `release_id`, and
redact a mismatch before lineage resolution. The canonical create-only object
then remains the sole candidate for its deterministic ID. Add a GCS-boundary
regression with the equal-timestamp service-created three-record chain plus a
different filename carrying the copied deterministic root/edge ID; assert the
valid terminal and all three valid records survive with exactly one redacted
issue. Keep the existing arbitrary-UUID fork regression as a separate case.

## Original Finding Status

- Release-history read failure fails closed before release/audit writes:
  **ADDRESSED**.
- Competing confirmations contend on one deterministic create-only key and
  only one release/audit wins: **ADDRESSED**.
- Equal-timestamp predecessor reconstruction and ordinary arbitrary-UUID fork
  handling: **ADDRESSED**, subject to the storage-identity blocker above.

## New Critical/Important Breakage in Fix Scope

No Critical issue was identified. The storage-identity/deterministic-claim
ambiguity above is one remaining Important blocker in the history-invariant
fix scope.

## Verification Evidence

- Focused Task 2 suite:
  `python -m unittest tests.test_dashboard_channel_release_confirmation tests.test_dashboard_channel_release_audit tests.test_dashboard_channel_releases tests.test_dashboard_gcs_audit -v`
  - Exit code `0`; `37/37` tests passed in `0.328s`.
- Adjacent immutable-publication suite:
  `python -m unittest tests.test_dashboard_publications tests.test_dashboard_publication_routes -v`
  - Exit code `0`; `18/18` tests passed in `0.207s`.
  - Only the two previously documented Starlette/FastAPI Python 3.16-targeted
    asyncio deprecation warnings appeared.
- `py_compile` passed for all nine scoped Python implementation/test files.
- Programming no-excuse audit: `no violations in 9 file(s)`.
- AST structural scans found no debug `print`, broad `except Exception`, or
  empty exception handler in the nine scoped files. Secret/default-return text
  scanning found no hardcoded credential assignment; the sole `return None`
  is the resolver's explicit no-selection result.
- LSP diagnostics were invoked for all nine scoped Python files. The configured
  `basedpyright` server is not installed and was previously declined, so no LSP
  diagnostic result is available.
- The workspace is not a Git repository, so `git diff` is unavailable; review
  evidence uses the prior review artifacts, updated report, governing spec and
  plan, current files, and fresh execution/reproduction evidence.

## Code Review Summary

**Files Reviewed:** 9  
**Total Issues:** 1

### By Severity

- CRITICAL: 0
- HIGH / Important: 1

## Recommendation

**REQUEST CHANGES.** Preserve and validate the release object name at the
repository boundary so a mis-keyed parseable duplicate deterministic claim is
redacted without suppressing the independent valid chain; add the keyed-GCS
adversarial regression before approving Task 2.
