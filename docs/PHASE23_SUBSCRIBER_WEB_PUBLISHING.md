# Phase 23 Subscriber Web Publishing - Verification Evidence

Status as of 2026-08-03 KST Goal-stage refresh: targeted real-Chromium,
immutable-container, tagged approved HTML/PDF, local production-shaped
failure/state-preservation, distributed-limiter contract, the approved
Cloud Run runtime pilot, and dependency-aware readiness are PASS. The final
custom-domain edge gate remains pending; run.app-only public availability is
the current pilot surface.

## Dashboard channel-release queue - deployment and acceptance (2026-08-23)

The authenticated Dashboard now has a local, manual-distribution-only review
queue for existing immutable weekly/monthly publication packages. The tested
sequence is `NEEDS_REVIEW -> APPROVED -> REVIEW_RESET`; it records a human
decision and exposes only the already verified asset-preview/download paths.
It does not publish, upload, send, or schedule content on any external channel
and does not create a public subscriber release.

The end-to-end fake-store scenario passed with all package asset checksums
unchanged, three create-only release records, three redacted audit events,
  zero external-channel/network calls, and zero Scheduler mutations. The final
  fix also validates every manifested Instagram/YouTube asset before release,
  rejects every non-deterministic release UUID-v5 edge, and records one typed
  create-only redacted failed audit outcome through the successful release
  store under the exact `channel_release_audit_recovery/` release-identity
  prefix after a successful release write. The fallback does not reuse the
  unavailable audit store or retry the release.
  The exact focused suite passed 102 tests and full unittest discovery passed
  1,238 tests.
The machine-readable artifact contains only statuses, counts, and booleans;
it contains no IAP assertion, confirmation token, review note, actor/email,
raw package JSON, asset checksum value, or object payload:
`output/channel-release-queue/channel-release-queue-verification.json`.
The required static external-client/POST boundary scan found zero matches and
returned native `rg` exit code `1` (`EXPECTED_NO_MATCH`).

The verified queue is deployed on Cloud Run revision
`market-briefing-dashboard-00012-xcp` at 100% traffic from immutable image
digest `sha256:3d395777eea7c72fca7cb6827d57958221ce6f3b8d6e6db529f8d1e62bcdba43`.
The existing IAP-only boundary, disabled Dashboard actions, operations setting,
audit bucket, and bucket-wide read-only access were preserved. Two exact
create-only Storage conditions cover only `channel_releases/` and
`channel_release_audit_recovery/`.

Production acceptance completed one IAP-authenticated
`NEEDS_REVIEW -> APPROVED -> REVIEW_RESET` sequence. It created three release
records and three accepted audit events while preserving the package checksum.
Scheduler count remained nine; no related Pub/Sub topic, external publication,
or Secret output was produced. Evidence:
`output/channel-release-queue/channel-release-queue-deployment-20260823.json`
and
`output/channel-release-queue/channel-release-queue-production-acceptance-20260823.json`.

The queue still does not publish to an external channel or public subscriber
surface. The custom-domain edge and every external publication path remain
separate explicit approval gates.

## Current Goal-stage evidence

| Goal stage | Local verdict | Evidence |
| --- | --- | --- |
| 1. Real browser invite/cookie/CSP/responsive smoke | PASS | `output/subscriber-web/stage1-browser-qa.json` |
| 2. Immutable image/package-data/same-image smoke | PASS | `output/subscriber-web/stage2-container-qa.json` |
| 3. Approved HTML/PDF checksum/render/tagged/semantic structure | PASS for local artifact gate | `output/subscriber-web/stage3-tagged-package-qa.json`, `output/subscriber-web/stage3-semantic-accessibility-qa.json`, `.superpowers/sdd/subscriber-web-publishing/stage3-final-qa.md` |
| 4. Failure/state-preservation matrix | PASS for local scope (60 tests, including the local timeout/recreation/HMAC campaign) | `output/subscriber-web/stage4-failure-matrix-qa.json`, `output/subscriber-web/stage4-local-failure-campaign-qa.json`, `.superpowers/sdd/subscriber-web-publishing/stage4-local-failure-campaign-qa.md` |
| 5. Cloud/IAP/IAM/DNS/TLS readiness | PASS for read-only bundle (39 tests + 40 local limiter tests + 7 distributed tests + edge design contract + redacted project probe + current image revalidation) | `output/subscriber-web/stage5-readonly-readiness-qa.json`, `output/subscriber-web/stage5-distributed-rate-limit-qa.json`, `output/subscriber-web/stage5-edge-policy-readiness.json`, `output/subscriber-web/stage5b-container-revalidation-qa.json`, `.superpowers/sdd/subscriber-web-publishing/stage5-readonly-readiness.md` |
| 6. Controlled pilot/rollout gate | PASS for approved immutable Cloud Run runtime, real Chromium run.app pilot at 375/768/1280, IAM-private Core, and validated custom-host deployment-plan contract; final custom-domain edge remains pending | `output/subscriber-web/stage6-runapp-pilot-20260803.json`, `output/subscriber-web/stage6-cloud-runtime-pilot-20260803.json`, `output/subscriber-web/stage6-edge-discovery-20260803.json`, `output/subscriber-web/stage6-runtime-listener-20260803.json`, `output/subscriber-web/stage6-scoped-authority-approved-20260803.json`, `output/subscriber-web/stage6-approval-matrix.json`, `output/subscriber-web/stage6-pilot-rollout-gate.json`, `.superpowers/sdd/subscriber-web-publishing/stage6-pilot-runbook.md` |
| 7. Subscriber operations readiness | PASS for dependency-aware Core/Web `/readyz` and bounded failure responses; weekly/monthly freshness monitor and pilot alert surface remain pending | `output/subscriber-web/stage7-operations-readiness-20260803.json`, `.superpowers/sdd/subscriber-web-publishing/stage7-operations-readiness.md` |
| 8. Publication freshness and incident contract | PASS for read-only weekly/monthly classification, redacted evidence, deterministic incident digest, and dashboard-admin-only Core route; scheduling and external alert delivery remain separate | `output/subscriber-web/stage8-publication-freshness-20260803.json`, `docs/superpowers/specs/2026-08-03-subscriber-publication-freshness-design.md`, `docs/superpowers/plans/2026-08-03-subscriber-publication-freshness.md` |
| 9A. Scheduled freshness execution contract | PASS for bounded schedule input, namespaced idempotency, duplicate replay without re-evaluation, redacted evidence, and private dashboard-admin route; no external scheduler or delivery mutation | `output/subscriber-web/stage9a-scheduled-freshness-20260803.json`, `docs/superpowers/specs/2026-08-03-subscriber-freshness-scheduled-run-design.md`, `docs/superpowers/plans/2026-08-03-subscriber-freshness-scheduled-run.md` |
| 9B-readiness. Scheduler/Pub/Sub approval pack | PASS for read-only inventory, observed-versus-proposed resource boundary, rollback/expiry matrix, and explicit no-send/no-mutation guard; beta notification-channel probe remains a validation gap | `output/subscriber-web/stage9b-readiness-20260803.json`, `docs/superpowers/specs/2026-08-03-subscriber-scheduler-pubsub-readiness-design.md`, `docs/superpowers/plans/2026-08-03-subscriber-scheduler-pubsub-readiness.md` |
| 9B-local. Scheduler caller and durable runner wiring | PASS for dedicated scheduler identity, route separation, fail-closed optional config, and local regression coverage; no cloud or outbound operation | `output/subscriber-web/stage9b-local-caller-wiring-20260803.json`, `docs/superpowers/specs/2026-08-03-subscriber-scheduler-caller-wiring-design.md`, `docs/superpowers/plans/2026-08-03-subscriber-scheduler-caller-wiring.md` |
| 9B-rehearsal. Scheduler OIDC request shape | PASS for Authorization Bearer precedence, malformed-header fail-closed behavior, idempotent replay, lifecycle denial, and no-side-effect rehearsal | `output/subscriber-web/stage9b-scheduler-request-rehearsal-20260803.json`, `docs/superpowers/specs/2026-08-03-subscriber-scheduler-request-rehearsal-design.md`, `docs/superpowers/plans/2026-08-03-subscriber-scheduler-request-rehearsal.md` |
| 9C. Scheduler retry/failure matrix | PASS for local claim/update failures, malformed and pending duplicate records, monitor timeout/provider errors, expired or malformed OIDC, secret-free failed results, and no repeated evaluation or external delivery | `output/subscriber-web/stage9c-retry-failure-matrix-20260803.json`, `docs/superpowers/specs/2026-08-03-subscriber-scheduler-retry-failure-matrix-design.md`, `docs/superpowers/plans/2026-08-03-subscriber-scheduler-retry-failure-matrix.md` |
| 9D. Production-shaped Scheduler/Pub/Sub readiness | PASS for typed local resource/request/IAM/GCS/rollback/expiry boundaries, redacted Stage 9B inventory reuse, bounded dry-run evidence, and explicit no-mutation/no-send controls | `output/subscriber-web/stage9d-production-shaped-readiness-20260803.json`, `docs/superpowers/specs/2026-08-03-subscriber-scheduler-production-readiness-design.md`, `docs/superpowers/plans/2026-08-03-subscriber-scheduler-production-readiness.md` |
| 9E. Production pilot preflight and final proposal | PASS for fresh redacted Scheduler/Core/IAM/Pub/Sub/Monitoring read-only checks, run.app/OIDC presence, exact rollback/expiry matrix, explicit notification-channel gap, and `READY_FOR_EXPLICIT_OPERATOR_APPROVAL` final state | `output/subscriber-web/stage9e-production-pilot-preflight-20260803.json`, `output/subscriber-web/stage9e-final-pilot-proposal-20260803.md`, `docs/superpowers/specs/2026-08-03-subscriber-scheduler-production-pilot-preflight-design.md`, `docs/superpowers/plans/2026-08-03-subscriber-scheduler-production-pilot-preflight.md` |

## Historical Task 11 snapshot

The remaining narrative below is retained for traceability from the earlier
Task 11 handoff. Its older counts and `DEFERRED` labels are historical and do
not supersede the current Stage 1-6 table above or the machine-readable refresh
in `output/subscriber-web/verification-summary.json`.

Stage 3's structural semantic audit now passes; full PDF/UA certification is a
non-blocking follow-up limitation. Stage 4's real Firestore/GCS, process-restart,
managed-HMAC, and distributed/cloud failure campaign is likewise deferred.
Stage 5's distributed limiter now has a fake-Firestore transaction contract;
real Firestore provider validation, Cloud Armor policy, and any production
mutation remain approval-gated.

## Local evidence

The Task 11 evidence bundle is under `output/subscriber-web/`.

| Gate | Command / evidence | Result |
| --- | --- | --- |
| Focused subscriber suite | `python -m unittest tests.test_subscriber_models tests.test_subscriber_tokens tests.test_subscriber_store tests.test_subscriber_publication tests.test_subscriber_audit tests.test_subscriber_activity_boundaries tests.test_subscriber_core tests.test_subscriber_web tests.test_dashboard_subscriber_routes tests.test_subscriber_security_headers tests.test_subscriber_seo_accessibility tests.test_subscriber_failure_injection tests.test_subscriber_deployment_plan -q` | PASS: 140 tests, exit 0. The focused activity-boundary module keeps the same-day-future regression inside this explicit suite. |
| Full regression | `python -m unittest discover -s tests -p "test_*.py" -q` | PASS: 1,126 tests, exit 0. Existing fake-only legacy tests print simulated outcomes; no real send was made. |
| Two-app/fake-Web-facade smoke | `python tests/subscriber_web_container_smoke.py` | PASS: exit 0; all five exercised mutation/send counters were zero. The current image same-image smoke is separately recorded in `stage5b-container-revalidation-qa.json`. |
| HTML, SEO, accessibility, CSRF, headers, local rate limits | `python -m unittest tests.test_subscriber_seo_accessibility tests.test_subscriber_security_headers -v` | PASS: 18 tests, exit 0. |
| Browser matrix fallback | `python tests/subscriber_web_browser_smoke.py` | Fallback remains available for 375/768/1280 and light/dark. Targeted real Chromium invite/cookie/CSP/redirect evidence is PASS in `stage1-browser-qa.json`; broader screenshot/performance coverage is not claimed. |
| Exact Dashboard invite JavaScript | `tests.test_subscriber_web.SubscriberWebTests.test_dashboard_generated_invite_url_executes_shipped_fragment_exchange` | PASS in the Node DOM/fetch harness and targeted real Chromium journey; raw-token clearing and clean `/app` navigation are evidenced. |
| Artifact/Core contracts | `python -m unittest tests.test_subscriber_publication tests.test_subscriber_core -v` | PASS: 35 tests, exit 0. Core metadata, client/Web HTML/PDF digest gates, release identity, instant-bounded activity, and fail-closed reads are covered locally. |
| Security scan | `output/subscriber-web/security-review.md` | PASS for reviewed local source patterns: no direct external-send or listener call; three URL/cookie parsing imports only; no unreviewed high/critical finding. |

FastAPI/Starlette emitted Python 3.14 deprecation warnings for
`asyncio.iscoroutinefunction`, and Starlette emitted a per-request-cookie test
warning. They did not fail a test and were not changed in this verification
task.

## Container and cloud boundary

Docker 29.5.3 and Docker Compose v5.1.4 are installed. Local immutable image
builds and same-image package-data smoke passed for Stage 2 and the current
Stage 5b image. The approved immutable digest push and Cloud Run deployment
are recorded in the Stage 6 runtime evidence.

The in-process fallback created Web/Core applications with local fakes only;
its local counters remain:

```text
gcp_mutation_count=0
external_publication_count=0
telegram_api_call_count=0
email_api_call_count=0
payment_api_call_count=0
```

The approved Stage 6 cloud runtime also exercised one requester-only real
invite/session/publication read path and the Web run.app smoke. Temporary test
IAM was removed afterward. No Telegram, email, payment, or social send was
made, and the final custom-domain edge was not cut over.

Stage 7 adds dependency-aware readiness to both services. Core performs
read-only Firestore, publication-adapter, and HMAC-key checks; Web calls Core
through its existing IAM-authenticated client. The deployed run.app pilot
returned `200 {"status":"ok","failed_checks":[]}` for Web `/readyz`, with
root and the 2026-08-03 weekly briefing also returning 200. No readiness path
triggers Telegram or another external send.

Stage 8 adds a private Core operator route at
`/core/ops/publication-freshness`. It classifies weekly releases with a
14-day policy and monthly releases with a 45-day policy, records only redacted
metadata, and derives a deterministic incident digest. It does not install a
Web/public route and does not call Telegram, email, payment, social, Scheduler,
or Pub/Sub services. The immutable run.app deployment
`sha256:941c7c420f512e2536de8252916a3e7af600386eb45541038356857af0b95bac`
serves Core revision `subscriber-core-00021-bq5` and Web revision
`subscriber-web-00025-bp8`; Web readiness/root/weekly/invite returned 200,
Core operator access without identity returned 403, and the Web operator path
returned 404.

Stage 9A adds an optional private POST route at
`/core/ops/publication-freshness/scheduled`. It accepts only the bounded
schedule key and scheduler idempotency key, hashes the key before persistence,
evaluates freshness once, and records only redacted evidence. Replaying the
same delivery returns `duplicate` without a second monitor call. The route is
dashboard-admin-only, returns generic 503 when no runner is wired, and fixes
`external_delivery=disabled`; it does not call Telegram, email, payment,
social, Cloud Scheduler, or Pub/Sub.

Cloud readiness remains DEFERRED only for resource-level URL-map/SSL/DNS/TLS,
Cloud Armor enforcement, the final custom-host browser pilot, and the complete
cloud-shaped failure campaign. The Compute and Cloud DNS APIs are enabled, but
no edge resources exist and the actual host/zone authority is not supplied. Firestore/GCS/
audit/HMAC runtime wiring and the IAM-private Core smoke are PASS in the Stage
6 runtime evidence.

## Browser, HTML, and PDF evidence

The targeted Chromium runner is available for the invite/cookie/CSP/redirect
journey and passed with zero page errors. Full viewport/theme screenshots,
performance, and overflow measurement remain outside that targeted evidence.
The TestClient fallback, the 18 HTML/SEO/accessibility/security/CSRF/local-
rate-limit tests, and the Node DOM/fetch harness remain supporting contracts.

Poppler was usable through its direct runtime executables. A pre-existing
Phase 20 weekly PDF was rendered to three PNGs and visually inspected only to
verify the local PDF toolchain. Its SHA-256 was
`467F6324A6E510F0F67FAF6467BC8C982BB6D0CD3BFBE3F9947A51B17D948EEE`.
`pdfinfo` reports `Tagged: no`; it is not a Subscriber Web approved release,
so this does not satisfy the Subscriber PDF or tagged-PDF gate. Accessible
HTML remains the tested primary reading alternative.

## Final-fix control boundary

The final-fix pass demonstrated these local controls:

- the Dashboard-generated fragment invite is exchanged by the shipped
  JavaScript using a normal same-origin followed redirect; the Node harness
  proves `replaceState` precedes exchange, the raw token is cleared, and final
  navigation is `/app` without relying on a readable 303 `Location`;
- Core lifecycle idempotency claims an invite command durably before minting,
  never persists or replays the raw token, and returns stable redacted terminal
  outcomes for success, failure, and audit-pending states;
- Core activity reads use the typed audit read model with subscriber scope,
  bounded count, and the inclusive instant window
  `now - 90 days <= occurred_at <= now`, including a same-day-future rejection;
- Core-to-Web HTML/PDF handoff uses typed, bounded, checksum-bound asset
  metadata and Web verifies the bytes again before serving them;
- logout and session revocation require same-origin double-submit CSRF, while
  public/invite and subscriber-protected paths enforce the approved local rate
  buckets.

The in-memory limiter is deliberately single-process. A shared/distributed
limiter and Cloud Armor enforcement remain part of the cloud rollout gate.
Likewise, the implemented failure-injection tests cover representative local
paths, but the complete production-shaped failure matrix—including Core
timeouts, real Firestore/GCS behavior, process-restart withdrawal, managed-HMAC
failure, and unrelated-system state preservation—remains DEFERRED. See
`output/subscriber-web/requirement-audit.md` for the row-by-row boundary.

## Local verdict and next approval gate

**PASS (local plus approved runtime evidence):** 140 focused tests, 1,126 full
regression tests, Stage 1 real-Chromium targeted evidence, Stage 2/5b
immutable-image same-image smoke, the Stage 3 tagged package and structural
semantic audit, the Stage 4 60-row local failure matrix, the Stage 5 seven-test
distributed-limiter contract, the five zeroed smoke counters, and the reviewed
HTML/SEO/accessibility/CSRF/security-header/local-rate-limit controls, plus the
Stage 6 immutable Cloud Run runtime and requester-only invite/session smoke.

**DEFERRED (not PASS):** the complete cloud-shaped failure campaign, Cloud
Armor enforcement, resource-level URL-map/SSL/DNS/TLS verification, the final
custom-host edge browser pilot, full PDF/UA certification, and Telegram send.

Stage 9B remains a separate approval gate for Cloud Scheduler/Pub/Sub resource
creation, service-account IAM, durable GCS idempotency, private alert policy,
and any outbound channel.

Stage 9B-readiness confirms that the project already has nine enabled legacy
Scheduler jobs and one Admin Alert Telegram Pub/Sub pair, but none targets the
Subscriber Core freshness route. Core currently allows only Dashboard and Web
invokers. The proposed next change is one weekday OIDC Scheduler call with a
dedicated `subscriber_scheduler` caller kind and a separate freshness
idempotency prefix. No production resource or alert change is included in the
readiness PASS.

Stage 9B-local adds the `subscriber_scheduler` caller kind without broadening
Dashboard Admin authority. The scheduled freshness route accepts Dashboard
Admin or Scheduler identity; lifecycle mutation routes remain Dashboard Admin
only. Runtime wiring constructs the GCS idempotency-backed runner only when
both optional scheduler account and freshness bucket settings are present;
otherwise it remains disabled. This change was verified locally without a
Cloud Run deploy, IAM/GCS mutation, Scheduler mutation, Pub/Sub publish, or
Telegram call.

Stage 9B-rehearsal confirms the route accepts the standard Scheduler OIDC
header shape. A valid Bearer token takes precedence over the compatibility
header, malformed Authorization does not fall back, and a local scheduler
request replays as `duplicate` without a second freshness evaluation.

Stage 9C closes the local retry/failure matrix. Claim and update failures return
typed redacted results; malformed stored duplicates fail generically; pending
claims block re-evaluation; monitor timeout/provider errors become the typed
`freshness_monitor_error` category; and expired or malformed Scheduler OIDC
requests return generic `401`. The local route preserves a secret-free typed
failed result, and no branch performs external delivery. Focused affected
modules are 52 tests PASS and full discovery is 1,173 tests PASS. Evidence is
in `output/subscriber-web/stage9c-retry-failure-matrix-20260803.json`.

Stage 9D freezes the production-shaped readiness boundary without executing a
cloud probe or mutation. The typed plan accepts the approved
`marketsignalnote-v2`/`asia-northeast3` proposal, weekday `08:05 KST` request,
private Core route, bounded deadline/retry, redacted OIDC identity references,
dedicated freshness GCS prefix, rollback owner, and `2026-08-10 18:00 KST`
expiry. It blocks Telegram-coupled namespaces, Admin Alert topic reuse,
Pub/Sub publication, enabled delivery, raw identity values, and expired or
missing pilot controls. The artifact reuses only the redacted Stage 9B
read-only counts and records zero mutation/publish/send counters. Focused
affected modules are 58 tests PASS and full discovery is 1,179 tests PASS.
Evidence is in
`output/subscriber-web/stage9d-production-shaped-readiness-20260803.json`.

Stage 9E performs the final read-only preflight. The live project is configured
as `marketsignalnote-v2`/`asia-northeast3`; all nine existing Scheduler jobs are
enabled but none targets Core; Core has a ready revision and run.app URI, while
the Scheduler invoker binding is absent as expected before approval. The only
Pub/Sub pair is the existing Telegram-coupled Admin Alert path, no freshness
topic exists, all five discovered Monitoring policies are enabled, and the
notification-channel command remains a validation gap. The final proposal is
`READY_FOR_EXPLICIT_OPERATOR_APPROVAL`, not deployed. Evidence is in
`output/subscriber-web/stage9e-production-pilot-preflight-20260803.json` and
`output/subscriber-web/stage9e-final-pilot-proposal-20260803.md`.

The next step is the separately approved production Scheduler/Pub/Sub pilot
gate: one Scheduler job, the Core `roles/run.invoker` binding, dedicated GCS
prefix/IAM configuration, and any later Pub/Sub or outbound send. Actual
public/app hostnames and DNS zone authority remain required for the later edge
resource evidence and final custom-host browser pilot. Telegram remains
post-pilot only.

## Stage 9E Refresh - 2026-08-18

The read-only refresh against the recovered all-nine briefing baseline passed
its inventory checks: nine enabled legacy Schedulers, zero Subscriber Core
targets, a ready private Core service with two service-account invoker members
and no Scheduler member, one unchanged Admin Alert Telegram Pub/Sub pair, no
Subscriber freshness topic, five enabled Monitoring policies, and two storage
buckets by count only. No cloud resource, IAM policy, GCS object, Pub/Sub
message, or external channel was changed.

The execution verdict is nevertheless `BLOCKED_EXPIRED_REAPPROVAL_REQUIRED`.
The prior pilot expiry (`2026-08-10 18:00 KST`) has passed, so the refresh does
not renew any Scheduler/IAM/GCS authority or choose a replacement expiry.
Before a separate future pilot approval, retain the no-reuse rules for legacy
briefing Schedulers and the Admin Alert path, then revalidate the Core revision,
OIDC audience, exact identity, expiry, and rollback owner immediately before
any mutation.

Evidence: `output/subscriber-web/stage9e-production-pilot-preflight-20260818.json`
and `output/subscriber-web/stage9e-final-pilot-proposal-20260818.md`.

The corresponding non-executable renewal pack is
`output/subscriber-web/subscriber-freshness-pilot-approval-pack-20260818.md`.
It freezes the one-Scheduler/one-Core-binding/one-GCS-prefix scope and keeps
the new execution date, fixed expiry, and renewed operator authority unset.
It cannot be treated as a deployment instruction until those fields are
explicitly approved together.

## Expired Pilot Closeout Readiness - 2026-08-22

The 2026-08-18 pilot must be treated as expired and unverified. Its local
08:10 verification task and 18:00 rollback task both recorded delayed runs
with nonzero results, and no first-run/duplicate verification report exists.
Do not infer a successful cleanup from the earlier arm artifact.

Current Cloud Scheduler read-only inventory is blocked because the project has
a linked but disabled billing account and no accessible open billing account.
The Cloud Scheduler API remains enabled, but its resource calls reject until
billing is restored. No billing, GCP-resource, Pub/Sub, Telegram, or other
external change was made during this diagnostic.

After billing propagation, first run the exact redacted ownership audit. Only
if it proves the 2026-08-18 pilot contract may the guarded closeout remove the
pilot Scheduler, its Core invoker binding and three Core settings, the exact
freshness-prefix objects/conditional binding, and the verified dedicated
service account. The legacy nine briefing Schedulers and Admin Alert path are
preserved. Evidence: `output/subscriber-web/subscriber-freshness-pilot-closeout-readiness-20260822.json`.

NO_GIT: this task updated local evidence/documentation and performed only the
approved cloud runtime mutations; it made no commit, push, PR, or repository
initialization.

## Expired Pilot Closeout - 2026-08-22

After the billing account was restored, the redacted ownership audit proved
the expired 2026-08-18 freshness pilot still matched its approved scope. The
closeout removed only its Scheduler, Core invoker binding, exact conditional
Storage binding, three Core environment settings, and the dedicated Scheduler
service account. The freshness prefix was already empty.

The final read-only audit reports zero residual pilot Scheduler, invoker,
environment, Storage-binding, prefix-object, and service-account targets.
All nine legacy briefing Schedulers remain, and `subscriber-core` is Ready on
its post-closeout revision. No Admin Alert Pub/Sub resource, Telegram or other
external delivery, secret value, custom-domain, DNS, SSL, URL-map, or Cloud
Armor resource was changed.

The guarded closeout script now covers three observed CLI response shapes:
an empty service-account IAM policy without a `bindings` field, an empty
filtered Scheduler response, and Storage IAM removal requiring its full
title/description/expression condition. Evidence:
`output/subscriber-web/subscriber-freshness-pilot-closeout-20260822.json`.

## Cost Guard - 2026-08-22

The project now has a KRW 5,000 recurring monthly Cloud Billing budget scoped
to `marketsignalnote-v2`. Default billing-account recipients receive alerts at
50%, 90%, and 100% of actual spend. This is notification-only and does not
stop running resources; it changes neither Subscriber delivery nor any
Telegram, Scheduler, Secret, DNS, SSL, URL-map, or Cloud Armor setting.

Evidence: `output/operations/billing-budget-20260822.json`.
