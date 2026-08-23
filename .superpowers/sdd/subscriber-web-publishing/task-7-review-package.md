# Task 7 review package — public Subscriber Web

Base: `NO_GIT`; inspect current files directly.

## Artifacts

- Plan/brief: `docs/superpowers/plans/2026-08-01-subscriber-web-publishing.md`, `.superpowers/sdd/subscriber-web-publishing/task-7-brief.md`
- Report: `.superpowers/sdd/subscriber-web-publishing/task-7-report.md`
- Changed files: `market_briefing/subscriber_web_app.py`, `market_briefing/subscriber_web_routes.py`, `market_briefing/subscriber_core_client.py`, `tests/test_subscriber_web.py`, `tests/test_subscriber_security_headers.py`
- Core contract: `market_briefing/subscriber_core_app.py`, `subscriber_core_routes.py`

## Evidence

- `python -m unittest tests.test_subscriber_web tests.test_subscriber_security_headers -v` — 10 passed, fake-only.
- `py_compile` for all three Web modules — passed.

## Reviewer instructions

Read approved design/plan/brief and Core contracts, then inspect current files. Do not edit. Verify:

1. Public/app host separation is explicit and fail-closed; public host exposes teaser only; app/protected routes require the host cookie and delegate authorization to Core; unexpected host/path/ID errors are generic.
2. Invite exchange is actually compatible with Task 6 Core's cookie-only handoff, sets `__Host-msn_subscriber_session` Secure/HttpOnly/SameSite=Strict/Path=/ with bounded expiry, redirects to `/app` with no token query/fragment, and never forwards browser cookie as Core service credential.
3. Core HTTP client uses a separate Core-audience service ID token, bounded response contracts, correct internal route paths (including sessions/activity), and no network in fake tests. Check that Core endpoints really exist.
4. Protected HTML/PDF responses require cookie/Core approval, bind version identity, preserve exact Core-approved bytes, use safe filenames, and fail closed without protected bodies.
5. Security headers/cache/robots/CSP/Referrer/XFO/nosniff/Permissions/HSTS and no-store policies are correct on public/protected/exchange routes; no raw tokens in URL/response/error.
6. Tests meaningfully cover the above, including Core-client transport headers/cookie parsing and no external counters. No existing publication/Telegram/Dashboard behavior is modified.

Write full review to `.superpowers/sdd/subscriber-web-publishing/task-7-review.md` with Important/Minor/None, file/line, impact/fix, and release-blocking status.
