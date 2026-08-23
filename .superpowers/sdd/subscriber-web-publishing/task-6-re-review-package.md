# Task 6 scoped re-review package

Base: `NO_GIT`; inspect current files directly.

Prior review: `.superpowers/sdd/subscriber-web-publishing/task-6-review.md`.
Fix report: `.superpowers/sdd/subscriber-web-publishing/task-6-fix-report.md`.
The Task 6 brief was amended to allow a narrow consent transaction extension in the state-store/local/Firestore contracts and focused tests.

## Required re-checks

1. No hardcoded release IDs: typed publication reader resolves requested current issue and bounded recent library, with state/12-month/allowlist checks.
2. Protected HTML/PDF reads use typed verified release/artifact/checksum metadata, recompute SHA-256 before Task 5 audit, and fail closed on release/read/MIME/checksum/withdrawal failures.
3. Core-wide validation errors contain no rejected token/session/cookie input or details.
4. Redacted create-only audits gate subscriber/invite/session/admin lifecycle mutations in the required order and fail closed; withdrawal emergency semantics are explicit.
5. Invite consumption atomically persists consent, consumes invite, and creates a 30-day session in local and Firestore stores; replay/failure rolls back.
6. Verified caller model enforces expected audience, per-kind service-account allowlists, expiry, and admin actor reference before operations.
7. Tests cover the above plus failure injection, PDF, epoch/revocation, activity scope, idempotency, and zero external counters; no raw session JSON leakage.

Do not edit files. Run focused/impacted tests if useful. Write verdict to `.superpowers/sdd/subscriber-web-publishing/task-6-re-review.md` with Important/Minor/None labels and release status. Identify any remaining gap/regression.
