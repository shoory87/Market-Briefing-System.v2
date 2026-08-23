# Residual fix independent review package

Review the current shared workspace after `residual-fix-report.md`. Do not
modify source/tests/evidence and do not perform deployment, listener, IAM,
DNS, Secret Manager, subscriber, invite delivery, Telegram/email/payment/
social, registry, or Git operations.

## Required findings

1. I-1: inspect `subscriber_auth.js` and its regression. Reproduce the exact
   Dashboard URL `/auth/invite#t=<opaque-token>` under browser-compatible Fetch
   semantics. Confirm no `redirect:'manual'`, same-origin redirect validation,
   clean `/app` navigation, fragment removal, and token clearing. Real browser
   availability must be reported honestly.
2. I-3: verify local/GCS-shaped activity projections and Core use timezone-aware
   instants with `now - 90 days <= occurred_at <= now`; confirm same-day future
   events are excluded or fail closed and reader errors/scope/limit remain
   fail-closed.
3. I-5: inspect Phase 23, Test Plan, verification JSON, requirement audit,
   Task 1 metadata, Task 11/residual reports, and progress ledger. Confirm only
   demonstrated local controls are PASS and production/browser/image/PDF/cloud
   gates remain DEFERRED. Task 1 must be transparently retrospective, not
   falsely independent.

## Fresh verification

Run and report exact results for the targeted Web/Audit/Core suite, full
`unittest discover`, browser fallback, container smoke counters, compileall,
JSON validation, and the direct shipped-JS harness if needed. Review the
no-excuse checker output as pre-existing baseline findings unless the residual
diff introduced a new violation.

Write `.superpowers/sdd/subscriber-web-publishing/residual-review.md` with
READY/NOT READY, per-finding evidence, new regressions, and local-vs-cloud
handoff verdict. Do not claim a real-browser PASS without Playwright.
