# SDD ledger — plan: docs/superpowers/plans/2026-08-22-channel-release-queue.md

## Preflight

| Shared task/interface | Finding | Ruling |
| --- | --- | --- |
| Tasks 1 and 2: `dashboard_channel_releases.py` | Task 1 provides immutable read models; Task 2 adds transition writes. | Keep repository read-only in Task 1; Task 2 owns every create-only write. |
| Tasks 1 and 3: `DashboardPublication` | Task 1 adds optional release snapshot; Task 3 renders it. | Default `None` preserves existing publication routes until Task 3 wiring. |
| Tasks 2 and 3: confirmation and audit services | Task 2 supplies typed services; Task 3 consumes them through an opt-in route context. | Do not extend the operation confirmation enum or route catalogue. |
| Tasks 3 and 4: Dashboard app/templates | Task 3 delivers the visible flow; Task 4 supplies end-to-end evidence. | Task 4 may change only test harness/documentation/evidence, not production flow. |

Ruling: Git-based SDD workspace and commit-diff package are unavailable because this workspace is not a Git repository. Use native task reports, direct changed-file review, and fresh test evidence instead; do not initialize Git. Cost if wrong: review evidence has no commit range, but remains reproducible from named files and commands.

Task 1: fix round 1/5 (2 findings addressed, 1 open — html_pdf required only manifest metadata; fixed by round 2).
Task 1: fix round 2/5 (1 finding addressed, 0 open — exact HTML/PDF object validation preserves older valid release).
Task 1: complete (no Git commit range; review clean; reports: task-1-report.md, task-1-review.md, task-1-rereview.md, task-1-rereview2.md).

Task 2: Ruling: use one deterministic server-generated UUID v5 per `(identity, expected predecessor, transition)` as the create-only release object key. The first successful object creation is the atomic compare-and-create claim; a competing request receives a typed stale conflict. Cost if wrong: a duplicate manual request is rejected and must begin from the refreshed current state, which is safer than two approvals.
Task 2: Ruling: add typed `predecessor_release_id` to `channel_release.v1` so legal history edges are verifiable rather than inferred from timestamps. Cost if wrong: existing pre-implementation local fixtures must be migrated; no deployed release record exists.
Task 2: Ruling: read release records as `(object_key, payload)` pairs and validate that the key's final UUID equals the payload `release_id` under the exact identity prefix. Cost if wrong: old keyless fake stores require migration, but a mis-keyed object cannot suppress valid history.
Task 2: fix round 1/5 (3 findings addressed, later equal-timestamp ordering issue found).
Task 2: fix round 2/5 (equal-timestamp predecessor ordering addressed, later fork selection issue found).
Task 2: fix round 3/5 (fork selection addressed, later mis-keyed payload issue found).
Task 2: fix round 4/5 (exact object-key/payload validation added, 0 open Critical/Important findings).
Task 2: complete (no Git commit range; review clean; reports: task-2-report.md, task-2-review.md, task-2-rereview.md through task-2-rereview4.md).
Task 3: fix round 1/5 (2 findings addressed — URL identity/token intent binding and IAP-first POST parsing; 0 open Critical/Important findings).
Task 3: complete (no Git commit range; review clean; reports: task-3-report.md, task-3-review.md, task-3-rereview.md).
Task 4: fix round 1/5 (documentation corrected: zero-match static scan records native rg exit 1 as EXPECTED_NO_MATCH; review clean).
Task 4: complete (no Git commit range; review clean; reports: task-4-report.md, task-4-review.md, task-4-rereview.md).
Final integrated review: fix round 1/5 (3 Important findings addressed: complete
sidecar bundle validation, strict deterministic UUID-v5 lineage, and durable
failed audit outcome; fresh Task 4 evidence/docs regenerated).
