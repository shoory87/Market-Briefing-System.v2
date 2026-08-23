# Task 4 Independent Review: Channel-Release Queue Verification

## Verdict

**REQUEST_CHANGES**

The Task 4 implementation and checked-in evidence satisfy the observable local
state-flow, immutable-asset, redaction, and no-external-action requirements.
One Important documentation defect prevents a clean PASS: the static-scan
report records an impossible exit code for the exact command it displays.

## Scope Reviewed

- `docs/superpowers/plans/2026-08-22-channel-release-queue.md`
- `docs/superpowers/specs/2026-08-22-channel-release-queue-design.md`
- `.superpowers/sdd/2026-08-22-channel-release-queue/task-4-report.md`
- `tests/dashboard_publications_preview_app.py`
- `tests/test_channel_release_queue_end_to_end.py`
- `tests/test_dashboard_app.py`
- `docs/PLANS.md`
- `docs/PHASE23_SUBSCRIBER_WEB_PUBLISHING.md`
- `output/channel-release-queue/channel-release-queue-verification.json`
- Static release/app surfaces under `market_briefing/dashboard_channel_release*.py`
  and `market_briefing/dashboard_app*.py`

## Findings

### [IMPORTANT] The static-scan exit code in the verification report is inaccurate

**File:** `.superpowers/sdd/2026-08-22-channel-release-queue/task-4-report.md:67`

The report shows this command:

```text
rg -n -i --glob "dashboard_channel_release*.py" --glob "dashboard_app*.py" "instagram.*(api|client)|youtube.*(api|client)|telegram.*(api|client)|requests\.post|httpx\.post" market_briefing
```

It then says the corrected command exited `0` after finding no matches. The
displayed command exits `1` when `rg` finds no matches; the independent rerun
returned `1`, while still proving the desired empty result. This makes the
verification transcript non-reproducible as written and conflicts with Task
4's requirement to document exact verification results.

**Fix:** Either report `exit code 1 (expected: no matches)` for the displayed
command, or display the actual PowerShell wrapper that converts only `rg` exit
code `1` into a successful verification exit while preserving exit code `2`
and other errors as failures.

## Verified Requirements

- **Observable legal flow:** A real FastAPI `TestClient` flow issued three
  distinct confirmations and observed repository-backed and UI-rendered
  `NEEDS_REVIEW -> APPROVED -> REVIEW_RESET` states. Confirmations returned
  three `2xx` responses, transitions returned three `303` responses, and
  detail renders returned three `2xx` responses.
- **Immutable assets:** The harness's declared checksum tuples remained equal.
  An independent byte-level read through `DashboardPublicationRepository`
  also confirmed the seeded HTML/PDF bytes had identical SHA-256 digests
  before and after the full flow.
- **Create-only results:** The regenerated scenario produced exactly three
  release records and three audit events, matching the checked-in artifact.
- **Evidence redaction:** The artifact is schema-allowlisted to statuses,
  counts, and booleans. A case-insensitive scan found no token, note, raw,
  payload, assertion, actor, email, secret, password, credential,
  authorization, cookie, or IAP data. The checked-in artifact exactly matched
  a freshly generated temporary artifact.
- **Zero external/network effects:** The local flow uses fake release and audit
  stores and a fake IAP verifier. The network guard observed zero
  `socket.create_connection` attempts. The required external-client/POST scan
  found no matches in the release/app surface.
- **Zero Scheduler effects:** No Scheduler surface was present in the reviewed
  release/app modules, no Scheduler collaborator was constructed by the
  harness, and the flow recorded zero Scheduler mutations.
- **No production external action:** Verification was in-process and local;
  no production external-channel client, deployment, IAM, GCP resource,
  Scheduler, Telegram, DNS, SSL, or public-subscriber action was invoked.
- **Documentation counts:** The focused suite currently passes `93/93`; full
  unittest discovery currently passes `1,229/1,229`. These counts agree with
  `docs/PLANS.md`, `docs/PHASE23_SUBSCRIBER_WEB_PUBLISHING.md`, and the Task 4
  report.

## Validation Evidence

- Required focused suite: `93 tests`, exit `0`.
- Full discovery: `1,229 tests`, exit `0`.
- Required static boundary scan: no matches, `rg` exit `1`.
- Scheduler implementation scan: no matches, `rg` exit `1`.
- Evidence secret-like-data scan: no matches, `rg` exit `1`.
- `python -m py_compile` on all three reviewed Python files: exit `0`.
- Programming no-excuse audit on the new harness/wrapper: no violations,
  exit `0`.
- LSP diagnostics were requested for all three reviewed Python files, but the
  configured `basedpyright` server is not installed and was previously
  declined. `ruff` is also not installed. These are validation-tool gaps, not
  additional Critical/Important code findings in the reviewed Task 4 slice.

## Severity Summary

- Critical: 0
- Important: 1

## Stop Condition

Correct the static-scan exit-code statement (or show the real wrapper that
normalizes the no-match case). No implementation or evidence-artifact change
is required for this finding.
