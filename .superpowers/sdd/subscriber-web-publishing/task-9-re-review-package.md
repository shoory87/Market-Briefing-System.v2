# Task 9 scoped re-review package

Base: `NO_GIT`; inspect current files directly.

Prior review: `.superpowers/sdd/subscriber-web-publishing/task-9-review.md`.
Fix report: `.superpowers/sdd/subscriber-web-publishing/task-9-fix-report.md`.

## Required re-checks

1. Publish route obtains typed Core `PublishPreview` and constant-time compares only the operator confirmation to the server-verified content hash; syntactically valid wrong hash causes zero publish calls; preview UI shows safe verified issue/type/date/checksum fields.
2. Fake/client/list/error state retains only redacted invite metadata; raw link appears only in immediate response and is absent from later pages/diagnostics.
3. CSRF is per-page/session, cookie-bound, HTTPS Secure when appropriate, SameSite Strict, and rotates after successful mutation; replay/mismatch fails.
4. Publish/withdraw invalid/repeat/idempotency/audit-pending paths are safe and no existing Dashboard routes regress.

Do not edit. Run focused/existing tests if useful. Write verdict to `.superpowers/sdd/subscriber-web-publishing/task-9-re-review.md` with Important/Minor/None and release status.
