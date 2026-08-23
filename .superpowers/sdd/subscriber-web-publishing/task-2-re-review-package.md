# Task 2 scoped re-review package

Base: `NO_GIT`; review current files directly.

## Prior review findings

- Important/release-blocking: local `create_session` accepted an expiry beyond the approved 30-day absolute lifetime.
- Minor: missing tests for revoked/inactive invite consumers and revoked/epoch-stale listing entries.

## Fix artifacts

- Fix report: `.superpowers/sdd/subscriber-web-publishing/task-2-fix-report.md`
- Files changed since the prior review: `market_briefing/subscriber_local_store.py`, `tests/test_subscriber_store.py`

## Scoped re-review instructions

Read the prior review and fix report, then inspect the current files. Confirm:

1. `create_session` rejects any `expires_at > created_at + 30 days`, while accepting the exact boundary (and clearly handling shorter expiry).
2. The check cannot be bypassed by the injected store clock or delayed persistence.
3. New tests cover the 30-day boundary and over-boundary rejection, and the prior minor fail-closed branches.
4. No regressions were introduced in invite/session/revocation/epoch/listing behavior, HMAC injection, or secret handling.

Run the focused suite if useful. Do not edit files. Write the verdict to `.superpowers/sdd/subscriber-web-publishing/task-2-re-review.md` with any remaining findings labeled Important/Minor/None and release-blocking status.
