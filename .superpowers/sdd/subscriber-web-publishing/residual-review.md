# Subscriber Web residual independent review

Date: 2026-08-02 KST  
Workspace: `NO_GIT`  
Review boundary: local read-only source, test, document, evidence, ledger, and
debug-journal inspection plus the requested local verification commands. The
only workspace write in this review is this report. No listener, deployment,
image/registry, IAM, DNS, Secret Manager, subscriber, invite delivery,
Telegram/email/payment/social, cloud, public-endpoint, or Git operation was
performed.

## Verdict: NOT READY

I-1 and I-3 are addressed for their demonstrated local contracts. I-5 is not
fully addressed because current authoritative evidence disagrees about the
publication/Core subset count: the fresh command runs **35** tests, while
`verification-summary.json`, `task-11-report.md`, and `final-fix-report.md`
still say **34**. The progress ledger's aggregate local PASS is therefore
premature.

The residual also introduces one directly attributable no-excuse regression:
the new same-day-future audit regression pushes
`tests/test_subscriber_audit.py` above the 250-pure-LOC limit. The checker
reports 57 current findings across five files; the other findings are treated
as pre-existing baseline findings because this `NO_GIT` workspace has no
commit-range diff and none is tied to the residual changes by the available
fix report/debug journal.

Real-browser, image, approved Subscriber HTML/PDF, tagged-PDF, complete
production failure-matrix, distributed limiter/Cloud Armor, cloud, real
subscriber/invite, external-send, and public-availability gates remain
**DEFERRED / NOT AUTHORIZED**. Playwright is unavailable, so this review makes
no real-browser PASS claim.

| Required finding | Verdict | Result |
| --- | --- | --- |
| I-1 browser-compatible invite redirect/token clearing | **ADDRESSED locally** | Shipped JS uses normal Fetch redirect following, validates a same-origin clean `/app`, clears the fragment before exchange, clears the retained token after first FormData capture, and navigates with `location.replace('/app')`. Node browser-response-semantics evidence passes; real browser remains DEFERRED. |
| I-3 timezone-aware activity instant cutoff/Core fail-closed reader | **ADDRESSED locally** | Projection, local/GCS-shaped readers, and Core enforce the inclusive instant window `now - 90 days <= occurred_at <= now`; same-day-future rows are excluded or rejected with 503. Reader exception, subscriber scope, type, timezone, 100-item bound, and requested limit are fail-closed in source and the targeted suite. |
| I-5 truthful PASS/DEFERRED evidence and Task 1 label | **NOT ADDRESSED** | PASS versus DEFERRED scope and Task 1's retrospective label are truthful, but the current 34-versus-35 subset count is inconsistent across authoritative artifacts. |

## I-1 evidence

- `market_briefing/subscriber_static/subscriber_auth.js` has no
  `redirect: 'manual'`. The Fetch options are `POST`, body, and
  `credentials: 'same-origin'`, allowing the browser to follow the 303.
- The final Fetch response must be successful and redirected, with
  `destination.origin === location.origin`, path exactly `/app`, and no search
  or fragment before `location.replace('/app')` executes.
- `history.replaceState(..., location.pathname + location.search)` runs before
  the submit handler, removing `#t=` immediately. The first submit copies the
  token to FormData and then sets the retained variable to `null`.
- The exact Dashboard fixture remains
  `https://subscriber.example/auth/invite#t=invite-safe-id.raw-secret`.
- Direct shipped-JS Node harness, Node `v24.15.0`, exit 0:

```json
{"immediate":{"hash":"","events":[["replaceState","/auth/invite"]]},"events":[["replaceState","/auth/invite"],["fetch","/auth/exchange","invite-safe-id.raw-secret","same-origin",null],["replace","/app"],["fetch","/auth/exchange",null,"same-origin",null],["replace","/app"]]}
```

The trace proves fragment removal precedes exchange, the first request carries
the opaque token without manual redirect mode, the next retained-token value
is null, and clean `/app` replacement occurs. The harness's fake returns a
successful followed response even for the second null-token submit; that is a
harness limitation, not a real-browser or server-rejection claim.

`python -c "import importlib.util,shutil; ..."` reported
`playwright_available=False` and a present Node runtime. Therefore this is
executable shipped-JS/browser-semantics evidence only, not real-browser proof.

## I-3 evidence

- `SubscriberActivitySummary.last_seen` rejects naive datetimes.
- `SubscriberActivityReadModel.project()` and `_prune()` compare full aware
  datetimes against `reference - timedelta(days=90)` and `reference`; they no
  longer compare calendar dates.
- `InMemorySubscriberAuditStore` and `GcsSubscriberAuditStore` delegate the
  same subscriber-scoped, limit-validated projection.
- Core calls the reader with the authenticated subscriber ID and `limit=100`,
  catches reader exceptions as 503, rejects more than 100 items, wrong item
  types, wrong subscriber scope, naive `last_seen`, stale instants, and future
  instants before returning any activity data.
- The targeted suite includes the local/GCS-shaped same-day-future exclusion
  and Core same-day-future 503 regressions. It passed 48/48.

## I-5 evidence and finding

Truthful portions:

- `task-1-review.md` is titled `Task 1 retrospective reconstruction verdict`,
  identifies its authoring context as `retrospective reconstruction by the
  final-review fix worker`, and explicitly says it is not independent or
  contemporaneous. The retrospective Task 1 model/token command freshly passes
  13/13.
- Phase 23, Test Plan, verification JSON, requirement audit, browser/PDF note,
  security note, Task 11 report, residual report, and progress ledger keep real
  browser, image, approved/tagged PDF, full production failure campaign,
  distributed limiter, cloud, real delivery, and public rollout out of PASS.
- Focused 138 and full 1,112 counts are fresh and consistent.

Blocking evidence inconsistency:

- Fresh command
  `python -m unittest tests.test_subscriber_publication tests.test_subscriber_core -q`
  ran **35 tests** and passed.
- `docs/PHASE23_SUBSCRIBER_WEB_PUBLISHING.md` and
  `output/subscriber-web/browser-html-pdf-verification.md` correctly say 35.
- `output/subscriber-web/verification-summary.json` says
  `artifact_core_contract.test_count = 34`.
- `.superpowers/sdd/subscriber-web-publishing/task-11-report.md` calls its
  residual-fix refresh authoritative but says 34.
- `.superpowers/sdd/subscriber-web-publishing/final-fix-report.md` also says 34.

This is a current demonstrated-evidence mismatch, so I-5 and the aggregate
local handoff cannot be PASS until the authoritative artifacts agree with the
fresh executable count.

## New residual regression

### R-1 - no-excuse module-size violation introduced by the residual audit test

Command:

```text
python C:\Users\kimse\.codex\plugins\cache\sisyphuslabs\omo\4.19.4\skills\programming\scripts\python\check-no-excuse-rules.py market_briefing/subscriber_audit_storage.py market_briefing/subscriber_core_routes.py tests/test_subscriber_web.py tests/test_subscriber_audit.py tests/test_subscriber_core.py
```

Result: exit 1, **57 violations in 5 files**. Most are pre-existing broad/generic
exception, typing, silent-handler, and oversized-module baseline findings.
One violation is directly attributable to the residual:

```text
tests/test_subscriber_audit.py:1:1: [oversized-module] 261 pure LOC (limit: 250)
CURRENT_PURE_LOC=261
RESIDUAL_METHOD_PURE_LOC=27
COUNTERFACTUAL_WITHOUT_RESIDUAL_METHOD=234
```

The residual report/debug journal identifies
`test_activity_view_and_store_readers_exclude_same_day_future_events` as the
new failing-first regression. Removing only that 27-pure-LOC method from the
measurement yields 234, so the residual addition is what crosses the checker
limit. No source behavior failed, but this is a new quality-gate regression and
must not be reclassified as baseline.

## Fresh commands and exact results

| Command | Fresh result |
| --- | --- |
| `python -m unittest tests.test_subscriber_audit tests.test_subscriber_core tests.test_subscriber_web -v` | **PASS:** 48 tests in 1.666s; exit 0. |
| `python -m unittest tests.test_subscriber_models tests.test_subscriber_tokens tests.test_subscriber_store tests.test_subscriber_publication tests.test_subscriber_audit tests.test_subscriber_core tests.test_subscriber_web tests.test_dashboard_subscriber_routes tests.test_subscriber_security_headers tests.test_subscriber_seo_accessibility tests.test_subscriber_failure_injection tests.test_subscriber_deployment_plan -v` | **PASS:** 138 tests in 1.759s; exit 0. |
| `python -m unittest discover -s tests -p "test_*.py" -q` | **PASS:** 1,112 tests in 33.416s; exit 0. The suite prints simulated legacy live-send outcomes from fakes; no external action was performed by this review. |
| `python -m unittest tests.test_subscriber_publication tests.test_subscriber_core -q` | **PASS:** 35 tests in 0.788s; exit 0. This disproves the three current 34-count claims. |
| `python -m unittest tests.test_subscriber_models tests.test_subscriber_tokens -v` | **PASS:** 13 tests in 0.003s; exit 0. |
| `python tests/subscriber_web_browser_smoke.py` | **EXECUTED fallback:** exit 0; TestClient 375/768/1280 light/dark matrix; explicitly reports console observation unavailable. **Not browser PASS.** |
| `python tests/subscriber_web_container_smoke.py` | **PASS local in-process fake:** exit 0; GCP mutation, external publication, Telegram, email, and payment counters are all exactly 0; reports `browser_tooling=fallback_in_process_testclient`. |
| `python -m compileall -q market_briefing tests` | **PASS:** exit 0. |
| `python -m json.tool output/subscriber-web/verification-summary.json` | **PASS syntax only:** exit 0; valid JSON. Semantic count remains wrong at 34. |
| Direct Node stdin DOM/Fetch harness against shipped `subscriber_auth.js` and exact Dashboard URL | **PASS local JS semantics:** exit 0; event trace shown under I-1. Not real-browser evidence. |
| Python no-excuse checker over the five residual Python source/test files | **FAIL:** exit 1; 57 current findings in five files, including new R-1. |

Python 3.14 emitted the known FastAPI/Starlette
`asyncio.iscoroutinefunction` deprecation warnings and the known Starlette
per-request-cookie warning. They did not fail the suites and are not residual
functional regressions.

## Local-versus-cloud handoff

| Boundary | Verdict |
| --- | --- |
| I-1 invite redirect/token-clearing contract | **PASS local Node/browser-response-semantics harness; real browser DEFERRED.** |
| I-3 instant-bounded activity/read fail-closed contract | **PASS local/in-memory/GCS-shaped/Core TestClient. Real GCS/cloud DEFERRED.** |
| I-5 evidence truthfulness | **FAIL** until all current authoritative artifacts use the demonstrated 35-test subset count. |
| Residual code-quality gate | **FAIL** due new R-1 oversized test module. |
| Overall local residual handoff | **NOT READY.** Functional I-1/I-3 are clear, but evidence coherence and the new checker regression remain open. |
| Real browser, image, approved/tagged PDF, complete production campaign, distributed limiter | **DEFERRED / NOT READY.** |
| Cloud integration, real subscriber/invite, external delivery, public rollout | **NOT ESTABLISHED; NOT AUTHORIZED.** |

Stop condition: reconcile the 35-test authoritative evidence, split or
otherwise resolve the newly oversized audit test module without weakening the
same-day-future regression, and rerun the targeted/focused/full/checker gates.
