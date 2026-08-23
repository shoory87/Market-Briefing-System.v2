# Task 6 review package — private Subscriber Core

Base: `NO_GIT`; inspect current files directly.

## Artifacts

- Plan/brief: `docs/superpowers/plans/2026-08-01-subscriber-web-publishing.md`, `.superpowers/sdd/subscriber-web-publishing/task-6-brief.md`
- Report: `.superpowers/sdd/subscriber-web-publishing/task-6-report.md`
- Changed files: `market_briefing/subscriber_core_app.py`, `market_briefing/subscriber_core_routes.py`, `tests/test_subscriber_core.py`, `tests/test_subscriber_failure_injection.py`
- Prior contracts: Tasks 1–5 subscriber models/tokens/store/publication/audit.

## Evidence

- `python -m py_compile market_briefing\\subscriber_core_app.py market_briefing\\subscriber_core_routes.py` — passed.
- `python -m unittest tests.test_subscriber_core tests.test_subscriber_failure_injection -v` — 9 passed; fake-only/no external calls.

## Reviewer instructions

Read the approved design/plan/brief and inspect current files. Do not edit. Verify:

1. Caller boundary validates the injected service identity (audience/allowlist/expiry contract), distinguishes Dashboard admin vs Subscriber Web, blocks unknown/expired callers and cross-caller mutations, and returns generic bounded errors.
2. Invite creation/consumption uses Task 1 opaque tokens and Task 2 atomic HMAC-only store operations, 24-hour one-use invite, explicit consent, 30-day session/epoch/revocation, Secure HttpOnly SameSite=Strict cookie, no raw token persistence/logging/errors.
3. Protected HTML/PDF reads require session/account/release/artifact/checksum checks and successful Task 5 access audit before returning bytes; all audit/checksum/release/store failures fail closed with no body. Admin publish/withdraw/revoke-all are not reachable by Web routes.
4. Public teaser/library/activity are current/12-month/allowlisted and do not use hardcoded releases or reveal protected/admin fields. `GET /core/activity` is subscriber-scoped and safe.
5. Publish/withdraw/idempotency/audit ordering delegate to Task 4/5 without mutating publication package/manifest/final briefing or external calls.
6. Failure-injection tests meaningfully cover Firestore/GCS/checksum/release/audit failures, generic not-found, consent/replay/session expiry/epoch/revocation, and zero external-call counters.

Report Important/Minor/None findings with file/line, impact, concrete fix, and release-blocking status. Write review to `.superpowers/sdd/subscriber-web-publishing/task-6-review.md`.
