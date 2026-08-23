# Task 6 final scoped re-review package 4

Base: `NO_GIT`; inspect current files directly.

Prior review: `.superpowers/sdd/subscriber-web-publishing/task-6-re-review-3.md`.
Fix report: `.superpowers/sdd/subscriber-web-publishing/task-6-fix-report.md` (Invite idempotency addendum).

## Required re-checks

1. `InviteCreate.idempotency_key` is bounded and required; the exact same command identity is used for pending lookup and record after an invite mutation. With audit failure, first request returns 202 and retry returns byte-identical pending metadata without issuing/storing a second invite or exposing token material.
2. Other lifecycle command identities remain stable across retries; `LifecycleOutcomeStore` is consulted before mutation; release-object/version and typed HTML/PDF asset gates remain intact.
3. Invalid operations produce failure audits, successful operations success audits, withdrawal pending semantics remain explicit, and outcome-store failure is explicit.
4. Focused suites and no-external/Git evidence remain clean.

Do not edit files. Run impacted tests if useful. Write verdict to `.superpowers/sdd/subscriber-web-publishing/task-6-re-review-4.md` with Important/Minor/None labels and release status. Identify any remaining gap/regression.
