# Task 9 final scoped re-review package

Base: `NO_GIT`; inspect current files directly.

Prior review: `.superpowers/sdd/subscriber-web-publishing/task-9-re-review.md`.
Fix report: `.superpowers/sdd/subscriber-web-publishing/task-9-fix2-report.md`.

Verify only that publish replay now uses a fresh valid CSRF token, reaches the Core fake with the same approval/hash/idempotency key, and proves a single idempotent mutation/result; stale-CSRF rejection remains separately covered. Confirm prior exact-hash, invite redaction, CSRF rotation, withdrawal/audit-pending, optional wiring, and existing tests remain intact. Do not edit. Write verdict to `.superpowers/sdd/subscriber-web-publishing/task-9-re-review-2.md` with Important/Minor/None and release status.
