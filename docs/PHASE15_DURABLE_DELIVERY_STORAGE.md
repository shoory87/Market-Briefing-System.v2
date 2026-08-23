# PHASE15_DURABLE_DELIVERY_STORAGE.md

## Summary

Phase 15 adds durable output and Telegram idempotency storage before scheduled
Telegram live delivery is opened.

Phase 14C already deployed Cloud Run Jobs and Cloud Scheduler with
`TELEGRAM_MODE=dry_run`. Phase 15 keeps broad live Telegram sending closed until
the duplicate-send guard works outside ephemeral Cloud Run storage.

## Phase 15A Status

```text
[x] Scheduler paused during Phase 15 development to avoid live LLM quota drift.
[x] Durable idempotency store interface added.
[x] File-backed store added for deterministic tests and local simulation.
[x] GCS-backed idempotency store added using Google Cloud Storage JSON API.
[x] Telegram sender claims idempotency before live API call.
[x] Telegram sender updates idempotency record after live attempt.
[x] Cloud/live with TELEGRAM_IDEMPOTENCY_STORE=local remains blocked.
[x] GCS bucket created and IAM granted to Cloud Run runtime service account.
[x] Cloud Run Job redeployed with TELEGRAM_IDEMPOTENCY_STORE=gcs.
[x] Cloud Run dry-run smoke completed after redeploy.
[x] Durable output artifact store added.
[x] Scheduled Cloud Run outputs are uploaded to GCS.
[x] Durable output manifest verified from Cloud Run not-due smoke.
[x] Durable output GCS paths are execution-scoped to avoid overwrite on rerun.
[x] Limited scheduled Telegram live smoke executed.
[x] GCS idempotency duplicate blocking verified from Cloud Run.
[x] Phase 15E Scheduler resume plan generated.
[x] Scheduler status/env guard script verified.
[x] Phase 15F Scheduler dry-run resume executed.
[x] Post-resume Scheduler status verified as ENABLED.
[x] Phase 15G first-window monitoring plan generated.
[x] Phase 15G pre-window monitoring check completed.
[x] Phase 15H first-window verifier added.
[x] Phase 15H pre-window verification report generated.
[x] Phase 15I pre-live security gate added.
[x] Phase 15I current run completed with secret findings 0.
```

## Required Runtime Settings

For local preview/dry_run:

```text
TELEGRAM_IDEMPOTENCY_STORE=local
REQUIRE_DURABLE_TELEGRAM_IDEMPOTENCY=false
```

For Cloud Run scheduled live:

```text
APP_ENV=cloud
REQUIRE_DURABLE_TELEGRAM_IDEMPOTENCY=true
TELEGRAM_IDEMPOTENCY_STORE=gcs
TELEGRAM_IDEMPOTENCY_GCS_BUCKET=<bucket name>
TELEGRAM_IDEMPOTENCY_GCS_PREFIX=telegram_idempotency
DURABLE_OUTPUT_STORE=gcs
DURABLE_OUTPUT_GCS_BUCKET=<bucket name>
DURABLE_OUTPUT_GCS_PREFIX=scheduled_outputs
```

`GCS_BUCKET` may be used as a fallback for `TELEGRAM_IDEMPOTENCY_GCS_BUCKET`
and `DURABLE_OUTPUT_GCS_BUCKET`.

## GCS IAM

The Cloud Run runtime service account needs object access to the selected
idempotency bucket.

```text
market-briefing-run@marketsignalnote-v2.iam.gserviceaccount.com
roles/storage.objectAdmin on the idempotency bucket
```

Object admin is used because Phase 15A creates a pending claim object and then
updates it with the final `sent`, `partial_sent`, or `failed` status. The same
bucket role is also used for Phase 15C scheduled output artifact uploads.

## Idempotency Record

Each live send attempt writes a durable record:

```text
schema_version: telegram_idempotency_record.v1
idempotency_key
dispatch_status
briefing_type
as_of_kst
run_dir
manifest_path
api_call_performed
attempt_count
```

The sender claims the record before Telegram API calls. If an existing durable
record is found, the sender returns:

```text
dispatch_decision=blocked_by_policy
dispatch_status=blocked
error_summary.category=duplicate_send
api_call_performed=false
```

## Remaining Phase 15 Work

```text
1. Monitor 2026-06-14 07:40 KST weekend_news_briefing.
2. Monitor 2026-06-14 20:00 KST weekly_strategy_report.
3. Fetch GCS durable output manifests for both scheduled runs.
4. Run Phase 15H verifier against downloaded manifests.
5. Run Phase 15I pre-live security gate after Phase 15H strict PASS.
6. Keep broad scheduled Telegram live closed until separate production approval.
```

## Phase 15B Cloud Setup 2026-06-13

```text
bucket: gs://marketsignalnote-v2-briefing-artifacts
location: ASIA-NORTHEAST3
runtime service account: market-briefing-run@marketsignalnote-v2.iam.gserviceaccount.com
bucket role: roles/storage.objectAdmin
image digest after rebuild: sha256:19c927b35fbc992eeffa2fb600bc64d0a93319b4f5a2e148b6e3491abad3e35f
smoke execution: market-briefing-morning-intraday-briefing-vwnwj
smoke result: skipped_not_due
```

## Phase 15C Durable Output Smoke 2026-06-13

```text
bucket: gs://marketsignalnote-v2-briefing-artifacts
durable output prefix: scheduled_outputs
image digest after durable output rebuild: sha256:00d4296c429220416965cc26c343d73cd5b3a87f108628871c6ab8cea52751bd
smoke execution: market-briefing-morning-intraday-briefing-9q7qh
smoke result: skipped_not_due
telegram_mode: dry_run
scheduler state: PAUSED
```

GCS artifacts verified:

```text
gs://marketsignalnote-v2-briefing-artifacts/scheduled_outputs/2026-06-13/morning_intraday_briefing/scheduled_job_run_manifest.json
gs://marketsignalnote-v2-briefing-artifacts/scheduled_outputs/2026-06-13/morning_intraday_briefing/durable_output_manifest.json
```

`durable_output_manifest.json` verification:

```text
schema_version: durable_output_manifest.v1
store: gcs
status: completed
file_count: 2
errors: []
```

Local validation after Phase 15C:

```text
python -m unittest: 222 tests OK
python -m market_briefing validate-samples: OK
python -m market_briefing eval-report: 70/70
python -m market_briefing collector-secrets --env-file .env: 20/20 ready
```

## Phase 15D Limited Scheduled Telegram Live Smoke 2026-06-13

Scope:

```text
job: market-briefing-phase15d-live-smoke
briefing_type: morning_intraday_briefing
date_kst: 2026-06-12
collector_mode: planned
llm_mode: sample
telegram_mode: live
scheduler state: PAUSED
```

Live send smoke:

```text
execution: market-briefing-phase15d-live-smoke-l8hxv
schedule_due: True
status: completed
send_telegram.status: sent
dispatch_decision: ready_to_send
api_call_performed: true
quality_score: 94
professional_quality_score: 98
```

GCS idempotency record:

```text
prefix: gs://marketsignalnote-v2-briefing-artifacts/telegram_idempotency/
record: 1b9db95cfdf0734e148a0d91736eab15f932e6eced43bcf268a6295a97806cd9.json
dispatch_status: sent
attempt_count: 1
api_call_performed: true
```

Duplicate blocking smoke:

```text
execution: market-briefing-phase15d-live-smoke-dhdrp
status: blocked
dispatch_decision: blocked_by_policy
dispatch_status: blocked
error_summary.category: duplicate_send
api_call_performed: false
```

Durable output overwrite fix:

```text
image digest after run-scoped artifact rebuild: sha256:b5d80d1c0c37f5ccd8a34f96b9183a4e8d6c13ea4b516313a73401383ccb625a
namespace example: 2026-06-12/morning_intraday_briefing/market-briefing-phase15d-live-smoke-dhdrp
gcs prefix: gs://marketsignalnote-v2-briefing-artifacts/scheduled_outputs/2026-06-12/morning_intraday_briefing/market-briefing-phase15d-live-smoke-dhdrp/
durable manifest status: completed
durable manifest file_count: 26
```

The temporary live-smoke Cloud Run Job was deleted after verification. The
Cloud Scheduler jobs remained paused until the Phase 15F dry-run resume.

## Phase 15E Scheduler Resume Plan 2026-06-13

Generated artifacts:

```text
outputs/phase15e_scheduler_resume_plan/2026-06-13/phase15e_scheduler_resume_plan.json
outputs/phase15e_scheduler_resume_plan/2026-06-13/phase15e_scheduler_resume_plan.md
outputs/phase15e_scheduler_resume_plan/2026-06-13/gcloud_07_scheduler_status.dry_run.ps1
outputs/phase15e_scheduler_resume_plan/2026-06-13/gcloud_08_resume_schedulers.dry_run.ps1
outputs/phase15e_scheduler_resume_plan/2026-06-13/gcloud_09_pause_schedulers.dry_run.ps1
outputs/phase15e_scheduler_resume_plan/2026-06-13/gcloud_10_first_window_monitoring.dry_run.ps1
```

Status verification:

```text
resume_policy: dry_run_all
overall_status: PASS
scheduler_job_count: 9
all Scheduler jobs: PAUSED
all Cloud Run env guards: passed
expected Cloud Run TELEGRAM_MODE: dry_run
expected durable output store: gcs
expected Telegram idempotency store: gcs
```

The resume script was generated but not executed during Phase 15E. Broad
scheduled Telegram live remained closed.

## Phase 15F Scheduler Dry-run Resume 2026-06-13

Execution:

```text
pre-resume script: outputs/phase15e_scheduler_resume_plan/2026-06-13/gcloud_07_scheduler_status.dry_run.ps1
resume script: outputs/phase15e_scheduler_resume_plan/2026-06-13/gcloud_08_resume_schedulers.dry_run.ps1
monitoring script: outputs/phase15e_scheduler_resume_plan/2026-06-13/gcloud_10_first_window_monitoring.dry_run.ps1
rollback script: outputs/phase15e_scheduler_resume_plan/2026-06-13/gcloud_09_pause_schedulers.dry_run.ps1
```

Result:

```text
pre-resume guard: passed
Scheduler jobs resumed: 9/9
post-resume state: ENABLED
Cloud Run telegram mode: dry_run
durable output store: gcs
Telegram idempotency store: gcs
broad scheduled Telegram live: closed
```

Calendar gate:

```text
2026-06-13 due jobs: 0
2026-06-14 due jobs: weekend_news_briefing, weekly_strategy_report
```

The next operational check is the first scheduled dry-run window. Expected
behavior is durable GCS output with `api_call_performed=false`.

Local validation after Phase 15H:

```text
python -m unittest: 241 tests OK
python -m market_briefing validate-samples: OK
python -m market_briefing eval-report: 70/70
python -m market_briefing collector-secrets --env-file .env: 20/20 ready
gcloud scheduler jobs list: 9/9 ENABLED
phase15e status guard: 9 Scheduler ENABLED, 9 Cloud Run env guards passed
phase15g pre-window scripts: completed without Telegram API execution
phase15h pre-window verifier: NEEDS_REVIEW, Telegram API call count 0, strict_after_window false
phase15i pre-live security gate: NEEDS_REVIEW, secret finding count 0, broad_live_ready false
```

## Phase 15G First-window Monitoring Plan 2026-06-14

Artifacts:

```text
outputs/phase15g_first_window_monitoring/2026-06-14/phase15g_first_window_monitoring_plan.json
outputs/phase15g_first_window_monitoring/2026-06-14/phase15g_first_window_monitoring_plan.md
outputs/phase15g_first_window_monitoring/2026-06-14/gcloud_11_first_window_targeted_monitoring.dry_run.ps1
outputs/phase15g_first_window_monitoring/2026-06-14/gcloud_12_first_window_gcs_manifest_fetch.dry_run.ps1
```

Plan result:

```text
overall_status: PASS
due_job_count: 2
due jobs: weekend_news_briefing, weekly_strategy_report
gcp_execution_by_cli: false
telegram_api_execution_by_cli: false
broad scheduled Telegram live: closed
```

Pre-window monitoring result:

```text
9 Scheduler jobs: ENABLED
weekend_news_briefing Scheduler: ENABLED
weekly_strategy_report Scheduler: ENABLED
2026-06-14 GCS artifacts: pending as expected before the scheduled windows
```

## Phase 15H First-window Verification 2026-06-14

Verifier artifacts:

```text
outputs/phase15h_first_window_verification/2026-06-14/phase15h_first_window_verification_report.json
outputs/phase15h_first_window_verification/2026-06-14/phase15h_first_window_verification_report.md
```

Pre-window result:

```text
overall_status: NEEDS_REVIEW
job_count: 2
PASS/NEEDS_REVIEW/FAIL: 0/2/0
telegram_api_call_performed_count: 0
missing_scheduled_manifest_count: 2
missing_durable_manifest_count: 2
```

This is expected before the 2026-06-14 scheduled windows. After each window,
fetch manifests with the Phase 15G script and run:

```powershell
python -m market_briefing phase15h-first-window-verification --phase15g-report outputs\phase15g_first_window_monitoring\2026-06-14\phase15g_first_window_monitoring_plan.json --manifest-dir outputs\phase15g_first_window_monitoring\2026-06-14\downloaded_manifests --output-dir outputs\phase15h_first_window_verification
```

After both 2026-06-14 windows have passed, use strict mode so missing manifests
become a `FAIL` instead of pre-window `NEEDS_REVIEW`:

```powershell
python -m market_briefing phase15h-first-window-verification --phase15g-report outputs\phase15g_first_window_monitoring\2026-06-14\phase15g_first_window_monitoring_plan.json --manifest-dir outputs\phase15g_first_window_monitoring\2026-06-14\downloaded_manifests --output-dir outputs\phase15h_first_window_verification --strict-after-window
```

## Phase 15I Pre-live Security Gate 2026-06-14

Artifacts:

```text
outputs/phase15i_pre_live_security_gate/2026-06-14/phase15i_pre_live_security_gate_report.json
outputs/phase15i_pre_live_security_gate/2026-06-14/phase15i_pre_live_security_gate_report.md
```

Current result:

```text
overall_status: NEEDS_REVIEW
status_counts: {'PASS': 3, 'NEEDS_REVIEW': 1, 'FAIL': 0}
secret_finding_count: 0
broad_live_ready: false
gcp_execution_by_cli: false
telegram_api_execution_by_cli: false
```

The repository-level security checks passed. The only remaining gate is the
Phase 15H strict verification result. Broad scheduled Telegram live can be
considered only after this command returns `PASS`:

```powershell
python -m market_briefing phase15i-pre-live-security-gate --phase15h-report outputs\phase15h_first_window_verification\2026-06-14\phase15h_first_window_verification_report.json --output-dir outputs\phase15i_pre_live_security_gate
```
