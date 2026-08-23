# Task 10 scoped re-review package

Review only the Task 10 IAM/package-data remediation. Do not broaden to later
tasks or perform any deployment, network, IAM, DNS, secret, or external-send
operation.

## Required checks

1. Read `task-10-brief.md`, `task-10-review.md`, and
   `task-10-fix-report.md` and inspect the current implementation.
2. Reproduce the original IAM concern against
   `market_briefing/subscriber_deployment_plan.py`: verify the default plan
   requires distinct explicit Web/Core runtime identities and that validation
   accepts exactly the documented allowlist only. Exercise extra grants for
   public Core, Core owner/admin, Core invocation, Web secret access, and
   Dashboard direct data access; all must fail closed.
3. Verify `build_subscriber_deployment_plan()` contains no credentials and all
   design-time mutation/publication/Telegram counters remain zero.
4. Verify package-data evidence covers every on-disk subscriber template and
   static asset via the declared `pyproject.toml` patterns; do not build or
   write artifacts.
5. Run the focused Task 10 tests, the read-only container smoke, and the
   publication foundation tests listed in the Task 10 report. Report exact
   commands and results.

## Review output

Write `task-10-re-review.md` with READY or NOT READY, concrete findings, and
the test evidence. A finding is Important if the IAM boundary can still be
over-broad, if package data can omit an on-disk asset, or if verification
requires a mutating/external operation.
