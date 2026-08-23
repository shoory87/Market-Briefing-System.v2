# Subscriber Web Publishing Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the approved subscriber web delivery path for weekly and monthly publication packages with manual one-time Telegram invite delivery, immutable HTML/PDF artifacts, explicit publication approval, revocation, audit, SEO, accessibility, and fail-closed security.

**Architecture:** Keep the existing IAP Dashboard and `publication_package.v1` pipeline unchanged. Add a private Subscriber Core that owns subscriber state, invite/session validation, release control, artifact verification, and create-only audit writes; add a public Subscriber Web that has no Firestore/GCS/audit IAM and calls Core with a Google-signed service-to-service ID token. The administrator creates an invite in the IAP Dashboard, copies it once, and sends it manually through Telegram; v1 does not add a Telegram Bot, email provider, payment flow, or automatic publication.

**Tech Stack:** Python 3.11+, FastAPI, Pydantic v2, Jinja2, existing `google-cloud-storage` adapter patterns, Google Cloud Firestore server client, Cloud Run service-to-service OIDC, External HTTPS Load Balancer/Cloud Armor, Playwright browser/PDF smoke, existing `unittest` suite.

## Global Constraints

- Use `publication_package.v1` as the only web/HTML/PDF content source.
- Keep `final_briefing.parts` as the only direct Telegram-message input; do not rewrite it for web.
- The v1 content set is `weekly_strategy_report` and `monthly_strategy_report` only.
- Public preview exposes only approved title, date, short summary, brand cover, and investment-not-advice disclosure.
- Protected content requires a valid session, active subscriber, unexpired access, `PUBLISHED` release, valid artifact contract, and successful access audit.
- Manifest artifacts remain immutable; never overwrite a package, manifest, HTML, PDF, or approval record.
- Current worker output is normally `QA_PASS`; use a separate `subscriber_web_approval.v1` record and mutable release registry instead of mutating the manifest to `APPROVED`/`PUBLISHED`.
- Invite links are single-use and valid for 24 hours; sessions are opaque, Secure, HttpOnly, SameSite=Strict cookies with a 30-day absolute expiry and no device limit.
- v1 delivers invites manually through Telegram; do not call Telegram, email, payment, or social APIs.
- Keep administrator IAP and the existing Dashboard service account boundary intact; Dashboard calls Core instead of receiving direct Firestore access.
- Public Subscriber Web receives no Firestore, publication GCS, audit GCS, or HMAC-secret IAM.
- Audit originals are create-only and retained for 400 days; the subscriber activity read model is 90 days.
- Recent 12-month weekly/monthly releases are the only subscriber archive; immutable GCS retention is a separate policy.
- Public teaser pages are indexable; the protected app host is `noindex, nofollow, noarchive` and `private, no-store`.
- Web UI targets WCAG 2.2 AA; accessible HTML is the primary reading alternative when PDF is not tagged.
- Fail closed on session, entitlement, release, artifact, checksum, or audit failure; emergency withdrawal may block first and record `AUDIT_PENDING`.
- Do not add automatic/scheduled publication or external channel posting.
- Do not create or modify `.env` values, API keys, service-account JSON keys, or real subscriber data.
- This workspace is not a Git repository. Do not run `git init`, add a remote, commit, or create a PR unless the user explicitly requests Git work.
- Every task must end with focused tests and recorded evidence before the next task begins.

---

## File Map Before Implementation

### New domain and storage files

- Create: `market_briefing/subscriber_models.py` — immutable Pydantic contracts for subscribers, invites, sessions, approvals, releases, and audit events.
- Create: `market_briefing/subscriber_tokens.py` — cryptographic token generation, parsing, keyed HMAC comparison, and token scrubbing helpers.
- Create: `market_briefing/subscriber_store.py` — storage protocols and transaction interfaces used by Core.
- Create: `market_briefing/subscriber_local_store.py` — deterministic in-memory/local implementation for unit and FastAPI tests.
- Create: `market_briefing/subscriber_firestore.py` — production Firestore implementation with explicit expiry checks and transaction boundaries.
- Create: `market_briefing/subscriber_audit.py` — audit event model, redaction policy, local sink, and GCS sink protocol.
- Create: `market_briefing/subscriber_publication.py` — artifact/release eligibility, approval, publish, correction, withdrawal, and 12-month policy.

### New application files

- Create: `market_briefing/subscriber_core_app.py` — private FastAPI Core factory and configuration validation.
- Create: `market_briefing/subscriber_core_routes.py` — internal Core endpoints with caller/service allowlists.
- Create: `market_briefing/subscriber_web_app.py` — public Web FastAPI factory and host/security middleware.
- Create: `market_briefing/subscriber_web_routes.py` — public teaser, auth exchange, library, reader, download, session, and activity routes.
- Create: `market_briefing/subscriber_core_client.py` — Web-to-Core OIDC client with bounded request/response contracts.
- Create: `market_briefing/dashboard_subscriber_routes.py` — IAP-admin invite, subscriber, release, publish, and withdrawal controls.
- Create: `market_briefing/dashboard_subscriber_client.py` — Dashboard-to-Core service client that carries verified administrator actor context.

### New templates and static assets

- Create: `market_briefing/subscriber_templates/public_teaser.html`
- Create: `market_briefing/subscriber_templates/library.html`
- Create: `market_briefing/subscriber_templates/reader.html`
- Create: `market_briefing/subscriber_templates/auth_invite.html`
- Create: `market_briefing/subscriber_templates/withdrawn.html`
- Create: `market_briefing/subscriber_templates/error.html`
- Create: `market_briefing/subscriber_templates/sessions.html`
- Create: `market_briefing/subscriber_templates/activity.html`
- Create: `market_briefing/subscriber_templates/admin_subscribers.html`
- Create: `market_briefing/subscriber_templates/admin_release.html`
- Create: `market_briefing/subscriber_static/subscriber.css`
- Create: `market_briefing/subscriber_static/subscriber_auth.js`
- Create: `market_briefing/subscriber_static/brand-cover.svg`

### Existing files to modify only when a task explicitly names them

- Modify: `market_briefing/dashboard_app.py:112-220` — register admin subscriber-control routes without changing existing publication routes.
- Modify: `market_briefing/dashboard_app_factory.py:51-176` — inject Core/control client and validate cloud configuration without adding direct Firestore access to the Dashboard service account.
- Modify: `pyproject.toml:6-16,33-40` — add a bounded Firestore dependency and package subscriber templates/static assets.
- Modify: `docs/RUNTIME_AND_SECRETS.md` — document secret names and service identities without values.
- Modify: `docs/RUNBOOK.md` — add invite/revoke/withdrawal/recovery procedures.
- Modify: `docs/TEST_PLAN.md` — add subscriber web verification gates.
- Create: `docs/PHASE23_SUBSCRIBER_WEB_PUBLISHING.md` — implementation evidence and readiness record.

### New test files

- Create: `tests/test_subscriber_models.py`
- Create: `tests/test_subscriber_tokens.py`
- Create: `tests/test_subscriber_store.py`
- Create: `tests/test_subscriber_publication.py`
- Create: `tests/test_subscriber_audit.py`
- Create: `tests/test_subscriber_core.py`
- Create: `tests/test_subscriber_web.py`
- Create: `tests/test_dashboard_subscriber_routes.py`
- Create: `tests/test_subscriber_security_headers.py`
- Create: `tests/test_subscriber_seo_accessibility.py`
- Create: `tests/test_subscriber_failure_injection.py`
- Create: `tests/subscriber_web_browser_smoke.py`
- Create: `tests/subscriber_web_container_smoke.py`

---

## Task 1: Freeze subscriber contracts and token primitives

**Files:**
- Create: `market_briefing/subscriber_models.py`
- Create: `market_briefing/subscriber_tokens.py`
- Test: `tests/test_subscriber_models.py`
- Test: `tests/test_subscriber_tokens.py`

**Interfaces:**

```python
SubscriberStatus = Literal["PENDING", "ACTIVE", "SUSPENDED", "REVOKED"]

class SubscriberRecord(BaseModel):
    subscriber_id: str
    display_label: str
    status: Literal["PENDING", "ACTIVE", "SUSPENDED", "REVOKED"]
    access_expires_at: datetime
    consent_version: str | None

class SubscriberInvite(BaseModel):
    invite_id: str
    subscriber_id: str
    key_id: str
    purpose: Literal["initial_login", "re_login"]
    expires_at: datetime
    consumed_at: datetime | None
    revoked_at: datetime | None

class SubscriberSession(BaseModel):
    session_id: str
    subscriber_id: str
    key_id: str
    created_at: datetime
    expires_at: datetime
    revoked_at: datetime | None
    session_epoch: int

class SubscriberWebApproval(BaseModel):
    approval_id: str
    content_hash: str
    manifest_checksum: str
    package_checksum: str
    html_checksum: str
    pdf_checksum: str
    approved_by: str
    approved_at: datetime

class SubscriberRelease(BaseModel):
    issue_id: str
    public_version_id: str
    content_hash: str
    approval_id: str
    state: Literal["PENDING", "PUBLISHED", "WITHDRAWING", "WITHDRAWN", "SUPERSEDED", "FAILED"]
    published_at: datetime | None
    withdrawn_at: datetime | None
    replacement_version_id: str | None

class IssuedToken(NamedTuple):
    token: str
    token_id: str
    key_id: str
    secret_hmac: str
    expires_at: datetime

class TokenKeyRing(Protocol):
    def current(self) -> tuple[str, bytes]: ...
    def verify_keys(self) -> tuple[tuple[str, bytes], ...]: ...

def issue_opaque_token(*, now: datetime, expires_at: datetime, purpose: str, key_id: str, key: bytes) -> IssuedToken: ...
def verify_token_secret(*, presented: str, stored_hmac: str, key: bytes) -> bool: ...
def scrub_token_for_log(value: str) -> str: ...
```

- [ ] **Step 1: Write the failing model tests.** Cover valid/invalid status literals, timezone-aware datetimes, 64-character SHA-256 checksums, safe IDs, extra-field rejection, and `PENDING` consent state.
- [ ] **Step 2: Run the focused model tests to confirm failure.**

Run: `python -m unittest tests.test_subscriber_models -v`

Expected: FAIL because the new contracts do not exist.

- [ ] **Step 3: Implement frozen Pydantic v2 models.** Set `extra="forbid"`, `frozen=True`, exact literals, and validators matching existing `publication_models.py` patterns.
- [ ] **Step 4: Write token tests.** Cover 256-bit entropy, URL-safe serialization, purpose/audience binding, expiry boundary, keyed HMAC comparison, and redaction of the raw secret.
- [ ] **Step 5: Implement token primitives.** Generate `id.secret`, store only keyed HMAC, reject malformed delimiters, and never expose token values from `__repr__` or error strings.
- [ ] **Step 6: Run focused tests.**

Run: `python -m unittest tests.test_subscriber_models tests.test_subscriber_tokens -v`

Expected: PASS with no raw token in captured log/error output.

- [ ] **Step 7: Record the evidence.** Write the focused test result into the future Phase 23 evidence record; do not commit because this workspace is not a Git repository.

## Task 2: Implement state-store protocols and deterministic local store

**Files:**
- Create: `market_briefing/subscriber_store.py`
- Create: `market_briefing/subscriber_local_store.py`
- Test: `tests/test_subscriber_store.py`

**Interfaces:**

```python
class StoredSession(NamedTuple):
    record: SubscriberSession
    secret_hmac: str

class SubscriberStateStore(Protocol):
    def create_subscriber(self, record: SubscriberRecord) -> SubscriberRecord: ...
    def get_subscriber(self, subscriber_id: str) -> SubscriberRecord | None: ...
    def set_subscriber_status(self, subscriber_id: str, status: SubscriberStatus) -> None: ...
    def create_invite(self, invite: SubscriberInvite, secret_hmac: str) -> None: ...
    def consume_invite(self, invite_id: str, secret_hmac: str, now: datetime) -> SubscriberInvite: ...
    def create_session(self, session: SubscriberSession, secret_hmac: str) -> None: ...
    def get_session(self, session_id: str) -> StoredSession | None: ...
    def revoke_session(self, session_id: str, now: datetime) -> None: ...
    def revoke_all_sessions(self, subscriber_id: str, now: datetime) -> None: ...
    def increment_session_epoch(self, subscriber_id: str) -> int: ...
```

- [ ] **Step 1: Write failing store tests.** Cover subscriber creation, duplicate ID rejection, invite one-time consumption, expiry, concurrent consumption, session lookup, per-session revoke, all-session revoke, and epoch invalidation.
- [ ] **Step 2: Run the focused store tests.**

Run: `python -m unittest tests.test_subscriber_store -v`

Expected: FAIL because protocols and local store do not exist.

- [ ] **Step 3: Implement protocol and in-memory/local store.** Use locks/transactions so two concurrent invite consumers cannot both succeed. Check `expires_at` and account status on every read; do not rely on cleanup to enforce authorization.
- [ ] **Step 4: Add bounded listing APIs for the subscriber's own sessions/activity.** Never provide an all-subscriber listing from the public-facing interface.
- [ ] **Step 5: Run focused tests and a concurrency test.**

Run: `python -m unittest tests.test_subscriber_store -v`

Expected: PASS; exactly one of two simultaneous invite consumers succeeds.

## Task 3: Add Firestore production adapter with database-scoped access

**Files:**
- Modify: `pyproject.toml:6-16` — add `google-cloud-firestore>=2.20,<3`.
- Create: `market_briefing/subscriber_firestore.py`
- Test: `tests/test_subscriber_store.py`

**Interfaces:**

```python
class FirestoreSubscriberStateStore(SubscriberStateStore):
    @classmethod
    def from_default_credentials(cls, *, project_id: str | None, database: str) -> Self: ...

    def run_transaction(self, operation: Callable[[Transaction], T]) -> T: ...
```

- [ ] **Step 1: Add the bounded dependency and run import checks.**

Run: `python -c "from google.cloud import firestore; print('firestore import ok')"`

Expected: PASS in the implementation environment; no credential call.

- [ ] **Step 2: Write adapter tests against a fake Firestore client.** Cover document paths, transaction retries, `if_absent` invite consumption, expiry checks, and no raw token fields.
- [ ] **Step 3: Implement collection/document mapping.** Keep `subscribers`, `invites`, `sessions`, `publication_releases`, and `activity_views` in the dedicated database; use deterministic document IDs and separate fields for HMAC values.
- [ ] **Step 4: Implement transaction boundaries.** Invite consumption must atomically verify unconsumed/valid and mark consumed; release pointer updates must reject stale expected versions; epoch increments must be atomic.
- [ ] **Step 5: Run all store tests with local and fake Firestore implementations.**

Run: `python -m unittest tests.test_subscriber_store -v`

Expected: PASS; Firestore adapter has no network call when given the fake client.

- [ ] **Step 6: Document IAM boundary in `docs/RUNTIME_AND_SECRETS.md`.** Document the database name and service-account roles without real project IDs or values.

## Task 4: Implement immutable approval, release, and artifact eligibility

**Files:**
- Create: `market_briefing/subscriber_publication.py`
- Create: `market_briefing/subscriber_publication_storage.py`
- Test: `tests/test_subscriber_publication.py`

**Interfaces:**

```python
class VerifiedPackage(NamedTuple):
    package: PublicationPackage
    manifest: PublicationManifest
    identity: DashboardPublicationIdentity

class SubscriberPublicationSource(Protocol):
    def load_verified_package(self, identity: DashboardPublicationIdentity) -> VerifiedPackage: ...
    def read_verified_asset(self, identity: DashboardPublicationIdentity, asset_id: Literal["html", "pdf"]) -> bytes: ...

class SubscriberReleaseCoordinator:
    def approve(self, *, actor: str, identity: DashboardPublicationIdentity) -> SubscriberWebApproval: ...
    def publish(self, *, actor: str, approval_id: str, idempotency_key: str) -> SubscriberRelease: ...
    def withdraw(self, *, actor: str, public_version_id: str, reason_code: str) -> SubscriberRelease: ...
    def resolve_current(self, issue_id: str, *, now: date) -> SubscriberRelease | None: ...
```

- [ ] **Step 1: Write failing eligibility tests.** Cover `QA_PASS` plus channel approval, rejected/invalid approval checksums, missing PDF, non-QA asset, unsupported briefing type, stale 12-month release, and current-pointer conflict.
- [ ] **Step 2: Run focused tests.**

Run: `python -m unittest tests.test_subscriber_publication -v`

Expected: FAIL because the coordinator does not exist.

- [ ] **Step 3: Implement verified package loading by adapting `DashboardPublicationRepository`.** Reuse its identity, manifest, package, asset, and checksum validation; do not copy package bytes into Firestore.
- [ ] **Step 4: Implement `subscriber_web_approval.v1` creation.** Persist exact manifest/package/HTML/PDF checksums and a verified IAP actor; reject a second approval for a mismatched content hash.
- [ ] **Step 5: Implement release transitions and idempotency.** Enforce `PENDING→PUBLISHED`, `PUBLISHED→WITHDRAWING`, `WITHDRAWING→WITHDRAWN`, and `PUBLISHED→SUPERSEDED`; reject direct restoration or two current published versions.
- [ ] **Step 6: Implement correction and archive resolution.** A correction receives a new `public_version_id` and content hash; the old version returns a withdrawal/supersession state; 12-month eligibility is computed from KST issue date.
- [ ] **Step 7: Run focused tests and existing publication tests.**

Run: `python -m unittest tests.test_subscriber_publication tests.test_dashboard_publications tests.test_dashboard_publication_routes -v`

Expected: PASS; existing Dashboard publication behavior is unchanged.

## Task 5: Implement create-only subscriber audit and activity read model

**Files:**
- Create: `market_briefing/subscriber_audit.py`
- Create: `market_briefing/subscriber_audit_storage.py`
- Test: `tests/test_subscriber_audit.py`

**Interfaces:**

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

class SubscriberAuditSink(Protocol):
    def append_create_only(self, event: SubscriberAuditEvent) -> None: ...
```

- [ ] **Step 1: Write failing audit tests.** Cover event validation, redaction of invite/session/cookie/IP/User-Agent, deterministic object key, duplicate generation failure, and `AUDIT_PENDING` handling.
- [ ] **Step 2: Run focused tests.**

Run: `python -m unittest tests.test_subscriber_audit -v`

Expected: FAIL because the new audit module does not exist.

- [ ] **Step 3: Implement local audit sink.** Store immutable event snapshots and a separate 90-day activity view; never let read-model updates mutate the source event.
- [ ] **Step 4: Implement GCS sink using the existing `GcsDashboardAuditStore` upload pattern.** Use `if_generation_match=0`, an event UUID path, bounded JSON, and `storage.objectCreator` as the only write role.
- [ ] **Step 5: Require audit success before protected bytes.** Expose an explicit result type so Core can distinguish `authorized`, `audit_failed`, and `delivery_not_attempted`.
- [ ] **Step 6: Run focused tests and verify no sensitive value appears in serialized events.**

Run: `python -m unittest tests.test_subscriber_audit -v`

Expected: PASS; raw secrets and cookies are absent from payloads and error messages.

## Task 6: Build private Subscriber Core

**Files:**
- Create: `market_briefing/subscriber_core_app.py`
- Create: `market_briefing/subscriber_core_routes.py`
- Test: `tests/test_subscriber_core.py`
- Test: `tests/test_subscriber_failure_injection.py`

**Interfaces:**

```python
def create_subscriber_core_app(services: SubscriberCoreServices) -> FastAPI: ...

class SubscriberCoreServices:
    state: SubscriberStateStore
    publication: SubscriberReleaseCoordinator
    audit: SubscriberAuditSink
    token_keys: TokenKeyRing
```

Internal endpoint contract:

```text
POST /core/subscribers
POST /core/subscribers/{subscriber_id}/invites
POST /core/invites/consume
POST /core/sessions/revoke
POST /core/sessions/revoke-all
GET  /core/public-teaser/{issue_id}
GET  /core/library
GET  /core/reports/{public_version_id}
GET  /core/reports/{public_version_id}/pdf
GET  /core/activity
POST /core/releases/{approval_id}/publish
POST /core/releases/{public_version_id}/withdraw
```

- [ ] **Step 1: Write failing Core route tests.** Cover caller identity allowlists, admin-only mutations, Web-only read calls, invalid actor token, bounded issue/version inputs, and generic not-found responses.
- [ ] **Step 2: Run focused Core tests.**

Run: `python -m unittest tests.test_subscriber_core -v`

Expected: FAIL because Core app/routes do not exist.

- [ ] **Step 3: Implement service-to-service caller verification.** Validate Google-signed ID token audience and service-account allowlist; require a verified actor context for admin actions.
- [ ] **Step 4: Implement invite creation and consumption.** Create the raw link only in the admin response, store only HMAC, accept one atomically, require consent, and return a session cookie payload without logging the token.
- [ ] **Step 5: Implement protected content reads.** Validate session, account, expiry, release, artifact, and asset checksum; append `access_authorized` audit before returning bounded bytes.
- [ ] **Step 6: Implement public teaser reads.** Resolve only current PUBLISHED recent issue and return the approved public field allowlist plus cover metadata.
- [ ] **Step 7: Implement publish/withdraw/admin controls.** Enforce two-step idempotency, immediate `WITHDRAWING` block, and audit ordering from the approved spec.
- [ ] **Step 8: Add failure injection tests.** Make Firestore, GCS, checksum, audit, and release-pointer fakes fail; assert protected bytes are never returned and existing publication state is preserved.
- [ ] **Step 9: Run focused Core and failure tests.**

Run: `python -m unittest tests.test_subscriber_core tests.test_subscriber_failure_injection -v`

Expected: PASS; no public route can invoke Core admin mutations.

## Task 7: Build public Subscriber Web and secure host/cookie middleware

**Files:**
- Create: `market_briefing/subscriber_web_app.py`
- Create: `market_briefing/subscriber_web_routes.py`
- Create: `market_briefing/subscriber_core_client.py`
- Create: `tests/test_subscriber_web.py`
- Create: `tests/test_subscriber_security_headers.py`

**Interfaces:**

```python
def create_subscriber_web_app(services: SubscriberWebServices) -> FastAPI: ...

class SessionCookie(NamedTuple):
    value: str
    expires_at: datetime

class LibraryFilter(BaseModel):
    kind: Literal["all", "weekly", "monthly", "unread"] = "all"
    page: int = Field(ge=1, le=10000)
    query: str = Field(default="", max_length=120)

class PublicTeaser(BaseModel):
    issue_id: str
    public_version_id: str
    title: str
    summary: str
    briefing_type: Literal["weekly_strategy_report", "monthly_strategy_report"]
    date_kst: date
    cover_url: str

class LibraryPage(BaseModel):
    items: tuple[PublicTeaser, ...]
    page: int
    has_next: bool

class ReaderPayload(BaseModel):
    public_version_id: str
    title: str
    html: str
    disclosure: str

class PdfPayload(NamedTuple):
    filename: str
    payload: bytes
    checksum: str

class SubscriberWebServices:
    core: "SubscriberCoreClient"
    templates: Jinja2Templates

class SubscriberCoreClient(Protocol):
    def exchange_invite(self, *, token: str, consent_version: str) -> SessionCookie: ...
    def load_public_teaser(self, *, issue_id: str) -> PublicTeaser: ...
    def load_library(self, *, session_cookie: str, filter: LibraryFilter) -> LibraryPage: ...
    def read_report(self, *, session_cookie: str, public_version_id: str) -> ReaderPayload: ...
    def read_pdf(self, *, session_cookie: str, public_version_id: str) -> PdfPayload: ...
```

Routes:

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

- [ ] **Step 1: Write failing route/security tests.** Cover public/protected host separation, `__Host-` cookie attributes, fragment auth page, clean redirect, `no-store`, `noindex`, CSP, Referrer-Policy, X-Frame-Options, and safe filenames.
- [ ] **Step 2: Run focused Web tests.**

Run: `python -m unittest tests.test_subscriber_web tests.test_subscriber_security_headers -v`

Expected: FAIL because the Web app/routes do not exist.

- [ ] **Step 3: Implement OIDC Core client.** Fetch a Google-signed ID token for the Core audience using the Cloud Run service identity; keep the local fake client injectable for tests; never forward browser cookies as service credentials.
- [ ] **Step 4: Implement host-aware routes.** Public routes serve teaser only; app routes require the opaque cookie and delegate authorization to Core; unknown protected resources do not reveal existence before authorization.
- [ ] **Step 5: Implement invite exchange.** Serve a first-party fragment reader, POST token and consent version, set the `__Host-msn_subscriber_session` cookie, then redirect to an internal `/app` path with no token in the URL.
- [ ] **Step 6: Implement headers and cache policy.** Use `public, max-age=0, must-revalidate` for teaser, `private, no-store` for protected pages, and the CSP/robots/permissions policy from the spec.
- [ ] **Step 7: Implement protected HTML/PDF actions.** Render reader view from verified package fields; return exact immutable HTML/PDF download bytes only from Core-approved payloads.
- [ ] **Step 8: Run focused tests.**

Run: `python -m unittest tests.test_subscriber_web tests.test_subscriber_security_headers -v`

Expected: PASS; public routes cannot access protected bytes and no token appears in response URLs.

## Task 8: Add templates, library UX, SEO, and accessibility checks

**Files:**
- Create: `market_briefing/subscriber_templates/public_teaser.html`
- Create: `market_briefing/subscriber_templates/library.html`
- Create: `market_briefing/subscriber_templates/reader.html`
- Create: `market_briefing/subscriber_templates/auth_invite.html`
- Create: `market_briefing/subscriber_templates/withdrawn.html`
- Create: `market_briefing/subscriber_templates/error.html`
- Create: `market_briefing/subscriber_templates/sessions.html`
- Create: `market_briefing/subscriber_templates/activity.html`
- Create: `market_briefing/subscriber_static/subscriber.css`
- Create: `market_briefing/subscriber_static/subscriber_auth.js`
- Create: `market_briefing/subscriber_static/brand-cover.svg`
- Test: `tests/test_subscriber_seo_accessibility.py`
- Test: `tests/subscriber_web_browser_smoke.py`

- [ ] **Step 1: Write failing template contract tests.** Assert semantic landmarks, approved public field allowlist, title/date/summary metadata, no internal hash/QA labels, public/protected robots behavior, and action labels.
- [ ] **Step 2: Run the focused template tests.**

Run: `python -m unittest tests.test_subscriber_seo_accessibility -v`

Expected: FAIL because templates/static assets do not exist.

- [ ] **Step 3: Implement public teaser and OG metadata.** Use only approved title, summary, date, disclosure, and checksum-approved data-free brand cover; add canonical, Article JSON-LD, `datePublished`, `dateModified`, and recent-12-month sitemap membership.
- [ ] **Step 4: Implement library hierarchy.** Make the latest weekly report the hero card, monthly report the secondary card, and provide weekly/monthly/unread tabs, bounded pagination, and title/summary/date search only.
- [ ] **Step 5: Implement reader and withdrawal views.** Preserve market character, core judgment, liquidity quality, sections, scenarios, checkpoints, sources, and disclosure; never expose internal state or forbidden investment instructions.
- [ ] **Step 6: Implement accessibility CSS/HTML.** Add `lang=ko`, skip link, semantic landmarks, visible focus, keyboard navigation, 44px targets, contrast-safe state labels, alt text, reduced motion, responsive reflow, and clear error/status messages.
- [ ] **Step 7: Run browser smoke at 375/768/1280 × light/dark.** Assert no horizontal overflow, no console errors, focus visibility, keyboard path, public/protected route behavior, and PDF/HTML action availability.

Run: `python tests/subscriber_web_browser_smoke.py`

Expected: PASS for all six viewport/theme combinations; save screenshots under the Phase 23 output directory.

- [ ] **Step 8: Run template and browser tests again.**

Run: `python -m unittest tests.test_subscriber_seo_accessibility -v`

Expected: PASS with no unreviewed accessibility or SEO findings.

## Task 9: Integrate IAP Dashboard subscriber controls

**Files:**
- Modify: `market_briefing/dashboard_app.py:112-220`
- Modify: `market_briefing/dashboard_app_factory.py:51-176`
- Create: `market_briefing/dashboard_subscriber_routes.py`
- Create: `market_briefing/dashboard_subscriber_client.py`
- Create: `market_briefing/subscriber_templates/admin_subscribers.html`
- Create: `market_briefing/subscriber_templates/admin_release.html`
- Test: `tests/test_dashboard_subscriber_routes.py`

**Interfaces:**

```python
def register_dashboard_subscriber_routes(
    app: FastAPI,
    context: DashboardSubscriberRouteContext,
) -> None: ...

class DashboardSubscriberClient(Protocol):
    def create_subscriber_invite(self, *, label: str, expires_at: datetime, actor: IapIdentity) -> OneTimeInvite: ...
    def publish_release(self, *, approval_id: str, idempotency_key: str, actor: IapIdentity) -> SubscriberRelease: ...
    def withdraw_release(self, *, public_version_id: str, reason_code: str, actor: IapIdentity) -> SubscriberRelease: ...
```

- [ ] **Step 1: Write failing IAP route tests.** Cover valid IAP actor, missing/invalid/mismatched actor, invite creation, one-time link display, no raw token persistence, publish two-step confirmation, withdrawal, and audit failure handling.
- [ ] **Step 2: Run focused admin tests.**

Run: `python -m unittest tests.test_dashboard_subscriber_routes -v`

Expected: FAIL because the routes/client do not exist.

- [ ] **Step 3: Implement Core client injection into `create_dashboard_app`.** Preserve existing action/operation/publication route signatures and make subscriber controls unavailable when the Core client is absent.
- [ ] **Step 4: Implement invite UI.** Require a label and expiry, return the raw link only in the creation response, provide a copy button, and never render it in later list views or logs.
- [ ] **Step 5: Implement release control UI.** Display verified issue/content hash/checksum summaries, require exact-hash confirmation, prevent bulk publish, and show immutable correction/withdrawal states.
- [ ] **Step 6: Run focused and existing Dashboard tests.**

Run: `python -m unittest tests.test_dashboard_subscriber_routes tests.test_dashboard_app tests.test_dashboard_publication_routes -v`

Expected: PASS; existing administrator IAP and publication behavior remains unchanged.

## Task 10: Add configuration, packaging, deployment dry-run, and runbook evidence

**Files:**
- Modify: `pyproject.toml:33-40` — include subscriber templates/static assets.
- Modify: `docs/RUNTIME_AND_SECRETS.md` — document secret names and service-account roles only.
- Modify: `docs/RUNBOOK.md` — add manual invite, revoke, withdrawal, key rotation, and fail-closed recovery.
- Modify: `docs/TEST_PLAN.md` — add Phase 23 gates and counter requirements.
- Create: `market_briefing/subscriber_deployment_plan.py`
- Create: `market_briefing/subscriber_deployment_scripts.py`
- Create: `market_briefing/subscriber_web_container_smoke.py`
- Create: `tests/subscriber_web_container_smoke.py`
- Create: `tests/test_subscriber_deployment_plan.py`
- Create: `docs/PHASE23_SUBSCRIBER_WEB_PUBLISHING.md`

Deployment plan contracts:

```python
class ServiceAccountGrant(BaseModel):
    service_account: str
    resource: str
    roles: tuple[str, ...]

class SubscriberDeploymentPlan(BaseModel):
    web_service: str
    core_service: str
    public_hosts: tuple[str, str]
    default_url_disabled: bool
    service_accounts: tuple[ServiceAccountGrant, ...]
    secret_names: tuple[str, ...]
    gcp_mutation_count: int
    external_publication_count: int
    telegram_api_call_count: int
```

- [ ] **Step 1: Write failing deployment-plan tests.** Assert separate Web/Core services, no public Core invoker, default URL disabled, no Telegram Bot secret, no Dashboard direct Firestore grant, and all design-time mutation counters equal zero.
- [ ] **Step 2: Run focused deployment tests.**

Run: `python -m unittest tests.test_subscriber_deployment_plan -v`

Expected: FAIL because the plan module does not exist.

- [ ] **Step 3: Implement plan/script generators.** Generate reviewable commands/manifests only; do not execute `gcloud`, IAM changes, DNS changes, load-balancer changes, secret writes, or public routes.
- [ ] **Step 4: Implement container smoke app.** Start Web and Core with fake stores, fake OIDC identity, fake artifact reader, and no external credentials; assert all external-call counters remain zero.
- [ ] **Step 5: Run container smoke.**

Run: `python tests/subscriber_web_container_smoke.py`

Expected: PASS with `gcp_mutation_count=0`, `external_publication_count=0`, `telegram_api_call_count=0`, `email_api_call_count=0`, and `payment_api_call_count=0`.

- [ ] **Step 6: Write Phase 23 evidence and update runbook/test plan.** Include the exact commands, output paths, image digest, test result, known risks, and the explicit statement that deployment/public exposure did not occur.
- [ ] **Step 7: Run the existing publication foundation focused suite.**

Run: `python -m unittest tests.test_publication_builder tests.test_dashboard_publications tests.test_dashboard_publication_routes -v`

Expected: PASS; no existing publication contract regression.

## Task 11: Full verification and handoff gate

**Files:**
- Modify: `docs/PHASE23_SUBSCRIBER_WEB_PUBLISHING.md`
- Create: `output/subscriber-web/` evidence files generated by commands; do not commit them unless the user later requests artifact retention.

- [ ] **Step 1: Run all focused subscriber tests.**

Run: `python -m unittest tests.test_subscriber_models tests.test_subscriber_tokens tests.test_subscriber_store tests.test_subscriber_publication tests.test_subscriber_audit tests.test_subscriber_core tests.test_subscriber_web tests.test_dashboard_subscriber_routes tests.test_subscriber_security_headers tests.test_subscriber_seo_accessibility tests.test_subscriber_failure_injection tests.test_subscriber_deployment_plan -v`

Expected: PASS with no relevant skipped or expected-failure tests.

- [ ] **Step 2: Run full unittest regression.**

Run: `python -m unittest discover -s tests -p "test_*.py" -v`

Expected: PASS for the full current suite plus subscriber tests.

- [ ] **Step 3: Build the final container image and run the same-image smoke.** Use the existing project container workflow; do not deploy it.

Expected: image digest recorded, Web/Core smoke PASS, all external mutation/send counters zero.

- [ ] **Step 4: Run browser and PDF verification.** Save viewport screenshots, HTML accessibility/SEO report, PDF renders, and checksum report.

Expected: six viewport/theme combinations PASS, no overflow/console errors, PDF visual checks PASS, accessible HTML route present.

- [ ] **Step 5: Run the prescribed security scan.** Review every matching line; no unreviewed secret-like value, unsafe route, raw token, or direct external-send path.

Expected: zero unreviewed high/critical findings.

- [ ] **Step 6: Perform requirement-by-requirement completion audit.** Map every spec section to a test/report/doc evidence path; mark missing or indirect evidence as not PASS.
- [ ] **Step 7: Update `docs/PHASE23_SUBSCRIBER_WEB_PUBLISHING.md` with the final verdict.** The verdict must distinguish local/container PASS from cloud deployment readiness; do not claim public availability.
- [ ] **Step 8: Stop and request the next user gate.** Do not deploy, send invites, call Telegram/email, change IAM, or expose DNS until the user separately approves the next rollout phase.

## Self-Review Before Execution

### Spec coverage

- Goal/scope/exclusions: Tasks 1, 9, and 10.
- Existing `publication_package.v1` and `final_briefing.parts`: Tasks 4 and 11.
- Manual invite/auth/session: Tasks 1, 2, 6, and 7.
- Publication approval/release/correction/withdrawal/archive: Task 4.
- HTML/PDF: Tasks 4, 7, 8, and 11.
- Public teaser/library/UX: Task 8.
- SEO/accessibility: Task 8 and Task 11.
- Audit/privacy/security/failure boundaries: Tasks 5, 6, 7, and 11.
- IAP/minimum privilege/deployment boundary: Tasks 6, 9, and 10.
- PASS evidence and no external mutation: Tasks 10 and 11.

### Placeholder scan

The plan must contain no unresolved placeholder markers, vague implementation instructions,
or undefined neighboring function references. If a new interface is needed, add it to the
File Map and the task's Interfaces block before execution.

### Type and naming consistency

- `SubscriberRecord.status` includes `PENDING`, `ACTIVE`, `SUSPENDED`, `REVOKED` everywhere.
- `SubscriberRelease.state` uses the same six literals everywhere.
- `SubscriberWebApproval` is channel-specific and never replaces the immutable manifest.
- `SubscriberStateStore` is the injected protocol for local, fake, and Firestore stores.
- `SubscriberCoreClient` is the only Web-to-Core dependency; Web never imports Firestore/GCS clients.
- `DashboardSubscriberClient` is the only Dashboard-to-Core dependency; Dashboard never imports Firestore clients.
- `public_version_id` is distinct from `content_hash` and is used in protected routes.
- `session_epoch` is checked by every protected read and revoke-all increments it atomically.

## Execution Handoff

Plan complete and saved to `docs/superpowers/plans/2026-08-01-subscriber-web-publishing.md`.

Two execution options:

1. **Subagent-Driven** — dispatch a fresh worker per task with review checkpoints.
2. **Inline Execution** — execute the tasks in this session using `superpowers:executing-plans` with batch checkpoints.

Do not start either option until the user selects one. Neither option is authorized to deploy,
send external messages, expose public DNS, change IAM, or create real subscriber records without
a separate explicit approval.
