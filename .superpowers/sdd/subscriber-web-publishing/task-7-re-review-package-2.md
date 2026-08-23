# Task 7 final scoped re-review package

Base: `NO_GIT`; inspect current files directly.

Prior review: `.superpowers/sdd/subscriber-web-publishing/task-7-re-review.md`.
Fix report: `.superpowers/sdd/subscriber-web-publishing/task-7-report.md` (read-state/expiry amendment).

## Required re-checks

1. Core has an explicit subscriber-scoped read-state boundary. `kind=unread` includes unread weekly/monthly releases, excludes only that subscriber's read issues, isolates another subscriber, and fails closed if read-state storage is unavailable. Successful audited protected delivery marks read only after audit authorization and never returns bytes if read-state marking fails.
2. Core HTTP client rejects past/naive/over-30-day session expiry metadata before Web cookie setting, using deterministic injected clock.
3. In-process Core/Web transport covers session list/named revoke and cross-subscriber rejection, plus existing cookie/teaser/library/query/service-token/separation/security behavior.
4. No regressions in prior host/protected/no-token/no-external boundaries.

Do not edit files. Run impacted tests if useful. Write verdict to `.superpowers/sdd/subscriber-web-publishing/task-7-re-review-2.md` with Important/Minor/None labels and release status. Identify any remaining gap/regression.
