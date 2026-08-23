# Task 9 review package — IAP Dashboard subscriber controls

Base: `NO_GIT`; inspect current workspace directly.

## Artifacts

- Plan/brief: `docs/superpowers/plans/2026-08-01-subscriber-web-publishing.md`, `.superpowers/sdd/subscriber-web-publishing/task-9-brief.md`
- Report: `.superpowers/sdd/subscriber-web-publishing/task-9-report.md`
- Changed files: `market_briefing/dashboard_subscriber_routes.py`, `dashboard_subscriber_client.py`, `dashboard_app.py`, admin templates, `tests/test_dashboard_subscriber_routes.py`
- Existing security/IAP patterns: `market_briefing/dashboard_iap.py`, dashboard middleware/publication routes.

## Evidence

- `python -m unittest tests.test_dashboard_subscriber_routes tests.test_dashboard_app tests.test_dashboard_publication_routes -v` — 33 passed, fake-only/no external calls.

## Reviewer instructions

Read approved design/plan/brief and inspect current files. Do not edit. Verify:

1. Every subscriber control requires valid IAP assertion/audience and trusted `IapIdentity`; missing/invalid/mismatched actor and absent Core produce safe generic responses; existing Dashboard routes/signatures remain unchanged when optional context is absent.
2. CSRF/session security is appropriate for Dashboard; invite label/expiry bounded to manual 24h flow; raw link is returned/displayed exactly once and not retained in fake/client/list/error state; later pages use redaction/copy hook only.
3. Publish requires exact lower-case SHA-256 confirmation, approval ID/idempotency, explicit single action, no bulk/scheduled fields; withdrawal requires safe reason/confirmation, invalid/repeat/Core failure safe and audit/outcome semantics delegated.
4. Templates are semantic and Dashboard CSP-compatible (no inline script); IAP email/header mismatch is rejected; no raw secrets/exception details.
5. Tests cover all required boundaries and existing Dashboard/publication suites remain green; no Telegram/GCP/network/deployment/Git changes.

Write detailed review to `.superpowers/sdd/subscriber-web-publishing/task-9-review.md` with Important/Minor/None findings, file/line, impact/fix, and release-blocking status.
