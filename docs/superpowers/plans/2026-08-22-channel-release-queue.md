# Channel Release Queue Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let an authenticated Dashboard administrator record, approve, and
withdraw a manual-distribution decision for an existing weekly or monthly
publication package without invoking any external channel.

**Architecture:** Keep `publication_package.v1` and its manifest immutable and
read-only. Add a hash-bound `channel_release.v1` record with its own
create-only storage abstraction, a dedicated one-time confirmation store, and
a release service that derives eligibility from `DashboardPublicationRepository`.
The Dashboard routes render and transition release state, while existing
HTML/PDF/Instagram/YouTube routes remain the only asset-preview/download paths.

**Tech Stack:** Python 3.14, Pydantic v2, FastAPI, Jinja2, existing GCS fake
stores and IAP identity verification, unittest.

**Spec:** `docs/superpowers/specs/2026-08-22-channel-release-queue-design.md`

## Global Constraints

- Allow only `weekly_strategy_report` and `monthly_strategy_report`.
- Derive identity, checksum, facts lock, safety, and available assets from the
  validated repository; never trust them from browser form fields.
- Keep all release records and audit records create-only; never modify a
  publication manifest or an existing release record.
- Require a unique, actor-bound, 120-second confirmation token for every
  state transition.
- Do not import external social/video clients or create routes that post,
  upload, schedule, email, or publish.
- Do not make GCP, IAM, Scheduler, Secret, DNS, SSL, URL-map, Cloud Armor, or
  Telegram changes as part of this local implementation.
- The repository is not a Git repository; do not create commits or initialize
  Git.

---

### Task 1: Immutable channel-release domain and repository

**Files:**

- Create: `market_briefing/dashboard_channel_releases.py`
- Create: `tests/test_dashboard_channel_releases.py`
- Modify: `market_briefing/dashboard_publications.py`

**Interfaces:**

- Consumes: `DashboardPublicationIdentity`, `DashboardPublication`, and
  `DashboardPublicationRepository.load_detail()` from
  `market_briefing/dashboard_publications.py`.
- Produces: `ChannelRelease`, `ChannelReleaseState`,
  `ChannelReleaseSnapshot`, `DashboardChannelReleaseError`,
  `DashboardChannelReleaseRepository`, and `ChannelReleaseStore` for route
  and transition services.
- `DashboardPublication` gains `release_snapshot: ChannelReleaseSnapshot | None`
  with a default of `None`; existing callers retain their current behavior.

- [ ] **Step 1: Write failing repository tests**

```python
def test_weekly_package_loads_newest_valid_release_snapshot(self) -> None:
    publication = _weekly_publication()
    store = FakeChannelReleaseStore.with_records(
        _record(state="NEEDS_REVIEW", created_at="2026-08-22T09:00:00+09:00"),
        _record(state="APPROVED", created_at="2026-08-22T10:00:00+09:00"),
    )
    snapshot = DashboardChannelReleaseRepository(store).load_latest(publication)
    self.assertIs(snapshot.current.state, ChannelReleaseState.APPROVED)

def test_daily_package_is_not_release_eligible(self) -> None:
    with self.assertRaisesRegex(DashboardChannelReleaseError, "release_not_eligible"):
        DashboardChannelReleaseRepository(FakeChannelReleaseStore()).eligibility(
            _daily_publication()
        )
```

- [ ] **Step 2: Run the repository tests and confirm they fail because the module does not exist**

Run: `python -m unittest tests.test_dashboard_channel_releases -v`

Expected: import failure for `market_briefing.dashboard_channel_releases`.

- [ ] **Step 3: Implement the minimal immutable models and read repository**

```python
class ChannelReleaseState(StrEnum):
    NEEDS_REVIEW = "NEEDS_REVIEW"
    APPROVED = "APPROVED"
    REVIEW_RESET = "REVIEW_RESET"

class ChannelRelease(BaseModel):
    release_id: UUID
    identity: DashboardPublicationIdentity
    package_checksum: str
    channels: tuple[Literal["html_pdf", "instagram", "youtube"], ...]
    state: ChannelReleaseState
    requested_at_kst: datetime
    requested_by: str
    confirmed_at_kst: datetime | None
    confirmed_by: str | None
    review_note: str | None
    supersedes_release_id: UUID | None
```

Implement `ChannelReleaseStore.list_text(prefix)` and
`DashboardChannelReleaseRepository.load_latest(publication)`. Validate the
`channel_releases/{date}/{briefing_type}/{namespace}/{content_hash}/` prefix,
reject duplicate channels, reject malformed JSON, and choose the newest valid
record by `(requested_at_kst, release_id)`. A malformed record becomes a
redacted load issue, not a valid state.

- [ ] **Step 4: Extend publication read models without changing asset behavior**

```python
class DashboardPublication(BaseModel):
    # existing fields
    release_snapshot: ChannelReleaseSnapshot | None = None
```

Update only construction sites and fixtures required by the new optional field.
Do not alter `_validate_publication_eligibility`, asset paths, checksums, or
download status.

- [ ] **Step 5: Run focused repository and existing publication tests**

Run: `python -m unittest tests.test_dashboard_channel_releases tests.test_dashboard_publications -v`

Expected: all tests pass; malformed releases are ignored and existing
publication rows remain unchanged when no release record exists.

### Task 2: Actor-bound confirmation, create-only transitions, and audit

**Files:**

- Create: `market_briefing/dashboard_channel_release_confirmation.py`
- Create: `market_briefing/dashboard_channel_release_audit.py`
- Modify: `market_briefing/dashboard_channel_releases.py`
- Modify: `market_briefing/dashboard_gcs_audit.py`
- Create: `tests/test_dashboard_channel_release_confirmation.py`
- Create: `tests/test_dashboard_channel_release_audit.py`
- Modify: `tests/test_dashboard_channel_releases.py`

**Interfaces:**

- Consumes: release eligibility and latest snapshot from Task 1; IAP actor
  identity from `dashboard_iap.IapIdentity`.
- Produces: `ChannelReleaseConfirmationStore`, `ChannelReleaseIntent`,
  `ChannelReleaseTransitionService`, and `DashboardChannelReleaseAuditEvent`.
- `ChannelReleaseStore.create_text(key, data)` uses generation-match zero in
  its GCS implementation; the fake implementation rejects a duplicate key.

- [ ] **Step 1: Write failing transition tests**

```python
def test_approve_consumes_one_actor_bound_token_and_creates_one_record(self) -> None:
    token = service.issue_approval(identity, actor=ACTOR, now=NOW)
    release = service.approve(token, actor=ACTOR, now=NOW)
    self.assertIs(release.state, ChannelReleaseState.APPROVED)
    with self.assertRaisesRegex(ChannelReleaseConfirmationError, "confirmation_not_found"):
        service.approve(token, actor=ACTOR, now=NOW)

def test_reset_keeps_prior_approval_and_links_to_it(self) -> None:
    reset = service.reset(_approved_release(), token, actor=ACTOR, now=NOW)
    self.assertIs(reset.state, ChannelReleaseState.REVIEW_RESET)
    self.assertEqual(reset.supersedes_release_id, approved.release_id)
```

- [ ] **Step 2: Run the new tests and confirm they fail because transition services do not exist**

Run: `python -m unittest tests.test_dashboard_channel_release_confirmation tests.test_dashboard_channel_release_audit tests.test_dashboard_channel_releases -v`

Expected: import failure for the new confirmation/audit modules.

- [ ] **Step 3: Implement confirmation and transition services**

```python
class ChannelReleaseIntent(BaseModel):
    request_id: str
    actor_id: str
    transition: Literal["REQUEST_REVIEW", "APPROVE", "RESET"]
    identity: DashboardPublicationIdentity
    expected_release_id: UUID | None
    package_checksum: str
    channels: tuple[ChannelName, ...]
    expires_at: datetime

class ChannelReleaseTransitionService:
    def issue(self, intent: ChannelReleaseIntent, *, now: datetime) -> str: ...
    def request_review(self, token: str, *, actor: IapIdentity, now: datetime) -> ChannelRelease: ...
    def approve(self, token: str, *, actor: IapIdentity, now: datetime) -> ChannelRelease: ...
    def reset(self, token: str, *, actor: IapIdentity, now: datetime) -> ChannelRelease: ...
```

Store only token digests, bind the token to IAP subject, and re-load current
eligibility plus expected release ID immediately before each create-only write.
`request_review` writes `NEEDS_REVIEW`; `approve` requires the latest record
to be `NEEDS_REVIEW`; `reset` requires `APPROVED`. Build a new UUID and object
key for each transition. Write a `DashboardChannelReleaseAuditEvent` only after
the release record is successfully created; audit failures return a safe typed
failure and never issue a retry or external action.

- [ ] **Step 4: Extend the GCS audit union with the new safe event**

```python
class DashboardChannelReleaseAuditEvent(BaseModel):
    request_id: str
    created_at: datetime
    actor_id: str
    actor_email: str
    release_id: UUID
    identity: DashboardPublicationIdentity
    channels: tuple[ChannelName, ...]
    transition: Literal["REQUEST_REVIEW", "APPROVE", "RESET"]
    package_checksum: str
    status: Literal["accepted", "failed"]
```

Update `GcsDashboardAuditStore.append()` and `_event_key()` with one
`channel-release-{transition}.json` terminal branch. Keep the existing
publication-access, operation, and dry-run keys byte-for-byte unchanged.

- [ ] **Step 5: Run transition and audit suites**

Run: `python -m unittest tests.test_dashboard_channel_release_confirmation tests.test_dashboard_channel_release_audit tests.test_dashboard_channel_releases tests.test_dashboard_gcs_audit -v`

Expected: all tests pass, duplicate/other-actor/expired confirmations fail,
and no record contains raw confirmation tokens or asset bytes.

### Task 3: Dashboard routes, templates, and dependency injection

**Files:**

- Create: `market_briefing/dashboard_channel_release_routes.py`
- Modify: `market_briefing/dashboard_app.py`
- Modify: `market_briefing/dashboard_app_factory.py`
- Modify: `market_briefing/dashboard_publication_routes.py`
- Modify: `market_briefing/dashboard_templates/library.html`
- Modify: `market_briefing/dashboard_templates/publication_detail.html`
- Modify: `market_briefing/dashboard_static/dashboard.css`
- Create: `tests/test_dashboard_channel_release_routes.py`
- Modify: `tests/test_dashboard_publication_routes.py`

**Interfaces:**

- Consumes: `DashboardChannelReleaseRepository`,
  `ChannelReleaseTransitionService`, existing `verify_publication_actor()`,
  `DashboardPublicationRouteContext`, and validated identity path parsing.
- Produces: `DashboardChannelReleaseRouteContext` and routes nested below the
  existing immutable publication identity path.
- Route registration is opt-in: no release routes exist unless both a release
  service and existing publication audit/IAP services are present.

- [ ] **Step 1: Write failing route and template tests**

```python
def test_detail_shows_manual_distribution_only_release_panel() -> None:
    response = _client_with_release_service().get(PUBLICATION_PATH)
    assert response.status_code == 200
    assert "검토 요청" in response.text
    assert "외부 자동 게시 없음" in response.text
    assert "Instagram 게시" not in response.text

def test_approval_route_requires_iap_and_distinct_confirmation() -> None:
    response = client.post(APPROVE_PATH, data={"confirmation_token": token})
    assert response.status_code == 403
    assert fake_release_store.records == []
```

- [ ] **Step 2: Run the route tests and confirm they fail because release routes are absent**

Run: `python -m unittest tests.test_dashboard_channel_release_routes tests.test_dashboard_publication_routes -v`

Expected: missing route/context import failures and no release panel markup.

- [ ] **Step 3: Implement route registration and form flow**

```text
POST /publications/{date}/{type}/{namespace}/{hash}/release/confirm
POST /publications/{date}/{type}/{namespace}/{hash}/release/request-review
POST /publications/{date}/{type}/{namespace}/{hash}/release/approve
POST /publications/{date}/{type}/{namespace}/{hash}/release/reset
```

Every POST first verifies the IAP actor through the existing server-audience
path, parses the URL into `DashboardPublicationIdentity`, reloads the
publication via the repository, and passes only an allowlisted channel tuple
plus an escaped review note to the release service. A confirmation response
must not include a raw token in logs, audit events, or an error page. Use
303 redirects after accepted transitions and fixed generic 403/409/503 pages
for authentication, stale-state, and persistence failures.

- [ ] **Step 4: Render release state without adding publish controls**

Add the library `Release` label and a detail-panel form that conditionally
shows `검토 요청`, `수동 배포 승인`, or `승인 철회`. Add static CSS only for
the release status badge and compact checkbox group. Render selected channel
names, actor email, timestamp, package checksum, and the literal copy
`외부 자동 게시 없음`. Do not add any button, URL, JavaScript, environment
variable, import, or route containing `publish`, `post`, `upload`, or
`schedule` semantics.

- [ ] **Step 5: Wire the default factory only for local-capable services**

Create the release repository/service in `dashboard_app_factory.py` only when
the configured store supplies its create-only adapter and existing Dashboard
audit/IAP services are available. Otherwise pass `None`, preserving current
read-only Dashboard behavior and keeping the new routes absent. Do not add an
IAM mutation or a new Cloud Run environment variable in this task.

- [ ] **Step 6: Run focused route/browser-surface tests**

Run: `python -m unittest tests.test_dashboard_channel_release_routes tests.test_dashboard_publication_routes tests.test_dashboard_instagram_routes tests.test_dashboard_youtube_routes -v`

Expected: manual-review flow passes; current HTML/PDF/Instagram/YouTube
downloads still use their existing allowlisted asset paths and responses.

### Task 4: End-to-end safety verification and documentation

**Files:**

- Modify: `tests/dashboard_publications_preview_app.py`
- Modify: `tests/test_dashboard_app.py`
- Modify: `docs/PLANS.md`
- Modify: `docs/PHASE23_SUBSCRIBER_WEB_PUBLISHING.md`
- Create: `output/channel-release-queue/channel-release-queue-verification.json`

**Interfaces:**

- Consumes: all Task 1-3 implementations and their fake-store fixtures.
- Produces: a redacted verification artifact documenting local manual-review
  behavior and explicit zero external-publication actions.

- [ ] **Step 1: Write the failing end-to-end safety test**

```python
def test_review_approval_reset_preserves_assets_and_never_calls_external_channel() -> None:
    result = exercise_release_queue(_weekly_package_with_all_channels())
    assert result.states == ("NEEDS_REVIEW", "APPROVED", "REVIEW_RESET")
    assert result.asset_checksums_unchanged is True
    assert result.external_calls == 0
    assert result.scheduler_mutations == 0
```

- [ ] **Step 2: Run the safety test and confirm it fails before the full flow is wired**

Run: `python -m unittest tests.test_dashboard_app -v`

Expected: the new release-queue browser/fake-store assertion fails until Task
3 routes and templates are integrated.

- [ ] **Step 3: Implement only the test harness and redacted evidence writer**

Extend `dashboard_publications_preview_app.py` to seed a weekly package and
fake release store, then capture state labels, HTTP result classes, immutable
checksum comparisons, and zero external-call counters. The evidence file must
contain no IAP assertion, confirmation token, review-note content, raw package
JSON, or object payload.

- [ ] **Step 4: Run focused, full, and static boundary verification**

Run:

```text
python -m unittest tests.test_dashboard_channel_releases tests.test_dashboard_channel_release_confirmation tests.test_dashboard_channel_release_audit tests.test_dashboard_channel_release_routes tests.test_dashboard_publications tests.test_dashboard_publication_routes tests.test_dashboard_instagram_routes tests.test_dashboard_youtube_routes tests.test_dashboard_gcs_audit tests.test_dashboard_app -v
python -m unittest discover -s tests -p "test_*.py" -q
rg -n -i "instagram.*(api|client)|youtube.*(api|client)|telegram.*(api|client)|requests\.post|httpx\.post" market_briefing\\dashboard_channel_release*.py market_briefing\\dashboard_app*.py
```

Expected: tests pass; the static scan returns no external-channel client or
POST-call implementation in the new release-queue modules.

- [ ] **Step 5: Update operational documentation and emit evidence**

Record that the feature is local/manual-distribution-only, cite the exact test
counts and verification artifact, and state that deployment/IAM access for the
new create-only prefix remains a separate explicit approval gate. Do not claim
external publishing, public subscriber release, or production Cloud deployment.
