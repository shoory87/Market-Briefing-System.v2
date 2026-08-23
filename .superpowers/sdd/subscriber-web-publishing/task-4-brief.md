# Task 4 brief — immutable approval, release state, and artifact eligibility

Plan identity: `docs/superpowers/plans/2026-08-01-subscriber-web-publishing.md`, Task 4. Read the approved design at `docs/superpowers/specs/2026-08-01-subscriber-web-publishing-design.md`, the existing publication contracts/docs, and `market_briefing/dashboard_publications.py` before coding.

## Objective

Build a small, testable publication coordinator for subscriber Web releases. It must reuse the existing immutable `publication_package.v1`/`PublicationManifest` and `DashboardPublicationRepository` verification path, create a separate immutable `subscriber_web_approval.v1` sidecar, and maintain a separate mutable release registry/pointer. It must never mutate an existing manifest/package/HTML/PDF or `final_briefing.parts`, and it must not publish automatically or call external services.

## Allowed files

- Create `market_briefing/subscriber_publication.py`.
- Create `market_briefing/subscriber_publication_storage.py`.
- Create `tests/test_subscriber_publication.py`.
- Add a Task 4 report/review evidence file under `.superpowers/sdd/subscriber-web-publishing/`.

Do not modify existing publication modules/tests unless a strictly necessary compatibility import is proven; no deploy, GCP/GCS/Firestore writes, Telegram/API sends, real subscriber records, or credentials.

## Required interfaces

Use the plan's public shape (exact types may be refined with typed protocols):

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

Define storage protocols and a deterministic in-memory storage in this task. Approval records are immutable: a duplicate approval id/content hash may be idempotent, but a mismatched content hash/checksum must be rejected. Release registry writes must be idempotent by caller-supplied key and must reject conflicting duplicate keys.

## Eligibility and immutable artifact rules

1. Only `weekly_strategy_report` and `monthly_strategy_report` are eligible in v1. Reject other briefing types.
2. The source must verify identity, immutable prefix, package/manifest checksums, canonical content hash, `manifest.status == "QA_PASS"`, and package safety before approval. The manifest must not be rewritten to APPROVED/PUBLISHED.
3. Both `report_html` and `report_pdf` must exist, be generated/QA_PASS, use the expected immutable object paths and MIME types, and have bytes whose SHA-256 matches the manifest. Missing PDF, non-QA asset, unsafe package, invalid/mismatched checksum, and source read failure fail closed.
4. `SubscriberWebApproval` must persist exact content, manifest, package, HTML, and PDF SHA-256 checksums plus verified IAP actor and approval timestamp. Approval is a sidecar, never package mutation.
5. Never copy artifact bytes into the approval/release store; `read_verified_asset` is the only source for bytes and must re-verify checksums.

## Release state, correction, and archive policy

- Allowed transitions: `PENDING -> PUBLISHED`; `PUBLISHED -> WITHDRAWING`; `WITHDRAWING -> WITHDRAWN`; `PUBLISHED -> SUPERSEDED`. `FAILED` is terminal/error-only. Reject direct restoration, invalid transitions, or two current published versions for one issue.
- `publish` creates/returns a deterministic `public_version_id` and exact approval/content hash. Repeated identical idempotency key returns the same release; a conflicting reuse fails closed. No scheduled/automatic publication.
- `withdraw` requires a non-empty safe reason code, records actor/reason through the storage contract without secrets, and makes the protected release unavailable before/while audit integration is added later.
- A correction must use a new content hash and `public_version_id`; the old release is superseded/withdrawn rather than overwritten. Keep old immutable records addressable.
- `resolve_current(issue_id, now=KST date)` returns only a `PUBLISHED` release whose issue date is within the most recent 12 months using `Asia/Seoul` date semantics; exclude withdrawn/superseded/failed/stale releases. Do not use system-local timezone implicitly.

## Tests and evidence

Write failing tests first, then implement. Cover at minimum: QA_PASS + eligible type + both assets; unsupported type; non-QA manifest/asset; missing PDF; unsafe package; identity/content/package/manifest checksum mismatch; asset-byte checksum mismatch; duplicate approval mismatch; transition matrix/idempotency/conflict; current-pointer conflict; withdrawal and correction; stale 12-month resolution; no mutation of source manifests/packages; no artifact bytes copied into storage; no external calls.

Run:

```text
python -m unittest tests.test_subscriber_publication -v
python -m unittest tests.test_dashboard_publications tests.test_dashboard_publication_routes tests.test_publication_builder -v
```

Record exact results and `NO_GIT` in `.superpowers/sdd/subscriber-web-publishing/task-4-report.md`. Do not commit or create a PR.

## Safety constraints

No investment advice, auto publication, external channel posting, Telegram/email/payment/social calls, `.env`/API keys, IAM/DNS/deployment changes, or modification of existing final briefing delivery behavior.
