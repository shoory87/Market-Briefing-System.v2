# SDD ledger — plan: docs/superpowers/plans/2026-08-01-subscriber-web-publishing.md

Execution mode: subagent-driven development in the shared workspace. This workspace is not a Git repository; no commits, worktrees, or remote operations are allowed without explicit user approval.

## Task status

- Task 1: complete (NO_GIT; missing contemporary review reconstructed retrospectively in `task-1-review.md`; focused review evidence clean)
- Task 2: complete (NO_GIT, review clean after 30-day lifetime fix and scoped re-review)
- Task 3: complete (NO_GIT, review clean after retry/epoch/database-scope fixes and final scoped re-review)
- Task 4: complete (NO_GIT, review clean after exact-byte checksum, atomic pointer, and source-immutability evidence fixes)
- Task 5: complete (NO_GIT, review clean after validation redaction, retention-count, GCS hierarchy, and result-boundary fixes)
- Task 6: complete (NO_GIT, review clean after typed asset/release gates, caller/consent/audit boundaries, durable lifecycle outcome store, and non-replaying invite idempotency fixes)
- Task 7: complete (NO_GIT, review clean after Core/Web cookie, typed activity and asset payloads, session-route, read-state, expiry, and CSRF/rate-limit fixes)
- Task 8: complete (NO_GIT, review clean after reader sanitization, fragment-safe invite DOM flow, typed sitemap, accessibility, error/withdrawal, checksum handoff, and Core disposition fixes)
- Task 9: complete (NO_GIT, review clean after server-verified publish preview, invite redaction, per-page CSRF, lifecycle coverage, and fresh idempotency replay evidence)
- Task 10: complete (NO_GIT, review clean after explicit Web/Core identities, exact IAM allowlist, package-data asset coverage, and read-only smoke evidence)
- Task 11: complete (NO_GIT; the historical evidence-count refresh recorded 48 targeted, 138 focused, 35 publication/Core, and 1,112 full tests PASS. The current Goal-stage refresh is recorded below and supersedes those counts for present status.)

## Current Goal-stage refresh — 2026-08-03 KST

- Stage 1 targeted real Chromium invite/cookie/CSP/redirect: PASS.
- Stage 2 and Stage 5b immutable image/same-image package-data smoke: PASS;
  the approved digest was pushed and deployed to Cloud Run.
- Stage 3 tagged HTML/PDF package and structural semantic audit: PASS locally;
  full PDF/UA certification remains optional.
- Stage 4 local production-shaped failure/state-preservation matrix: PASS, 60
  tests; the extended local timeout/recreation/HMAC campaign adds 3 passing
  tests. Real provider/process-restart campaign remains deferred.
- Stage 5 read-only cloud bundle, edge design, and seven-test fake-Firestore
  distributed limiter contract: PASS; credentialed resource-level provider and
  Cloud Armor enforcement remain deferred.
- Stage 6 local pilot rehearsal, mutation-free provider probe contract, and the
  approved Cloud Run runtime pilot: PASS. The immutable digest
  `sha256:fc457745e016fda617a958687c26d543d35cd1386209aa449541de65cbeccc5b`
  serves `subscriber-core-00014-5hh` and `subscriber-web-00017-8gc`; real
  invite/session, sitemap, HTML/PDF, and temporary Web run.app smoke passed.
  Evidence is recorded in
  `output/subscriber-web/stage6-cloud-runtime-pilot-20260803.json` and
  `output/subscriber-web/stage6-runtime-listener-20260803.json`.
  The run.app-only controlled pilot now PASSes with Web public access and
  Core IAM-private: 375/768/1280 real Chromium, public weekly/Sitemap, app
  invite form, and zero page errors. Evidence is in
  `output/subscriber-web/stage6-runapp-pilot-20260803.json`. The final custom
  edge gate remains pending a purchased domain, URL-map/SSL/DNS resources, and
  Cloud Armor; Telegram remains pending until that gate passes.
- Current regression counts: 140 focused tests and 1,126 full tests PASS. See
  `output/subscriber-web/verification-summary.json` and
  `output/subscriber-web/stage6-pilot-rollout-gate.json`.
- 2026-08-03 read-only refresh confirms Subscriber Web/Core, runtime identities,
  HMAC secrets, and the asia-northeast3 Firestore database are present. Optional
  edge resources remain unconfigured or unverified; temporary test IAM was
  removed, and Telegram/email/payment/social send counters remain zero.
- Stage 7 operations stabilization is PASS for dependency-aware readiness. The
  deployed immutable digest `sha256:94944f441f09715cfae17f27f7e7d1ead6bf83ef1429771cc25728b03096347b`
  serves `subscriber-core-00020-zc4` and `subscriber-web-00024-d6p`; Web
  `/readyz`, root, and the 2026-08-03 weekly briefing returned 200, and the
  readiness response contained no failed categories. The targeted local suite
  is 49 tests PASS. Weekly/monthly freshness monitoring and a dedicated pilot
  incident-alert surface remain the next gate; no Telegram, email, payment, or
  social send occurred.
- Stage 8 publication freshness is PASS for the read-only weekly/monthly
  monitor, 14/45-day policy, redacted evidence, deterministic incident digest,
  and dashboard-admin-only Core route. Evidence is in
  `output/subscriber-web/stage8-publication-freshness-20260803.json`; Scheduler,
  Pub/Sub, retention, and any private external alert delivery remain the next
  separately approved Goal. The immutable digest
  `sha256:941c7c420f512e2536de8252916a3e7af600386eb45541038356857af0b95bac`
  serves `subscriber-core-00021-bq5` and `subscriber-web-00025-bp8`; Web
  readiness/root/weekly/invite returned 200, the Core operator path stayed
  private at 403 without identity, and the Web path is 404. No external send
  or IAM/DNS/LB/SSL/Cloud Armor mutation was performed.
- Stage 9A scheduled freshness execution is PASS for the bounded
  `weekly`/`monthly`/`both` request contract, deterministic namespaced
  idempotency, redacted completion evidence, and dashboard-admin-only private
  POST route. First delivery evaluates the Stage 8 monitor once; duplicate
  delivery returns the stored result with zero re-evaluation. Evidence is in
  `output/subscriber-web/stage9a-scheduled-freshness-20260803.json`. The
  completed idempotency status is blocking, and `external_delivery` is fixed
  to `disabled`. Cloud Scheduler, Pub/Sub, IAM, and all outbound channels are
  intentionally unchanged and remain the separately approved Stage 9B gate.
- Stage 9B-readiness is PASS for the redacted GCP inventory and approval pack.
  Read-only probes found nine enabled legacy Scheduler jobs, one existing
  Admin Alert Telegram Pub/Sub pair, no Scheduler target for Subscriber Core,
  and no scheduler invoker binding on Core. The existing Admin Alert topic is
  explicitly not reused. Evidence is in
  `output/subscriber-web/stage9b-readiness-20260803.json`; the beta
  notification-channel listing remains a recorded tool validation gap. No
  GCP mutation, Pub/Sub publish, or outbound send occurred.
- Stage 9B-local is PASS for the dedicated `subscriber_scheduler` caller kind,
  scheduler-only route authorization, lifecycle mutation denial, and optional
  GCS-backed freshness runner wiring. Existing deployments remain unchanged
  when the optional scheduler account/bucket settings are absent. Evidence is
  in `output/subscriber-web/stage9b-local-caller-wiring-20260803.json`.
  Targeted tests are 39 PASS and full discovery is 1,163 PASS. No Cloud Run,
  Scheduler, IAM, GCS production, Pub/Sub, or outbound message operation was
  performed.
- Stage 9B-rehearsal is PASS for the production-shaped Scheduler OIDC request:
  `Authorization: Bearer scheduler` is accepted with precedence over the
  legacy `X-Core-Caller`, malformed/non-Bearer values fail closed, and the
  local runner observes `completed -> duplicate` without a second dispatch.
  Evidence is in
  `output/subscriber-web/stage9b-scheduler-request-rehearsal-20260803.json`.
  Focused tests are 44 PASS and full discovery is 1,165 PASS. No cloud
  mutation, Pub/Sub publish, or external send occurred.
- Stage 9C is PASS for the local Scheduler retry/failure matrix. Claim and
  update store failures, malformed duplicate records, pending-claim replay,
  monitor timeout/provider errors, expired or malformed OIDC, and secret-free
  failed route results are covered. A failed monitor leaves the pending claim
  as the retry barrier; duplicate and failure replays do not re-evaluate or
  deliver externally. Evidence is in
  `output/subscriber-web/stage9c-retry-failure-matrix-20260803.json`.
  Focused affected modules are 52 PASS and full discovery is 1,173 PASS. No
  cloud mutation, Pub/Sub publish, or external send occurred.
- Stage 9D is PASS for the production-shaped Scheduler/Pub/Sub readiness
  contract. A frozen local plan validates project/region, weekday schedule,
  route/request/OIDC references, bounded deadline/retry, dedicated GCS prefix,
  rollback/expiry, and explicit no-Pub/Sub/no-send controls. The artifact uses
  the redacted Stage 9B read-only snapshot and never copies identity tokens,
  email addresses, or invalid values. Evidence is in
  `output/subscriber-web/stage9d-production-shaped-readiness-20260803.json`.
  Focused affected modules are 58 PASS and full discovery is 1,179 PASS. No
  cloud mutation, Pub/Sub publish, or external send occurred.
- Stage 9E is PASS for the read-only production pilot preflight and final
  proposal. Fresh gcloud checks confirm 9 enabled legacy Scheduler jobs with 0
  Core targets, Core service/revision/run.app presence, no Scheduler invoker,
  the isolated Admin Alert Telegram pair, no freshness topic, 5 enabled
  Monitoring policies, and 2 visible buckets by count only. The beta
  notification-channel listing remains an explicit validation gap. Evidence is
  in `output/subscriber-web/stage9e-production-pilot-preflight-20260803.json`
  and the final proposal is in
  `output/subscriber-web/stage9e-final-pilot-proposal-20260803.md`. Focused
  affected modules are 58 PASS and full discovery is 1,179 PASS. No cloud
  mutation, Pub/Sub publish, GCS production write, or external send occurred.

## Historical Task 11 review ledger

The review narrative below is retained for traceability. Its older 138/1,112
counts and pre-Stage-4/5/6 deferred labels do not supersede the current Goal-
stage refresh above or the machine-readable evidence bundle.

Task 1 completed with focused model/token tests PASS. Because its contemporary
review artifact was absent, `task-1-review.md` records an explicitly
retrospective reconstruction; it is not misrepresented as a historical review.
The process-local HMAC concern was fixed by injecting durable `key_id` and key
material; Phase 23 evidence was created and release/error redaction coverage was
added.

The original Task 11 review remains historical evidence for the pre-final-fix
package. The current implementation and evidence are summarized by
`final-fix-report.md`. A fresh independent whole-branch post-fix review is the
next review gate; browser, image, approved/tagged PDF, distributed limiter,
complete production failure-matrix, cloud, and public-rollout claims remain
deferred until separately authorized and demonstrated.

Final review fix wave: I-2 and I-4 were addressed; the single scoped
re-review reproduced load-bearing I-1 (manual invite `fetch(...,
redirect='manual')` cannot expose the 303 Location needed for browser
navigation) and I-3 (same-day future activity timestamps pass the date-only
cutoff). I-5 remains open because current PASS evidence still overstates the
I-3 future cutoff and Task 1's retrospective review is not independent.

Final review residuals: Minor I-4 negative-test branch evidence and Task 1
review-label inconsistency are parked as evidence-quality follow-ups. The
load-bearing browser journey/activity boundary remains unresolved.

Final review: BLOCKED — I-1 and I-3 are real local contract defects and I-5
has consequential evidence overstatement. Stop before image/browser/PDF/cloud
or public rollout; a new authorized fix/review wave is required.

## Residual-fix update (supersedes the blocked final-review state above)

I-1 now uses normal same-origin Fetch redirect following and clean `/app`
replacement. The Node harness reproduces the opaque response that made the
prior manual redirect fail; real-browser evidence remains DEFERRED. I-3 now
compares timezone-aware instants across the projection, local/GCS-shaped
readers, and Core, including same-day-future regressions. I-5 PASS claims,
counts, and Task 1 review metadata are reconciled in
`residual-fix-report.md`.

Historical local verdict: PASS for demonstrated local contracts. The current
Goal-stage refresh above supersedes the old cloud/public labels; Stage 6
immutable Cloud Run runtime and requester-only invite/session smoke now PASS,
while the final custom-domain edge remains pending.

Residual independent review: READY for demonstrated local scope. I-1 and I-3
are locally verified; current authoritative publication/Core evidence is 35,
focused is 138, and full discovery is 1,112. The directly attributable
test-module-size regression is removed. The remaining deferred items are the
complete production failure campaign, final custom-domain edge, Cloud Armor,
and channel delivery. The focused-suite label was corrected to 13 modules in
the current fix reports; older review wording is historical review text.

## Evidence-count and test-size refresh

The canonical publication/Core command now agrees across current evidence at
35 tests. Older 31- and 34-test records remain labeled historical. The new
same-day-future reader regression was moved to
`tests/test_subscriber_activity_boundaries.py`; explicit targeted/focused
commands include that module, so the 48 targeted, 138 focused, and 1,112 full
discovery counts are unchanged. The directly attributable 261-pure-LOC
violation is removed; unrelated pre-existing no-excuse findings remain
baseline and are not promoted to PASS.
