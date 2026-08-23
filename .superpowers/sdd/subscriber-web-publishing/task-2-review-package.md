# Task 2 review package — State-store protocol and local implementation

Base: `NO_GIT` (workspace is not a Git repository; review current files directly)

## Plan and task artifacts

- Approved plan: `docs/superpowers/plans/2026-08-01-subscriber-web-publishing.md`
- Task brief: `.superpowers/sdd/subscriber-web-publishing/task-2-brief.md`
- Implementation report: `.superpowers/sdd/subscriber-web-publishing/task-2-report.md`
- Prior task contract: `market_briefing/subscriber_models.py`, `market_briefing/subscriber_tokens.py`

## Changed files

- `market_briefing/subscriber_store.py`
- `market_briefing/subscriber_local_store.py`
- `tests/test_subscriber_store.py`

## Verification evidence

Command: `python -m unittest tests.test_subscriber_store -v`

Result: 7 tests passed, including concurrent invite consumption with exactly one success.

## Reviewer instructions

Review the current files against the task brief, the approved plan, and these non-negotiable constraints:

1. The protocol must be usable by the later Firestore adapter and private Core without leaking token/session secrets.
2. Invite consume must be one-time, expiry/revocation/account checks must fail closed, and concurrent consumers must have exactly one success.
3. Session reads must enforce absolute expiry, subscriber ACTIVE status/access expiry, explicit revocation, and session epoch invalidation.
4. `key_id` and HMAC injection must remain compatible with Task 1; no process-local durable secret may be introduced.
5. Revocation-all and epoch invalidation must be atomic within the store abstraction; session listing must be subscriber-scoped and bounded.
6. No external APIs, Telegram sends, deployment changes, investment recommendations, raw secret logging, or changes to `publication_package.v1`/`final_briefing.parts`.
7. Tests must provide meaningful coverage of the above and be deterministic with an injected clock.

Report findings as **Important**, **Minor**, or **None**. For each finding include file/line, impact, and a concrete fix. Do not modify files during review. If there are findings, classify whether they are release-blocking.
