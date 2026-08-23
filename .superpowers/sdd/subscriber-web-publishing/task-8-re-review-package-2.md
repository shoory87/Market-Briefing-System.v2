# Task 8 final scoped re-review package

Base: `NO_GIT`; inspect current files directly.

Prior review: `.superpowers/sdd/subscriber-web-publishing/task-8-re-review.md`.
Fix report: `.superpowers/sdd/subscriber-web-publishing/task-8-fix-report.md`.

## Required re-checks

1. Generic Web failures/withdrawal use safe semantic error/withdrawn templates without IDs/internal detail/existence oracle; status/cache/security boundaries remain.
2. Public teaser includes escaped `og:image` and Twitter image only for approved cover URL; no field leakage.
3. Deterministic accessibility tests calculate focus contrast against declared light/dark surfaces and assert actual 44px target declarations.
4. Smoke fallback remains explicit about Playwright absence/no listener, and any optional browser path does not introduce external/network side effects.
5. Previous Important fixes (reader sanitizer, invite DOM clearing, typed sitemap, focus implementation) remain intact.

Do not edit. Run focused/smoke tests if useful. Write verdict to `.superpowers/sdd/subscriber-web-publishing/task-8-re-review-2.md` with Important/Minor/None and release status.
