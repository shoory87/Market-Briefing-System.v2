# PHASE15H_FIRST_WINDOW_VERIFICATION.md

## Summary

Phase 15H adds a post-window verifier for the first scheduled dry-run window.

The verifier consumes the manifests downloaded by Phase 15G and classifies each
due briefing as `PASS`, `NEEDS_REVIEW`, or `FAIL`.

It does not call GCP, does not send Telegram messages, and does not change
Scheduler state.

## Verification Contract

`PASS` requires all of the following:

```text
scheduled_job_run_manifest.json exists
durable_output_manifest.json exists
scheduled_job_run_manifest.status == completed
durable_output_manifest.status == completed
telegram_mode == dry_run
send_telegram.api_call_performed == false
```

`NEEDS_REVIEW` is used when the scheduled window has not produced artifacts yet
or the job produced a non-terminal/repair/skipped state that needs operator
review.

`FAIL` is used when the scheduled job failed, durable output failed, Telegram
mode is not `dry_run`, or any Telegram API call was performed during the dry-run
window.

Provider-limit exception:

```text
If scheduled_job_run_manifest.status == failed only because live LLM providers
returned quota_exhausted, rate_limited, prompt_too_large, network_error, or
the local LLM_RUN_CALL_BUDGET guard stopped further calls with
llm_budget_exceeded, the job is classified as NEEDS_REVIEW with
provider_limit_blocked.

This is not PASS and does not open broad Telegram live. It only separates
external provider limits or transport failures from infrastructure or Telegram
safety failures.
```

## Command

```powershell
python -m market_briefing phase15h-first-window-verification --phase15g-report outputs\phase15g_first_window_monitoring\2026-06-14\phase15g_first_window_monitoring_plan.json --manifest-dir outputs\phase15g_first_window_monitoring\2026-06-14\downloaded_manifests --output-dir outputs\phase15h_first_window_verification
```

## Current Pre-window Result

Current time when first generated:

```text
2026-06-13 16:43 KST
```

The first scheduled windows are still in the future, so the current result is
expected to be `NEEDS_REVIEW`.

```text
overall_status: NEEDS_REVIEW
job_count: 2
PASS/NEEDS_REVIEW/FAIL: 0/2/0
telegram_api_call_performed_count: 0
missing_scheduled_manifest_count: 2
missing_durable_manifest_count: 2
```

Reports:

```text
outputs/phase15h_first_window_verification/2026-06-14/phase15h_first_window_verification_report.json
outputs/phase15h_first_window_verification/2026-06-14/phase15h_first_window_verification_report.md
```

## Next Use

After each scheduled dry-run window:

```powershell
powershell -ExecutionPolicy Bypass -File "outputs\phase15g_first_window_monitoring\2026-06-14\gcloud_11_first_window_targeted_monitoring.dry_run.ps1"
powershell -ExecutionPolicy Bypass -File "outputs\phase15g_first_window_monitoring\2026-06-14\gcloud_12_first_window_gcs_manifest_fetch.dry_run.ps1"
python -m market_briefing phase15h-first-window-verification --phase15g-report outputs\phase15g_first_window_monitoring\2026-06-14\phase15g_first_window_monitoring_plan.json --manifest-dir outputs\phase15g_first_window_monitoring\2026-06-14\downloaded_manifests --output-dir outputs\phase15h_first_window_verification
```

After all expected windows for the date have passed, run final strict
verification:

```powershell
python -m market_briefing phase15h-first-window-verification --phase15g-report outputs\phase15g_first_window_monitoring\2026-06-14\phase15g_first_window_monitoring_plan.json --manifest-dir outputs\phase15g_first_window_monitoring\2026-06-14\downloaded_manifests --output-dir outputs\phase15h_first_window_verification --strict-after-window
```

Do not open broad scheduled Telegram live until this verifier passes for the
scheduled dry-run windows.
