# PHASE15I_PRE_LIVE_SECURITY_GATE.md

## Summary

Phase 15I adds a local pre-live security gate before any broad scheduled
Telegram live transition.

This phase does not call GCP, LLM providers, Telegram, or any external network
API. It only inspects local project files and the latest Phase 15H verification
report.

## Gate Checks

```text
1. .gitignore contains sensitive-file protection patterns.
2. .dockerignore contains sensitive-file protection patterns for Cloud Build.
3. .gcloudignore contains sensitive-file protection patterns for the actual
   Cloud Build source-upload boundary.
4. Repository source files do not contain obvious secret/token patterns.
5. Phase 15H has passed in --strict-after-window mode.
6. Phase 15H observed zero Telegram API calls during scheduled dry-run.
```

All three ignore boundaries require protection for `.env`, `.env.*`, generated
outputs, `*.key`, `*.secret`, service-account JSON files, OAuth credential JSON
files, and `필수 키.txt`.
The gate also rejects a later `!` rule that would re-include one of these
protected paths. `!.env.example` is the only explicit exception because that
file contains names and placeholders rather than live credential values.

The scanner intentionally excludes `.env`, `.env.*`, `outputs/`, caches, logs,
and local build artifacts. Secret values are not printed; findings are redacted.

## CLI

```powershell
python -m market_briefing phase15i-pre-live-security-gate --phase15h-report outputs\phase15h_first_window_verification\2026-06-14\phase15h_first_window_verification_report.json --output-dir outputs\phase15i_pre_live_security_gate
```

Report artifacts:

```text
outputs/phase15i_pre_live_security_gate/<date>/phase15i_pre_live_security_gate_report.json
outputs/phase15i_pre_live_security_gate/<date>/phase15i_pre_live_security_gate_report.md
```

## Current Result 2026-06-14

```text
overall_status: NEEDS_REVIEW
secret_finding_count: 0
broad_live_ready: false
gcp_execution: false
telegram_api_execution: false
```

Reason:

```text
Phase 15H is not PASS yet. The scheduled dry-run manifests for the first
window still need to be fetched and verified after the window.
```

## Live Transition Rule

Broad scheduled Telegram live remains closed until all are true:

```text
1. Phase 15H strict-after-window verification is PASS.
2. Phase 15I pre-live security gate is PASS.
3. The operator explicitly approves broad scheduled Telegram live.
4. Cloud Run Jobs are deliberately redeployed with TELEGRAM_MODE=live.
```

Limited single-job smoke tests remain separate from broad scheduled live.

The ignore-boundary implementation can be complete while the current pre-live
gate remains pending. A fresh `PASS` report must be generated from the latest
strict operational evidence after Phase 15BC; an older Phase 15I report is not
reused as production approval evidence.

## Current Security Boundary Update - 2026-07-31

The repository contains a local Dashboard OAuth credential JSON with
non-placeholder `clientId` and `clientSecret` fields. Secret values were not
printed or persisted during review. The Phase 15I ignore contract and all three
local ignore files now require `*oauth_credentials*.json`, including unsafe
negation detection.

```text
Phase 15I ignore regression: 10/10 PASS
current Phase 15I evidence: PASS
secret_finding_count: 0
external mutation: false
Telegram API execution: false
```
