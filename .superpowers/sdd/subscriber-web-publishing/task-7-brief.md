# Task 7 brief — public Subscriber Web and secure host/cookie middleware

Plan identity: `docs/superpowers/plans/2026-08-01-subscriber-web-publishing.md`, Task 7. Read the approved design/spec, AGENTS.md, Task 6 Core contracts/report, existing FastAPI/security-header patterns, and current project runbook before coding.

## Objective and safety boundary

Build the public Subscriber Web edge as a thin host-aware FastAPI service. It must expose public teaser data only on the public host, protect all library/reader/session/activity routes behind the opaque `__Host-msn_subscriber_session` cookie and the private Core client, and never hold Firestore/GCS/audit/HMAC IAM. Tests are local/fake-only: no Google token endpoint, Core network, GCP/GCS/Telegram/email/payment call, deployment, DNS, or real subscriber data.

## Allowed files

- Create `market_briefing/subscriber_web_app.py`.
- Create `market_briefing/subscriber_web_routes.py`.
- Create `market_briefing/subscriber_core_client.py`.
- Create `tests/test_subscriber_web.py`.
- Create `tests/test_subscriber_security_headers.py`.
- Add `.superpowers/sdd/subscriber-web-publishing/task-7-report.md`.
- If compatibility with the already-approved Task 6 Core wire contract requires it, narrowly modify `market_briefing/subscriber_core_app.py`, `market_briefing/subscriber_core_routes.py`, and their focused tests. Preserve all Task 6 security/audit/consent boundaries, and record the amendment and rerun the impacted Core suites.

Do not modify existing publication/Telegram/dashboard modules or `.env` values. Templates/static assets are Task 8; use a minimal safe renderer or injected Jinja templates that can be replaced by Task 8 without changing route contracts.

## Required interfaces

Implement/refine the plan's typed contracts:

```python
def create_subscriber_web_app(services: SubscriberWebServices) -> FastAPI: ...

class SessionCookie(NamedTuple):
    value: str
    expires_at: datetime

class LibraryFilter(BaseModel):
    kind: Literal["all", "weekly", "monthly", "unread"] = "all"
    page: int = Field(ge=1, le=10000)
    query: str = Field(default="", max_length=120)

class PublicTeaser(BaseModel): ...
class LibraryPage(BaseModel): ...
class ReaderPayload(BaseModel): ...
class PdfPayload(NamedTuple): ...

class SubscriberCoreClient(Protocol):
    def exchange_invite(self, *, token: str, consent_version: str) -> SessionCookie: ...
    def load_public_teaser(self, *, issue_id: str) -> PublicTeaser: ...
    def load_library(self, *, session_cookie: str, filter: LibraryFilter) -> LibraryPage: ...
    def read_report(self, *, session_cookie: str, public_version_id: str) -> ReaderPayload: ...
    def read_pdf(self, *, session_cookie: str, public_version_id: str) -> PdfPayload: ...
```

The production-shaped Core client must use an injected service identity/ID-token provider for the Core audience and bounded request/response contracts. A browser session cookie is forwarded only as a narrowly scoped Core session header/body value; it must never become the service credential. Tests inject a fake client and assert zero network calls.

## Host-aware routes and route set

Implement:

```text
GET  /
GET  /briefings
GET  /briefings/weekly/{period}
GET  /briefings/monthly/{period}
GET  /auth/invite
POST /auth/exchange
GET  /app
GET  /reports/{public_version_id}
GET  /reports/{public_version_id}/pdf
POST /logout
GET  /sessions
POST /sessions/{session_id}/revoke
GET  /activity
GET  /robots.txt
GET  /sitemap.xml
```

Use an explicit allowed public host (`briefings.example.com`) and protected app host (`app.briefings.example.com`) configuration; reject unexpected/missing Host with a safe 400/404. Public host routes may expose only approved teaser fields. Protected routes must reject public-host access and delegate authorization to Core; unknown protected IDs must not reveal existence before authorization.

Invite exchange serves a first-party fragment/reader page that does not place the token in an HTML URL, referrer, redirect query, log, or response error. `POST /auth/exchange` sends token+consent to Core, sets `__Host-msn_subscriber_session` with Secure, HttpOnly, SameSite=Strict, Path=/ and bounded expiry, then redirects cleanly to `/app` (no token in Location). Invalid/expired/replayed token responses are generic.

## Headers and cache policy

Apply on every response, with route-specific cache overrides:

- public teaser: `Cache-Control: public, max-age=0, must-revalidate`; public `robots` may index teaser only.
- protected HTML/PDF/app/session/activity: `Cache-Control: private, no-store`, `X-Robots-Tag: noindex, nofollow, noarchive`.
- security: strict CSP with no unsafe inline script for protected pages (fragment exchange may use a narrowly hashed/static script), `Referrer-Policy: no-referrer`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Permissions-Policy` deny-by-default, and HSTS only when configured HTTPS.
- never cache `Set-Cookie` exchange responses; no token in URLs, HTML comments, or error detail.

## Protected payload behavior

Render reader pages from the typed Core `ReaderPayload` and disclosure fields only. PDF downloads return exact Core-approved bytes/checksum with a safe filename derived from a bounded public version (no path traversal/control chars). Any Core auth/release/checksum/audit failure returns a generic response without protected bytes. Logout clears the host cookie and never calls external identity APIs.

## Tests and evidence

Use FastAPI `TestClient`, fake Core client, fake token provider, and deterministic configuration. Write tests first and cover public/protected host separation, unexpected host, cookie attributes/expiry, fragment auth/no token URL, clean redirect, Core service-token separation, no-store/noindex/CSP/Referrer/XFO/Permissions headers, safe PDF filename, generic unknown/error behavior, public teaser allowlist, library bounds/filter validation, and zero network/GCP/Telegram/email/payment counters.

Run:

```text
python -m unittest tests.test_subscriber_web tests.test_subscriber_security_headers -v
```

Record exact output, no-network evidence, known Task 8 template handoff, and `NO_GIT` in `.superpowers/sdd/subscriber-web-publishing/task-7-report.md`. Do not commit or create a PR.
