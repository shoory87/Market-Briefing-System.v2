# Task 6 final scoped re-review package

Base: `NO_GIT`; inspect current files directly.

Prior review: `.superpowers/sdd/subscriber-web-publishing/task-6-re-review-2.md`.
Fix report: `.superpowers/sdd/subscriber-web-publishing/task-6-fix-report.md` (Outcome-store addendum).

## Required re-checks

1. `release()` rejects a returned `VerifiedRelease` whose `public_version_id` differs from the request before reading HTML/PDF; typed `VerifiedAsset` checks remain intact.
2. `LifecycleOutcomeStore` is an explicit injected durable boundary. After a committed mutation and failed success audit, Core records a stable `AUDIT_PENDING` outcome before returning 202; deterministic retry reads that outcome and does not duplicate state. Withdrawal attempts the allowed pending audit/emergency path and keeps release blocked. Outcome-store failure is explicit fail-closed.
3. Invalid/duplicate/replay operations produce failure audit outcomes, not success; successful audit produces success; no raw secret or ambiguous 503 after committed state.
4. Tests cover cross-version HTML/PDF, pending persistence/retry/withdrawal, Firestore atomic consent, typed asset failure, caller/redaction, and no external state.

Do not edit files. Run impacted suites if useful. Write verdict to `.superpowers/sdd/subscriber-web-publishing/task-6-re-review-3.md` with Important/Minor/None labels and release status. Identify any remaining gap/regression.
