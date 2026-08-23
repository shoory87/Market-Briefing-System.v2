# Channel Release Queue Design

## Goal

Add an administrator-only release queue to the existing Dashboard publication
library. It records a human review decision for an immutable, facts-locked
publication package and exposes its existing HTML/PDF, Instagram, and YouTube
assets for manual distribution. It does not call, authenticate to, upload to,
or schedule any external channel.

## Scope and non-goals

In scope:

- Weekly and monthly publication packages only.
- A per-package review state visible in the Dashboard library and publication
  detail page.
- An immutable approval record bound to one publication identity and content
  hash.
- A Dashboard confirmation flow and create-only audit event for a human
  approval or review reset.
- Existing verified asset preview and download routes reused without changing
  their bytes or object keys.

Out of scope:

- Instagram, YouTube, Telegram, email, blog, RSS, TTS, or any other external
  API call.
- Public links, subscriber authentication, custom domains, DNS, SSL, Cloud
  Armor, or Cloud Run/IAM deployment changes.
- Asset regeneration, mutation of publication manifests, mutable `latest`
  pointers, bulk approval, automatic scheduling, or automatic publishing.
- Investment advice, price targets, buy/sell instructions, or portfolio
  allocation instructions.

## Existing integration points

The queue extends the existing immutable package boundary rather than creating
a second content model.

- `market_briefing/publication_models.py` owns `publication_package.v1` and
  `publication_manifest.json` validation.
- `market_briefing/dashboard_publications.py` reads approved immutable
  publication assets and supplies library/detail records.
- `market_briefing/dashboard_publication_routes.py`,
  `dashboard_instagram_routes.py`, and `dashboard_youtube_routes.py` already
  serve allowlisted preview/download assets.
- `market_briefing/dashboard_publication_audit.py` provides the create-only
  Dashboard audit pattern.
- `market_briefing/dashboard_confirmation.py` provides the server-side
  confirmation pattern; it must be reused rather than accepting a browser
  boolean as approval proof.

## Release-record model

Create `channel_release.v1` as a small immutable JSON record stored beside the
existing package under a separate hash-addressed release prefix. The record is
not written into `publication_manifest.json` and never changes package state.

Required fields:

```text
release_id             UUID generated server-side
identity               date_kst, briefing_type, namespace, content_hash
package_checksum       exact checksum from the validated publication manifest
channels               non-empty subset of html_pdf, instagram, youtube
state                  NEEDS_REVIEW | APPROVED | REVIEW_RESET
requested_at_kst       server-generated timestamp
requested_by           authenticated Dashboard actor identifier
confirmed_at_kst       server-generated timestamp or null
confirmed_by           authenticated Dashboard actor identifier or null
review_note            optional text, length-limited and rendered escaped
predecessor_release_id exact prior release ID, or null only for initial review
supersedes_release_id  optional release ID for REVIEW_RESET
```

The only transition sequence is:

```text
no record -> NEEDS_REVIEW -> APPROVED -> REVIEW_RESET
```

`APPROVED` is terminal for its specific release record. A reset does not alter
or delete it; it creates a new `REVIEW_RESET` record referencing the approved
record. A subsequent approval creates a new release ID. This preserves a
complete, immutable history while allowing an editor to withdraw the current
manual-release decision.

Every non-initial record names its exact predecessor. `NEEDS_REVIEW` either has
no predecessor for the first queue entry or follows the current `REVIEW_RESET`;
`APPROVED` follows the exact `NEEDS_REVIEW`; and `REVIEW_RESET` follows and
supersedes the exact `APPROVED`. The server derives one deterministic UUID v5
from publication identity, predecessor ID, and transition. That UUID is the
create-only object key, so competing confirmations for the same edge contend
on one atomic storage claim and only one can be accepted.

## Eligibility and safety contract

The queue accepts only a package that all of the following prove:

1. `briefing_type` is `weekly_strategy_report` or `monthly_strategy_report`.
2. The existing publication repository validates identity, manifest checksum,
   facts lock, required quality status, analyst status, and asset allowlist.
3. The publication manifest has a downloadable terminal status and all chosen
   channel assets exist and validate through their current repositories.
4. No unresolved blocking safety state exists in the package.

The server derives the identity, checksum, and channel asset availability from
the repository. The browser supplies only an allowlisted channel selection and
an optional note. Invalid identity, hash, channel, or stale package state
returns a generic safe error and writes no release or audit record.

## Dashboard flow

1. The library adds a `Release` column: `Not queued`, `Needs review`,
   `Approved`, or `Review reset` for the latest valid release record.
2. The publication detail page shows only eligible channel checkboxes and an
   escaped optional review note. Existing asset downloads remain unchanged.
3. `Request review` creates one `NEEDS_REVIEW` record after one server-side
   confirmation token is consumed.
4. `Approve manual release` is visible only for the latest `NEEDS_REVIEW`
   record. It requires a separate confirmation token and creates one
   `APPROVED` record.
5. `Reset approval` requires a separate confirmation token and creates one
   `REVIEW_RESET` record pointing to the approved record.
6. On success, the Dashboard re-renders the immutable record details,
   selected channels, actor, time, and package checksum. It never displays a
   “published” state because no publication happened.

Duplicate confirmation consumption, a stale expected release ID, or an
already-terminal state must fail closed. Every accepted transition records a
create-only audit event containing only release ID, identity, selected channel
names, result, and checksum; it contains no asset bytes, tokens, raw source
JSON, or secret-like values.

## Storage and access boundary

Use the existing artifact bucket and a new immutable prefix:

```text
channel_releases/
  {date_kst}/{briefing_type}/{namespace}/{content_hash}/{release_id}.json

channel_release_audit_recovery/
  {date_kst}/{briefing_type}/{namespace}/{content_hash}/{release_id}.json
```

The Dashboard runtime gets no new broad object permissions. Its existing
create-only audit pattern is extended only if the deployed identity already has
the exact create-only prefix bindings needed for `channel_releases/` and
`channel_release_audit_recovery/`; otherwise the deployment/IAM change is a
separate explicit approval gate. Local work and Dashboard preview use the
repository abstraction and fake store.

## Failure behavior

- Missing or malformed release files are ignored as unavailable history; they
  never make a package eligible.
- A malformed newest record cannot hide an older valid approved record; the
  repository reports a redacted load issue and selects the newest valid record
  by server timestamp and release ID tie-breaker.
- Create-only write failure returns failure without presenting a new state.
- Audit failure after a release write records one typed, redacted, create-only
  failed outcome through the already-successful release store under the exact
  release-identity `channel_release_audit_recovery/` prefix. It does not reuse
  the unavailable audit store, retry the release, or issue an external action.
- The queue never changes Scheduler state, briefing runtime configuration,
  Telegram settings, or an existing package asset.

## Test and completion criteria

Targeted tests must prove:

- only weekly/monthly packages with validated immutable assets can enter the
  queue;
- package identity, checksum, facts lock, and selected channel assets cannot
  be forged from route input;
- each transition requires one distinct confirmation and duplicates fail;
- release records are create-only, approval is immutable, and reset preserves
  the prior approved record;
- route responses escape notes, reject traversal/unknown assets, and do not
  expose internal payloads;
- all existing HTML/PDF/Instagram/YouTube download tests still pass;
- no implementation imports an external social/video API client or creates a
  public publishing route.

The implementation is complete when the Dashboard can show and transition a
weekly/monthly package through the release queue in the fake-store/browser
test harness, audit the accepted decision, and preserve the explicit
`manual_distribution_only` boundary in UI copy and code contracts.
