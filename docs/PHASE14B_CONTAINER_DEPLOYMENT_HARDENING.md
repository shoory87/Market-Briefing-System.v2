# PHASE14B_CONTAINER_DEPLOYMENT_HARDENING.md

## Summary

Phase 14B hardens the container and deployment command handoff for Cloud Run Jobs and Cloud Scheduler.

This phase still does not execute GCP commands, does not call LLM APIs, and does not send Telegram messages. It generates reviewable artifacts for:

```text
Dockerfile / .dockerignore
-> container image build command
-> Secret Manager resource mapping
-> Cloud Run Job deploy commands
-> Cloud Scheduler create commands
-> scheduled-briefing-job runtime entrypoint
```

## Scope

Included:

```text
[x] Dockerfile added for Python CLI runtime.
[x] .dockerignore excludes .env, outputs, logs, caches, and local key files.
[x] scheduled-briefing-job CLI added.
[x] phase14b-deployment-hardening CLI added.
[x] container_build_plan.dry_run.json generated.
[x] cloud_run_jobs.hardened.dry_run.json generated.
[x] cloud_scheduler_jobs.hardened.dry_run.json generated.
[x] gcloud_commands.dry_run.ps1 generated for review.
[x] Phase 14C staged gcloud scripts generated for setup, secrets, checks, build, deploy, and scheduler.
[x] Secret values are never written to generated artifacts.
[x] Generated deploy script checks that each required Secret Manager secret has an enabled version before deploy.
[x] Cloud Scheduler cron expressions are derived from `configs/automation_schedule.example.json` send times.
[x] Scheduled Telegram live delivery is blocked at Phase 14B; Phase 15 adds durable storage before live scheduling.
[x] `KIS_ACCESS_TOKEN`, `SEC_USER_AGENT`, and `TELEGRAM_MESSAGE_THREAD_ID` are not required Secret Manager version checks.
[x] Phase 14B reports NEEDS_REVIEW unless Cloud Run scheduled dry-runs use GCS durable output and GCS Telegram idempotency.
```

Excluded from the Phase 14B generator itself:

```text
[ ] gcloud command execution
[ ] Docker image build/push execution
[ ] Cloud Run Job deployment
[ ] Cloud Scheduler registration
[ ] broad scheduled Telegram live delivery
[ ] GCS/Firestore write path
```

Phase 14C executed the generated gcloud scripts manually. The current execution
status is recorded below.

## Command

```powershell
python -m market_briefing phase14b-deployment-hardening --date-kst 2026-06-13 --output-dir outputs\phase14b_deployment_hardening --env-file .env --llm-mode live --collector-mode live --telegram-mode dry_run
```

## Runtime Job Entrypoint

Cloud Run Jobs should use the container entrypoint:

```text
python -m market_briefing
```

Each Cloud Run Job receives args for one briefing type:

```text
scheduled-briefing-job
--briefing-type <briefing_type>
--schedule configs/automation_schedule.example.json
--output-dir /workspace/outputs
--due-only
```

Execution modes are injected as environment variables to avoid Cloud Run
`--args` comma parsing issues:

```text
COLLECTOR_MODE=live
LLM_MODE=live
TELEGRAM_MODE=dry_run
LLM_MAX_RETRIES=0
LLM_RUN_CALL_BUDGET=2
TELEGRAM_IDEMPOTENCY_STORE=gcs
DURABLE_OUTPUT_STORE=gcs
```

`LLM_RUN_CALL_BUDGET=2` is the scheduled dry-run default. It limits each
briefing pipeline run to two actual provider calls and records
`llm_budget_exceeded` before any additional provider API call is made.
`CLOUD_RUN_LLM_RUN_CALL_BUDGET` must be a non-negative integer.

Phase 14B should not report `PASS` if the generated Cloud Run job env would use
`TELEGRAM_IDEMPOTENCY_STORE=local`, omit `TELEGRAM_IDEMPOTENCY_GCS_BUCKET`, use a
non-GCS durable output store, or omit `DURABLE_OUTPUT_GCS_BUCKET`.

`scheduled-briefing-job` performs:

```text
calendar gate
-> collect-sources
-> promote briefing_input.json
-> run briefing pipeline
-> send-telegram preview/dry_run/live policy
-> scheduled_job_run_manifest.json
```

The default deployment mode remains `telegram_mode=dry_run`. Scheduled live delivery must stay closed until an explicit later phase opens it.

## Live Delivery Safety Gate

Phase 14B intentionally keeps broad scheduled Telegram live delivery closed.

```text
Local limited smoke:
- allowed only with --confirm-live-send
- duplicate-send protection uses the local run_dir manifest

Cloud Run scheduled live:
- APP_ENV=cloud forces durable idempotency
- REQUIRE_DURABLE_TELEGRAM_IDEMPOTENCY=true is injected into Cloud Run Jobs
- TELEGRAM_IDEMPOTENCY_STORE=local is not sufficient
- live send is blocked until a later phase implements GCS or Firestore idempotency
```

This prevents repeated Cloud Scheduler executions from sending the same briefing more than once when `/workspace/outputs` is ephemeral.

## Secret Classification

```text
Required for live LLM:
- GITHUB_MODELS_TOKEN
- GEMINI_API_KEY

Required for live collectors:
- DART_API_KEY
- NAVER_CLIENT_ID
- NAVER_CLIENT_SECRET
- KRX_API_KEY
- FRED_API_KEY
- BLS_API_KEY
- ALPHA_VANTAGE_API_KEY
- ECOS_API_KEY
- KIS_APP_KEY
- KIS_APP_SECRET
- DATA_GO_KR_SERVICE_KEY

Plain env, not Secret Manager:
- SEC_USER_AGENT

Optional, not a required Secret Manager version:
- KIS_ACCESS_TOKEN
- TELEGRAM_MESSAGE_THREAD_ID
```

For infrastructure smoke before `GEMINI_API_KEY` is stored, generate Phase 14B with `--llm-mode sample`. That deploys the same Cloud Run Job shape without requiring live LLM secrets.

## Generated Artifacts

```text
outputs/phase14b_deployment_hardening/YYYY-MM-DD/phase14b_deployment_hardening_report.json
outputs/phase14b_deployment_hardening/YYYY-MM-DD/phase14b_deployment_hardening_report.md
outputs/phase14b_deployment_hardening/YYYY-MM-DD/container_build_plan.dry_run.json
outputs/phase14b_deployment_hardening/YYYY-MM-DD/cloud_run_jobs.hardened.dry_run.json
outputs/phase14b_deployment_hardening/YYYY-MM-DD/cloud_scheduler_jobs.hardened.dry_run.json
outputs/phase14b_deployment_hardening/YYYY-MM-DD/gcloud_commands.dry_run.ps1
outputs/phase14b_deployment_hardening/YYYY-MM-DD/gcloud_01_setup.dry_run.ps1
outputs/phase14b_deployment_hardening/YYYY-MM-DD/gcloud_02_secrets_and_access.dry_run.ps1
outputs/phase14b_deployment_hardening/YYYY-MM-DD/gcloud_03_secret_version_checks.dry_run.ps1
outputs/phase14b_deployment_hardening/YYYY-MM-DD/gcloud_04_build_image.dry_run.ps1
outputs/phase14b_deployment_hardening/YYYY-MM-DD/gcloud_05_deploy_cloud_run_jobs.dry_run.ps1
outputs/phase14b_deployment_hardening/YYYY-MM-DD/gcloud_06_create_scheduler_jobs.dry_run.ps1
```

Run order for Phase 14C:

```text
1. gcloud_01_setup.dry_run.ps1
2. gcloud_02_secrets_and_access.dry_run.ps1
3. gcloud_03_secret_version_checks.dry_run.ps1
4. gcloud_04_build_image.dry_run.ps1
5. gcloud_05_deploy_cloud_run_jobs.dry_run.ps1
6. Manual Cloud Run Job smoke
7. gcloud_06_create_scheduler_jobs.dry_run.ps1 only after smoke passes
```

## Phase 14C Execution Status 2026-06-13

```text
[x] GCP project selected: marketsignalnote-v2
[x] ADC quota project aligned with marketsignalnote-v2
[x] Required Secret Manager enabled versions checked
[x] Artifact Registry image built and pushed
[x] Cloud Build runtime service-account IAM gap fixed
[x] 9 Cloud Run Jobs deployed with telegram_mode=dry_run
[x] Manual Cloud Run Job smoke completed
[x] Cloud Scheduler jobs created
[x] Manual Scheduler-to-Cloud-Run smoke completed
```

Manual smoke result:

```text
job: market-briefing-morning-intraday-briefing
execution: market-briefing-morning-intraday-briefing-sfjzj
status: completed
application_status: skipped_not_due
schedule_due: false
date_kst: 2026-06-13
```

Scheduler smoke result:

```text
scheduler: scheduler-market-briefing-morning-intraday-briefing
cloud_run_execution: market-briefing-morning-intraday-briefing-xz26b
run_by: market-briefing-scheduler@marketsignalnote-v2.iam.gserviceaccount.com
application_status: skipped_not_due
```

Scheduler jobs were created and smoke-tested. They are currently paused during
Phase 15 development to avoid live collector/LLM quota drift. Current Cloud Run
Jobs still use `TELEGRAM_MODE=dry_run`, so scheduled runs do not send Telegram
messages.

Cloud Build runtime permissions required for new projects:

```text
roles/artifactregistry.writer
roles/logging.logWriter
roles/storage.objectViewer
```

## Default GCP Naming

For the new project:

```text
GCP_PROJECT_ID=marketsignalnote-v2
GCP_REGION=asia-northeast3
CLOUD_SCHEDULER_REGION=asia-northeast3
ARTIFACT_REPOSITORY=market-briefing
CLOUD_RUN_IMAGE_NAME=market-briefing-system-v2
CLOUD_RUN_IMAGE_TAG=latest
```

The derived image is:

```text
asia-northeast3-docker.pkg.dev/marketsignalnote-v2/market-briefing/market-briefing-system-v2:latest
```

The derived service accounts are:

```text
market-briefing-run@marketsignalnote-v2.iam.gserviceaccount.com
market-briefing-scheduler@marketsignalnote-v2.iam.gserviceaccount.com
```

These derived values still require actual creation in GCP before deployment execution.

## Safety Invariants

```text
[x] Phase 14B does not execute generated commands.
[x] Generated commands reference Secret Manager names only.
[x] Generated commands check enabled Secret Manager versions before deploy.
[x] .env values for API keys or Telegram tokens are never serialized.
[x] Cloud Scheduler targets Cloud Run Jobs run API with OAuth.
[x] Every scheduled job keeps an application calendar gate through --due-only.
[x] Telegram live send still requires explicit --confirm-live-send and remains closed for broad scheduling.
[x] `repair_required`, `blocked`, and `partial_sent` scheduled jobs are not reported as completed.
```

## References

- [Cloud Run jobs](https://docs.cloud.google.com/run/docs/create-jobs)
- [Execute Cloud Run jobs on a schedule](https://docs.cloud.google.com/run/docs/execute/jobs-on-schedule)
- [Cloud Scheduler HTTP target authentication](https://docs.cloud.google.com/scheduler/docs/http-target-auth)
- [Build and push a Docker image with Cloud Build](https://docs.cloud.google.com/build/docs/build-push-docker-image)
- [Artifact Registry push and pull images](https://docs.cloud.google.com/artifact-registry/docs/docker/pushing-and-pulling)
- [Create service accounts](https://docs.cloud.google.com/iam/docs/service-accounts-create)
