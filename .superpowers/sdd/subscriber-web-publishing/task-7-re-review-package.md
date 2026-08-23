# Task 7 scoped re-review package

Base: `NO_GIT`; inspect current files directly.

Prior review: `.superpowers/sdd/subscriber-web-publishing/task-7-review.md`.
Fix report: `.superpowers/sdd/subscriber-web-publishing/task-7-report.md` (Core/Web wire amendment).

## Required re-checks

1. Invite exchange uses the current Core cookie-only response: named Set-Cookie parsing plus bounded `session_expires_at`, no raw token JSON/URL/error, Web sets its own secure host cookie.
2. Core teaser and library responses exactly satisfy Web typed `PublicTeaser`/`LibraryPage`, including weekly/monthly/unread filtering, bounded page/has_next, query URL encoding, and invalid payload safe failure.
3. Web session list/revoke client paths exist in Core, are bounded and current-subscriber scoped; cross-subscriber list/revoke is rejected.
4. Service ID token and browser session remain separate; protected HTML/PDF/headers/cache/no-token behavior stays intact.
5. In-process Core/Web integration tests and focused suites provide meaningful contract evidence with no external calls.

Do not edit files. Run impacted tests if useful. Write verdict to `.superpowers/sdd/subscriber-web-publishing/task-7-re-review.md` with Important/Minor/None labels and release status. Identify any remaining mismatch/regression.
