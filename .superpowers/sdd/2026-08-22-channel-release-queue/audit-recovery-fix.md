# Channel Release Queue - Audit Recovery Fix

## Outcome

The final re-review durability defect is repaired locally. After a create-only
release write succeeds, an `OSError` from the accepted audit append now writes
one typed, redacted, create-only failure outcome through the already-successful
`ChannelReleaseStore` under this exact release-identity key:

```text
channel_release_audit_recovery/
  {date_kst}/{briefing_type}/{namespace}/{content_hash}/{release_id}.json
```

The recovery path does not call `DashboardChannelReleaseAuditStore.append_failed`,
does not retry the release, and performs no external action. After the recovery
write succeeds, the service raises the typed
`DashboardChannelReleaseAuditError("channel_release_audit_failed")` boundary.

The recovery object is `channel_release_audit_recovery.v1` and contains only
request ID, timestamp, release UUID, immutable publication identity, selected
channel names, transition, package checksum, `status="failed"`, and the fixed
`failure_code="accepted_audit_append_failed"`. It excludes actor subject,
actor email, confirmation token, provider error text, review note, asset bytes,
and raw package/source payloads.

## Changes

- `market_briefing/dashboard_channel_release_audit.py` adds the frozen typed
  failure outcome, deterministic exact-identity key builder, and independent
  release-store persistence boundary.
- `market_briefing/dashboard_channel_release_confirmation.py` routes accepted
  audit `OSError` recovery through `release_store`, then raises the existing
  typed audit-failed error.
- `market_briefing/dashboard_channel_release_storage.py` allowlists the exact
  recovery prefix while preserving generation-match-zero create-only writes.
- `tests/test_dashboard_channel_release_audit.py` adds the GCS-shaped
  regression with an audit bucket where both `append` and `append_failed`
  raise `OSError`; the separate release bucket retains one release plus one
  recovery object, both at generation match zero.
- `tests/test_dashboard_channel_release_confirmation.py` proves one release,
  one recovery record, no audit-store failed event, no release retry, and no
  sensitive fields.
- The design, Phase 23 status, active plan, and final-fix report now name the
  recovery prefix and keep deployment/IAM access as a separate approval gate.

## TDD Evidence

RED command:

```text
python -m unittest tests.test_dashboard_channel_release_audit.DashboardChannelReleaseAuditTests.test_unavailable_gcs_audit_store_recovers_through_release_store -v
```

Observed before implementation: exit `1`. The real GCS-shaped audit adapter
failed both accepted and failed-outcome writes, and the service surfaced
`channel_release_audit_failure_record_failed`; no independent recovery object
existed.

GREEN coverage:

- The same regression passes with one accepted-audit attempt, one release
  object, and one typed recovery object in the independent release store.
- A direct `append_failed` probe against the same unavailable GCS-shaped audit
  adapter still raises `OSError`, proving recovery does not rely on that seam.
- The release store records exactly two create-only uploads: the release and
  its recovery outcome. No duplicate release or transition retry occurs.

## Fresh Verification

- Required focused suite:

  ```text
  python -m unittest tests.test_dashboard_channel_releases tests.test_dashboard_channel_release_confirmation tests.test_dashboard_channel_release_audit tests.test_dashboard_channel_release_routes tests.test_dashboard_publications tests.test_dashboard_publication_routes tests.test_dashboard_instagram_routes tests.test_dashboard_youtube_routes tests.test_dashboard_gcs_audit tests.test_dashboard_app -q
  ```

  Result: exit `0`; `102/102` passed in `2.349s`.

- Expanded release/dashboard suite: exit `0`; `132/132` passed in `4.219s`.

- Full discovery:

  ```text
  python -m unittest discover -s tests -p "test_*.py" -q
  ```

  Result: exit `0`; `1,238/1,238` passed in `32.853s`. Output contained only
  pre-existing dependency deprecation warnings and existing fake diagnostic
  output.

- Scoped syntax check:

  ```text
  python -m py_compile market_briefing\dashboard_channel_release_audit.py market_briefing\dashboard_channel_release_confirmation.py market_briefing\dashboard_channel_release_storage.py tests\test_dashboard_channel_release_audit.py tests\test_dashboard_channel_release_confirmation.py
  ```

  Result: exit `0`.

- Reproducible programming audit with the complete five-file changed-Python
  allowlist; no legacy baseline files were excluded from this allowlist:

  ```text
  python C:\Users\kimse\.codex\plugins\cache\sisyphuslabs\omo\4.19.4\skills\programming\scripts\python\check-no-excuse-rules.py market_briefing\dashboard_channel_release_audit.py market_briefing\dashboard_channel_release_confirmation.py market_briefing\dashboard_channel_release_storage.py tests\test_dashboard_channel_release_audit.py tests\test_dashboard_channel_release_confirmation.py
  ```

  Result: exit `0`; `no violations in 5 file(s)`.

- External-client/direct-POST scan used PowerShell-expanded exact file paths
  for `dashboard_channel_release*.py` and `dashboard_app*.py`: native `rg` exit
  `1`, zero matches, the expected no-match result.

- `output/channel-release-queue/channel-release-queue-verification.json` was
  regenerated by the full suite through the local FastAPI/fake-store scenario;
  it remains `PASS`, redacted, checksum-preserving, and records zero external
  channel calls and zero Scheduler mutations.

## Tooling Gaps and Boundaries

- The configured `basedpyright` LSP remains unavailable because it is not
  installed and installation was previously declined. Every edit triggered
  the same explicit LSP-unavailable notice; `py_compile`, the programming
  audit, focused suites, and full discovery provide the available local checks.
- `ruff` is not installed in the active Python environment; the exact attempt
  returned `No module named ruff`.
- No GCP, IAM, deployment, Scheduler, Telegram, external-channel, Git, or
  network publication action occurred.
- Any create-only IAM binding for `channel_releases/` or
  `channel_release_audit_recovery/` remains a separate explicit approval gate.
