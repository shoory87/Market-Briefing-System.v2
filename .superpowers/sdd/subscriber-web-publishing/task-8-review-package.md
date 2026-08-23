# Task 8 review package — templates, SEO, accessibility, smoke

Base: `NO_GIT`; inspect current files directly.

## Artifacts

- Plan/brief: `docs/superpowers/plans/2026-08-01-subscriber-web-publishing.md`, `.superpowers/sdd/subscriber-web-publishing/task-8-brief.md`
- Report: `.superpowers/sdd/subscriber-web-publishing/task-8-report.md`
- Task 7 Web contracts/routes: `market_briefing/subscriber_web_app.py`, `subscriber_web_routes.py`, `subscriber_core_client.py`
- Changed files: `market_briefing/subscriber_templates/*`, `market_briefing/subscriber_static/*`, Task 7 renderer wiring, `tests/test_subscriber_seo_accessibility.py`, `tests/subscriber_web_browser_smoke.py`

## Evidence

- `python -m unittest tests.test_subscriber_web tests.test_subscriber_security_headers tests.test_subscriber_seo_accessibility -v` — 17 passed.
- `python tests/subscriber_web_browser_smoke.py` — TestClient fallback passed at 375/768/1280 light/dark; Playwright unavailable.
- `py_compile` — passed.

## Reviewer instructions

Read approved design/plan/brief, Task 7 contracts, compliance/disclosure docs, and inspect all current templates/static/wiring/tests. Do not edit. Verify:

1. Public templates expose only approved title/summary/KST date/type/cover/disclosure/canonical/Article metadata; no internal hash/QA/manifest/path/session/raw JSON/investment instructions. Protected templates are private/no-store/noindex and use Core-approved fields only.
2. All eight templates are valid Jinja/HTML with `lang=ko`, skip link, semantic landmarks, heading order, labels/aria-live, safe escaping, accessible HTML-first reader/PDF action, generic withdrawal/error.
3. CSS/JS/SVG meet visible focus, 44px targets, contrast-safe light/dark, responsive reflow/no overflow markers, reduced motion; auth JS reads only fragment, clears it, posts cleanly, and no token in URL/DOM/comment/error after clearing.
4. SEO robots/sitemap/canonical/OG/JSON-LD fields and public/protected cache/headers align with Task 7; no HSTS/CSP regression.
5. Browser fallback assertions are honest about Playwright absence and no external counters; if the smoke script claims tests, verify routes actually execute under both hosts/themes and no dangerous assumptions are hidden.
6. No changes to publication/Telegram/Dashboard behavior or external state.

Write detailed review to `.superpowers/sdd/subscriber-web-publishing/task-8-review.md` with Important/Minor/None labels, file/line, impact/fix, and release-blocking status.
