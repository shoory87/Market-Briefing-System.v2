# Task 7 final narrow re-review package

Base: `NO_GIT`; inspect current files directly.

Prior review: `.superpowers/sdd/subscriber-web-publishing/task-7-re-review-2.md`.
Fix report: `.superpowers/sdd/subscriber-web-publishing/task-7-fix2-report.md`.

Verify only that `SubscriberCoreHttpClient.exchange_invite` has an explicit parseable naive `session_expires_at` test vector and raises a safe `CoreClientError` without raw cookie/token leakage, while the current Task 7 focused suite remains green. Do not edit. Write verdict to `.superpowers/sdd/subscriber-web-publishing/task-7-re-review-3.md` with Important/Minor/None and release status.
