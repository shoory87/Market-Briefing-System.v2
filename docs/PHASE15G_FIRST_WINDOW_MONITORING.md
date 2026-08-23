# PHASE15G_FIRST_WINDOW_MONITORING.md

## Summary

Phase 15G prepares read-only monitoring for the first scheduled dry-run window
after Scheduler resume.

It does not deploy code, send Telegram messages, or change Scheduler state.

Current target date:

```text
2026-06-14
```

Due jobs:

```text
2026-06-14 07:40 KST: weekend_news_briefing
2026-06-14 20:00 KST: weekly_strategy_report
```

Expected delivery mode:

```text
TELEGRAM_MODE=dry_run
api_call_performed=false
```

## Artifacts

```text
outputs/phase15g_first_window_monitoring/2026-06-14/phase15g_first_window_monitoring_plan.json
outputs/phase15g_first_window_monitoring/2026-06-14/phase15g_first_window_monitoring_plan.md
outputs/phase15g_first_window_monitoring/2026-06-14/gcloud_11_first_window_targeted_monitoring.dry_run.ps1
outputs/phase15g_first_window_monitoring/2026-06-14/gcloud_12_first_window_gcs_manifest_fetch.dry_run.ps1
```

Generation command:

```powershell
python -m market_briefing phase15g-first-window-monitoring-plan --date-kst 2026-06-14 --output-dir outputs\phase15g_first_window_monitoring --env-file .env --durable-output-bucket marketsignalnote-v2-briefing-artifacts
```

The bucket override is non-secret runtime metadata. If `.env` has a populated
`GCS_BUCKET` or `DURABLE_OUTPUT_GCS_BUCKET`, the override is not required.

## Pre-window Check

The targeted monitoring script was executed before the first window.

Result:

```text
9 Scheduler jobs: ENABLED
weekend_news_briefing Scheduler: ENABLED
weekly_strategy_report Scheduler: ENABLED
2026-06-14 GCS artifacts: not yet present, expected before the window
Telegram live send: not executed
```

## Post-window Monitoring

After each window, run:

```powershell
powershell -ExecutionPolicy Bypass -File "outputs\phase15g_first_window_monitoring\2026-06-14\gcloud_11_first_window_targeted_monitoring.dry_run.ps1"
powershell -ExecutionPolicy Bypass -File "outputs\phase15g_first_window_monitoring\2026-06-14\gcloud_12_first_window_gcs_manifest_fetch.dry_run.ps1"
python -m market_briefing phase15h-first-window-verification --phase15g-report outputs\phase15g_first_window_monitoring\2026-06-14\phase15g_first_window_monitoring_plan.json --manifest-dir outputs\phase15g_first_window_monitoring\2026-06-14\downloaded_manifests --output-dir outputs\phase15h_first_window_verification
```

After both due windows have passed, add `--strict-after-window` to the Phase 15H
verification command.

Acceptance checklist:

```text
[ ] Scheduler target remains ENABLED.
[ ] Cloud Run execution exists for the due job.
[ ] scheduled_job_run_manifest.json is present in GCS.
[ ] durable_output_manifest.json is present in GCS.
[ ] durable_output_manifest.status == completed.
[ ] Telegram mode remains dry_run.
[ ] api_call_performed == false.
[ ] No broad scheduled Telegram live has been opened.
```

## Current Status

```text
phase15g plan generation: PASS
due_job_count: 2
gcp_execution_by_cli: false
telegram_api_execution_by_cli: false
broad scheduled Telegram live: closed
first post-window verification: pending
Phase 15H verifier pre-window result: NEEDS_REVIEW, because manifests are not present yet
```
