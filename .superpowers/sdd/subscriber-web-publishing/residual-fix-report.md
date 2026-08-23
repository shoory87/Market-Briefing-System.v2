# Subscriber Web residual-fix report

Date: 2026-08-02 KST  
Workspace: `NO_GIT`  
Scope: approved local I-1, I-3, and I-5 residuals only

## Outcome

- I-1: the shipped invite JavaScript no longer depends on a browser-readable
  manual 303 response. It follows the same-origin redirect normally, validates
  the final same-origin `/app` URL, then uses `location.replace('/app')`.
  Fragment removal occurs before exchange and the retained token is cleared.
- I-3: activity projection, local/GCS-shaped readers, and Core enforce the
  timezone-aware instant window `now - 90 days <= occurred_at <= now`.
  Same-day-future rows are excluded or rejected fail-closed.
- I-5: Phase 23, Test Plan, JSON evidence, requirement/security/browser notes,
  progress/task/final reports, counts, and Task 1 metadata now describe only
  demonstrated evidence. Task 1 is explicitly a fixer-authored retrospective
  reconstruction, not an independent contemporaneous review.

## TDD red evidence

All production changes followed failing-first regressions.

| Command | Required red observation |
| --- | --- |
| `python -m unittest tests.test_subscriber_web.SubscriberWebTests.test_dashboard_generated_invite_url_executes_shipped_fragment_exchange -v` | FAIL: fetch event contained `redirect='manual'` rather than normal browser following; the modeled opaque response produced no clean navigation. |
| `python -m unittest tests.test_subscriber_audit.SubscriberAuditTests.test_activity_view_and_store_readers_exclude_same_day_future_events -v` | FAIL: same-day future event was counted (`2 != 1`). |
| `python -m unittest tests.test_subscriber_core.SubscriberCoreTests.test_activity_reader_same_day_future_summary_fails_closed -v` | FAIL: Core returned `200` rather than fail-closed `503`. |

## TDD green evidence

The same three commands passed after the minimal implementation changes. The
combined targeted command
`python -m unittest tests.test_subscriber_activity_boundaries tests.test_subscriber_audit tests.test_subscriber_core tests.test_subscriber_web -q`
passed 48 tests.

## Changed files

Implementation and regressions:

- `market_briefing/subscriber_static/subscriber_auth.js`
- `market_briefing/subscriber_audit_storage.py`
- `market_briefing/subscriber_core_routes.py`
- `tests/test_subscriber_web.py`
- `tests/test_subscriber_audit.py`
- `tests/test_subscriber_activity_boundaries.py` (same-day-future reader
  regression relocated here to keep each touched test module below 250 pure
  LOC without changing discovery or focused-suite counts)
- `tests/test_subscriber_core.py`

Truthful evidence and ledger:

- `docs/PHASE23_SUBSCRIBER_WEB_PUBLISHING.md`
- `docs/TEST_PLAN.md`
- `output/subscriber-web/verification-summary.json`
- `output/subscriber-web/requirement-audit.md`
- `output/subscriber-web/security-review.md`
- `output/subscriber-web/browser-html-pdf-verification.md`
- `.superpowers/sdd/subscriber-web-publishing/progress.md`
- `.superpowers/sdd/subscriber-web-publishing/task-1-review.md`
- `.superpowers/sdd/subscriber-web-publishing/task-11-report.md`
- `.superpowers/sdd/subscriber-web-publishing/final-fix-report.md`
- `.superpowers/sdd/subscriber-web-publishing/residual-fix-report.md`
- `.debug-journal.md` (temporary debugging ledger; removed at cleanup)

## Verification

- Prescribed subscriber-focused suite: **PASS, 138 tests**.
- Full unittest discovery: **PASS, 1,112 tests**.
- Publication/Core canonical subset: **PASS, 35 tests** with
  `python -m unittest tests.test_subscriber_publication tests.test_subscriber_core -q`.
- Targeted activity/Core/Web slice: **PASS, 48 tests** with the relocated
  boundary module included explicitly.
- Compileall and verification-summary JSON validation: **PASS, exit 0**.
- The original Task 11 31-test and pre-residual 34-test subset results remain
  historical snapshots, not current count sources.

## Explicitly deferred gates

- complete production-shaped failure/state-preservation matrix;
- distributed multi-instance limiter and Cloud Armor;
- real browser, screenshots, console, layout/overflow, and performance;
- immutable image build/digest and same-image smoke;
- approved Subscriber HTML/PDF and tagged-PDF accessibility;
- Cloud Run/IAP/OIDC, Firestore/GCS/audit/HMAC, IAM, DNS/TLS/load balancer,
  Secret Manager, real subscriber/invite delivery, external sends, and public
  rollout.

No deployment, listener, IAM/DNS/Secret Manager mutation, real subscriber or
invite, Telegram/email/payment/social call, image action, Git commit, push, or
PR occurred.
