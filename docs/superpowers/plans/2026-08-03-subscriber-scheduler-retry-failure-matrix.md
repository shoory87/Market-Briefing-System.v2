# Subscriber Scheduler Retry/Failure Matrix Implementation Plan

**Goal:** Close the local Stage 9C failure matrix for scheduled freshness without
any external deployment, send, or cloud mutation.

**Constraints:** TDD RED -> GREEN; preserve pending claims as a fail-closed
retry barrier; do not expose exception text, idempotency keys, or tokens.

## Tasks

### Task 1: Add matrix tests

- [x] Add store fakes for claim failure, update failure, pending duplicate, and
  malformed duplicate records.
- [x] Add monitor-error/timeout tests and assert safe error categories, zero or one
  monitor call as appropriate, and no secret reflection.
- [x] Run the focused runner tests and capture RED before implementation.

### Task 2: Implement safe monitor failure handling

- [x] Extend the typed result error category with `freshness_monitor_error`.
- [x] Catch only known local provider/timeout boundary errors around one monitor
  invocation and return a redacted failed result.
- [x] Keep the claimed `pending` record intact and preserve existing store behavior.

### Task 3: Verify and rehearse

- [x] Run focused and full unittest discovery, compileall, JSON and template-marker
  checks, and no-side-effect scans.
- [x] Use local TestClient/FileIdempotencyStore/manual probes to confirm safe route
  behavior and no repeated evaluation.

### Task 4: Record PASS and synchronize docs

- [x] Write `output/subscriber-web/stage9c-retry-failure-matrix-20260803.json`.
- [x] Update the SDD progress ledger, Stage 7 readiness page, and Phase 23 matrix.
- [x] Mark this Goal PASS only after fresh evidence exists.
