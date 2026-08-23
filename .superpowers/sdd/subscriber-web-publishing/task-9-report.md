# Task 9 report — IAP Dashboard subscriber controls

Status: local fake-only implementation complete.

## Changed files

- `market_briefing/dashboard_subscriber_client.py`: typed, injectable Dashboard-to-Core mutation boundary. The verified `IapIdentity` is required for every Core mutation.
- `market_briefing/dashboard_subscriber_routes.py`: opt-in IAP/CSRF-protected invite, publish, and withdrawal controls with bounded input validation and safe Core-failure responses.
- `market_briefing/subscriber_templates/admin_subscribers.html`: one-time invite display with a copy-button hook; the raw invite link is only passed to this immediate response.
- `market_briefing/subscriber_templates/admin_release.html`: explicit single-release publish and withdrawal confirmation forms.
- `market_briefing/dashboard_app.py`: additive `subscriber_routes` injection and template lookup support; existing callers continue to work when it is absent.
- `tests/test_dashboard_subscriber_routes.py`: deterministic fake IAP/Core coverage.

## TDD evidence

The first focused test run was red before the new client module existed:

```text
ModuleNotFoundError: No module named 'market_briefing.dashboard_subscriber_client'
```

The route implementation was then added and the focused suite passed.

## Verification

Commands run:

```text
python -m unittest tests.test_dashboard_subscriber_routes -v
python -m unittest tests.test_dashboard_subscriber_routes tests.test_dashboard_app tests.test_dashboard_publication_routes -v
```

Exact final result:

```text
Ran 33 tests in 0.897s

OK
```

The run emitted two known upstream Python 3.14 FastAPI/Starlette deprecation warnings concerning `asyncio.iscoroutinefunction`; there were no test failures.

## Safety and no-network evidence

- Tests inject deterministic fake IAP and Core objects only; the Core fake records zero network, GCP, Telegram, email, and payment calls.
- Missing assertions return 401; invalid or dashboard-header-mismatched IAP identities return a generic 403.
- Invite labels and expiry are bounded; expiry must be future and no more than 24 hours away. Browser `datetime-local` values are interpreted as KST.
- The raw invite value is rendered only in the immediate creation response. Later views have no invite-list or token state, and the fake persistence state records only `redacted`.
- Publishing requires an approval ID, valid lower-case SHA-256 checksum, exact repeated checksum, idempotency key, and explicit single-release confirmation. Bulk/scheduled fields are not accepted.
- Withdrawal requires a bounded reason code and explicit confirmation. Core errors map to generic 503 responses without exception/token detail.
- No existing publication, Telegram, or Core route behavior was changed.

## Known integration risks

- This task deliberately provides no production HTTP/OIDC transport client. A later deployment task must supply a Core adapter that creates service-to-service identity while preserving the `DashboardSubscriberClient` protocol and verified Dashboard actor.
- The Dashboard's existing strict CSP does not permit inline JavaScript, so the invite template provides a semantic copy-button hook (`data-copy-target`) rather than adding an inline script or relaxing the CSP. A future approved static-asset task can bind that hook without changing these security headers.
- The default Dashboard factory does not inject subscriber controls; controls remain unavailable unless an explicit Core client, IAP verifier, and audience are wired.

NO_GIT
