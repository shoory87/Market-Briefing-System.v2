# Task 6 final scoped re-review package

Base: `NO_GIT`; inspect current files directly.

Prior scoped review: `.superpowers/sdd/subscriber-web-publishing/task-6-re-review.md`.
Fix report: `.superpowers/sdd/subscriber-web-publishing/task-6-fix-report.md`.

## Required re-checks

1. `VerifiedAsset` includes and the route enforces requested public-version identity, HTML/PDF asset ID, exact MIME, declared checksum, release checksum, and recomputed payload checksum before audit/bytes; requested version cannot receive a different release object.
2. Lifecycle audits contain success only after successful mutation/coordinator operation; failed duplicate/invalid/replay/mutation cases have failure outcomes and no false success. Audit failure behavior is fail-closed and withdrawal semantics explicit.
3. Firestore atomic consent/session success/replay/forced rollback coverage is present; local/Firestore contracts remain compatible.
4. Core/Failure tests cover HTML+PDF asset mismatch/read/checksum/release failures, caller and token redaction, audit ordering/failure, session/revoke/epoch/consent, bounded current/recent reads, and no external calls.

Do not edit files. Run impacted tests if useful. Write verdict to `.superpowers/sdd/subscriber-web-publishing/task-6-re-review-2.md` with Important/Minor/None findings and release status; identify any remaining gap/regression.
