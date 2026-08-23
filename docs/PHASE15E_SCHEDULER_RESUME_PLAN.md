# PHASE15E_SCHEDULER_RESUME_PLAN.md

## Summary

Phase 15E fixes the Scheduler resume policy after durable storage and limited
Telegram live smoke have passed.

This phase does not open broad scheduled Telegram live delivery. It generates
reviewable status, resume, pause, and monitoring scripts so the operator can
restart Scheduler in a controlled dry-run window.

## Current Decision

```text
resume_policy: dry_run_all
broad_scheduled_telegram_live: closed
Cloud Scheduler: paused
Cloud Run Jobs: deployed
Cloud Run TELEGRAM_MODE: dry_run
Cloud Run COLLECTOR_MODE: live
Cloud Run LLM_MODE: live
durable_output_store: gcs
telegram_idempotency_store: gcs
```

The next safe operational step is Scheduler resume to existing dry-run Cloud
Run Jobs. Telegram API calls remain disabled in that path.

## Generated Artifacts

```text
outputs/phase15e_scheduler_resume_plan/2026-06-13/phase15e_scheduler_resume_plan.json
outputs/phase15e_scheduler_resume_plan/2026-06-13/phase15e_scheduler_resume_plan.md
outputs/phase15e_scheduler_resume_plan/2026-06-13/gcloud_07_scheduler_status.dry_run.ps1
outputs/phase15e_scheduler_resume_plan/2026-06-13/gcloud_08_resume_schedulers.dry_run.ps1
outputs/phase15e_scheduler_resume_plan/2026-06-13/gcloud_09_pause_schedulers.dry_run.ps1
outputs/phase15e_scheduler_resume_plan/2026-06-13/gcloud_10_first_window_monitoring.dry_run.ps1
```

The Phase 15E generator does not execute GCP commands. The status script was run
manually for verification because it is read-only and contains Cloud Run env
guards.

## Status Script Verification

```text
all 9 Cloud Scheduler jobs: PAUSED
all 9 Cloud Run env guards: passed
required Cloud Run guard:
  TELEGRAM_MODE=dry_run
  DURABLE_OUTPUT_STORE=gcs
  TELEGRAM_IDEMPOTENCY_STORE=gcs
```

## Resume Rules

Run order:

```text
1. gcloud_07_scheduler_status.dry_run.ps1
2. gcloud_08_resume_schedulers.dry_run.ps1
3. gcloud_10_first_window_monitoring.dry_run.ps1
```

Rollback:

```text
gcloud_09_pause_schedulers.dry_run.ps1
```

Do not deploy `TELEGRAM_MODE=live` to the 9 scheduled Cloud Run Jobs until the
operator explicitly approves a production live window.

## First Window Monitoring

Monitor:

```text
- Cloud Scheduler state and lastAttemptTime
- Cloud Run Job logs
- scheduled_job_run_manifest.json in GCS
- durable_output_manifest.json in GCS
- telegram_send_manifest.json in GCS
```

Expected dry-run behavior:

```text
telegram_mode: dry_run
api_call_performed: false
durable_output_manifest.status: completed
scheduled_job_run_manifest.status: completed, skipped_not_due, repair_required, blocked, or failed
```

`repair_required`, `blocked`, or `failed` should keep Scheduler paused or trigger
immediate rollback until the cause is classified.

## Completion Criteria

```text
[x] Phase 15E CLI added.
[x] Resume plan generated.
[x] Status script verifies current Scheduler and Cloud Run guard state.
[ ] Operator approves Scheduler resume.
[ ] First scheduled dry-run window is monitored.
[ ] Broad scheduled Telegram live decision is made separately.
```
