# Task 8 scoped re-review package

Base: `NO_GIT`; inspect current files directly.

Prior review: `.superpowers/sdd/subscriber-web-publishing/task-8-review.md`.
Fix report: `.superpowers/sdd/subscriber-web-publishing/task-8-report.md` (review follow-up verification).

## Required re-checks

1. Core reader HTML passes through a strict allowlisted sanitizer/typed safe boundary before the only `|safe` use; hostile script/event/javascript/data markup is removed and semantic content remains.
2. Invite JS keeps token only in a short-lived closure, removes the fragment, posts via FormData, discards token, and leaves no token form control/DOM/URL/error.
3. Sitemap is generated from typed Core recent eligible entries, filters weekly/monthly recent published entries, escapes XML, and handles empty/stale/mixed data.
4. Interactive links/buttons are real >=44px targets and focus outline colors meet 3:1 on light/dark surfaces; tests include deterministic contrast/computed-style evidence or honest browser fallback.
5. Review any remaining Minor regressions: error/withdrawn templates wired, social `og:image`/Twitter image, honest CSP/hash, Playwright fallback disclosure. No publication/security/external regressions.

Do not edit files. Run focused/smoke tests if useful. Write verdict to `.superpowers/sdd/subscriber-web-publishing/task-8-re-review.md` with Important/Minor/None and release status.
