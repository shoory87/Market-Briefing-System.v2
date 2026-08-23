# Task 5 review package — create-only audit and activity read model

Base: `NO_GIT`; inspect current workspace directly.

## Artifacts

- Plan/brief: `docs/superpowers/plans/2026-08-01-subscriber-web-publishing.md`, `.superpowers/sdd/subscriber-web-publishing/task-5-brief.md`
- Report: `.superpowers/sdd/subscriber-web-publishing/task-5-report.md`
- Changed files: `market_briefing/subscriber_audit.py`, `market_briefing/subscriber_audit_storage.py`, `tests/test_subscriber_audit.py`
- Existing patterns: `market_briefing/dashboard_gcs_audit.py`, `dashboard_publication_audit.py`

## Evidence

- `python -m unittest tests.test_subscriber_audit -v` — 9 passed; fake-only/no credentials/network.

## Reviewer instructions

Read the approved design/plan/brief and inspect current files. Do not edit. Verify:

1. `SubscriberAuditEvent` is immutable/extra-forbidden, timezone-safe, bounded, and accepts only redacted hashes/allowlisted IDs; raw invite/session/cookie/IP/User-Agent/email/token values cannot appear in serialized events or errors. `AUDIT_PENDING` is restricted to explicit emergency withdrawal semantics.
2. Local sink is create-only and snapshots immutable events; duplicate event IDs fail without overwrite. Activity is a separate subscriber-safe 90-day projection that cannot mutate source events and excludes stale data correctly.
3. GCS-shaped sink lazily creates credentials, validates bucket/prefix, uses deterministic UUID object key, canonical bounded JSON, `content_type=application/json`, and `if_generation_match=0`; duplicate generation is safe and tests make no network calls.
4. Protected delivery exposes `authorized`, `audit_failed`, and `delivery_not_attempted` distinctly; protected bytes are returned only after successful audit append, with no raw payload/error leakage on failure.
5. Retention/400-day source policy and 90-day read model are documented without external writes; no existing audit/publication behavior or final briefing contracts are changed.

Report Important/Minor/None findings with file/line, impact, concrete fix, and release-blocking status. Write review to `.superpowers/sdd/subscriber-web-publishing/task-5-review.md`.
