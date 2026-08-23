# Subscriber Web final-review fix report

Date: 2026-08-02 KST  
Workspace: `NO_GIT`  
Status: **COMPLETE for final-review findings I-1 through I-5 and demonstrated local verification**

This report is superseded for the I-1/I-3/I-5 residuals and current counts by
`residual-fix-report.md` and `evidence-count-fix-report.md`. A fresh
independent whole-branch post-fix review is still the next review gate; this
report does not self-authorize deployment or public rollout.

## Authorized boundary

Local source, tests, documentation, and evidence only. No deployment, image
build/push, IAM/DNS/Secret Manager mutation, listener, real subscriber/invite,
external message/payment/social call, Git initialization, commit, push, or PR
was performed.

## Finding resolution

| Finding | Resolution | Demonstrated verdict |
| --- | --- | --- |
| I-1: exact Dashboard invite URL did not exercise the shipped fragment exchange and CSP | Residual fix: `subscriber_auth.js` now uses normal same-origin Fetch redirect following, validates the final same-origin `/app` URL, and replaces history without reading a 303 `Location`. The Node harness reproduces opaque manual redirects and followed browser responses. | **PASS local JavaScript/browser-semantics harness. Real browser DEFERRED.** |
| I-2: invite retry could mint/reveal again because the terminal outcome was not durably claimed | Core claims `(subscriber_id, idempotency_key)` before minting, stores bounded `IN_PROGRESS`/`SUCCEEDED`/`AUDIT_PENDING`/`FAILED` metadata, and never persists a raw token. First success can reveal once; same-key retries return a stable redacted terminal outcome and cannot remint. The Firestore-shaped adapter preserves the outcome across adapter recreation and concurrent same-key calls produce one secret. | **PASS local/fake durable contract. Real Firestore execution DEFERRED.** |
| I-3: `/activity` used a placeholder rather than the audit read model | Residual fix: the read model, local/GCS-shaped stores, and Core enforce `now - 90 days <= occurred_at <= now` using timezone-aware instants. Same-day-future summaries fail closed. | **PASS local/fake typed contract. Real GCS execution DEFERRED.** |
| I-4: Core-to-Web asset identity was reconstructed and bytes could cross a release boundary | Core emits typed, bounded, URL-safe asset metadata binding issue/version/asset/MIME/checksum/length/filename/title/disclosure. The Core client validates the header and payload; Web rehashes HTML/PDF again immediately before render/download. Cross-version, MIME, length, digest, and tampered-byte cases fail closed. | **PASS local in-process contract. Approved release artifact DEFERRED.** |
| I-5: required security/evidence controls were incomplete or overstated | Logout and session revoke now require same-origin double-submit CSRF. Exact approved public/invite/protected/search/PDF rate buckets are enforced locally, subject keys are hashed, and bounded Core `429 Retry-After` is preserved. The placeholder smoke assertion now executes the actual smoke. Task/evidence ledgers, approval state, current counts, and failure-matrix claims were reconciled. | **PASS for demonstrated local controls only. Distributed limiting and complete production failure matrix DEFERRED.** |

Safe invite retry policy is now explicit: reuse of the same idempotency key
never returns the original secret and never mints a replacement. A new key is a
deliberate new invite command, not an automatic recovery mechanism for a lost
link.

## Main implementation and test files

Source changes include:

- `market_briefing/subscriber_static/subscriber_auth.js`
- `market_briefing/subscriber_web_app.py`
- `market_briefing/subscriber_web_routes.py`
- `market_briefing/subscriber_core_app.py`
- `market_briefing/subscriber_core_routes.py`
- `market_briefing/subscriber_core_client.py`
- `market_briefing/subscriber_firestore.py`
- `market_briefing/subscriber_audit_storage.py`
- `market_briefing/subscriber_asset_contract.py`
- `market_briefing/subscriber_rate_limit.py`
- `market_briefing/subscriber_templates/sessions.html`

Executable coverage was added or updated in:

- `tests/test_subscriber_web.py`
- `tests/test_subscriber_core.py`
- `tests/test_subscriber_store.py`
- `tests/test_subscriber_audit.py`
- `tests/test_subscriber_security_headers.py`
- `tests/test_subscriber_seo_accessibility.py`
- `tests/test_subscriber_failure_injection.py`
- `tests/subscriber_web_container_smoke.py`

## TDD evidence

| Slice | Initial red result | Green result |
| --- | --- | --- |
| I-1 exact invite JS/CSP (2 tests) | wrong body field and missing `connect-src` | 2 tests, `OK` |
| I-2 retry/concurrency/durable outcome (6 tests) | token replay/remint, missing failure terminal/claim API | 6 tests, `OK`; related Core/failure/store regression 44 tests, `OK` |
| I-3 activity reader (3 tests) | missing typed dependency/reader methods | 3 tests, `OK`; related regression 37 tests, `OK` |
| I-4 asset identity (3 tests) | missing metadata and accepted mismatched/tampered bytes | 3 tests, `OK`; related regression 46 tests, `OK` |
| I-5 CSRF (1 test) | no CSRF cookie/form enforcement | 1 test, `OK` |
| I-5 rate limiting (4 tests) | missing typed limiter and Core/Web `429` handoff | 4 tests, `OK` |

## Final fresh verification

All commands below were run after the implementation and evidence
reconciliation on 2026-08-02 KST.

| Command | Result |
| --- | --- |
| Current 13-module focused `unittest` command, including `tests.test_subscriber_activity_boundaries` | **PASS:** 138 tests, exit 0 (`Ran 138 tests in 2.048s`) |
| `python -m unittest discover -s tests -p "test_*.py" -v` | **PASS:** 1,112 tests, exit 0 (residual-fix refresh) |
| `python tests/subscriber_web_container_smoke.py` | **PASS local fallback:** five exact counters are zero; explicitly reports `browser_tooling=fallback_in_process_testclient` |
| `python tests/subscriber_web_browser_smoke.py` | **EXECUTED fallback:** 375/768/1280 and light/dark TestClient matrix; explicitly says console/layout are not browser-observable |
| HTML/SEO/accessibility/security/CSRF/local-rate subset | **PASS:** 18 tests, exit 0 |
| `python -m unittest tests.test_subscriber_publication tests.test_subscriber_core -q` | **PASS:** 35 tests, exit 0 (`Ran 35 tests in 0.853s`) |
| Task 1 model/token subset | **PASS:** 13 tests, exit 0 |
| `python -m compileall -q market_briefing tests` | **PASS:** exit 0 |
| `python -m json.tool output/subscriber-web/verification-summary.json` | **PASS:** valid JSON |

The full suite prints simulated legacy diagnostics from fake-only tests. Those
lines are not real sends; no external transport was invoked by this work.
Expected Python 3.14 FastAPI/Starlette deprecation warnings and Starlette's
per-request-cookie warning remain non-failing observations.

## Evidence reconciliation

- The design header and section 17 record the approved 2026-08-01 design while
  preserving a separate approval gate for every deployment/external action.
- `task-1-review.md` fills the missing Task 1 artifact and explicitly labels
  itself a retrospective reconstruction, not a contemporaneous event.
- `progress.md` contains exactly one complete status entry for each Task 1-11.
- `task-11-report.md` carries an authoritative current refresh; its original
  121/1,095 results remain clearly historical.
- `task-11-review.md` is explicitly labeled as a historical pre-final-fix
  verdict, not an independent post-fix review.
- `output/subscriber-web/requirement-audit.md` maps each design section and each
  required failure row to demonstrated local evidence or `DEFERRED`.
- `output/subscriber-web/verification-summary.json`, Phase 23, the test plan,
  runbook, runtime/secrets boundary, browser/PDF note, and security review carry
  the current 138/1,112 counts and honest local-versus-deferred scope.
- Historical raw Task 11 logs under `output/subscriber-web/` are retained and
  explicitly excluded as the source of current counts.
- Historical 31- and 34-test publication/Core results in the original Task 11
  and pre-residual independent-review records remain historical snapshots;
  the current canonical subset count is 35.

## Deferred gates and residual risk

The following are **DEFERRED, not PASS**:

- complete production-shaped failure/state-preservation campaign, including
  controlled Core timeout, real Firestore/GCS failures, process-restart
  withdrawal recovery, managed-HMAC failure/rotation, and unrelated-system
  preservation for every injected row;
- shared/distributed multi-instance rate limiting and Cloud Armor enforcement;
- immutable image build/digest, package-data proof in the built image, and
  same-image smoke;
- real-browser screenshots, console, layout/overflow, and performance checks;
- approved Subscriber HTML/PDF checksum-to-render evidence and tagged-PDF
  accessibility;
- Cloud Run/IAP/OIDC, Firestore/GCS/audit/HMAC, IAM, DNS, TLS/load balancer,
  Cloud Armor, controlled real subscriber/invite, external delivery, and public
  availability.

No deferred gate was promoted through an aggregate PASS claim. The next action
is an independent post-fix review; any image, cloud, subscriber, invite-delivery,
or external/public action requires separate explicit user authorization.
