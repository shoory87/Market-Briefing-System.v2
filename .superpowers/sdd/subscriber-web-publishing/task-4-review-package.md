# Task 4 review package — immutable approval and release coordinator

Base: `NO_GIT`; inspect current workspace directly.

## Artifacts

- Plan/brief: `docs/superpowers/plans/2026-08-01-subscriber-web-publishing.md`, `.superpowers/sdd/subscriber-web-publishing/task-4-brief.md`
- Report: `.superpowers/sdd/subscriber-web-publishing/task-4-report.md`
- Changed files: `market_briefing/subscriber_publication.py`, `market_briefing/subscriber_publication_storage.py`, `tests/test_subscriber_publication.py`
- Existing contracts to preserve: `market_briefing/publication_models.py`, `market_briefing/dashboard_publications.py`, `final_briefing.parts`, and `publication_package.v1` behavior.

## Evidence

- `python -m unittest tests.test_subscriber_publication -v` — 8 passed.
- `python -m unittest tests.test_dashboard_publications tests.test_dashboard_publication_routes tests.test_publication_builder -v` — 28 passed; two upstream deprecation warnings only.

## Reviewer instructions

Review current files against the approved design, Task 4 brief, and existing publication contracts. Do not edit files. Verify:

1. Approval uses the existing repository verification boundary, only permits weekly/monthly reports, requires `QA_PASS`, safe package, correct immutable identity/prefix, both generated/QA_PASS HTML/PDF assets with expected paths/MIME/checksums, and never mutates or copies package/artifact bytes.
2. Approval sidecar records exact content/manifest/package/HTML/PDF checksums and actor/time; duplicate equivalent approval is idempotent while mismatched immutable content is rejected.
3. Release transitions are exactly constrained, publish/withdraw/correction are explicit and fail closed, idempotency conflicts are rejected, and two current published versions for an issue cannot coexist. No automatic/external publication.
4. `resolve_current` uses KST date semantics and the most recent 12-month policy, excludes withdrawn/superseded/failed/stale releases, and does not rely on local timezone.
5. Storage is metadata-only, replacement/idempotency semantics are clear for later persistent atomic implementations, and current tests meaningfully cover all required failure/edge cases and preservation of existing models.
6. No secret/API/deployment/IAM changes or out-of-scope edits.

Report all findings as Important/Minor/None with file/line, impact, concrete fix, and release-blocking status. Write review to `.superpowers/sdd/subscriber-web-publishing/task-4-review.md`.
