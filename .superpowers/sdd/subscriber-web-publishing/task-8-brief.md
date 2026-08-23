# Task 8 brief — templates, library UX, SEO, and accessibility checks

Plan identity: `docs/superpowers/plans/2026-08-01-subscriber-web-publishing.md`, Task 8. Read the approved design/spec, AGENTS.md, Task 7 routes/report, `docs/COMPLIANCE_AND_DISCLOSURE_POLICY.md`, and existing brand/content conventions before coding. This is presentation work only; do not alter publication facts or subscriber authorization.

## Objective and safety boundary

Replace Task 7 minimal inline renderers with reviewable Jinja/static assets for the public teaser, subscriber library, reader, invite exchange, withdrawal/error, sessions, and activity views. Meet WCAG 2.2 AA target and SEO/cache/robots boundaries while preserving the Core/Web contracts. Tests are local/fake-only; no deployment, GCP/GCS/Firestore/API/Telegram/email/payment calls, real subscriber data, or `.env` edits.

## Allowed files

- Create templates under `market_briefing/subscriber_templates/`: `public_teaser.html`, `library.html`, `reader.html`, `auth_invite.html`, `withdrawn.html`, `error.html`, `sessions.html`, `activity.html`.
- Create static assets under `market_briefing/subscriber_static/`: `subscriber.css`, `subscriber_auth.js`, `brand-cover.svg`.
- Create/modify only the Task 7 Web renderer wiring if required (`subscriber_web_app.py`, `subscriber_web_routes.py`) without changing route/auth contracts.
- Create `tests/test_subscriber_seo_accessibility.py` and `tests/subscriber_web_browser_smoke.py`.
- Add `.superpowers/sdd/subscriber-web-publishing/task-8-report.md`.
- If data-driven sitemap or typed reader sanitization requires a narrow compatibility change, modify only the relevant Task 6 Core/Web contract files and focused tests, preserving all authorization/audit boundaries; record the amendment and rerun impacted suites.

## Required public/protected field boundaries

- Public teaser/OG/JSON-LD/sitemap: approved title, summary, KST date, weekly/monthly type, public version ID where contract permits, brand cover URL/alt, disclosure, canonical URL, `datePublished`/`dateModified`. Never expose internal content hash, QA status, manifest/object path, audit/session fields, raw source JSON, or investment instructions.
- Protected library/reader: preserve market character, core judgment, liquidity quality, sections/scenarios/checkpoints/sources, and investment-not-advice disclosure from Core-approved payloads. Do not invent numbers or mutate `publication_package.v1`/`final_briefing.parts`; escape dynamic values and use allowlisted structured fields.
- Withdrawn/error views: generic safe reason/status; no existence oracle or internal exception text.

## Accessibility/UX requirements

Every document has `lang="ko"`, a unique descriptive `<title>`, skip link, semantic `header/nav/main/footer`, logical heading order, visible `:focus-visible`, keyboard-operable links/buttons, minimum 44px targets, labeled form controls, useful alt text, sufficient contrast in light/dark, responsive reflow at 375/768/1280 without horizontal overflow, reduced-motion media query, and status/error text in an `aria-live` region. Reader must expose HTML as primary accessible alternative to PDF. CSS must not rely on color alone.

## SEO/security requirements

- Public teaser: canonical link, OpenGraph/Twitter-safe metadata, Article JSON-LD with approved fields only, public `robots`/sitemap membership only for recent eligible weekly/monthly releases, `Cache-Control: public, max-age=0, must-revalidate`.
- Protected app/reader/session/activity: `noindex,nofollow,noarchive`, `private,no-store`, no canonical leakage, and no token in URL/DOM/comment/error.
- Preserve Task 7 CSP/Referrer-Policy/XFO/nosniff/Permissions/HSTS headers; `subscriber_auth.js` must read only the URL fragment, POST token/consent, then clear the fragment and redirect cleanly.

## Tests and smoke evidence

Use deterministic fake Core and TestClient/HTML parsing; use Playwright only if installed, otherwise the smoke script must state its local fallback and still exercise all route/viewport/theme assertions. Write tests first. Cover semantic landmarks, public/protected allowlists, no internal hash/QA labels, title/date/summary/disclosure metadata, robots/sitemap, action labels, fragment clearing, keyboard/focus/target/contrast/reduced-motion CSS markers, safe PDF/HTML actions, and 375/768/1280 light/dark no-overflow/no-console contract checks. Include zero external-call counters.

Run:

```text
python -m unittest tests.test_subscriber_seo_accessibility -v
python tests/subscriber_web_browser_smoke.py
```

Record exact output, any Playwright/fallback note, screenshot/output paths if generated, known handoff risks, and `NO_GIT` in `.superpowers/sdd/subscriber-web-publishing/task-8-report.md`. Do not commit or create a PR.
