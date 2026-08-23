# Task 2 Code Review: Actor-Bound Confirmation, Create-Only Transitions, and Audit

## Verdict

**NEEDS_FIX / REQUEST CHANGES**

## Findings

### [HIGH] Release history read failure is treated as empty state

`DashboardChannelReleaseRepository.load_latest()` converts storage failure into
`current=None`, and the transition service checks only `current`. A request
with no expected release can create and audit a new record without proving the
actual current state. A mutation read failure must instead return a fixed
`release_state_read_failed` error before any release or audit write.

### [HIGH] Expected-state check and create-only write are not atomic

Two valid approval tokens can observe the same `NEEDS_REVIEW` record and each
create a distinct UUID-keyed `APPROVED` record. Object create-only protects the
new keys, not the shared predecessor state. The store boundary needs a
deterministic compare-and-create claim keyed by identity, predecessor, and
transition, with a typed stale/conflict outcome for the loser. Add a concurrent
regression that proves one write/audit wins.

### [HIGH] Release records do not enforce state or lineage invariants

The model accepts `APPROVED` without confirmation fields and `REVIEW_RESET`
without an approved predecessor. Repository loading selects those malformed
records as current. Encode per-state fields and validate a legal chain:
`NEEDS_REVIEW -> APPROVED -> REVIEW_RESET`, with a reset referencing the exact
approved release. Invalid records must be redacted while preserving the latest
older valid chain.

## Passing checks

- Digest-only tokens, actor binding, one-time consumption, and 120-second TTL
  are present.
- Normal-path eligibility rechecks checksum/channel availability and expected
  release ID.
- GCS release creation uses generation-match zero and audit follows successful
  creation only.
- No route, external channel, GCP, Scheduler, or Telegram surface was added.

## Verification from reviewer

- Focused Task 2 suites: 31 tests passed.
- `py_compile` and programming no-excuse audit passed.
- LSP diagnostics unavailable because basedpyright is not installed.
