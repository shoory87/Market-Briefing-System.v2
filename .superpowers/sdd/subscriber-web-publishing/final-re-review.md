# Subscriber Web Publishing Final Scoped Re-review

Date: 2026-08-02 KST  
Workspace: `NO_GIT` (current files reviewed directly; no commit-range diff exists)  
Review boundary: local, read-only source/test/evidence review plus the prescribed
local verification commands. No implementation/evidence file, external system,
listener, deployment, subscriber, invite delivery, IAM/DNS/secret, registry, or
public endpoint was changed or invoked.

## Final verdict: NOT READY

The final fix wave does not clear the local handoff gate. I-2 and I-4 are
addressed, and every requested suite/count check passes, but I-1 and I-3 still
have directly reproducible contract failures. I-5 is therefore also not fully
addressed because current authoritative evidence marks the I-3 future cutoff as
locally demonstrated when it is not. The Task 1 artifact also calls itself an
independent review while identifying its author as the final-review fix worker.

This is not a cloud-readiness verdict. Container-image, real-browser, approved
Subscriber HTML/PDF, tagged-PDF, complete production failure-matrix,
distributed rate-limit, cloud, real-subscriber, invite-delivery, external-send,
and public-availability gates remain **DEFERRED / NOT AUTHORIZED**.

| Original finding | Verdict | Summary |
| --- | --- | --- |
| I-1 manual invite URL/JS/CSP | **NOT ADDRESSED** | Named `#t=` parsing, immediate fragment clearing, one-use in-memory clearing, and `connect-src 'self'` are present, but the shipped script requests `redirect: 'manual'` and waits for an exposed `303`/`Location`. A browser exposes a manual redirect as `opaqueredirect` (`status == 0`, no readable `Location`), so the required `/app` navigation does not occur. The Node regression mocks a response a browser cannot expose. |
| I-2 durable invite idempotency | **ADDRESSED** | The command is claimed before minting; success, failure, and audit-pending outcomes are terminal and secret-free; retry, concurrent, and Firestore-adapter-recreation coverage is present; no retry mints or reveals another token. |
| I-3 typed 90-day activity reader | **NOT ADDRESSED** | Typed/scoped reader wiring and reader-error fail-closed behavior are present, but the future cutoff compares calendar dates rather than timestamps. A summary at `now + 1 hour` on the same UTC date is returned with `200`. |
| I-4 Core-to-Web asset identity | **ADDRESSED** | Core emits bounded typed metadata and validates release/asset/MIME/checksum/bytes; the HTTP client validates metadata and rehashes; Web rehashes again before render/download. Independent valid-metadata tamper probes were rejected. |
| I-5 ledger/security/evidence truthfulness | **NOT ADDRESSED** | Counts, progress entries, design approval, CSRF, local rate buckets, smoke counters, and deferred production/cloud gates are reconciled. However Phase 23/Test Plan claim the future cutoff as PASS despite the I-3 reproduction, and the reconstructed Task 1 file is not an independent task review by its own metadata. |

## Per-finding evidence

### I-1 — NOT ADDRESSED

Addressed portions:

- `market_briefing/subscriber_static/subscriber_auth.js:4` extracts the named
  fragment with `URLSearchParams(...).get('t')`.
- `subscriber_auth.js:5` removes the fragment before the request;
  `subscriber_auth.js:9-10` copies the token into `FormData` and clears the
  retained variable.
- `market_briefing/subscriber_web_app.py:91-94` adds only
  `script-src 'self'; connect-src 'self'` on the invite page.
- `tests/test_subscriber_web.py:149-274` starts with the exact Dashboard fixture
  URL and loads the shipped JavaScript.

Remaining load-bearing defect:

- `subscriber_auth.js:11-12` uses `fetch(..., redirect: 'manual')` and navigates
  only when `response.status === 303`, reading `Location` from the response.
  The browser-visible response to a manual redirect is an opaque redirect with
  status `0` and no exposed `Location`; the designed `303 -> /app` transition in
  `docs/superpowers/specs/2026-08-01-subscriber-web-publishing-design.md:335-347`
  therefore cannot complete.
- The regression fake at `tests/test_subscriber_web.py:237-240` returns
  `{status: 303, Location: '/app'}`. That validates the fake, not the browser
  Fetch contract.

Direct shipped-JS reproduction (Node stdin DOM/fetch harness; the only change
from the checked-in harness is the browser-exposed manual-redirect response):

```text
fetch result = {type: "opaqueredirect", status: 0, headers.get() => null}
output = [["replaceState","/auth/invite"],
          ["fetch","/auth/exchange","opaque-id.raw-secret","manual"]]
```

There is no `assign` event. Real-browser screenshots/console/layout remain
properly deferred, but this is a known static browser-contract failure, not
merely missing browser evidence.

### I-2 — ADDRESSED

- `market_briefing/subscriber_core_routes.py:148-180` defines the atomic claim
  and terminal-record boundary; `:242-265` claims before subscriber lookup,
  token mint, or invite persistence and returns a first token only after a
  `SUCCEEDED` terminal result.
- `market_briefing/subscriber_core_app.py:60-83` defines bounded secret-free
  `IN_PROGRESS`/`SUCCEEDED`/`AUDIT_PENDING`/`FAILED` outcomes;
  `:86-128` provides the locked local implementation.
- `market_briefing/subscriber_firestore.py:297-345` uses transaction-backed
  claim/terminal operations; `:367-388` derives one bounded document identity
  from command, subscriber ID, and idempotency key.
- `tests/test_subscriber_failure_injection.py:40-128` covers audit-pending,
  successful redacted retry, terminal failure, and concurrent same-key
  creation. Exactly one concurrent response contains `invite_token`.
- `tests/test_subscriber_store.py:308-346` recreates the Firestore-shaped
  adapter over the same client and reads the same `SUCCEEDED` terminal document;
  it asserts one outcome document and no raw secret.
- `tests/test_subscriber_core.py:132-141` verifies the first token is not stored
  or echoed. The fresh focused/full suites include all of these tests.

The safe policy is implemented consistently: the first successful request may
display the secret once; a same-key retry returns bounded status metadata with
`secret_disposition=NOT_REPLAYED` or `NOT_AVAILABLE` and cannot remint.

### I-3 — NOT ADDRESSED

Addressed portions:

- `market_briefing/subscriber_audit_storage.py:50-55` defines the typed
  `SubscriberActivityReader` protocol.
- `subscriber_audit_storage.py:103-116`, `:157-162`, and `:206-213` wire the
  subscriber-scoped bounded projection through the read model, local store,
  and GCS-shaped store.
- `market_briefing/subscriber_core_app.py:146-156` requires the reader in Core
  services; `market_briefing/subscriber_core_routes.py:405-437` calls it and
  fails closed on reader errors, oversize results, wrong types, and wrong
  subscriber scope.
- `tests/test_subscriber_audit.py:106-159` covers the 90-day boundary and both
  local/GCS-shaped scoping; `tests/test_subscriber_core.py:283-333` covers the
  Core handoff, reader failure, wrong scope, and a stale row.

Remaining load-bearing defect:

- The projection admits future events on the current date because
  `subscriber_audit_storage.py:68-71` compares `event.occurred_at.date()` to a
  reference date.
- Core repeats the same date-only check at
  `subscriber_core_routes.py:417-424`. It rejects a future date, but not a
  future timestamp later on the same date.
- There is no same-day-future regression in the named activity tests.

Fresh in-process probe using the current Core, current session flow, and a
typed reader returning `SubscriberActivitySummary(last_seen=now + 1 hour)`:

```text
GET /core/activity status=200
items=[{'action': 'future_access', 'publication_id': None,
        'event_count': 1,
        'last_seen': '2026-08-01T01:00:00+00:00'}]
```

The package requires a 90-day **and future** cutoff. This result must fail
closed, so I-3 remains open.

### I-4 — ADDRESSED

- `market_briefing/subscriber_asset_contract.py:18-42` bounds and binds issue,
  public version, `PUBLISHED` state, asset ID, MIME, checksum, byte length,
  filename, title, and disclosure; `:45-76` bounds the encoded header.
- `market_briefing/subscriber_core_routes.py:288-344` verifies release state,
  requested version/asset, MIME, release checksum, actual digest, byte length,
  and audit/read-state gates before returning bytes plus typed metadata.
- `market_briefing/subscriber_core_client.py:165-230` rejects missing/malformed,
  cross-version, wrong-asset, MIME, length, or digest metadata and decodes HTML
  only after validation.
- `market_briefing/subscriber_web_routes.py:168-199` invokes the final HTML/PDF
  handoff; `:261-275` rechecks typed identity, version, asset, length, and SHA-256
  immediately before render/download.

Fresh probes used a valid `SubscriberAssetMetadata` object whose checksum and
length described approved bytes while the returned HTML/PDF bytes were changed,
and a correctly keyed Core HTTP metadata header with changed HTML bytes:

```text
web:/reports/release-1:404:tampered=False
web:/reports/release-1/pdf:404:tampered=False
client:tampered_html:rejected
```

No mismatched bytes crossed the render/download boundary.

### I-5 — NOT ADDRESSED

Reconciled portions:

- `.superpowers/sdd/subscriber-web-publishing/progress.md:7-17` has exactly one
  status entry for every Task 1-11; `:28-33` correctly treats the prior Task 11
  review as historical and preserves the next independent review gate.
- The design header records approval while retaining separate deployment and
  external-action approval (`docs/superpowers/specs/2026-08-01-subscriber-web-publishing-design.md:3-5`).
- Task 11 current/historical counts are explicitly separated in
  `task-11-report.md`; current counts match Phase 23, the requirement audit,
  and `verification-summary.json`.
- Same-origin double-submit CSRF is implemented at
  `market_briefing/subscriber_web_routes.py:109-119,201-236` and exercised at
  `tests/test_subscriber_security_headers.py:44-108`.
- The exact five local buckets live in
  `market_briefing/subscriber_rate_limit.py:12-54`; Web/Core enforcement and
  bounded `429 Retry-After` are covered in
  `tests/test_subscriber_security_headers.py:110-176`,
  `tests/test_subscriber_core.py:335-378`, and
  `tests/test_subscriber_web.py:497-511`.
- `tests/test_subscriber_failure_injection.py:25-38` calls the actual smoke;
  the fresh standalone command returned all five counters as zero.
- `output/subscriber-web/requirement-audit.md:27-29,34-58` honestly keeps the
  complete production failure matrix and all image/browser/PDF/cloud gates
  partial or deferred.

Remaining evidence/coherence defects:

1. `docs/PHASE23_SUBSCRIBER_WEB_PUBLISHING.md:81-82` and
   `docs/TEST_PLAN.md:650` claim the 90-day/future cutoff is demonstrated.
   `verification-summary.json` marks the activity reader `PASS`, and Phase 23
   rolls it into the local PASS at `:99-102`. The I-3 probe disproves the future
   portion, so these are not truthful current PASS statements.
2. `.superpowers/sdd/subscriber-web-publishing/task-1-review.md:1` calls itself
   an `independent review verdict`, while `:5` says it is a retrospective
   reconstruction by the final-review fix worker. The body is commendably
   transparent and the fresh 13-test result reproduces, but a fixer-authored
   reconstruction is not an independent Task 1 review. This whole-branch
   re-review supplies independent current scrutiny; it does not make that
   historical task artifact independent.

## New breakage found in the fix wave

### Minor M-1 — the I-4 negative regression tests reject before the claimed mismatch checks

The implementation is correct under the stronger direct probes above, but the
two named negative tests do not exercise the branches their names claim:

- `tests/test_subscriber_web.py:403-455` puts the metadata header in a plain
  case-sensitive `dict` under lowercase `x-subscriber-asset-metadata`, while
  the client looks up `X-Subscriber-Asset-Metadata`. The fake therefore fails
  on a missing header before reaching cross-version/digest comparison.
- `tests/test_subscriber_web.py:457-495` returns a `SimpleNamespace` with
  flattened metadata fields and no `.identity`. Web rejects `identity is None`
  before reaching its digest comparison.

Add regression cases using the actual header constant and an actual valid
`SubscriberAssetMetadata` whose bytes are mismatched. This is Minor because the
current implementation rejected those stronger probes; it is nevertheless a
real durable-regression-evidence gap.

### Minor M-2 — Task 1 review independence label is internally inconsistent

As noted under I-5, the artifact is honest about retrospective reconstruction
but its title still calls the fixer-authored verdict independent. Rename the
review type or obtain a genuinely independent Task 1 verdict.

The prior final-review M-1 (unkeyed audit pseudonyms) is not fixed; the current
requirement audit explicitly defers a managed audit pseudonymization key at
`output/subscriber-web/requirement-audit.md:26`. It remains a known prior Minor,
not new fix-wave breakage. Prior M-2's smoke-boundary overstatement is corrected
in Phase 23, which now calls it a two-app/fake-Web-facade TestClient smoke.

## Fresh verification

All commands below were run against the current workspace during this review.

| Command/check | Fresh result |
| --- | --- |
| `python -m unittest tests.test_subscriber_models tests.test_subscriber_tokens tests.test_subscriber_store tests.test_subscriber_publication tests.test_subscriber_audit tests.test_subscriber_core tests.test_subscriber_web tests.test_dashboard_subscriber_routes tests.test_subscriber_security_headers tests.test_subscriber_seo_accessibility tests.test_subscriber_failure_injection tests.test_subscriber_deployment_plan -v` | **PASS:** 136 tests in 2.125s; exit 0; 0 failure markers; 0 skips. |
| `python -m unittest discover -s tests -p "test_*.py" -v` | **PASS:** 1,110 tests in 34.092s; exit 0; 0 failure markers; 0 skips; 0 expected failures. |
| `python -m unittest tests.test_subscriber_seo_accessibility tests.test_subscriber_security_headers -v` | **PASS:** 18 tests in 0.479s; exit 0; 0 failures/skips. |
| `python -m unittest tests.test_subscriber_publication tests.test_subscriber_core -v` | **PASS:** 34 tests in 0.844s; exit 0; 0 failures/skips. |
| `python -m unittest tests.test_subscriber_models tests.test_subscriber_tokens -v` | **PASS:** 13 tests in 0.003s; exit 0. |
| `python tests/subscriber_web_container_smoke.py` | **PASS local fallback:** all five exact counters `0`; explicitly reports `browser_tooling=fallback_in_process_testclient`. |
| `python tests/subscriber_web_browser_smoke.py` | **EXECUTED fallback:** TestClient 375/768/1280 light/dark matrix; explicitly says console/layout are not browser-observable. This is not browser PASS. |
| `python -m compileall -q market_briefing tests` | **PASS:** exit 0. |
| `python -m json.tool output/subscriber-web/verification-summary.json` | **PASS:** exit 0; valid JSON. |

The clean suites do not override the direct I-1 and I-3 negative probes.

## Credential, external-action, and investment-scope checks

- Fresh high-confidence credential-signature scan across source, tests, docs,
  SDD, and Subscriber evidence found six matches. Every match is a deliberate
  safety-test fixture in `tests/test_instagram_builder.py` or
  `tests/test_publication_safety.py`; no operational credential, private key,
  Bearer token, JWT, service-account key, or `.env` value was found in source or
  evidence. The local `.env` was not read and is correctly ignored by
  `.gitignore`; `.env.example` is the only exception.
- The fresh subscriber raw-token/sink scan found fixed error labels plus the
  explicit `local-invite`/`local-session` smoke fixtures only. Lifecycle
  outcomes persist bounded metadata, not raw secrets.
- The fresh direct-send/listener scan returned only `SimpleCookie`,
  `urlencode`, and `urlparse` imports. No Subscriber Telegram/email/payment/
  social send, direct HTTP client call, Uvicorn/Hypercorn listener, or socket
  call was found.
- Fresh prohibited-investment scan over Subscriber/Dashboard-Subscriber code,
  templates, JS, and CSS returned zero matches for automated trading, buy/sell
  recommendations, target/stop prices, or portfolio-allocation instructions.
- Fresh standalone smoke counters were exactly:

```text
gcp_mutation_count=0
external_publication_count=0
telegram_api_call_count=0
email_api_call_count=0
payment_api_call_count=0
```

No evidence indicates deployment, image build/push, IAM/DNS/Secret Manager
mutation, listener creation, real subscriber/invite creation, external
delivery, public exposure, Git initialization, commit, push, or PR.

## Honest deferred evidence

- **Real browser:** DEFERRED. Playwright is unavailable and the checked command
  is a TestClient/Node fallback. I-1 is additionally a known code blocker.
- **Approved Subscriber HTML/PDF and tagged PDF:** DEFERRED. The three inspected
  PNGs and matching SHA-256
  `467F6324A6E510F0F67FAF6467BC8C982BB6D0CD3BFBE3F9947A51B17D948EEE`
  come from the pre-existing Phase 20 PDF (206,179 bytes, `Tagged: no`), not an
  approved Subscriber artifact. They are legible toolchain evidence only.
- **Immutable image/digest/same-image smoke:** DEFERRED. No image build or push
  occurred; current smoke is two-app instantiation with a fake Web Core facade.
- **Failure campaign:** DEFERRED as a complete production-shaped matrix.
  Component fakes pass, but controlled Core timeout, real Firestore/GCS,
  process-restart withdrawal, managed-HMAC failure/rotation, and unrelated-
  system preservation for every row are not demonstrated.
- **Rate limiting:** local single-process buckets PASS as exercised;
  distributed multi-instance enforcement and Cloud Armor remain DEFERRED.
- **Cloud/public:** Cloud Run/IAP/OIDC, Firestore/GCS/audit/HMAC, IAM, DNS, TLS/
  load balancer, Cloud Armor, real subscriber/invite delivery, external send,
  and public availability remain DEFERRED / NOT AUTHORIZED.

## Local-versus-cloud handoff

| Boundary | Verdict |
| --- | --- |
| Requested fresh unit/full/subset/smoke/compile/JSON checks | **PASS as executed** with the exact counts above. |
| I-2 invite idempotency and I-4 typed asset handoff | **ADDRESSED locally/fake**, with real Firestore/cloud and approved-artifact gates deferred. |
| Local requirement-complete Subscriber Web branch | **NOT READY** due I-1, I-3, and consequent I-5 evidence overstatement. |
| Real browser/manual invite journey | **NOT READY / DEFERRED**; static I-1 defect must be fixed before browser approval. |
| Approved Subscriber HTML/PDF, tagged PDF, immutable image | **DEFERRED / NOT READY**. |
| Complete production failure campaign and distributed limiter | **DEFERRED / NOT READY**. |
| Cloud integration, real subscriber/invite, external delivery, public rollout | **NOT ESTABLISHED; NOT AUTHORIZED**. |

The next gate is local remediation and another explicitly authorized review,
not image/cloud/public rollout. Fix the browser redirect contract, enforce an
instant-level future activity cutoff, correct the affected PASS evidence, and
replace the ineffective I-4 negative regressions before considering any
external gate.
