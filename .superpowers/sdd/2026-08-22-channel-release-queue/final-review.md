# Channel Release Queue — Final Integrated Review

## Verdict

**NEEDS_FIX / REQUEST CHANGES**

The integrated implementation is not ready for a final PASS. The normal
Dashboard flow is well bounded and all checked-in suites pass, but three
Important contract defects remain:

1. Instagram and YouTube are advertised as release-eligible without proving
   every manifested channel asset still exists and matches its checksum.
2. The read repository accepts a sole lineage edge whose release ID is not the
   required deterministic UUID-v5 claim.
3. An audit-store failure after a successful release write leaves the accepted
   release with no recorded failed audit outcome.

### Severity summary

- CRITICAL: 0
- IMPORTANT / HIGH: 3

## Scope reviewed

- Governing design, implementation plan, persistent ledger, and all Task 1-4
  reports/reviews/re-reviews under the SDD directory.
- 32 current implementation, related repository, test/harness, template/CSS,
  documentation, and evidence files.
- The workspace is not a Git repository (`git status` returns the expected
  fatal not-a-repository result), so review scope was reconstructed from the
  plan, ledger, task artifacts, current files, and fresh execution.

## Findings

### [IMPORTANT] Selected Instagram/YouTube channels do not prove their asset bytes exist and validate

**Files:**

- `market_briefing/dashboard_publications.py:367`
- `market_briefing/dashboard_publications.py:383`
- `market_briefing/dashboard_instagram.py:159`
- `market_briefing/dashboard_youtube.py:212`
- `tests/test_dashboard_channel_releases.py:289`

**Issue:**

The binding eligibility contract requires all chosen channel assets to exist
and validate through their current repositories
(`docs/superpowers/specs/2026-08-22-channel-release-queue-design.md:104`).
`_available_release_channels()` satisfies that contract for HTML/PDF by reading
and checksum-validating both objects, but its Instagram and YouTube branches
only call each repository's `load()` operation
(`dashboard_publications.py:383-404`). Those load operations validate package
and manifest metadata, not every referenced downloadable object. The actual
existence/checksum checks occur later in `DashboardInstagramRepository.read_asset()`
(`dashboard_instagram.py:159-190`) and
`DashboardYouTubeRepository.read_asset_from_bundle()`
(`dashboard_youtube.py:222-249`).

Fresh adversarial execution demonstrated both failures:

```text
delete Instagram carousel-01.png
available_release_channels = ('html_pdf', 'instagram')
release selecting ('instagram',) = accepted, issues = []

delete YouTube long_script.md
available_release_channels = ('youtube',)
release selecting ('youtube',) = accepted, issues = []
```

The current unavailable-channel tests cover an entirely absent Instagram or
YouTube package, not a validated manifest whose referenced asset is missing or
corrupt. A human can therefore approve a manual distribution package that
cannot actually be downloaded intact.

**Fix:** Add a repository-level, non-mutating complete-bundle validation path
for Instagram and YouTube and use it when deriving
`available_release_channels`. It must read every required allowlisted asset,
verify checksum/MIME/format contracts through the existing repository seam,
and fail the channel closed on any missing or corrupt object. Add separate
missing-object and checksum-corruption regressions for both channels plus a
complete-bundle positive case.

### [IMPORTANT] A sole non-deterministic release ID is accepted as valid history

**Files:**

- `market_briefing/dashboard_channel_release_lineage.py:43`
- `market_briefing/dashboard_channel_release_lineage.py:47`
- `market_briefing/dashboard_channel_release_lineage.py:51`
- `tests/test_dashboard_channel_releases.py:70`
- `tests/test_dashboard_channel_releases.py:169`

**Issue:**

The binding design requires every edge to use the server-derived UUID v5 from
publication identity, predecessor ID, and transition, and that exact UUID is
the create-only object claim
(`docs/superpowers/specs/2026-08-22-channel-release-queue-design.md:92`).
However, `_select_unambiguous_edge()` immediately accepts any single eligible
record at lines 47-48. It compares the record against
`deterministic_channel_release_id()` only when two or more candidates claim
the same edge at lines 51-60.

Fresh execution stored one otherwise valid initial `NEEDS_REVIEW` record with
ID `00000000-0000-0000-0000-000000000001`. The required deterministic ID was
`3ad4d91c-8f06-50c2-9f29-ce4c36d7621d`; the repository nevertheless selected
the arbitrary ID as current with no load issue. Existing repository tests
encode this behavior by constructing complete lineages with arbitrary ascending
UUIDs and expecting no issues.

This is a silent compatibility fallback around the primary integrity contract.
No deployed pre-deterministic release history is documented, so it is not an
unavoidable version boundary. A mis-generated or manually inserted canonical-
filename record can become authoritative history and seed later deterministic
edges from an invalid predecessor.

**Fix:** For every candidate edge, compute the expected deterministic UUID and
reject/redact the record unless `release.release_id` equals it, even when it is
the only candidate. Update fixtures to create records through the transition
service or the deterministic ID helper. If legacy compatibility is genuinely
required, document the exact external/version boundary, keep the mismatch
visible, and add separate strict-primary and compatibility-path tests; do not
silently accept arbitrary IDs.

### [IMPORTANT] Audit failure after a successful release write records no failed outcome

**Files:**

- `market_briefing/dashboard_channel_release_confirmation.py:257`
- `market_briefing/dashboard_channel_release_confirmation.py:267`
- `market_briefing/dashboard_channel_release_confirmation.py:279`
- `tests/test_dashboard_channel_release_confirmation.py:284`

**Issue:**

The release object is created before the audit append. If append raises
`OSError`, the service only raises `channel_release_audit_failed`
(`dashboard_channel_release_confirmation.py:279-284`). The release remains
durably present, while no accepted or failed audit event exists. The committed
test explicitly asserts one release object and an empty audit list
(`test_dashboard_channel_release_confirmation.py:295-297`).

That contradicts both the requirement that every accepted transition have a
create-only audit event and the explicit failure rule that an audit failure
after a release write records a safe failed audit outcome
(`docs/superpowers/specs/2026-08-22-channel-release-queue-design.md:131` and
`:159`). The audit model already permits `status="failed"`, but production code
never constructs that state.

**Fix:** Provide a durable, create-only failure-outcome path that is independent
of retrying the accepted transition or issuing any external action, and assert
that an audit append failure leaves exactly one release plus a redacted failed
outcome. If the architecture cannot durably record such an outcome when the
primary audit store is unavailable, the binding failure contract must be
explicitly revised before implementation can be approved; a raised exception
alone is not a recorded audit outcome.

## Verified requirements

- Immutable package identity/checksum, facts lock, terminal download state,
  safety state, and selected-channel subset are derived server-side; browser
  form input cannot forge those fields.
- Canonical release object keys are checked against payload identity and
  release ID, and mis-keyed duplicate payloads do not suppress a valid chain.
- Competing confirmations for the same edge contend on one generation-match-zero
  deterministic write; the repeated concurrency regression preserves one
  release and one accepted audit winner.
- Tokens are digest-only, actor-subject-bound, one-time, and capped at 120
  seconds. Transition, typed URL identity, package checksum, selected channels,
  and expected release ID are rechecked after token consumption.
- Release POSTs verify IAP using the server-side audience before typed URL
  parsing; cross-publication token submission fails closed.
- Release routes and UI are opt-in. The default read-only GCS Dashboard store
  does not currently satisfy the release-store protocol, so default deployed
  route inventory remains unchanged.
- UI copy remains manual-distribution-only, review notes/actors are Jinja
  escaped, generic failures do not expose token/provider details, and no
  publish/post/upload/schedule control was added.
- No external social/video client or direct external POST call appears in the
  release/app surfaces. The only upload primitive is the allowed create-only
  release/audit object persistence adapter; no GCP/IAM/Scheduler/Telegram or
  deployment action was executed by this review.
- Existing HTML/PDF, Instagram, and YouTube route suites pass, preserving the
  current preview/download response behavior.
- Documentation and checked-in evidence remain internally accurate for the
  successful local scenario: exact focused suite `93/93`, full discovery
  `1,229` tests, and static scan `0` matches with native `rg` exit `1`.

## Fresh validation

- Expanded release/dashboard scope: `98/98` passed.
- Required documented focused scope: `93/93` passed.
- Full unittest discovery: exit `0`; loader count `1,229` tests.
- `py_compile`: passed for all 24 reviewed Python implementation/test files.
- Programming no-excuse audit: no violations in 15 new/below-limit scoped files.
- AST-aware scoped scans: no debug `print`, empty exception handler, or
  hardcoded `api_key` assignment in release/app files.
- Required external-client/direct-POST scan: zero matches, native `rg` exit `1`.
- LSP diagnostics were invoked on every reviewed Python implementation/test
  file, but the configured `basedpyright` server is not installed and the
  prior installation decision is recorded as declined. This is an explicit
  tooling gap; the verdict is already blocked by the three findings above.

## Recommendation

**REQUEST CHANGES.** Repair all three Important findings and add the named
regressions. Then rerun the required focused suite, the expanded release scope,
full discovery, syntax/static checks, and regenerate the redacted evidence
artifact before requesting another final review.
