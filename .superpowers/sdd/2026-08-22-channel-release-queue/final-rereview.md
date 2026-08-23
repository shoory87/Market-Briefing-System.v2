# Channel Release Queue — Final Re-review

## Verdict

**NEEDS_FIX / REQUEST CHANGES**

Two of the three prior Important findings are repaired. The complete
Instagram/YouTube asset validation and deterministic UUID-v5 lineage checks
pass code inspection and fresh regressions. The failed-audit fix is not durable
when the production audit store remains unavailable, so one Important finding
remains open.

### Severity summary

- CRITICAL: 0
- IMPORTANT / HIGH: 1
- LOW: 1

## Resolved findings

1. **Complete Instagram/YouTube asset validation — resolved.**
   `dashboard_publications.py:391` and `:404` call repository-level bundle
   validation. `dashboard_instagram.py:172-179` and
   `dashboard_youtube.py:222-229` load one validated bundle and read every
   manifested asset through the existing checksum/content validation seam.
   Fresh complete, missing-object, and corrupt-object regressions passed for
   both channels.
2. **Deterministic UUID on every lineage edge — resolved.**
   `dashboard_channel_release_lineage.py:43-61` filters every eligible edge,
   including a sole candidate, against `deterministic_channel_release_id()`.
   The sole arbitrary-ID rejection regression passed, and legal fixtures now
   derive IDs through the production helper.

## Open findings

### [IMPORTANT] The production failed-audit outcome reuses the unavailable audit store

**Files:**

- `market_briefing/dashboard_channel_release_confirmation.py:277-283`
- `market_briefing/dashboard_channel_release_audit.py:48-57`
- `market_briefing/dashboard_gcs_audit.py:65-91`
- `tests/test_dashboard_channel_release_confirmation.py:95-109`

**Issue:**

After the accepted audit append fails, the service calls `append_failed()`, but
the production `GcsDashboardAuditStore.append_failed()` immediately delegates
to the same `append()` method and same bucket writer that just failed. A fresh
persistent-`GoogleAPIError` probe produced
`channel_release_audit_failure_record_failed`; no failed outcome was durable.
The regression fake does not model this production condition: its `fail` flag
breaks only `append()`, while `append_failed()` always succeeds.

This still violates the binding failure rule at
`docs/superpowers/specs/2026-08-22-channel-release-queue-design.md:159-160` and
the prior review's requirement that the failed outcome remain recordable when
the primary audit store is unavailable.

**Fix:** Persist the recovery outcome through a genuinely independent durable
seam (for example, a create-only recovery/outbox record owned by the successful
release store), or atomically co-locate the audit recovery claim with the
release write. Add a GCS-shaped regression where the accepted audit write and
the primary audit store's failed-outcome write both fail, and prove a durable
redacted outcome still exists. If that guarantee is intentionally impossible,
revise the binding design contract explicitly instead of claiming it is met.

### [LOW] The programming-audit evidence is not reproducible as written

**Files:**

- `.superpowers/sdd/2026-08-22-channel-release-queue/final-fix-report.md:22`
- `.superpowers/sdd/2026-08-22-channel-release-queue/task-4-report.md:193-194`

**Issue:** The reports claim zero violations in nine changed files but do not
name the files or command. Ten Python files in the final-fix surface have the
corresponding timestamps, and the installed no-excuse checker reports existing
violations when run over that full set.

**Fix:** Record the exact command and file allowlist, and state whether legacy
baseline violations were excluded; otherwise correct the file count/scope.

## Fresh validation

- Final-fix regressions: `8/8` passed.
- Required focused suite: `101/101` passed.
- Expanded release/dashboard scope: `130/130` passed.
- Full unittest discovery: `1,237/1,237` passed.
- Scoped `py_compile`: passed for the ten inspected implementation/test files.
- External-client/direct-POST scan: zero matches, native `rg` exit `1`.
- The verification JSON remains redacted and its reported counts/booleans match
  the fresh end-to-end run.
- LSP diagnostics were invoked on all ten inspected Python files, but
  `basedpyright` is not installed and installation was previously declined.

## Recommendation

**REQUEST CHANGES.** Keep the two resolved fixes, repair or explicitly revise
the durable failed-audit contract, and make the programming-audit evidence
reproducible before final approval.
