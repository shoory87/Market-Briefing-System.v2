# PHASE15F_SCHEDULER_DRY_RUN_RESUME.md

## Summary

Phase 15F resumes the 9 Cloud Scheduler jobs against the existing Cloud Run
Jobs while keeping Telegram delivery in `dry_run`.

This is not broad scheduled Telegram live. It opens scheduled execution only
for the dry-run Cloud Run configuration:

```text
COLLECTOR_MODE=live
LLM_MODE=live
TELEGRAM_MODE=dry_run
DURABLE_OUTPUT_STORE=gcs
TELEGRAM_IDEMPOTENCY_STORE=gcs
```

## Execution

Pre-resume guard:

```text
script: outputs/phase15e_scheduler_resume_plan/2026-06-13/gcloud_07_scheduler_status.dry_run.ps1
result: passed
all 9 Scheduler jobs: PAUSED
all 9 Cloud Run env guards: passed
```

Resume:

```text
script: outputs/phase15e_scheduler_resume_plan/2026-06-13/gcloud_08_resume_schedulers.dry_run.ps1
result: 9 Scheduler jobs resumed
executed_at_kst: 2026-06-13 16:13
```

Post-resume status:

```text
all 9 Scheduler jobs: ENABLED
Cloud Run Jobs: unchanged
Telegram API live scheduling: closed
```

Post-resume monitoring:

```text
script: outputs/phase15e_scheduler_resume_plan/2026-06-13/gcloud_10_first_window_monitoring.dry_run.ps1
result: completed
```

## Current Scheduler State

```text
scheduler-market-briefing-morning-briefing: ENABLED, 08:00 KST, business days
scheduler-market-briefing-morning-intraday-briefing: ENABLED, 10:40 KST, business days
scheduler-market-briefing-afternoon-briefing: ENABLED, 12:30 KST, business days
scheduler-market-briefing-afternoon-intraday-briefing: ENABLED, 14:20 KST, business days
scheduler-market-briefing-closing-briefing: ENABLED, 16:20 KST, business days
scheduler-market-briefing-after-hours-briefing: ENABLED, 20:30 KST, business days
scheduler-market-briefing-weekend-news-briefing: ENABLED, 07:40 KST
scheduler-market-briefing-weekly-strategy-report: ENABLED, 20:00 KST
scheduler-market-briefing-monthly-strategy-report: ENABLED, 20:00 KST
```

## Calendar Gate Check

```text
2026-06-13 due jobs: 0
2026-06-14 due jobs: weekend_news_briefing, weekly_strategy_report
```

Because the Cloud Run entrypoint uses `--due-only`, a Scheduler trigger on a
non-due date should write a skipped manifest and upload durable outputs instead
of running the full pipeline.

## Expected First Dry-run Window

```text
2026-06-14 07:40 KST: weekend_news_briefing
2026-06-14 20:00 KST: weekly_strategy_report
```

Expected behavior:

```text
telegram_mode: dry_run
api_call_performed: false
scheduled_job_run_manifest uploaded to GCS
durable_output_manifest uploaded to GCS
```

## Verification

```text
python -m unittest: 226 tests OK
python -m market_briefing validate-samples: OK
python -m market_briefing eval-report: 70/70
python -m market_briefing collector-secrets --env-file .env: 20/20 ready
gcloud scheduler jobs list: 9/9 ENABLED
```

## Rollback

Run:

```powershell
powershell -ExecutionPolicy Bypass -File "outputs\phase15e_scheduler_resume_plan\2026-06-13\gcloud_09_pause_schedulers.dry_run.ps1"
```

Rollback expectation:

```text
all 9 Scheduler jobs: PAUSED
```

## Completion Criteria

```text
[x] Pre-resume guard passed.
[x] 9 Scheduler jobs resumed.
[x] Post-resume monitoring script executed.
[x] No broad scheduled Telegram live opened.
[ ] First scheduled dry-run window monitored.
[ ] Broad scheduled Telegram live decision made separately.
```
