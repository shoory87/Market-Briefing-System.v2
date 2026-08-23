# Subscriber Web Publishing Whole-Branch Final Review

Date: 2026-08-02 KST  
Workspace: `NO_GIT` (current files reviewed directly; no commit-range diff exists)

## Verdict: NOT READY

The branch is **NOT READY for local handoff as a completed Subscriber Web
implementation**, even though the fresh focused and full unit suites pass. The
review reproduced release-blocking gaps in the manual invite path, invite
idempotency, the subscriber activity read-model handoff, and the typed
Core-to-Web checksum contract. The required SDD review ledger is also
incomplete/internally contradictory, and the final requirement audit overstates
several unimplemented or unexercised security/failure gates as local PASS.

It is also **NOT READY for container-image, real-browser, approved Subscriber
HTML/PDF, tagged-PDF, cloud, or public rollout**. Those gates are honestly
documented as DEFERRED and no evidence of deployment/public availability was
found.

No implementation file was modified during this review. This file is the only
requested write.

## Fresh verification and direct reproductions

Fresh commands run during this review:

| Check | Result |
| --- | --- |
| Focused subscriber command from Task 11 | `121` tests, exit `0`, `OK` |
| Full `test_*.py` discovery | `1,095` tests, exit `0`, `OK` |
| `python tests/subscriber_web_container_smoke.py` | exit `0`; all five mutation/send counters `0`; in-process fake fallback only |
| `python tests/subscriber_web_browser_smoke.py` | exit `0`; declared TestClient fallback only, not browser evidence |
| Operational credential-signature scan | no operational credential/private key/Bearer/JWT signature in the reviewed Subscriber source/evidence; matches were synthetic test fixtures |
| Prohibited recommendation/trading scan | no Subscriber implementation path adding automated trading, buy/sell instruction, target price, stop loss, or portfolio-allocation direction |

Passing suites do not clear the following direct negative probes:

```text
same invite idempotency key, first request:       201
same invite idempotency key, second request:      201
stored invite records after retry:                2

documented #t=<token> value posted by current JS: 404
raw opaque token posted directly:                 200

90-day activity projection summaries present:    3
GET /core/activity returned items:                0

SubscriberCoreHttpClient successful PDF checksum: ''
```

The probes used the current Core app, current local store, current audit
projection, and deterministic in-process TestClient services. They made no
network, credential, GCP, Telegram, email, payment, or publication call.

## Important findings

### I-1 — The approved manual invite journey cannot complete in a real browser

Release-blocking: **Yes**.

- The approved URL contract is
  `/auth/invite#t={one_time_token}`
  (`docs/superpowers/specs/2026-08-01-subscriber-web-publishing-design.md:401`),
  and the Dashboard test fixture emits exactly that shape
  (`tests/test_dashboard_subscriber_routes.py:68`).
- `subscriber_auth.js` uses `location.hash.slice(1)` without extracting the
  `t` parameter (`market_briefing/subscriber_static/subscriber_auth.js:4`). It
  therefore posts `t=<opaque-token>`, which the Core token parser rejects. The
  direct current-Core probe returned `404` for that documented fragment value
  and `200` for the raw opaque token.
- The invite script sends the exchange through `fetch`
  (`subscriber_auth.js:11`), but the response CSP has `default-src 'none'` and
  adds only `script-src 'self'`; it omits the approved `connect-src 'self'`
  (`market_briefing/subscriber_web_app.py:46-48`; approved CSP at design
  `:474-486`). A conforming browser blocks the exchange request.
- The static/TestClient tests only search for fragment/fetch/CSP strings; they
  do not execute the page under CSP. The real-browser gate is deferred, so
  these defects escaped the clean Task 8 review.

Required remediation: parse the named fragment parameter, use a CSP that
permits only the intended same-origin exchange, exercise the actual clean
redirect behavior in a browser, and add a regression that starts with the
exact Dashboard-generated invite URL.

### I-2 — Successful invite creation does not honor its required idempotency key

Release-blocking: **Yes**.

`POST /core/subscribers/{subscriber_id}/invites` consults
`LifecycleOutcomeStore` only for a prior `AUDIT_PENDING` result
(`market_briefing/subscriber_core_routes.py:164-168`). A normally audited
success is not recorded under the request idempotency key; the route creates a
fresh token/invite and returns it (`:176-185`). Repeating the same request and
same idempotency key returned `201` twice and left two valid stored invites.

This contradicts the Task 6 “invite idempotency” completion claim and expands
the number of usable one-time links after an ordinary transport/operator retry.
The current regression covers only the post-commit audit-failure/pending retry
(`tests/test_subscriber_failure_injection.py:32-45`).

Required remediation: enforce one durable result/terminal state for the
request-known `(subscriber_id, idempotency_key)` on both success and pending
paths. A retry must not mint or reveal a second token; the one-time-display
policy should define the safe retry response explicitly.

### I-3 — The Task 5 90-day activity read model is not wired to Core

Release-blocking: **Yes**.

`SubscriberAuditSink` exposes only `append_create_only`
(`market_briefing/subscriber_audit.py:144-145`). The real local and GCS-shaped
audit stores maintain/expose `SubscriberActivityReadModel.list_recent`, but
neither implements `activity_for_subscriber`
(`market_briefing/subscriber_audit_storage.py:41-83`). Core dynamically looks
for that undeclared method and silently returns an empty list when it is absent
(`market_briefing/subscriber_core_routes.py:295-299`). The Core test fake adds
the missing method (`tests/test_subscriber_core.py:31-33`), masking the
cross-task mismatch.

The direct probe appended/projected current events, observed three activity
summaries in the 90-day projection, and received zero items from
`GET /core/activity`.

Required remediation: inject a typed, subscriber-scoped activity reader into
Core, implement it for the real read-model store, enforce the 90-day boundary,
and fail closed on read-model failure instead of treating a missing dependency
as an empty history.

### I-4 — The typed release/version/checksum identity is dropped at the Core-to-Web boundary

Release-blocking: **Yes**.

The plan defines `PdfPayload.checksum` as part of the Web/Core contract
(`docs/superpowers/plans/2026-08-01-subscriber-web-publishing.md:457-460`). Core
does verify release identity, MIME, declared checksum, and exact bytes before
responding. However, `SubscriberCoreHttpClient.read_pdf()` returns a successful
`PdfPayload` with an empty checksum
(`market_briefing/subscriber_core_client.py:122`), and the Web PDF route never
checks it (`market_briefing/subscriber_web_routes.py:147-154`). The direct
client probe confirmed `checksum == ''` for a successful PDF response. The
HTML client similarly reconstructs the requested version/title/disclosure
locally rather than receiving a typed verified-asset envelope (`subscriber_core_client.py:101-111`).

As a result, the final requirement “actual HTML/PDF checksum, MIME, filename,
and header verification” (design `:675`) is not carried across the service
boundary, and the final package's typed release/checksum identity claim is too
strong.

Required remediation: return bounded version/asset/MIME/checksum metadata from
Core, validate it in the HTTP client, recompute the payload digest at the Web
handoff, and reject any mismatch before rendering/downloading.

### I-5 — The review ledger and final local PASS evidence are not complete or coherent

Release-blocking: **Yes** for this final-review package.

- There is no `task-1-review.md` and no Task 1 final re-review verdict. Only
  `task-1-review-package.md` and `task-1-re-review-package.md` exist. Therefore
  Task 1 is not backed by the independent clean review explicitly required by
  `final-review-package.md`.
- `.superpowers/sdd/subscriber-web-publishing/progress.md:8-15` marks Tasks
  2–9 complete, while `:16-23` immediately marks the same Tasks pending.
- The governing design header still says final document approval is pending
  (`docs/superpowers/specs/2026-08-01-subscriber-web-publishing-design.md:3`),
  while later artifacts call it approved.

Tasks 2–11 do have a final clean scoped review, but the branch cannot satisfy
the requested “each Task 1–11 completion is backed by a clean review” check
until Task 1 is independently reviewed and the authoritative ledger/status is
reconciled.

#### Local PASS coverage overstatement

- The approved matrix requires Firestore, GCS, audit, Core timeout, checksum,
  missing PDF, release conflict, concurrent invite, interrupted withdrawal,
  and HMAC failure injection (design `:688-692`; plan Task 6 `:407`).
  `tests/test_subscriber_failure_injection.py` contains only protected-access
  audit failure, a pending-invite retry, and a “zero counter” assertion that
  reads absent attributes with `getattr(..., 0)` (`:11-45`). Some component
  failures are tested elsewhere, but the required end-to-end failure/state-
  preservation matrix is not present.
- The approved auth matrix requires CSRF failure coverage (design `:665`).
  Subscriber Web's cookie-authenticated `POST /logout` and
  `POST /sessions/{session_id}/revoke` contain no CSRF token or Origin check
  (`market_briefing/subscriber_web_routes.py:156-176`).
- The design specifies public/invite/protected/search/PDF rate limits
  (`design:492-504`), including subscriber-keyed protected limits. No
  Subscriber Web/Core limiter or `429` contract exists. This is not wholly an
  edge-only deferred check.
- Nevertheless `output/subscriber-web/requirement-audit.md:16-18` marks
  security/rate limits, fail-closed operations, and the evidence matrix as
  local PASS; Task 11 then promotes that to local code/contract readiness.

Required remediation: implement or explicitly defer each missing control,
replace the placeholder counter assertion with counters on exercised fakes,
add the full failure/state-preservation matrix, and change the requirement
audit so only demonstrated requirements are PASS.

## Minor findings

### M-1 — Audit pseudonyms use unkeyed SHA-256 for potentially predictable identifiers

`sha256_secret_reference()` is domain-separated but unkeyed
(`market_briefing/subscriber_audit.py:22-27`). Core uses it for subscriber/admin
references as well as high-entropy session material
(`market_briefing/subscriber_core_routes.py:81-85,227`). Predictable subscriber
IDs or administrator references can be enumerated offline across a 400-day
audit retention period. Use a managed audit pseudonymization HMAC key (separate
from invite/session keys) or document why all hashed identifiers are guaranteed
high entropy.

### M-2 — The “in-process Web/Core smoke” name is stronger than the smoke path

`market_briefing/subscriber_web_container_smoke.py` instantiates the real Core
app, but the Web app is connected to `FakeCoreClient`, not to that Core through
`SubscriberCoreHttpClient`. A separate focused test does exercise an in-process
Core HTTP transport, so this is not the cause of I-1–I-4. The evidence should
call the container fallback “two-app instantiation plus fake Web facade” rather
than implying one end-to-end smoke.

## Verified controls with no finding

- **Publication immutability:** approval is a separate frozen
  `subscriber_web_approval.v1` sidecar; exact manifest/package/HTML/PDF hashes
  are checked; source package/manifest/artifact bytes are not overwritten;
  in-memory current-pointer publication/withdrawal operations are atomic under
  their documented local boundary.
- **Audit immutability:** GCS-shaped audit writes use the exact
  `prefix/YYYY/MM/DD/event_id.json` hierarchy and `if_generation_match=0`;
  local snapshots are create-only; the standalone 90-day projection logic
  correctly excludes stale counts. I-3 concerns its missing Core handoff, not
  this storage logic.
- **Least privilege plan:** the value-free deployment model requires distinct
  Web/Core identities and an exact grant allowlist. Web has only Core invocation;
  Dashboard has only Core invocation; Core alone has database, immutable-
  artifact reader, create-only audit writer, and named HMAC secret access.
  Actual IAM remains a cloud gate.
- **Package data:** every one of the 13 current Subscriber template/static files
  matches the declared `pyproject.toml` package-data patterns. Built-wheel and
  immutable-image contents remain DEFERRED, as documented.
- **No external mutations/sends:** fresh smoke counters were
  `gcp_mutation_count=0`, `external_publication_count=0`,
  `telegram_api_call_count=0`, `email_api_call_count=0`, and
  `payment_api_call_count=0`. No subscriber source imports a direct Telegram,
  email, payment, social-send, listener, or cloud-mutation client.
- **Credentials/privacy evidence:** no operational API key, service-account
  private key, Bearer token, JWT, invite/session value, or `.env` value was
  found in reviewed source/evidence. Matches such as `opaque-secret` and
  `raw-secret` are deterministic negative-test fixtures.
- **Investment-safety scope:** no automatic trading/order functionality,
  buy/sell recommendation, target price, stop loss, or portfolio-weight
  instruction was introduced. Subscriber publication remains based on
  `publication_package.v1`; Subscriber code does not rewrite or repurpose
  `final_briefing.parts`.
- **Honest deferred gates:** Phase 23 and Task 11 clearly state that the
  TestClient matrix is not browser evidence, the Phase 20 PDF is not an
  approved Subscriber artifact and is untagged, no image digest/same-image
  smoke exists, and cloud/public availability has not been established. The
  three inspected Phase 20 render PNGs are legible toolchain evidence only.

## Local-versus-cloud handoff

| Boundary | Verdict |
| --- | --- |
| Unit/full regression execution | **PASS as executed**: 121 focused and 1,095 full tests, both exit 0 |
| Local requirement-complete branch | **NOT READY** due I-1 through I-5 |
| Source-tree package data | **PASS** for current files; built wheel/image **DEFERRED** |
| Real browser | **DEFERRED / NOT READY**; additionally blocked by I-1 |
| Approved Subscriber HTML/PDF and tagged PDF | **DEFERRED / NOT READY** |
| Immutable container image/digest/same-image smoke | **DEFERRED / NOT READY** |
| Cloud Run/IAP/OIDC/Firestore/GCS/audit/HMAC/IAM/DNS/LB/Cloud Armor | **DEFERRED / NOT READY** |
| Public availability or real invite rollout | **NOT ESTABLISHED; NOT AUTHORIZED** |

The next gate is not cloud rollout. First remediate and independently re-review
the local Important findings, reconcile the SDD ledger, rerun the focused/full
and real-browser invite flow, and refresh the requirement audit. Only then
should an explicit user-approved image/cloud rollout task be considered.

## Exact paths checked

### Governing inputs and related contracts

```text
AGENTS.md
docs/superpowers/specs/2026-08-01-subscriber-web-publishing-design.md
docs/superpowers/plans/2026-08-01-subscriber-web-publishing.md
.superpowers/sdd/subscriber-web-publishing/final-review-package.md
.superpowers/sdd/subscriber-web-publishing/progress.md
docs/PHASE23_SUBSCRIBER_WEB_PUBLISHING.md
docs/PROJECT_GUIDELINES.md
docs/FINAL_COMPLETION_CHECKLIST.md
docs/RUNBOOK.md
docs/INCIDENT_ACTION_CATALOG.md
docs/RUNTIME_AND_SECRETS.md
docs/TEST_PLAN.md
docs/COMPLIANCE_AND_DISCLOSURE_POLICY.md
docs/LLM_SAFETY_POLICY.md
docs/BRIEFING_OUTPUT_CONTRACT.md
docs/QUALITY_GATE.md
docs/PROJECT_HANDOFF.md (Subscriber/Phase-related cross-checks)
```

### SDD task artifacts

All paths below are under
`.superpowers/sdd/subscriber-web-publishing/`:

```text
task-1-brief.md
task-1-report.md
task-1-review-package.md
task-1-re-review-package.md

task-2-brief.md
task-2-report.md
task-2-review-package.md
task-2-review.md
task-2-fix-report.md
task-2-re-review-package.md
task-2-re-review.md

task-3-brief.md
task-3-report.md
task-3-review-package.md
task-3-review.md
task-3-fix-report.md
task-3-re-review-package.md
task-3-re-review.md
task-3-fix2-report.md
task-3-re-review-package-2.md
task-3-re-review-2.md

task-4-brief.md
task-4-report.md
task-4-review-package.md
task-4-review.md
task-4-fix-report.md
task-4-re-review-package.md
task-4-re-review.md
task-4-fix2-report.md
task-4-re-review-package-2.md
task-4-re-review-2.md

task-5-brief.md
task-5-report.md
task-5-review-package.md
task-5-review.md
task-5-fix-report.md
task-5-re-review-package.md
task-5-re-review.md

task-6-brief.md
task-6-report.md
task-6-review-package.md
task-6-review.md
task-6-fix-report.md
task-6-re-review-package.md
task-6-re-review.md
task-6-re-review-package-2.md
task-6-re-review-2.md
task-6-re-review-package-3.md
task-6-re-review-3.md
task-6-re-review-package-4.md
task-6-re-review-4.md

task-7-brief.md
task-7-report.md
task-7-review-package.md
task-7-review.md
task-7-re-review-package.md
task-7-re-review.md
task-7-re-review-package-2.md
task-7-re-review-2.md
task-7-fix2-report.md
task-7-re-review-package-3.md
task-7-re-review-3.md

task-8-brief.md
task-8-report.md
task-8-review-package.md
task-8-review.md
task-8-fix-report.md
task-8-re-review-package.md
task-8-re-review.md
task-8-re-review-package-2.md
task-8-re-review-2.md
task-8-re-review-package-3.md
task-8-re-review-3.md
task-8-re-review-package-4.md
task-8-re-review-4.md

task-9-brief.md
task-9-report.md
task-9-review-package.md
task-9-review.md
task-9-fix-report.md
task-9-re-review-package.md
task-9-re-review.md
task-9-fix2-report.md
task-9-re-review-package-2.md
task-9-re-review-2.md

task-10-brief.md
task-10-report.md
task-10-review-package.md
task-10-review.md
task-10-fix-report.md
task-10-re-review-package.md
task-10-re-review.md

task-11-brief.md
task-11-report.md
task-11-review-package.md
task-11-review.md
```

### Implementation and package surface

```text
market_briefing/subscriber_models.py
market_briefing/subscriber_tokens.py
market_briefing/subscriber_store.py
market_briefing/subscriber_local_store.py
market_briefing/subscriber_firestore.py
market_briefing/subscriber_audit.py
market_briefing/subscriber_audit_storage.py
market_briefing/subscriber_publication.py
market_briefing/subscriber_publication_storage.py
market_briefing/subscriber_core_app.py
market_briefing/subscriber_core_routes.py
market_briefing/subscriber_core_client.py
market_briefing/subscriber_web_app.py
market_briefing/subscriber_web_routes.py
market_briefing/subscriber_html.py
market_briefing/dashboard_subscriber_client.py
market_briefing/dashboard_subscriber_routes.py
market_briefing/subscriber_deployment_plan.py
market_briefing/subscriber_deployment_scripts.py
market_briefing/subscriber_web_container_smoke.py
market_briefing/dashboard_app.py
market_briefing/dashboard_app_factory.py
market_briefing/dashboard_publications.py
market_briefing/dashboard_publication_routes.py
market_briefing/dashboard_publication_audit.py
market_briefing/publication_models.py
market_briefing/publication_worker.py
pyproject.toml

market_briefing/subscriber_templates/activity.html
market_briefing/subscriber_templates/admin_release.html
market_briefing/subscriber_templates/admin_subscribers.html
market_briefing/subscriber_templates/auth_invite.html
market_briefing/subscriber_templates/error.html
market_briefing/subscriber_templates/library.html
market_briefing/subscriber_templates/public_teaser.html
market_briefing/subscriber_templates/reader.html
market_briefing/subscriber_templates/sessions.html
market_briefing/subscriber_templates/withdrawn.html
market_briefing/subscriber_static/brand-cover.svg
market_briefing/subscriber_static/subscriber.css
market_briefing/subscriber_static/subscriber_auth.js
```

### Focused tests and executable local checks

```text
tests/test_subscriber_models.py
tests/test_subscriber_tokens.py
tests/test_subscriber_store.py
tests/test_subscriber_publication.py
tests/test_subscriber_audit.py
tests/test_subscriber_core.py
tests/test_subscriber_failure_injection.py
tests/test_subscriber_web.py
tests/test_subscriber_security_headers.py
tests/test_subscriber_seo_accessibility.py
tests/test_dashboard_subscriber_routes.py
tests/test_subscriber_deployment_plan.py
tests/subscriber_web_browser_smoke.py
tests/subscriber_web_container_smoke.py
tests/test_publication_builder.py
tests/test_dashboard_publications.py
tests/test_dashboard_publication_routes.py
tests/test_dashboard_app.py
```

### Final evidence

All paths below are under `output/subscriber-web/`:

```text
verification-summary.json
focused-unittest.txt
full-unittest.txt
container-smoke-fallback.txt
browser-fallback.txt
html-seo-accessibility.txt
artifact-checksum-contract.txt
requirement-audit.md
security-review.md
security-secret-like.txt
security-subscriber-routes.txt
security-raw-token-sinks.txt
security-direct-external-or-listener.txt
browser-html-pdf-verification.md
pdf-info.txt
pdf-checksum.txt
pdf-render-command.txt
pdf-render/weekly-strategy-report-1.png
pdf-render/weekly-strategy-report-2.png
pdf-render/weekly-strategy-report-3.png
```

## Final decision

**NOT READY.** Preserve all external/cloud gates as closed. Remediate the local
Important findings and obtain a new independent whole-branch review before any
image, browser, approved-artifact, cloud, real-subscriber, invite-send, or
public-exposure action.
