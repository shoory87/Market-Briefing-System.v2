# Task 6 brief — private Subscriber Core

Plan identity: `docs/superpowers/plans/2026-08-01-subscriber-web-publishing.md`, Task 6. Read the approved design/spec, `AGENTS.md`, Tasks 1–5 artifacts/reports, existing FastAPI app/test patterns, and publication contracts before coding.

## Objective and safety boundary

Create a private FastAPI Subscriber Core that is the only service allowed to touch subscriber state, publication release metadata, verified artifacts, and subscriber audit. Web and Dashboard callers reach it only through verified service-to-service identity contexts. This task is local/fake-only: do not call Google token endpoints, Firestore/GCS, Telegram/email/payment/social APIs, deploy, change IAM/DNS, create real subscriber records, or write credentials. Existing publication and Telegram delivery behavior remains unchanged.

## Allowed files

- Create `market_briefing/subscriber_core_app.py`.
- Create `market_briefing/subscriber_core_routes.py`.
- Create `tests/test_subscriber_core.py`.
- Create `tests/test_subscriber_failure_injection.py`.
- Add `.superpowers/sdd/subscriber-web-publishing/task-6-report.md`.
- If consent persistence requires a contract extension, narrowly modify `market_briefing/subscriber_store.py`, `market_briefing/subscriber_local_store.py`, `market_briefing/subscriber_firestore.py`, and their existing focused tests; keep the extension backward-compatible and run those tests. Record the amendment in the report.

Do not modify existing dashboard/publication modules or `.env` values.

## Required service and caller contracts

Use/extend the plan's shape with typed protocols and injectable fakes:

```python
def create_subscriber_core_app(services: SubscriberCoreServices) -> FastAPI: ...

class SubscriberCoreServices:
    state: SubscriberStateStore
    publication: SubscriberReleaseCoordinator
    audit: SubscriberAuditSink
    token_keys: TokenKeyRing
```

Add an injected caller verifier that validates a Google-signed-ID-token-shaped context in production wiring (audience + service-account allowlist + expiry), while tests use a deterministic fake identity. Never make network calls during import/tests. Distinguish at least `dashboard_admin`, `subscriber_web`, and unknown callers; require a verified actor reference for admin mutations. A public/unknown caller must receive a generic 401/403 and no route detail.

## Internal routes and authorization

Implement these routes with bounded path/body validation and safe generic errors:

```text
POST /core/subscribers                         # Dashboard admin only
POST /core/subscribers/{subscriber_id}/invites # Dashboard admin only
POST /core/invites/consume                     # Subscriber Web only
POST /core/sessions/revoke                     # Subscriber Web/admin policy as specified
POST /core/sessions/revoke-all                 # Dashboard admin only
GET  /core/public-teaser/{issue_id}            # Subscriber Web read
GET  /core/library                             # Subscriber Web read
GET  /core/reports/{public_version_id}        # Subscriber Web protected read
GET  /core/reports/{public_version_id}/pdf     # Subscriber Web protected read
GET  /core/activity                             # Subscriber Web read
POST /core/releases/{approval_id}/publish      # Dashboard admin only
POST /core/releases/{public_version_id}/withdraw # Dashboard admin only
```

Admin mutation routes must not be callable with a Web caller, and Web read routes must not expose admin storage operations. Reject malformed/overlong issue/version/subscriber IDs and return generic not-found responses that do not reveal whether a secret/session/release exists.

## Invite/session behavior

- Admin invite creation issues a 24-hour one-time opaque link using Task 1 `TokenKeyRing` and `issue_opaque_token`; store only `SubscriberInvite` metadata plus keyed HMAC in the state store. The raw invite URL/token may appear only in the immediate admin response object and must not be logged, audited, persisted, or echoed in errors.
- Consume verifies the opaque token against injected verify keys, atomically consumes the invite through `SubscriberStateStore.consume_invite`, requires explicit consent/version, issues a 30-day absolute opaque session, and stores only keyed HMAC/metadata. Return a cookie/session payload with Secure/HttpOnly/SameSite=Strict semantics to the caller; no device limit.
- All expiry/status/revocation/session-epoch checks fail closed. Revoke and revoke-all use the state store and never reveal token material.

## Protected/public reads and audit ordering

- Protected report/HTML/PDF reads require a valid session, ACTIVE/unexpired subscriber, current `PUBLISHED` release, eligible recent issue, verified artifact/checksum, and a successful `access_authorized` audit append before bytes are returned. On audit/Firestore/GCS/checksum/release failure return a safe error/result and never return protected bytes (`audit_failed`/`delivery_not_attempted`).
- Public teaser returns only the approved allowlist (title/date/short summary/brand cover/disclosure) for a current recent release; never expose protected bytes, raw package fields, hashes/paths beyond approved metadata, or admin controls.
- Activity returns only the Task 5 subscriber-safe 90-day projection.

## Publish/withdraw/admin controls

Delegate to Task 4 coordinator/storage semantics. Enforce explicit idempotency and actor context, immediate WITHDRAWING/withdrawn protection before any bytes, create-only audit ordering, and no scheduled/automatic publish. Do not mutate `publication_package.v1`, manifest, HTML/PDF, or `final_briefing.parts`.

## Failure injection/tests

Use FastAPI `TestClient` and injected fakes; no external network. Cover caller audience/service allowlists, unknown/expired caller, admin-vs-Web route permissions, generic not-found, invite raw-token non-persistence/error redaction, one-time consumption/replay, consent/session expiry/epoch/revocation, protected HTML/PDF happy path, audit-before-bytes ordering, Firestore/GCS/checksum/release/audit failures, withdrawal blocking, teaser allowlist, bounded inputs, and the assertion that public routes cannot invoke Core admin mutations. Include explicit zero counters for network/GCP/Telegram/email/payment calls.

Run:

```text
python -m unittest tests.test_subscriber_core tests.test_subscriber_failure_injection -v
```

Record exact output, fake/no-network evidence, known integration risks, and `NO_GIT` in `.superpowers/sdd/subscriber-web-publishing/task-6-report.md`. Do not commit or create a PR.
