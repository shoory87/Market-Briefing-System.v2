# Task 2 Report: Actor-Bound Confirmation, Create-Only Transitions, and Audit

## Outcome

Implemented Task 2 only. Weekly/monthly publication releases can now move by
create-only records through `REQUEST_REVIEW -> APPROVE -> RESET`, producing
`NEEDS_REVIEW -> APPROVED -> REVIEW_RESET` without mutating an earlier release
or publication package. Each action consumes one 120-second token whose raw
value is never stored, binds the digest-backed intent to the IAP subject,
reloads the validated publication and expected current release immediately
before creation, and appends one audit event only after the release create
succeeds.

No route, template, factory, deployment, IAM, Scheduler, Telegram, or external
channel client was added or changed.

## TDD RED Evidence

### Foundational confirmation and audit modules

Command:

```text
python -m unittest tests.test_dashboard_channel_release_confirmation tests.test_dashboard_channel_release_audit tests.test_dashboard_channel_releases -v
```

Observed: exit code `1`; the two new suites failed to import with
`ModuleNotFoundError` for
`market_briefing.dashboard_channel_release_confirmation` and
`market_briefing.dashboard_channel_release_audit`. The 15 existing release
repository tests remained green. This was the intended module-absence RED.

### REQUEST_REVIEW

Command:

```text
python -m unittest tests.test_dashboard_channel_release_confirmation.ChannelReleaseTransitionServiceTests.test_request_review_creates_record_before_audit -v
```

Observed RED: exit code `1`; import failed because
`ChannelReleaseTransitionDependencies` and the transition service did not yet
exist.

Observed GREEN after the minimal request-review implementation: exit code `0`;
`1/1` test passed in `0.003s`.

### APPROVE

Command:

```text
python -m unittest tests.test_dashboard_channel_release_confirmation.ChannelReleaseTransitionServiceTests.test_approve_consumes_one_actor_bound_token_and_creates_one_record -v
```

Observed RED: exit code `1` with
`AttributeError: 'ChannelReleaseTransitionService' object has no attribute 'approve'`.

Observed GREEN after the minimal approval implementation: exit code `0`;
`1/1` test passed in `0.003s`.

### RESET

Command:

```text
python -m unittest tests.test_dashboard_channel_release_confirmation.ChannelReleaseTransitionServiceTests.test_reset_keeps_prior_approval_and_links_to_it -v
```

Observed RED: exit code `1` with
`AttributeError: 'ChannelReleaseTransitionService' object has no attribute 'reset'`.

Observed GREEN after the minimal reset implementation: exit code `0`; `1/1`
test passed in `0.003s`.

## Changed Files

- `market_briefing/dashboard_channel_release_confirmation.py`
  - Added digest-only actor-bound token issue/consume with a fixed 120-second
    maximum TTL.
  - Added typed `ChannelReleaseIntent`, dependencies, and transition service.
  - Added fresh publication/checksum/channel/current-release validation before
    every create-only write.
  - Added exhaustive transition enforcement, UUID object creation, typed
    persistence failures, and post-create-only audit ordering.
- `market_briefing/dashboard_channel_release_audit.py`
  - Added frozen, redacted `DashboardChannelReleaseAuditEvent`, audit store
    protocol, and typed audit failure.
- `market_briefing/dashboard_channel_releases.py`
  - Extended `ChannelReleaseStore` with `create_text()` while preserving the
    Task 1 immutable read path.
  - Added safe release object-key construction and a GCS adapter whose writes
    use `if_generation_match=0`.
- `market_briefing/dashboard_gcs_audit.py`
  - Extended the existing audit union with the terminal
    `channel-release-{transition}.json` key branch.
  - Kept publication-access, operation, and dry-run key branches unchanged.
  - Replaced the pre-existing bare invalid-bucket `ValueError` with a typed
    safe configuration error while touching this boundary.
- `tests/test_dashboard_channel_release_confirmation.py`
  - Added token uniqueness/actor/expiry/redaction tests; all three transitions;
    stale current state; fresh package reload; create failure; audit ordering;
    and no-retry audit failure coverage.
- `tests/test_dashboard_channel_release_audit.py`
  - Added redacted event/key coverage and GCS generation-match-zero coverage.

`tests/test_dashboard_channel_releases.py` was not modified; all Task 1 read
tests were retained and rerun unchanged.

## Final GREEN Verification

Required focused command:

```text
python -m unittest tests.test_dashboard_channel_release_confirmation tests.test_dashboard_channel_release_audit tests.test_dashboard_channel_releases tests.test_dashboard_gcs_audit -v
```

Observed: exit code `0`; `31/31` tests passed in `0.286s`.

Adjacent immutable publication regression:

```text
python -m unittest tests.test_dashboard_publications tests.test_dashboard_publication_routes -v
```

Observed: exit code `0`; `18/18` tests passed in `0.188s`. Output contained only
the two already-known Starlette/FastAPI Python 3.16-targeted asyncio deprecation
warnings.

Syntax verification:

```text
python -m py_compile market_briefing/dashboard_channel_release_confirmation.py market_briefing/dashboard_channel_release_audit.py market_briefing/dashboard_channel_releases.py market_briefing/dashboard_gcs_audit.py tests/test_dashboard_channel_release_confirmation.py tests/test_dashboard_channel_release_audit.py
```

Observed: exit code `0`.

Programming-guidance audit on all six changed Python files reported:

```text
no violations in 6 file(s)
```

The external-channel static scan for Instagram/YouTube/Telegram API clients and
`requests.post`/`httpx.post` returned no matches. The only upload method in the
new release module is the required create-only GCS object persistence adapter;
tests use in-memory fakes and made zero network or external-channel calls.

## Line Counts and Self-Review

- `market_briefing/dashboard_channel_release_confirmation.py`: `264` total /
  `230` pure lines.
- `market_briefing/dashboard_channel_release_audit.py`: `42` total / `31` pure
  lines.
- `market_briefing/dashboard_channel_releases.py`: `275` total / `224` pure
  lines.
- `market_briefing/dashboard_gcs_audit.py`: `113` total / `93` pure lines.
- `tests/test_dashboard_channel_release_confirmation.py`: `302` total / `248`
  pure lines.
- `tests/test_dashboard_channel_release_audit.py`: `117` total / `95` pure
  lines.

All changed files remain below the 250 pure-LOC ceiling. The transition service
uses one exhaustive `match` across the three allowed intents; there is no
variant fallthrough. Public data is frozen and typed, no `Any`, cast,
`type: ignore`, broad exception handler, raw dict API, token payload, asset
bytes, retry, destructive mutation, or external publication action was added.
The confirmation module owns confirmation/transition execution required by the
plan; the audit module owns release audit contracts; the release module owns
release record persistence and immutable reads.

## Known Gaps / Deferred Scope

- Basedpyright diagnostics could not run because the configured server is not
  installed and installation was previously declined.
- Ruff could not run because `python -m ruff` reported `No module named ruff`.
- No real GCS request was issued; generation-match-zero and audit object keys
  were verified through protocol-compatible fakes.
- The full repository suite was not run. The Task 2 required suites plus the
  directly adjacent publication and route regressions were run.
- Routes, templates, dependency injection, browser flow, deployment/IAM, and
  end-to-end evidence remain Task 3/4 scope and were intentionally untouched.

## Fix Round 1

### Findings Addressed

1. **Mutation history reads now fail closed.** A storage listing failure still
   becomes the redacted read snapshot issue `release_list_failed`, preserving
   Task 1 behavior. The transition service now detects that issue and returns
   the fixed typed `release_state_read_failed` error before UUID creation,
   release persistence, or audit persistence.
2. **Transition claims are atomic per legal edge.** The server derives one UUID
   v5 from `(publication identity, expected predecessor, transition)` and uses
   that UUID as the create-only release object key. The GCS adapter maps
   generation-precondition failure to a typed store conflict, and the service
   returns `stale_release_conflict`. Two confirmations that both observe the
   same predecessor therefore contend on one key; exactly one release and one
   audit event can win.
3. **State and lineage are encoded and checked.** `channel_release.v1` now has
   typed `predecessor_release_id`. Model validation enforces confirmation and
   supersession fields per state. Repository validation accepts only the
   single ordered chain: initial `NEEDS_REVIEW`, `APPROVED` following its exact
   review request, `REVIEW_RESET` following and superseding its exact approval,
   and a later review request following the exact reset. Broken records become
   fixed `invalid_release_record` issues and cannot displace the latest older
   valid chain.

The design spec now explicitly documents `predecessor_release_id`, the legal
edges, and deterministic UUID v5 compare-and-create ruling.

### Fix-Round TDD Evidence

Fail-closed read RED:

```text
python -m unittest tests.test_dashboard_channel_release_confirmation.ChannelReleaseTransitionServiceTests.test_release_list_failure_blocks_request_before_create -v
```

Observed RED: exit code `1`; the expected `DashboardChannelReleaseError` was
not raised, proving the service treated `release_list_failed` as empty state.
After the minimal guard, the same test passed `1/1` in `0.003s` and observed
only `load -> list`, with no release or audit write.

Lineage RED:

```text
python -m unittest tests.test_dashboard_channel_releases.DashboardChannelReleaseRepositoryTests.test_full_lineage_selects_review_reset tests.test_dashboard_channel_releases.DashboardChannelReleaseRepositoryTests.test_broken_reset_is_redacted_and_keeps_older_approved_chain -v
```

Observed RED: exit code `1`; both tests errored because `snapshot.current` was
`None`: the pre-fix model rejected the new predecessor field and had no legal
chain validation. After adding the typed field, state contracts, and exact-edge
validation, the same command passed `2/2` in `0.005s`. The green regression was
then expanded and renamed to `test_full_lineage_allows_review_after_reset`,
covering `NEEDS_REVIEW -> APPROVED -> REVIEW_RESET -> NEEDS_REVIEW`; a separate
unconfirmed-approval regression also preserves the older review request.

Transition-write integration RED:

```text
python -m unittest tests.test_dashboard_channel_release_confirmation.ChannelReleaseTransitionServiceTests.test_request_review_creates_record_before_audit -v
```

Observed RED: exit code `1` with Pydantic reporting required field
`predecessor_release_id` missing from the service-created record. Adding the
freshly validated predecessor to every created record made the test pass.

Atomic concurrency RED:

```text
python -m unittest tests.test_dashboard_channel_release_audit.DashboardChannelReleaseAuditTests.test_competing_approvals_create_one_release_and_one_audit -v
```

Observed RED: exit code `1`; both barrier-synchronized approvals returned
`APPROVED`, proving distinct random UUID keys allowed two accepted writes.
After deterministic UUID v5 keying and typed create conflict handling, the same
test passed `1/1` in `0.008s`, with outcomes exactly `APPROVED` and
`stale_release_conflict`, two total stored objects including the predecessor,
and one audit event.

### Fix-Round Final Verification

```text
python -m unittest tests.test_dashboard_channel_release_confirmation tests.test_dashboard_channel_release_audit tests.test_dashboard_channel_releases tests.test_dashboard_gcs_audit -v
```

Observed: exit code `0`; `36/36` tests passed in `0.394s`.

```text
python -m unittest tests.test_dashboard_publications tests.test_dashboard_publication_routes -v
```

Observed: exit code `0`; `18/18` adjacent immutable-publication tests passed in
`0.310s`, with only the two previously known Starlette/FastAPI Python
3.16-targeted asyncio deprecation warnings.

- `py_compile` passed for all eight changed Python modules/tests.
- Programming no-excuse audit: `no violations in 8 file(s)` including the
  pre-existing Task 1 release test module.
- External-channel client/POST scan returned no matches.
- No real GCS, external channel, route, template, factory, deployment, IAM,
  Scheduler, or Telegram operation was performed.

### Fix-Round Files and Line Counts

- `market_briefing/dashboard_channel_release_confirmation.py`: `273` total /
  `239` pure lines.
- `market_briefing/dashboard_channel_release_audit.py`: `42` total / `31` pure
  lines.
- `market_briefing/dashboard_channel_releases.py`: `268` total / `228` pure
  lines.
- `market_briefing/dashboard_channel_release_storage.py`: `108` total / `84`
  pure lines. The existing GCS adapter was extracted here so the release domain
  and lineage repository remain below the 250 pure-LOC ceiling; public imports
  remain compatible through `dashboard_channel_releases.py`.
- `market_briefing/dashboard_gcs_audit.py`: `113` total / `93` pure lines.
- `tests/test_dashboard_channel_release_confirmation.py`: `301` total / `250`
  pure lines.
- `tests/test_dashboard_channel_release_audit.py`: `232` total / `194` pure
  lines.
- `tests/test_dashboard_channel_releases.py`: `549` total / `476` pure lines.
  This is the existing Task 1 `SIZE_OK`-waived complete repository matrix; Fix
  Round 1 adds the required full-lineage and broken-edge regressions there.

Basedpyright and Ruff remain unavailable in this environment as documented
above. No Task 3/4 surface was touched.

## Fix Round 2

### Finding Addressed

Release reconstruction no longer assumes `(requested_at_kst, release_id)` is a
topological order. The repository now resolves only records whose legal
predecessor is the current accepted terminal. Timestamp and UUID are applied
after that dependency filter solely as a deterministic tie-break among records
eligible for the same edge. Records left without a resolvable legal edge remain
redacted as `invalid_release_record`, so a broken record or fork cannot poison
the valid older chain.

This preserves equal-timestamp server-created UUID-v5 history, including the
case where a child UUID sorts before its predecessor.

### RED / GREEN Evidence

Regression command:

```text
python -m unittest tests.test_dashboard_channel_release_audit.DashboardChannelReleaseAuditTests.test_equal_timestamp_service_chain_resolves_by_predecessor -v
```

Observed RED: exit code `1`. Four transitions created by the real transition
service at one KST timestamp all succeeded and wrote four audits, but repository
reload exposed the older reset UUID
`cfdc6173-0774-5d95-90b7-fb82897d307c` instead of the final review-request UUID
`43132f1e-5bb7-5b10-b6de-ee71f45cdf0b`. The fixture independently asserts that
the final child UUID sorts below its reset predecessor.

Observed GREEN after dependency-first reconstruction: exit code `0`; `1/1`
test passed in `0.006s`. Reload returned all four records, the final
`NEEDS_REVIEW` as current, no load issues, and all four accepted audit events.

### Final Verification

```text
python -m unittest tests.test_dashboard_channel_release_confirmation tests.test_dashboard_channel_release_audit tests.test_dashboard_channel_releases tests.test_dashboard_gcs_audit -v
```

Observed: exit code `0`; `37/37` focused tests passed in `0.259s`.

```text
python -m unittest tests.test_dashboard_publications tests.test_dashboard_publication_routes -v
```

Observed: exit code `0`; `18/18` adjacent immutable-publication tests passed in
`0.243s`, with only the two previously documented Starlette/FastAPI Python
3.16-targeted asyncio deprecation warnings.

- `py_compile` passed for all eight scoped Python modules/tests.
- Programming no-excuse audit: `no violations in 8 file(s)`.
- External-channel client/POST scan returned no matches.
- Current changed-file pure LOC: confirmation `239`, audit model `31`, release
  repository `238`, release storage `84`, GCS audit `93`, confirmation tests
  `250`, audit tests `242`; the existing Task 1 `SIZE_OK` release test matrix is
  `476` pure lines.
- No route, template, factory, external channel, real GCS, deployment, IAM,
  Scheduler, or Telegram action was added or performed.

## Fix Round 3

### Finding Addressed

Greedy minimum-child selection was removed. Release reconstruction now lives in
`dashboard_channel_release_lineage.py` and validates one legal history from its
root through exact predecessor edges. A single eligible edge is accepted
without timestamp ordering. If multiple parseable records claim the same edge,
the resolver binds that edge to the deterministic UUID-v5 claim derived from
identity, predecessor, and transition; it proceeds only when exactly one
candidate matches. Otherwise the history closes at the older valid terminal.
Unselected fork nodes and their descendants remain redacted without displacing
the independent valid chain.

This preserves the Fix Round 2 equal-timestamp behavior while preventing a
lower arbitrary UUID fork from becoming current.

### RED / GREEN Evidence

Regression command:

```text
python -m unittest tests.test_dashboard_channel_release_audit.DashboardChannelReleaseAuditTests.test_equal_timestamp_chain_survives_parseable_fork -v
```

The regression creates the real four-record UUID-v5 chain at one KST timestamp,
then adds the reviewer reproduction's parseable `APPROVED` fork with UUID
`00000000-0000-0000-0000-000000000001` and the genuine initial review request
as predecessor.

Observed RED: exit code `1`. Repository current became the arbitrary fork UUID
instead of the genuine terminal review UUID
`43132f1e-5bb7-5b10-b6de-ee71f45cdf0b`, reproducing the greedy branch poison.

Observed GREEN: exit code `0`; `1/1` test passed in `0.011s`. Reload preserved
all four genuine chain records, selected the final `NEEDS_REVIEW`, retained all
four accepted audits, and emitted exactly one `invalid_release_record` issue for
the fork.

### Final Verification

```text
python -m unittest tests.test_dashboard_channel_release_confirmation tests.test_dashboard_channel_release_audit tests.test_dashboard_channel_releases tests.test_dashboard_gcs_audit -v
```

Observed: exit code `0`; `37/37` focused tests passed in `0.285s`.

```text
python -m unittest tests.test_dashboard_publications tests.test_dashboard_publication_routes -v
```

Observed: exit code `0`; `18/18` adjacent immutable-publication tests passed in
`0.210s`, with only the two previously documented Starlette/FastAPI Python
3.16-targeted asyncio deprecation warnings.

- `py_compile` passed for all nine scoped Python modules/tests.
- Programming no-excuse audit: `no violations in 9 file(s)`.
- External-channel client/POST scan returned no matches.
- Current pure LOC: confirmation `239`, audit model `31`, release repository
  `197`, lineage resolver `88`, release storage `84`, GCS audit `93`,
  confirmation tests `250`, audit tests `250`; the existing Task 1 `SIZE_OK`
  release test matrix remains `476` pure lines.
- No route, template, factory, external channel, real GCS, deployment, IAM,
  Scheduler, or Telegram action was added or performed.

## Fix Round 4

### Finding Addressed

The release read-store boundary now preserves object identity. The typed frozen
`StoredChannelReleaseObject` carries both `object_key` and `payload`, and
`ChannelReleaseStore.list_objects()` returns those records instead of payload
text alone. `GcsChannelReleaseStore` retains each blob name while downloading
its payload.

Before lineage resolution, the repository now requires the stored object key
to equal the exact canonical key derived from the eligible publication identity
and parsed payload `release_id`. A parseable payload under another UUID
filename is therefore redacted as one `invalid_release_record`; it cannot
duplicate a deterministic claim or suppress the independent valid chain.

Deterministic UUID-v5 create keys, generation-match-zero writes, the
barrier-synchronized one-winner conflict behavior, dependency-first
equal-timestamp reconstruction, and legal lineage validation remain unchanged.

### RED / GREEN Evidence

Regression command:

```text
python -m unittest tests.test_dashboard_channel_release_storage.DashboardChannelReleaseStorageTests.test_miskeyed_duplicate_payload_does_not_hide_valid_gcs_history -v
```

The regression creates a genuine equal-timestamp
`NEEDS_REVIEW -> APPROVED -> REVIEW_RESET` chain through the transition service
and GCS adapter fake, then stores a copied deterministic root payload under
`ffffffff-ffff-ffff-ffff-ffffffffffff.json` with changed valid actor/note
fields.

Observed RED before preserving object keys: exit code `1`; repository reload
returned `current=None`, and the assertion failed with
`AttributeError: 'NoneType' object has no attribute 'release_id'`.

Observed GREEN after the keyed boundary validation: exit code `0`; `1/1` test
passed in `0.008s`. Reload retained all three genuine records, selected the
terminal `REVIEW_RESET`, and emitted exactly one redacted issue for the
mis-keyed object. The regression was moved from the already-full audit test
module into `test_dashboard_channel_release_storage.py` without changing its
scenario so every scoped module remains within the no-excuse size limit.

### Final Verification

```text
python -m unittest tests.test_dashboard_channel_release_confirmation tests.test_dashboard_channel_release_audit tests.test_dashboard_channel_release_storage tests.test_dashboard_channel_releases tests.test_dashboard_gcs_audit -v
```

Observed: exit code `0`; `38/38` focused Task 2 tests passed in `0.316s`.

```text
python -m unittest tests.test_dashboard_publications tests.test_dashboard_publication_routes -v
```

Observed: exit code `0`; `18/18` adjacent immutable-publication tests passed in
`0.211s`, with only the two previously documented Starlette/FastAPI Python
3.16-targeted asyncio deprecation warnings.

- The competing-approval regression passed `25/25` repeated runs.
- `py_compile` passed for all 11 scoped Python modules/tests.
- Programming no-excuse audit: `no violations in 11 file(s)`.
- Static scans found no obsolete `list_text` boundary, debug breakpoint,
  broad/empty exception handler, external-channel client/POST call, or console
  logging in the scoped files.
- Basedpyright diagnostics remain unavailable because the configured server is
  not installed and installation was previously declined.
- No route, template, factory, external channel, real GCS, deployment, IAM,
  Scheduler, Telegram, or Git action was added or performed.
