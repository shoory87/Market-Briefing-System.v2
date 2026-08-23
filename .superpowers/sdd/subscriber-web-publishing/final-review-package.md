# Whole-branch final review package (NO_GIT workspace)

This workspace is not a Git repository, so there is no commit-range diff.
Review the complete approved plan, spec, SDD ledger, implementation files,
task reports/reviews, and final evidence listed below as the whole-branch
review surface. Do not modify files or perform external/mutating operations.

## Governing inputs

- `docs/superpowers/specs/2026-08-01-subscriber-web-publishing-design.md`
- `docs/superpowers/plans/2026-08-01-subscriber-web-publishing.md`
- `.superpowers/sdd/subscriber-web-publishing/progress.md`
- `AGENTS.md`

## Task evidence

- `.superpowers/sdd/subscriber-web-publishing/task-{1..10}-brief.md`
- `.superpowers/sdd/subscriber-web-publishing/task-{1..10}-report.md`
- all task review/re-review files in that directory
- `.superpowers/sdd/subscriber-web-publishing/task-11-brief.md`
- `.superpowers/sdd/subscriber-web-publishing/task-11-report.md`
- `.superpowers/sdd/subscriber-web-publishing/task-11-review.md`

## Implementation surface

Review the subscriber model/token/store/Firestore/publication/audit/core/Web/
dashboard/deployment modules, templates/static assets, focused tests, and
package-data declarations under `market_briefing/`, `tests/`, and `pyproject.toml`.

## Final evidence

- `docs/PHASE23_SUBSCRIBER_WEB_PUBLISHING.md`
- all files under `output/subscriber-web/`

## Required verdict

1. Check that each Task 1–11 ledger completion is backed by a clean review and
   that all Important findings were fixed or explicitly deferred/parked.
2. Check cross-task contracts: typed release/version/checksum identity,
   fail-closed authorization, cookie-only Web/Core handoff, immutable
   publication/audit records, exact least-privilege IAM, package-data
   coverage, and zero external mutation/send counters.
3. Check that no document claims public availability or cloud readiness from
   local tests. Browser, image, approved Subscriber PDF/tagged-PDF, and cloud
   rollout must remain DEFERRED as documented.
4. Check no credentials/raw tokens are present in source or evidence and no
   prohibited automated trading/recommendation behavior was introduced.
5. Check final docs are internally consistent and the next explicit user gate
   is clear. Distinguish any true gap from an intentionally deferred gate.

Write `.superpowers/sdd/subscriber-web-publishing/final-review.md` with
`READY` or `NOT READY`, Important/Minor findings, exact paths checked, and a
clear local-vs-cloud handoff verdict. Do not create a commit or delete the SDD
workspace during review.
