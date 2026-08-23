# Task 8 final scoped re-review package 4

Base: `NO_GIT`; inspect current files directly.

Prior review: `.superpowers/sdd/subscriber-web-publishing/task-8-re-review-3.md`.
Fix report: `.superpowers/sdd/subscriber-web-publishing/task-8-fix-report.md` (Core/Web disposition update).

## Required re-checks

1. Web RequestValidationError handler renders `error.html` with status 400, no rejected input, and preserves security/cache headers.
2. Authenticated Core returns a bounded withdrawn disposition for known WITHDRAWN/WITHDRAWING releases without protected bytes; Core HTTP client parses/maps it; Web renders `withdrawn.html`/410. Missing/unauthorized remains generic 404.
3. Previous sanitizer/invite/sitemap/SEO/accessibility/security and no-external boundaries remain intact; focused tests/compile pass.

Do not edit. Run impacted tests if useful. Write verdict to `.superpowers/sdd/subscriber-web-publishing/task-8-re-review-4.md` with Important/Minor/None and release status.
