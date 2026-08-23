# Subscriber Web evidence-count and test-quality follow-up review

Date: 2026-08-02 KST  
Workspace: `NO_GIT`  
Review boundary: local read-only source, test, document, evidence, and ledger
inspection plus the prescribed local verification commands. The only workspace
write is this review report. No listener, deployment, image/registry, IAM, DNS,
Secret Manager, subscriber/invite delivery, external send, cloud, public
endpoint, or Git operation was performed.

## Verdict: READY for the demonstrated local follow-up scope

The evidence-count and directly attributable module-size residuals are
addressed. The canonical publication/Core command freshly passes **35 tests**;
the current authoritative evidence, current ledger, and current refreshes agree
at 35. The relocated same-day-future reader regression is discovered and is
present in the targeted and focused commands. Focused and full discovery pass
**138** and **1,112** tests. The new boundary module has no no-excuse finding,
and `tests/test_subscriber_audit.py` is back below the 250-pure-LOC ceiling.

This READY verdict is local only. It does not establish real-browser, image,
approved/tagged Subscriber PDF, production failure-matrix, distributed limiter,
cloud, real delivery, external-send, or public-rollout readiness.

## Acceptance evidence

### Canonical 35-test publication/Core count

- Exact command:
  `python -m unittest tests.test_subscriber_publication tests.test_subscriber_core -q`
- Fresh result: **PASS**, `Ran 35 tests in 0.743s`, exit 0.
- Current count sources inspected and found coherent at 35:
  `docs/PHASE23_SUBSCRIBER_WEB_PUBLISHING.md`,
  `output/subscriber-web/verification-summary.json`,
  `output/subscriber-web/requirement-audit.md`,
  `output/subscriber-web/browser-html-pdf-verification.md`,
  `.superpowers/sdd/subscriber-web-publishing/task-11-report.md`,
  `.superpowers/sdd/subscriber-web-publishing/final-fix-report.md`,
  `.superpowers/sdd/subscriber-web-publishing/residual-fix-report.md`,
  `.superpowers/sdd/subscriber-web-publishing/progress.md`, and
  `.superpowers/sdd/subscriber-web-publishing/evidence-count-fix-report.md`.
- `verification-summary.json` parses with `json.tool` and semantically reports
  `focused=138`, `full=1112`, and `publication_core=35`.
- The original Task 11 **31-test** row/raw log is retained under the Task 11
  report's explicit historical/superseded notice. The pre-residual **34-test**
  independent-review/package records and `residual-review.md` finding evidence
  are explicitly classified by `final-fix-report.md` and
  `evidence-count-fix-report.md` as historical/finding snapshots, not current
  PASS sources. `requirement-audit.md` likewise excludes older 31/34 records
  from current counts.

### Focused, full, and relocated-boundary discovery

| Command | Fresh result |
| --- | --- |
| `python -m unittest tests.test_subscriber_activity_boundaries tests.test_subscriber_audit tests.test_subscriber_core tests.test_subscriber_web -q` | **PASS:** 48 tests in 2.149s; exit 0. |
| `python -m unittest tests.test_subscriber_models tests.test_subscriber_tokens tests.test_subscriber_store tests.test_subscriber_publication tests.test_subscriber_audit tests.test_subscriber_activity_boundaries tests.test_subscriber_core tests.test_subscriber_web tests.test_dashboard_subscriber_routes tests.test_subscriber_security_headers tests.test_subscriber_seo_accessibility tests.test_subscriber_failure_injection tests.test_subscriber_deployment_plan -q` | **PASS:** 138 tests in 2.024s; exit 0. |
| `python -m unittest discover -s tests -p "test_*.py" -q` | **PASS:** 1,112 tests in 35.226s; exit 0. Printed live-send-style lines are legacy fake/simulated test output, not evidence of an external operation. |
| `python -m unittest discover -s tests -p "test_subscriber_activity_boundaries.py" -v` | **PASS:** discovered and ran `test_readers_exclude_same_day_future_events`; 1 test in 0.002s; exit 0. |

The relocated test constructs both `InMemorySubscriberAuditStore` and
GCS-shaped `GcsSubscriberAuditStore`, appends an event at `now` and another at
`now + 1 hour` on the same date, and asserts only the current event remains.
This preserves the same-day-future boundary rather than weakening it during the
move.

### No-excuse and module-size gate

Command:

`python C:\Users\kimse\.codex\plugins\cache\sisyphuslabs\omo\4.19.4\skills\programming\scripts\python\check-no-excuse-rules.py tests/test_subscriber_audit.py tests/test_subscriber_activity_boundaries.py`

Fresh result: expected baseline exit 1 with exactly three findings, all in
`tests/test_subscriber_audit.py`: one `type-ignore` at line 35 and two
`no-object` findings at lines 253 and 259. There is no `oversized-module`
finding. Running the checker on `tests/test_subscriber_activity_boundaries.py`
alone reports `no violations in 1 file(s)`, exit 0.

Independent pure-LOC measurement:

- `tests/test_subscriber_audit.py`: **234** pure LOC, below the 250 ceiling but
  in the 200-250 warning band.
- `tests/test_subscriber_activity_boundaries.py`: **40** pure LOC.

The three remaining audit-test findings are pre-existing baseline findings;
the relocated module introduces no new checker violation.

### I-1 and I-3 behavior

- Fresh command running
  `test_dashboard_generated_invite_url_executes_shipped_fragment_exchange` and
  `test_activity_reader_same_day_future_summary_fails_closed`: **PASS**, 2
  tests in 0.521s, exit 0.
- I-1 source inspection confirms `subscriber_auth.js` removes the fragment
  before exchange, captures the token into `FormData`, clears the retained
  token, performs same-origin Fetch without `redirect: 'manual'`, validates a
  successful followed same-origin clean `/app` destination, and calls
  `location.replace('/app')`.
- I-3 source inspection confirms aware-datetime validation, inclusive
  `now - 90 days <= occurred_at <= now` projection/pruning, subscriber-scoped
  bounded reader calls, and Core fail-closed rejection of reader errors,
  malformed summaries, stale instants, and future instants.
- `python tests/subscriber_web_browser_smoke.py`: exit 0; TestClient fallback
  covers 375/768/1280 and light/dark and explicitly states console/layout are
  not browser-observable. `playwright_available=False`; Node is present. This
  is fallback/local JavaScript semantics, not real-browser evidence.

### Smoke, compilation, and JSON

- `python tests/subscriber_web_container_smoke.py`: exit 0;
  `gcp_mutation_count=0`, `external_publication_count=0`,
  `telegram_api_call_count=0`, `email_api_call_count=0`, and
  `payment_api_call_count=0`; tooling is explicitly
  `fallback_in_process_testclient`.
- `python -m compileall -q market_briefing tests`: exit 0.
- `python -m json.tool output/subscriber-web/verification-summary.json`: exit
  0. Semantic read confirms all of `full_failure_matrix`, `browser`,
  `subscriber_pdf_artifact`, `container_image`, and
  `cloud_public_availability` remain `DEFERRED`.

Known non-failing diagnostics remain the Python 3.14 FastAPI/Starlette
`asyncio.iscoroutinefunction` deprecation warning and Starlette's per-request
cookie deprecation warning.

## Residual findings

### R-1 - non-blocking focused-command module-count wording

The explicit focused command contains **13** `tests.test_*` module arguments,
including `tests.test_subscriber_activity_boundaries`, and freshly runs 138
tests. `final-fix-report.md` calls it a “14-module” command, and
`evidence-count-fix-report.md` repeats that wording when describing the report
refresh. This does not affect discovery, the 138-test count, or the relocated
coverage, but the narrative module-count label should be corrected in a future
documentation-only cleanup.

### R-2 - inherited warning-band/baseline debt

`tests/test_subscriber_audit.py` is compliant with the size ceiling at 234 pure
LOC but remains in the warning band and still carries the three documented
pre-existing no-excuse findings. These are not introduced by the evidence-count
repair.

Neither residual disproves the requested test-count, discovery, boundary, or
no-new-module-size acceptance criteria.

## Local-versus-cloud verdict

| Boundary | Verdict |
| --- | --- |
| Publication/Core evidence count | **READY:** canonical 35-test command and current authoritative evidence agree. |
| Same-day-future relocation/test quality | **READY:** discovered, targeted/focused/full suites pass, and no new no-excuse or oversized-module finding exists. |
| I-1 invite redirect/token clearing | **PASS local Node/browser-semantics contract; real browser DEFERRED.** |
| I-3 instant-bounded activity reader | **PASS local/in-memory/GCS-shaped/Core contract; real GCS/cloud DEFERRED.** |
| Task 1 evidence | **Transparent retrospective reconstruction; not contemporaneous or independent.** |
| Production failure matrix, distributed limiter, real browser, image, approved/tagged PDF | **DEFERRED / NOT READY.** |
| Cloud integration, real subscriber/invite delivery, external sends, public rollout | **NOT ESTABLISHED; NOT AUTHORIZED.** |

Stop condition is satisfied for this local follow-up review: the authoritative
35 count is coherent, 138/1,112 suites pass, the boundary test is discovered
without weakened behavior, and the attributable oversized-module regression is
absent. All non-local gates remain deferred.
