# Task 9 brief — IAP Dashboard subscriber controls

Plan identity: `docs/superpowers/plans/2026-08-01-subscriber-web-publishing.md`, Task 9. Read approved design/plan, AGENTS.md, existing `dashboard_iap.py`, `dashboard_app.py`, publication routes/audit, and Task 6 Core lifecycle contracts before coding.

## Objective and safety boundary

Add optional IAP-authenticated Dashboard controls for manual subscriber invites and explicit release publish/withdraw actions. Preserve all existing Dashboard action/operation/publication route signatures and behavior; controls must be unavailable when no Core client is injected. This task is fake-only: no Core network, GCP/Firestore/GCS/IAP cert fetch, Telegram/email/payment send, deployment, DNS, credentials, or real subscriber records.

## Allowed files

- Modify `market_briefing/dashboard_app.py` and/or `dashboard_app_factory.py` only to inject/register optional subscriber routes without breaking existing callers.
- Create `market_briefing/dashboard_subscriber_routes.py`.
- Create `market_briefing/dashboard_subscriber_client.py`.
- Create templates `market_briefing/subscriber_templates/admin_subscribers.html` and `admin_release.html`.
- Create `tests/test_dashboard_subscriber_routes.py`.
- Add `.superpowers/sdd/subscriber-web-publishing/task-9-report.md`.

No existing publication/Telegram behavior changes, no `.env` edits, no external state.

## Required contracts

Use typed, injectable boundaries:

```python
def register_dashboard_subscriber_routes(app: FastAPI, context: DashboardSubscriberRouteContext) -> None: ...

class DashboardSubscriberClient(Protocol):
    def create_subscriber_invite(self, *, label: str, expires_at: datetime, actor: IapIdentity) -> OneTimeInvite: ...
    def publish_release(self, *, approval_id: str, idempotency_key: str, actor: IapIdentity) -> SubscriberRelease: ...
    def withdraw_release(self, *, public_version_id: str, reason_code: str, actor: IapIdentity) -> SubscriberRelease: ...
```

The client must carry verified IAP actor context to Core; browser-supplied actor/email is never trusted. Tests inject a fake `IapIdentityVerifier` and Core client; no Google verification network. Core mutation errors become safe bounded Dashboard messages without raw token/exception detail.

## Route/UI rules

- Require a valid IAP assertion and approved audience on every control route; invalid/missing/mismatched actor is generic 401/403. Do not expose controls or forms if Core client is absent.
- Invite UI requires non-empty bounded label and expiry within the approved 24-hour one-time window. Create response displays the raw invite link exactly once with a copy button; later list/detail views and logs never render or persist raw token. Store/display only safe token identifier or redacted state.
- Publish requires explicit two-step confirmation: approval ID, exact content hash/checksum confirmation, bounded idempotency key, and single-release action. Prevent bulk publish or an implicit/scheduled action. Render verified issue/type/date/content/checksum summary without secret/internal storage paths.
- Withdrawal requires non-empty bounded reason code and explicit confirmation. Show immutable correction/withdrawn/superseded states; protect against repeated/invalid transitions and keep audit failure fail-closed/pending per Task 6 outcome contract.
- Templates use semantic labels, no raw internal credentials, and Dashboard `no-store/noindex` security headers already supplied by `dashboard_app`.

## Tests and evidence

Use FastAPI TestClient and deterministic fake Core/IAP. Cover valid actor, missing/invalid/mismatched actor, absent Core controls unavailable, invite creation one-time raw-link display/no persistence, expiry bounds, copy action, publish exact-hash/two-step/idempotency/bulk rejection, withdrawal/repeat/invalid reason, audit/Core failure safe handling, and preservation of existing Dashboard tests/routes. Assert raw secrets are absent from later HTML/errors/log-like fake state and all external counters remain zero.

Run:

```text
python -m unittest tests.test_dashboard_subscriber_routes tests.test_dashboard_app tests.test_dashboard_publication_routes -v
```

Record exact results, no-network evidence, known dashboard wiring risks, and `NO_GIT` in `.superpowers/sdd/subscriber-web-publishing/task-9-report.md`. Do not commit or create a PR.
