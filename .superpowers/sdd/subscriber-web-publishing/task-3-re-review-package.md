# Task 3 scoped re-review package

Base: `NO_GIT`; inspect current files directly.

Prior review: `.superpowers/sdd/subscriber-web-publishing/task-3-review.md`.
Fix report: `.superpowers/sdd/subscriber-web-publishing/task-3-fix-report.md`.

## Required re-checks

1. `run_transaction` retries the supported Google transient exceptions (`Aborted`, `ServiceUnavailable`, `DeadlineExceeded`, `ResourceExhausted`) with bounded attempts, while preserving fake retry behavior and without import-time credentials/network.
2. `revoke_all_sessions` performs only an atomic subscriber epoch transition; protected reads reject all stale sessions and no unbounded transaction fan-out remains.
3. Injected clients expose an explicit database identity that must match the requested database before any document operation; the production factory remains database-scoped.
4. Collection constants/path helpers cover `subscribers`, `invites`, `sessions`, `publication_releases`, and `activity_views`.
5. New Firestore-specific fail-closed tests cover wrong HMAC, revoked/expired invite, inactive/expired subscriber, naive timestamps, high-cardinality revoke-all, and no raw secret persistence.

Do not edit files. Run focused tests/import/compile checks as needed. Write verdict to `.superpowers/sdd/subscriber-web-publishing/task-3-re-review.md` with Important/Minor/None labels and release-blocking status. Identify any regression from the prior implementation or fixes.
