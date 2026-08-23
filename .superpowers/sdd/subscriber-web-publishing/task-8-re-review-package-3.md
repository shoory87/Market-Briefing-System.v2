# Task 8 final scoped re-review package 3

Base: `NO_GIT`; inspect current files directly.

Prior review: `.superpowers/sdd/subscriber-web-publishing/task-8-re-review-2.md`.
Fix report: `.superpowers/sdd/subscriber-web-publishing/task-8-fix-report.md` (error/withdrawal wiring).

## Required re-checks

1. All request-bound Web failures render `error.html` with safe generic status/content, unchanged status/cache/security, and no internal IDs/details; host-level failures remain safe.
2. A typed Core withdrawn outcome can reach `withdrawn.html` as 410, while missing/unauthorized protected resources remain indistinguishable generic 404.
3. Previous sanitizer, invite DOM clearing, typed sitemap, OG/Twitter cover, contrast/44px, and Core/Web security contracts remain intact; focused tests/compile pass with no external calls.

Do not edit. Run focused/smoke tests if useful. Write verdict to `.superpowers/sdd/subscriber-web-publishing/task-8-re-review-3.md` with Important/Minor/None and release status.
