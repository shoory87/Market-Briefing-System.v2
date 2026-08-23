# PHASE14_SCHEDULER_CLOUD_RUN_DRY_RUN.md

## Summary

Phase 14 fixes the operating handoff between local CLI execution and a future GCP deployment.

This phase does not deploy to GCP and does not register Cloud Scheduler jobs. It creates dry-run artifacts that describe:

```text
automation schedule
-> local execution command chain
-> Cloud Run Job candidate specs
-> Cloud Scheduler candidate specs
-> deployment readiness checklist
```

## Scope

Included:

```text
[x] phase14-deployment-dry-run CLI
[x] automation_plan.json copied into the Phase 14 output set
[x] cloud_run_jobs.dry_run.json
[x] cloud_scheduler_jobs.dry_run.json
[x] phase14_deployment_dry_run_report.json
[x] phase14_deployment_dry_run_report.md
[x] GCP/Telegram/LLM execution is explicitly disabled in dry-run
```

Excluded:

```text
[ ] gcloud run jobs deploy
[ ] gcloud scheduler jobs create
[ ] Cloud Run execution
[ ] Cloud Scheduler registration
[ ] Telegram broad scheduled live delivery
[ ] GCS/Firestore write path
```

## Current Dry-run Command

```powershell
python -m market_briefing phase14-deployment-dry-run --date-kst 2026-06-13 --output-dir outputs\phase14_deployment_dry_run --env-file .env.example --llm-mode live --collector-mode live --telegram-mode dry_run
```

## Current Result

```text
overall_status: NEEDS_REVIEW
job_count: 9
due_job_count: 0
cloud_run_job_count: 9
scheduler_job_count: 9
network_execution: False
gcp_execution: False
telegram_api_execution: False
deployment_ready: False
missing_deployment_keys:
  - GCP_PROJECT_ID
  - CLOUD_RUN_IMAGE
  - CLOUD_RUN_SERVICE_ACCOUNT
  - CLOUD_SCHEDULER_SERVICE_ACCOUNT
```

`due_job_count=0` is expected for `2026-06-13` because it is a Saturday and the example KRX calendar does not mark weekend-news or strategy-report jobs due on that date.

## Artifacts

```text
outputs/phase14_deployment_dry_run/2026-06-13/phase14_deployment_dry_run_report.json
outputs/phase14_deployment_dry_run/2026-06-13/phase14_deployment_dry_run_report.md
outputs/phase14_deployment_dry_run/2026-06-13/automation/automation_plan.json
outputs/phase14_deployment_dry_run/2026-06-13/cloud_run_jobs.dry_run.json
outputs/phase14_deployment_dry_run/2026-06-13/cloud_scheduler_jobs.dry_run.json
```

## Scheduler Policy

All schedules use `Asia/Seoul`.

Business-day jobs use weekday cron:

```text
morning_briefing              0 8 * * 1-5
morning_intraday_briefing    40 10 * * 1-5
afternoon_briefing           30 12 * * 1-5
afternoon_intraday_briefing  20 14 * * 1-5
closing_briefing             20 16 * * 1-5
after_hours_briefing         30 20 * * 1-5
```

Calendar-dependent jobs use daily cron plus an application-level market-calendar gate:

```text
weekend_news_briefing        40 7 * * *
weekly_strategy_report       0 20 * * *
monthly_strategy_report      0 20 * * *
```

The market-calendar gate remains required because Korean holidays, next-business-day logic, weekly first-business-day logic, and monthly first-business-day logic cannot be safely represented by a simple static cron expression.

## Deployment Readiness

Before actual GCP deployment, the following values must be configured outside the repository:

```text
GCP_PROJECT_ID
CLOUD_RUN_IMAGE
CLOUD_RUN_SERVICE_ACCOUNT
CLOUD_SCHEDULER_SERVICE_ACCOUNT
```

For future scheduled live delivery, the following must also be configured through Secret Manager:

```text
TELEGRAM_BOT_TOKEN
TELEGRAM_CHAT_ID
```

Secret values must never be written to `cloud_run_jobs.dry_run.json`, `cloud_scheduler_jobs.dry_run.json`, report files, logs, or committed files. Phase 14 records only environment variable names.

## Safety Invariants

```text
[x] Phase 14 dry-run never calls GCP APIs.
[x] Phase 14 dry-run never calls Telegram APIs.
[x] Phase 14 dry-run never calls LLM APIs.
[x] Broad scheduled live delivery remains closed.
[x] Generated scheduler specs keep calendar_gate_required=true.
[x] Cloud Scheduler repeated delivery is handled by existing Telegram idempotency checks.
```

## GCP Handoff Notes

Cloud Run Job specs use placeholder `gcloud_preview` commands only. They are not executed by the CLI.

Phase 14B supersedes these placeholder commands with hardened container/deployment command artifacts:

```text
Dockerfile
.dockerignore
scheduled-briefing-job CLI
phase14b-deployment-hardening CLI
cloud_run_jobs.hardened.dry_run.json
cloud_scheduler_jobs.hardened.dry_run.json
gcloud_commands.dry_run.ps1
```

Cloud Scheduler specs target the Cloud Run Jobs run API:

```text
POST https://run.googleapis.com/v2/projects/{project}/locations/{region}/jobs/{job}:run
```

The Scheduler service account must have the least privileges required to invoke the selected Cloud Run Job. The Cloud Run runtime service account must have only the required Secret Manager, artifact storage, and future GCS/Firestore permissions.

## References

- [Cloud Run jobs](https://docs.cloud.google.com/run/docs/create-jobs)
- [Execute Cloud Run jobs](https://docs.cloud.google.com/run/docs/execute/jobs)
- [Execute Cloud Run jobs on a schedule](https://docs.cloud.google.com/run/docs/execute/jobs-on-schedule)
- [Cloud Scheduler cron and time zones](https://docs.cloud.google.com/scheduler/docs/configuring/cron-job-schedules)
- [Cloud Scheduler overview and idempotency note](https://docs.cloud.google.com/scheduler/docs/overview)
