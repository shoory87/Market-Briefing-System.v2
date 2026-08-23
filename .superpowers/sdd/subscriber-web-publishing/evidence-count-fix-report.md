# Subscriber Web evidence-count and test-size fix report

Date: 2026-08-02 KST  
Workspace: `NO_GIT`  
Scope: residual-review I-5 count coherence and directly attributable
no-excuse module-size regression only

## Outcome

- The canonical publication/Core command is
  `python -m unittest tests.test_subscriber_publication tests.test_subscriber_core -q`.
  It freshly passes **35 tests**, exit 0. Every current authoritative count
  source now agrees at 35.
- The same-day-future local/GCS-shaped reader regression was relocated to
  `tests/test_subscriber_activity_boundaries.py`. The original audit test
  module fell from 261 to **234 pure LOC**; the new focused module is **40 pure
  LOC**. Test behavior and discovery counts are unchanged. The audit module is
  still in the 200-250 warning band, so future audit-boundary additions should
  use focused modules rather than grow it again.
- Historical evidence remains intact: the original Task 11 31-test record and
  pre-residual 34-test independent-review/package records are historical
  snapshots. `residual-review.md` retains its 34-count references as the
  finding evidence that prompted this repair; none is a current PASS source.

## Changed files

| File | Change |
| --- | --- |
| `tests/test_subscriber_audit.py` | Removed only the newly added same-day-future reader method and its now-unused `timedelta` import; pure LOC is 234. |
| `tests/test_subscriber_activity_boundaries.py` | Added the relocated local/GCS-shaped same-day-future regression; pure LOC is 40. |
| `output/subscriber-web/verification-summary.json` | Changed `artifact_core_contract.test_count` from 34 to 35. |
| `docs/PHASE23_SUBSCRIBER_WEB_PUBLISHING.md` | Added the focused boundary module to the explicit 138-test command; retained the correct 35-test artifact/Core result. |
| `.superpowers/sdd/subscriber-web-publishing/task-11-report.md` | Current refresh now reports the canonical 35-test command; historical 31-test Task 11 row remains unchanged. |
| `.superpowers/sdd/subscriber-web-publishing/final-fix-report.md` | Current focused result reflects the 13-module/138-test command and publication/Core reflects 35; historical 31/34 boundary is explicit. |
| `.superpowers/sdd/subscriber-web-publishing/residual-fix-report.md` | Current targeted command includes the relocated module and records 48/138/35/1,112 plus historical-count boundaries. |
| `output/subscriber-web/requirement-audit.md` | Current evidence matrix now includes the 35-test publication/Core subset and labels older 31/34 records historical. |
| `.superpowers/sdd/subscriber-web-publishing/progress.md` | Current ledger records 48 targeted, 138 focused, 35 publication/Core, 1,112 full, and removal of the attributable size violation. |
| `.debug-journal.md` | Preserved and updated with root cause, relocation, exact QA, and baseline checker findings. |
| `.superpowers/sdd/subscriber-web-publishing/evidence-count-fix-report.md` | Added this final scoped evidence record. |

## Fresh verification

| Command | Result |
| --- | --- |
| `python -m unittest tests.test_subscriber_activity_boundaries tests.test_subscriber_audit tests.test_subscriber_core tests.test_subscriber_web -q` | **PASS:** 48 tests in 1.570s; exit 0. |
| `python -m unittest tests.test_subscriber_models tests.test_subscriber_tokens tests.test_subscriber_store tests.test_subscriber_publication tests.test_subscriber_audit tests.test_subscriber_activity_boundaries tests.test_subscriber_core tests.test_subscriber_web tests.test_dashboard_subscriber_routes tests.test_subscriber_security_headers tests.test_subscriber_seo_accessibility tests.test_subscriber_failure_injection tests.test_subscriber_deployment_plan -q` | **PASS:** 138 tests in 2.048s; exit 0. |
| `python -m unittest tests.test_subscriber_publication tests.test_subscriber_core -q` | **PASS:** 35 tests in 0.853s; exit 0. |
| `python -m unittest discover -s tests -p "test_*.py" -q` | **PASS:** 1,112 tests in 41.090s; exit 0. Printed outcomes are simulated fake-only legacy test output; no external action occurred. |
| `python -m compileall -q market_briefing tests` | **PASS:** exit 0. |
| `python -m json.tool output/subscriber-web/verification-summary.json` | **PASS:** exit 0. |
| `python C:\Users\kimse\.codex\plugins\cache\sisyphuslabs\omo\4.19.4\skills\programming\scripts\python\check-no-excuse-rules.py tests/test_subscriber_audit.py tests/test_subscriber_activity_boundaries.py` | **Expected baseline exit 1:** no oversized-module finding; three pre-existing findings remain in `test_subscriber_audit.py` (`type-ignore` once and `no-object` twice). The new focused module has no finding. |

Automatic basedpyright LSP diagnostics could not run because
`basedpyright-langserver` is not installed. No dependency was installed for
this scoped repair; compileall and the executable suites are the available
fresh diagnostic evidence.

## Remaining deferred gates

- complete production-shaped failure/state-preservation campaign;
- distributed multi-instance limiter and Cloud Armor enforcement;
- real browser screenshots, console, layout/overflow, and performance;
- immutable image build/digest and same-image smoke;
- approved Subscriber HTML/PDF render/checksum and tagged-PDF accessibility;
- Cloud Run/IAP/OIDC, real Firestore/GCS/audit/HMAC, IAM, DNS/TLS/load
  balancer, Secret Manager, controlled real subscriber/invite delivery,
  external sends, public availability, and rollout.

No deployment, listener, IAM/DNS/Secret Manager mutation, real subscriber or
invite, Telegram/email/payment/social action, image action, or Git operation
was performed.
