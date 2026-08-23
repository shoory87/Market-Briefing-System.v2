# Task 3 review package — Firestore adapter

Base: `NO_GIT` (review current workspace files directly).

## Artifacts

- Plan: `docs/superpowers/plans/2026-08-01-subscriber-web-publishing.md`, Task 3
- Brief: `.superpowers/sdd/subscriber-web-publishing/task-3-brief.md`
- Report: `.superpowers/sdd/subscriber-web-publishing/task-3-report.md`
- Task 1/2 contracts: `market_briefing/subscriber_models.py`, `subscriber_tokens.py`, `subscriber_store.py`, `subscriber_local_store.py`

## Changed files

- `pyproject.toml`
- `market_briefing/subscriber_firestore.py`
- `tests/test_subscriber_store.py`
- `docs/RUNTIME_AND_SECRETS.md`

## Evidence

- `python -m unittest tests.test_subscriber_store -v` — 12 tests passed.
- `python -c "from google.cloud import firestore; print('firestore import ok')"` — passed.
- Tests inject a fake Firestore client; no credentials/network/GCP mutation.

## Reviewer instructions

Read the Task 3 brief and approved plan, then inspect all changed files and the existing contracts. Do not edit files. Verify:

1. Firestore client/database is explicit and database-scoped; production client creation is lazy and import-safe; dependency bound is correct.
2. Document paths and mappings are deterministic for subscribers, invites, sessions, publication releases, and activity views; no raw token/session secrets appear in persisted docs or errors/logs; injected keyed HMAC and `key_id` remain compatible.
3. Invite consumption has an atomic one-use transaction, correct retry behavior, wrong-HMAC/consumed/revoked/expired/inactive checks, timezone fail-closed behavior, and no replay on retry.
4. Session create/read/list/revoke/epoch behavior enforces Task 2's `created_at + 30 days` maximum, active/unexpired access, stale epoch and revocation fail-closed, bounded subscriber scope, duplicate handling, and no HMAC leakage in listing.
5. Fake-client tests meaningfully cover the above and prove no network/credential calls. Documentation stays value-free and does not expand IAM or change existing publication contracts.

Report findings as Important/Minor/None with file/line, impact, concrete fix, and release-blocking status. Write the review to `.superpowers/sdd/subscriber-web-publishing/task-3-review.md`.
