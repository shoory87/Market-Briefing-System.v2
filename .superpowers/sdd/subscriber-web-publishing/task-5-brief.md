# Task 5 brief — create-only subscriber audit and activity read model

Plan identity: `docs/superpowers/plans/2026-08-01-subscriber-web-publishing.md`, Task 5. Read the approved design, `docs/PROJECT_GUIDELINES.md`, `docs/RUNBOOK.md`, existing `market_briefing/dashboard_gcs_audit.py` and audit models before coding.

## Objective

Implement a redacted, create-only audit boundary for subscriber Web/Core actions plus a separate 90-day activity read model. Audit originals are immutable and retained for 400 days by the storage policy; read-model updates must never mutate or overwrite source events. This task is local/fake-test code only: no GCS credentials, network, IAM, deployment, Telegram/API sends, or real subscriber data.

## Allowed files

- Create `market_briefing/subscriber_audit.py`.
- Create `market_briefing/subscriber_audit_storage.py`.
- Create `tests/test_subscriber_audit.py`.
- Add `.superpowers/sdd/subscriber-web-publishing/task-5-report.md`.

Do not modify existing dashboard audit modules or publication contracts. Do not add `.env` values or secrets.

## Required event contract

Implement an immutable Pydantic event (extra fields forbidden) equivalent to:

```python
class SubscriberAuditEvent(BaseModel):
    event_id: str
    occurred_at: datetime
    request_id: str
    actor_type: Literal["subscriber", "admin", "system"]
    actor_ref_hash: str
    action: str
    result: Literal["success", "failure", "pending"]
    reason_code: str | None
    subscriber_id: str | None
    session_ref_hash: str | None
    publication_identity: DashboardPublicationIdentity | None
    asset_id: str | None
    asset_checksum: str | None
```

Validate timezone-aware timestamps, safe bounded identifiers/actions, SHA-256 format for actor/session refs and asset checksum, allowed asset IDs, and no raw invite token, session token, cookie, IP address, User-Agent, email, or arbitrary request headers. Provide deterministic hashing helpers that return only a keyed/explicit SHA-256 reference; never accept or serialize the raw secret. Error messages must not echo sensitive input.

## Required sinks and read model

Define:

```python
class SubscriberAuditSink(Protocol):
    def append_create_only(self, event: SubscriberAuditEvent) -> None: ...
```

Implement a deterministic local sink and a GCS-shaped sink following the existing `GcsDashboardAuditStore` upload pattern: lazy `from_default_credentials`, validated bucket/prefix, deterministic event-UUID object key, bounded canonical JSON, `content_type="application/json"`, and `if_generation_match=0`. Duplicate event generation must raise a safe `audit_duplicate`/`OSError` error; never overwrite an existing object. GCS tests must inject fake client/bucket/blob and make zero network calls.

Keep a separate activity view (90-day read model) with only subscriber-safe summary fields and a deterministic upsert/append projection. It may aggregate counts/last-seen by subscriber/action/publication, but must not expose hashes as raw secrets or mutate the immutable original event. Enforce 90-day query/retention semantics with an injected clock/date; stale activity is excluded.

## Protected-delivery result boundary

Expose an explicit result type/function that lets Core distinguish `authorized`, `audit_failed`, and `delivery_not_attempted`. A protected artifact must not be considered delivered/returned unless the success audit write completed. If the audit write fails, return a safe failure result with no raw payload/secret and support `AUDIT_PENDING` only as a clearly recorded emergency/withdrawal state; do not silently continue.

## Tests and evidence

Use TDD and fake sinks/clients. Cover: event validation and immutability; deterministic object key; duplicate generation failure; redaction/absence of invite/session/cookie/IP/User-Agent/email/raw token in serialized event and errors; local event snapshot immutability; separate activity projection and 90-day exclusion; GCS `if_generation_match=0` and no network; audit failure returning `audit_failed` plus `delivery_not_attempted`; successful audit returning `authorized`; and `AUDIT_PENDING` handling. Run:

```text
python -m unittest tests.test_subscriber_audit -v
```

Record exact output, no-network/no-credentials evidence, known retention boundary, and `NO_GIT` in `.superpowers/sdd/subscriber-web-publishing/task-5-report.md`. Do not commit or create a PR.

## Safety boundaries

No raw secrets or personal tracking data, no investment recommendations, no automatic publication/external channel sends, no mutation of `publication_package.v1`/`final_briefing.parts`, and no real external storage writes.
