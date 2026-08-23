# PHASE15AE_LIMITED_LIVE_ROLLOUT.md

## Summary

Phase 15AE prepares a limited scheduled Telegram live rollout after the Phase 15AD single live canary passed.

This phase is not a broad live transition. It targets only:

```text
morning_intraday_briefing
afternoon_briefing
closing_briefing
```

## Current Plan

```text
target_date_kst: 2026-07-02
target_count: 3
temporary_target_llm_budget: 8
restore_llm_budget: 2
default_cloud_run_telegram_mode: dry_run
broad_scheduled_telegram_live: closed
```

Generated artifacts:

```text
outputs/phase15ae_limited_live_rollout/2026-07-02/phase15ae_limited_live_rollout_plan.json
outputs/phase15ae_limited_live_rollout/2026-07-02/phase15ae_limited_live_rollout_plan.md
outputs/phase15ae_limited_live_rollout/2026-07-02/gcloud_15ae_precheck.dry_run.ps1
outputs/phase15ae_limited_live_rollout/2026-07-02/gcloud_15ae_isolate_targets_live.operator_run.ps1
outputs/phase15ae_limited_live_rollout/2026-07-02/gcloud_15ae_monitoring.dry_run.ps1
outputs/phase15ae_limited_live_rollout/2026-07-02/gcloud_15ae_manifest_fetch.dry_run.ps1
outputs/phase15ae_limited_live_rollout/2026-07-02/gcloud_15ae_restore_dry_run.operator_run.ps1
```

## Operator Boundary

The CLI only creates local plan and verification artifacts.

Actual GCP/Scheduler mutations require the generated operator scripts and separate operator approval.

Required sequence:

```text
1. Run gcloud_15ae_precheck.dry_run.ps1.
2. If precheck passes, explicitly approve and run gcloud_15ae_isolate_targets_live.operator_run.ps1.
3. Wait for the 10:40, 12:30, and 16:20 KST target windows.
4. Run monitoring and manifest fetch scripts.
5. Run phase15ae-limited-live-rollout-verification --strict-after-rollout.
6. Run gcloud_15ae_restore_dry_run.operator_run.ps1.
7. Confirm target jobs are back to TELEGRAM_MODE=dry_run and LLM_RUN_CALL_BUDGET=2.
```

## Verification

Phase 15AE verification passes only when all target briefings have matching scheduled, durable, and Telegram manifests for the same execution namespace.

Target requirements:

```text
telegram_send_mode: live
dispatch_status: sent
api_call_performed: true
live_send_confirmed: true
```

Any non-target Telegram live send is FAIL.

The verifier does not call Telegram; it only reads downloaded manifests.

## 2026-06-23 Result

The first limited scheduled live rollout did not pass.

Observed outcome:

```text
overall_status: FAIL
target_pass_count: 0/3
telegram_api_call_performed_count: 0
live_send_confirmed_count: 0
non_target_live_send_count: 0
scheduled_telegram_mode_mismatch_count: 3
scheduled_llm_budget_mismatch_count: 3
```

Root cause classification:

```text
The target scheduled executions ran with TELEGRAM_MODE=dry_run and LLM_RUN_CALL_BUDGET=2.
Expected rollout state was TELEGRAM_MODE=live and LLM_RUN_CALL_BUDGET=8.
No Telegram API call was made.
```

Safety state after restore:

```text
All 9 Scheduler jobs are ENABLED.
All 9 Cloud Run Jobs are back to TELEGRAM_MODE=dry_run.
All 9 Cloud Run Jobs use LLM_RUN_CALL_BUDGET=2.
Broad scheduled Telegram live remains closed.
```

## 2026-07-10 Result And Phase 15AT Follow-up

Observed outcome:

```text
overall_status: FAIL
target_pass_count: 2/3
morning_intraday_briefing: sent
afternoon_briefing: sent
closing_briefing: blocked before Telegram API call
non_target_live_send_count: 0
```

Closing root cause:

```text
quality_score: 97
live analyst review score: 75
issue_codes: CONTRADICTORY_MARKET_CHARACTER, TEMPLATE_LIKE_PHRASING
provider calls: 4/4 success
```

Follow-up:

```text
Phase 15AT fixes direction-aware closing normalization and adds one bounded facts-locked repair cycle for regular live briefings.
Local same-input live smoke passed at quality 97 / analyst 95 with no issue codes and no Telegram API call.
Cloud Run deployment and closing-only provider smoke remain pending.
Broad scheduled Telegram live remains closed.
```

## Phase 15AR Final Text Polish Smoke

Additional polish:

```text
The first dry-run provider smoke completed, but review of final_briefing found awkward rewrite output such as 조사 결합 around "검증 구간로".
It also showed an action-like phrase, "추종 매수", in subscriber-facing text.
final_writer now rewrites "공식 확인 전 단계로" into "거래대금 반응을 검증할 관찰 재료로".
final_writer now removes "추종 매수" by translating it into non-actionable direction-confirmation language.
.dockerignore excludes 필수 키.txt from Cloud Build upload context.
```

Verification:

```text
python -m unittest tests.test_phase5_pipeline.Phase5PipelineTests.test_final_briefing_rewrites_morning_intraday_unverified_event_language: OK
python -m unittest tests.test_phase5_pipeline tests.test_quality_gate tests.test_telegram_sender: 44/44 OK
python -m unittest: 319/319 OK
python -m market_briefing validate-samples: OK
python -m market_briefing eval-report: 70/70
python -m market_briefing collector-secrets --env-file .env: 20/20 ready
```

Cloud Run dry-run deployment:

```text
image: asia-northeast3-docker.pkg.dev/marketsignalnote-v2/market-briefing/market-briefing-system-v2:phase15ar-final-text-polish-20260708
cloud_build_id: 5d0d44d1-9a8f-478a-9c09-74f9e7aca2ff
image_digest: sha256:5315a25e3320085cdfc32debddc4f5e71f587bc9c5821ef92c01a6b8485f89e5
all 9 Cloud Run Jobs updated to the image.
all 9 Cloud Run Jobs verified as TELEGRAM_MODE=dry_run, LLM_RUN_CALL_BUDGET=2, LLM_TIMEOUT_SECONDS=60.
all 9 Cloud Run Jobs verified with --confirm-live-send absent.
```

Targeted provider smoke:

```text
morning_intraday_briefing execution: market-briefing-morning-intraday-briefing-kqm6k
morning_intraday_briefing status: completed
morning_intraday_briefing quality_score: 97
morning_intraday_briefing analyst_score: 97
morning_intraday_briefing analyst_issue_codes: []
morning_intraday_briefing dispatch_decision: ready_to_send
morning_intraday_briefing dispatch_status: ready
morning_intraday_briefing telegram_api_call_performed: false
morning_intraday_briefing prohibited_final_text_hits: []

closing_briefing execution: market-briefing-closing-briefing-ft9tc
closing_briefing status: completed
closing_briefing quality_score: 97
closing_briefing analyst_score: 95
closing_briefing analyst_issue_codes: []
closing_briefing dispatch_decision: ready_to_send
closing_briefing dispatch_status: ready
closing_briefing telegram_api_call_performed: false
closing_briefing prohibited_final_text_hits: []
```

Next decision:

```text
The two previously failing target types are now ready_to_send in dry-run provider smoke.
Generate the next controlled core 3 limited live observation plan before another scheduled live attempt.
Do not promote broad scheduled Telegram live yet.
```

## 2026-07-09 Controlled Observation Plan

Plan generation:

```text
target_date: 2026-07-09 KST
report_json: outputs/phase15ae_limited_live_rollout/2026-07-09/phase15ae_limited_live_rollout_plan.json
report_md: outputs/phase15ae_limited_live_rollout/2026-07-09/phase15ae_limited_live_rollout_plan.md
precheck_script: outputs/phase15ae_limited_live_rollout/2026-07-09/gcloud_15ae_precheck.dry_run.ps1
isolate_targets_live_script: outputs/phase15ae_limited_live_rollout/2026-07-09/gcloud_15ae_isolate_targets_live.operator_run.ps1
monitoring_script: outputs/phase15ae_limited_live_rollout/2026-07-09/gcloud_15ae_monitoring.dry_run.ps1
manifest_fetch_script: outputs/phase15ae_limited_live_rollout/2026-07-09/gcloud_15ae_manifest_fetch.dry_run.ps1
restore_script: outputs/phase15ae_limited_live_rollout/2026-07-09/gcloud_15ae_restore_dry_run.operator_run.ps1
overall_status: NEEDS_OPERATOR_APPROVAL
evidence_ready: true
target_job_count: 3
target_briefing_types: morning_intraday_briefing, afternoon_briefing, closing_briefing
estimated_max_provider_calls: 24
telegram_api_execution_by_plan_cli: false
broad_live_telegram_closed: true
```

Read-only precheck:

```text
target morning_intraday_briefing: env guard PASS, Telegram secret binding guard PASS, Cloud Run args guard PASS, Scheduler ENABLED
target afternoon_briefing: env guard PASS, Telegram secret binding guard PASS, Cloud Run args guard PASS, Scheduler ENABLED
target closing_briefing: env guard PASS, Telegram secret binding guard PASS, Cloud Run args guard PASS, Scheduler ENABLED
non-target morning_briefing: dry-run env/args guard PASS, Scheduler ENABLED
non-target afternoon_intraday_briefing: dry-run env/args guard PASS, Scheduler ENABLED
non-target weekend_news_briefing: dry-run env/args guard PASS, Scheduler ENABLED
non-target weekly_strategy_report: dry-run env/args guard PASS, Scheduler ENABLED
non-target monthly_strategy_report: dry-run env/args guard PASS, Scheduler ENABLED
non-target after_hours_briefing: dry-run env/args guard PASS, Scheduler ENABLED
```

Operator boundary:

```text
No Windows Task Scheduler registration has been performed for 2026-07-09.
No isolate/live operator script has been executed.
No Telegram live send was triggered by plan generation or precheck.
Proceed only after explicit operator approval for live scheduling or manual live-isolation execution.
```

Fix pack:

```text
Phase 15AE scripts now include post-mutation Cloud Run env guards.
Monitoring now checks target live/budget state and non-target PAUSED state.
Verification now reports scheduled_llm_budget_mismatch separately from Telegram send failure.
```

Next rollout attempt must not start until the target live/budget state is verified immediately before the scheduled window.

## 2026-06-24 Result

The guarded rerun fixed the previous rollout-state mismatch, but Telegram live sending was still blocked by the live confirmation safety contract.

Observed outcome:

```text
overall_status: FAIL
target_pass_count: 0/3
telegram_api_call_performed_count: 0
live_send_confirmed_count: 0
non_target_live_send_count: 0
scheduled_telegram_mode_mismatch_count: 0
scheduled_llm_budget_mismatch_count: 0
```

What succeeded:

```text
target 3 scheduled executions ran with TELEGRAM_MODE=live
target 3 scheduled executions ran with LLM_RUN_CALL_BUDGET=8
target 3 pipelines completed generation
target 3 delivery_decision values were send
target 3 durable manifests were uploaded to GCS
restore completed and the 17:05 restore failsafe also passed
```

Why Telegram did not send:

```text
send_telegram was blocked_by_policy.
error_category: operator_cancelled
message: live mode requires explicit --confirm-live-send.
```

Fix pack:

```text
Phase 15AE target live update now also updates Cloud Run Job args with --confirm-live-send.
Phase 15AE restore now removes --confirm-live-send from Cloud Run Job args.
Phase 15AE precheck/monitoring/restore scripts now guard the Cloud Run args state.
```

Next rollout attempt should be generated from the updated code and must verify both runtime env and args before the first target window.

## 2026-06-26 Result

The guarded limited scheduled live rollout passed.

Observed outcome:

```text
overall_status: PASS
target_pass_count: 3/3
telegram_api_call_performed_count: 3
live_send_confirmed_count: 3
sent_attempt_count: 4
non_target_live_send_count: 0
scheduled_telegram_mode_mismatch_count: 0
scheduled_llm_budget_mismatch_count: 0
```

Target results:

```text
morning_intraday_briefing: completed, live, budget 8, sent
afternoon_briefing: completed, live, budget 8, sent
closing_briefing: completed, live, budget 8, sent
```

Quality:

```text
morning_intraday_briefing: quality 94, professional 100
afternoon_briefing: quality 94, professional 98
closing_briefing: quality 97, professional 97
```

Restore state:

```text
All 9 Cloud Run Jobs restored to TELEGRAM_MODE=dry_run.
All 9 Cloud Run Jobs restored to LLM_RUN_CALL_BUDGET=2.
All 9 Cloud Run Jobs have no --confirm-live-send arg after restore.
All 9 Scheduler jobs are ENABLED.
```

Decision boundary:

```text
Core 3 limited scheduled live is validated for one rollout day.
Broad scheduled Telegram live remains closed.
Next step should be a separate approval for either another core 3 live day or a core 3 steady-state live plan.
```

## 2026-06-29 Safety Fix Pack

Review result before the second stability run:

```text
overall_review_status: FAILED before fix
blocking_findings:
- manifest fetch downloaded only target prefixes, so non-target live sends could be missed.
- non-target Cloud Run Jobs were scheduler-guarded but not env/args-guarded before restore.
- Windows task wrappers did not propagate child script exit codes.
- live-isolation Windows task used StartWhenAvailable and could run late.
```

Applied fix pack:

```text
Existing 2026-06-29 Windows tasks were unregistered before changes.
Manifest fetch now downloads all 9 briefing prefixes for the same date.
Precheck guards all 9 Cloud Run Jobs for dry_run, LLM_RUN_CALL_BUDGET=2, and no --confirm-live-send.
Monitoring guards target 3 live/budget8/confirm and non-target 6 dry_run/budget2/no-confirm/PAUSED.
Restore updates all 9 Cloud Run Jobs back to dry_run, LLM_RUN_CALL_BUDGET=2, and no --confirm-live-send before resuming schedulers.
Windows wrappers now fail if child scripts fail.
The 10:30 live-isolation wrapper refuses execution outside 2026-06-29 10:25:00..10:34:59 KST.
The 10:30 live-isolation Windows task has StartWhenAvailable=false.
Restore and failsafe tasks keep StartWhenAvailable=true so recovery can still run if the PC wakes late.
```

Regenerated and registered state:

```text
plan: outputs/phase15ae_limited_live_rollout/2026-06-29/phase15ae_limited_live_rollout_plan.json
windows_task_status: all 4 tasks Ready
Phase15AE-20260629-1030-IsolateTargetsLive: StartWhenAvailable=false
Phase15AE-20260629-1035-MonitoringGuard: StartWhenAvailable=true
Phase15AE-20260629-1635-FetchVerifyRestore: StartWhenAvailable=true
Phase15AE-20260629-1705-RestoreFailsafe: StartWhenAvailable=true
Current Cloud Run runtime: all 9 dry_run, budget 2, no --confirm-live-send
```

## 2026-06-29 Result

The second core 3 stability run did not pass.

Observed outcome:

```text
overall_status: FAIL
target_pass_count: 1/3
telegram_api_call_performed_count: 1
live_send_confirmed_count: 1
sent_attempt_count: 2
non_target_live_send_count: 0
scheduled_telegram_mode_mismatch_count: 0
scheduled_llm_budget_mismatch_count: 0
target_runtime_config_mismatch_count: 0
```

Target results:

```text
morning_intraday_briefing: failed before send_telegram
afternoon_briefing: failed before send_telegram
closing_briefing: completed, live, budget 8, sent
```

Root cause classification:

```text
The Windows safety fix pack worked: target jobs ran live/budget8, non-target live sends were 0, and restore completed.
morning_intraday_briefing failed because Gemini primary returned HTTP 503 and fallback analysis returned template_like_output=true.
afternoon_briefing failed because Gemini primary returned HTTP 503 and GitHub fallback returned HTTP 429.
closing_briefing completed and Telegram live send was confirmed.
```

Safety state after restore:

```text
16:35 fetch/verify/restore returned 1 because strict verification failed.
16:35 restore step exited 0.
17:05 restore failsafe exited 0.
All 9 Scheduler jobs are ENABLED.
All 9 Cloud Run Jobs are back to TELEGRAM_MODE=dry_run.
All 9 Cloud Run Jobs use LLM_RUN_CALL_BUDGET=2.
All 9 Cloud Run Jobs have no --confirm-live-send arg.
Broad scheduled Telegram live remains closed.
```

Decision boundary:

```text
Do not promote core 3 steady-state live yet.
Next work should improve provider fallback and quality resilience, then rerun a limited live rollout.
```

## Phase 15AF Follow-up

The provider/quality resilience follow-up is tracked in:

```text
docs/PHASE15AF_PROVIDER_RESILIENCE.md
```

Current scope:

```text
morning_intraday_briefing now has a compact analysis prompt for Gemini/GitHub routes.
morning_intraday_briefing can clear template_like_output only when the output is case-specific and source-grounded enough.
afternoon_briefing still depends on provider capacity when Gemini 503 and GitHub 429 occur together.
No deterministic/sample fallback is introduced for live failures.
Broad scheduled Telegram live remains closed.
```

## 2026-06-30 Guarded Plan

After Phase 15AF dry-run smokes and the Phase 15AG provider capacity decision, the next guarded limited live rollout plan was generated.

Plan:

```text
plan: outputs/phase15ae_limited_live_rollout/2026-06-30/phase15ae_limited_live_rollout_plan.json
overall_status: NEEDS_OPERATOR_APPROVAL
evidence_ready: true
target_count: 3
target briefings: morning_intraday_briefing, afternoon_briefing, closing_briefing
target runtime: TELEGRAM_MODE=live, LLM_RUN_CALL_BUDGET=8, LLM_TIMEOUT_SECONDS=120
restore runtime: TELEGRAM_MODE=dry_run, LLM_RUN_CALL_BUDGET=2, LLM_TIMEOUT_SECONDS=60
broad scheduled Telegram live: closed
```

Precheck:

```text
gcloud_15ae_precheck.dry_run.ps1: PASS
target Telegram secret binding guards: PASS
target and non-target Cloud Run env/args guards: PASS
all Scheduler jobs: ENABLED
```

Windows Task Scheduler automation:

```text
registered: true
Phase15AE-20260630-1030-IsolateTargetsLive: Ready, StartWhenAvailable=false, live-isolation guard 10:25:00..10:34:59 KST
Phase15AE-20260630-1035-MonitoringGuard: Ready
Phase15AE-20260630-1635-FetchVerifyRestore: Ready
Phase15AE-20260630-1705-RestoreFailsafe: Ready
```

Next verification:

```text
After 2026-06-30 17:05 KST, run gcloud_15ae_windows_task_status.dry_run.ps1.
Then review the downloaded manifests and phase15ae-limited-live-rollout-verification output.
Broad scheduled Telegram live remains closed until a separate decision.
```

## Phase 15AH Result

2026-06-30 limited live rollout verification found two successful live sends and one quality block.

```text
morning_intraday_briefing: sent
afternoon_briefing: repair_required, api_call_performed=false
closing_briefing: sent
```

Fix pack:

```text
telegram_send_manifest.live_send_confirmed now requires actual live sent status.
afternoon_briefing weak_core_conclusion handling was strengthened in analysis contract, final writing contract, and live analysis normalization.
local sample dry-run after fix passes quality and Telegram dry_run readiness.
```

Current rollout decision:

```text
Do not retry core 3 limited live rollout yet.
The latest afternoon live LLM smoke could not reach quality review because Gemini returned HTTP 503 high demand and GitHub fallback timed out.
Retry only after a clean afternoon provider smoke or a fresh explicit operator-run plan.
Broad scheduled Telegram live remains closed.
```

## 2026-07-01 Retry Plan After Afternoon Smoke PASS

The blocking afternoon provider smoke was re-run after the Phase 15AI risk-condition fix.

```text
afternoon execution: market-briefing-afternoon-briefing-6pcpf
status: completed
quality_score: 98
professional_quality_score: 98
quality_issue_codes: []
analyst_review_issue_codes: []
telegram_dispatch_status: ready
telegram_api_call_performed: false
```

A new limited core 3 rollout plan was generated for the next target date.

```text
target date: 2026-07-01 KST
plan_json: outputs\phase15ae_limited_live_rollout\2026-07-01\phase15ae_limited_live_rollout_plan.json
overall_status: NEEDS_OPERATOR_APPROVAL
evidence_ready: true
target briefings: morning_intraday_briefing, afternoon_briefing, closing_briefing
estimated_max_provider_calls: 24
telegram_api_execution: false
broad_live_telegram_closed: true
```

Operational boundary:

```text
The generated plan does not perform a Telegram API call.
Run the precheck first.
Execute the operator live script only after explicit approval for the limited core 3 retry.
Broad scheduled Telegram live remains closed.
```

## 2026-07-01 Result

The guarded limited scheduled live rollout passed for the core 3 target briefings.

```text
overall_status: PASS
target_pass_count: 3/3
telegram_api_call_performed_count: 3
live_send_confirmed_count: 3
sent_attempt_count: 7
non_target_live_send_count: 0
scheduled_telegram_mode_mismatch_count: 0
scheduled_llm_budget_mismatch_count: 0
target_runtime_config_mismatch_count: 0
```

Target results:

```text
morning_intraday_briefing: completed, live, budget 8, sent
afternoon_briefing: completed, live, budget 8, sent
closing_briefing: completed, live, budget 8, sent
```

Restore state:

```text
All 9 Cloud Run Jobs restored to TELEGRAM_MODE=dry_run.
All 9 Cloud Run Jobs restored to LLM_RUN_CALL_BUDGET=2.
All 9 Cloud Run Jobs have no --confirm-live-send arg after restore.
All 9 Scheduler jobs are ENABLED.
Broad scheduled Telegram live remains closed.
```

Non-target note:

```text
morning_briefing produced a dry_run failed scheduled manifest because LLM_RUN_CALL_BUDGET=2 was exhausted.
This was not a live send and did not affect the Phase 15AE core 3 acceptance result.
Review default dry-run budget policy before promoting broader scheduled operation.
```

Decision:

```text
Core 3 limited scheduled live now has a clean PASS after the Phase 15AI fix pack.
Recommended next step is one more core 3 limited live observation day before any steady-state core 3 live decision.
Broad scheduled Telegram live remains closed.
```

## 2026-07-02 Stability Rerun Plan

A second post-fix core 3 stability observation was generated and registered.

```text
plan_json: outputs/phase15ae_limited_live_rollout/2026-07-02/phase15ae_limited_live_rollout_plan.json
overall_status: NEEDS_OPERATOR_APPROVAL
evidence_ready: true
target briefings: morning_intraday_briefing, afternoon_briefing, closing_briefing
target runtime: TELEGRAM_MODE=live, LLM_RUN_CALL_BUDGET=8, LLM_TIMEOUT_SECONDS=120
restore runtime: TELEGRAM_MODE=dry_run, LLM_RUN_CALL_BUDGET=2, LLM_TIMEOUT_SECONDS=60
telegram_api_execution_by_cli: false
broad scheduled Telegram live: closed
```

Precheck:

```text
gcloud_15ae_precheck.dry_run.ps1: PASS
target 3 Cloud Run env/secret/args guards: PASS
non-target 6 dry-run env/args guards: PASS
all Scheduler jobs: ENABLED
```

Windows Task Scheduler automation:

```text
registered: true
Phase15AE-20260702-1030-IsolateTargetsLive: Ready, StartWhenAvailable=false, live-isolation guard 10:25:00..10:34:59 KST
Phase15AE-20260702-1035-MonitoringGuard: Ready
Phase15AE-20260702-1635-FetchVerifyRestore: Ready
Phase15AE-20260702-1705-RestoreFailsafe: Ready
```

Current runtime after registration:

```text
All 9 Cloud Run Jobs remain TELEGRAM_MODE=dry_run.
All 9 Cloud Run Jobs remain LLM_RUN_CALL_BUDGET=2.
All 9 Cloud Run Jobs have no --confirm-live-send arg.
```

Next required check:

```text
After 2026-07-02 17:05 KST, run the 2026-07-02 Windows task status script.
Then review the generated Phase 15AE verification report and restore state.
Do not promote core 3 steady-state live until the second stability observation is verified.
```

## 2026-07-03 Result

The next guarded core 3 live observation did not pass because one target briefing was blocked before Telegram API execution.

```text
overall_status: FAIL
target_pass_count: 2/3
telegram_api_call_performed_count: 2
live_send_confirmed_count: 2
non_target_live_send_count: 0
scheduled_telegram_mode_mismatch_count: 0
scheduled_llm_budget_mismatch_count: 0
target_runtime_config_mismatch_count: 0
```

Target results:

```text
morning_intraday_briefing: completed, live, budget 8, sent
afternoon_briefing: repair_required, live, budget 8, api_call_performed=false
closing_briefing: completed, live, budget 8, sent
```

Root cause classification:

```text
The live rollout isolation, non-target safety guard, and restore flow worked.
afternoon_briefing was blocked by quality readiness, not by Scheduler, Cloud Run env, Telegram, or GCP.
The final text still exposed source/data collection limitation language and portfolio-action wording such as 추격 매수 and 현금 비중.
The analyst review also left weak_checkpoints, so Telegram sender correctly blocked live delivery before the API call.
```

Safety state after restore:

```text
All 9 Cloud Run Jobs restored to TELEGRAM_MODE=dry_run.
All 9 Cloud Run Jobs restored to LLM_RUN_CALL_BUDGET=2.
All 9 Cloud Run Jobs have no --confirm-live-send arg.
Broad scheduled Telegram live remains closed.
```

## Phase 15AP Afternoon Quality Fix Pack

Fix scope:

```text
final_briefing sanitizer now rewrites afternoon source/data limitation variants before Telegram delivery.
structured briefing delivery sanitizer mirrors the same rewrites for preview and review surfaces.
Quality Gate now blocks source/data gap variants such as 수집 제한, 데이터 공백, 데이터 제한, 확정 데이터.
Quality Gate now blocks portfolio-action wording such as 추격 매수, 현금 비중, 비중 확대/축소, 포트폴리오 비중.
Professional Quality now treats operational/trading checkpoint wording as weak_checkpoints.
```

Local verification:

```text
python -m unittest: 315/315 OK
python -m market_briefing validate-samples: OK
python -m market_briefing eval-report: 70/70
afternoon_briefing local scheduled dry_run smoke: completed, ready_to_send, api_call_performed=false
```

Next decision:

```text
Deploy the fix image in dry_run mode, run one afternoon_briefing provider smoke, then generate a fresh core 3 limited live rerun plan only if afternoon remains ready_to_send.
Do not promote core 3 steady-state live yet.
Broad scheduled Telegram live remains closed.
```

## 2026-07-06 V2 Readiness Recheck

The 2026-07-06 core 3 rollout was rechecked after a possible V1/V2 naming mix-up.

Important clarification:

```text
phase15ae_limited_live_rollout_plan.v1 is the artifact schema version.
It is not Project V1.
The active project/runtime remains MarketSignalNote V2.
```

V2 runtime evidence:

```text
repo_path: C:/Users/kimse/Documents/Codex/market-briefing-system.v2
windows_task_path: \MarketSignalNoteV2\
gcp_project: marketsignalnote-v2
cloud_run_image: asia-northeast3-docker.pkg.dev/marketsignalnote-v2/market-briefing/market-briefing-system-v2:phase15ap-afternoon-quality-fix-20260703
rollout_plan: outputs/phase15ae_limited_live_rollout/2026-07-06/phase15ae_limited_live_rollout_plan.json
target briefings: morning_intraday_briefing, afternoon_briefing, closing_briefing
```

Precheck and guard state:

```text
gcloud_15ae_precheck.dry_run.ps1: PASS
target 3 Cloud Run env/secret/args guards: PASS
non-target 6 dry-run env/args guards: PASS
all Scheduler jobs: ENABLED
all 9 Cloud Run Jobs: TELEGRAM_MODE=dry_run
all 9 Cloud Run Jobs: LLM_RUN_CALL_BUDGET=2
all 9 Cloud Run Jobs: no --confirm-live-send arg
```

Windows Task Scheduler state:

```text
Phase15AE-20260706-1030-IsolateTargetsLive: Ready, next run 2026-07-06 10:30 KST
Phase15AE-20260706-1035-MonitoringGuard: Ready, next run 2026-07-06 10:35 KST
Phase15AE-20260706-1635-FetchVerifyRestore: Ready, next run 2026-07-06 16:35 KST
Phase15AE-20260706-1705-RestoreFailsafe: Ready, next run 2026-07-06 17:05 KST
```

Action taken:

```text
Existing 2026-07-06 V2 Windows tasks were enabled.
No task was overwritten.
No task was run immediately.
No Cloud Run Job setting was changed.
No Telegram API call was made.
No secret value was printed.
```

Next required check:

```text
After 2026-07-06 17:05 KST, run the 2026-07-06 Windows task status script.
Then review the generated Phase 15AE verification report and restore state.
Do not promote core 3 steady-state live until this V2 readiness observation is verified.
```

## 2026-07-06 Result

The V2 core 3 limited scheduled live rollout passed.

Verification report:

```text
report_json: outputs/phase15ae_limited_live_rollout/2026-07-06/phase15ae_limited_live_rollout_verification_report.json
report_md: outputs/phase15ae_limited_live_rollout/2026-07-06/phase15ae_limited_live_rollout_verification_report.md
overall_status: PASS
target_count: 3
target_pass_count: 3
telegram_api_call_performed_count: 3
live_send_confirmed_count: 3
sent_attempt_count: 7
non_target_live_send_count: 0
scheduled_telegram_mode_mismatch_count: 0
scheduled_llm_budget_mismatch_count: 0
target_runtime_config_mismatch_count: 0
broad_live_telegram_closed: true
verification_calls_telegram_api: false
```

Target results:

```text
morning_intraday_briefing: PASS, completed, live, budget 8, sent, live confirmed, attempts 2
afternoon_briefing: PASS, completed, live, budget 8, sent, live confirmed, attempts 3
closing_briefing: PASS, completed, live, budget 8, sent, live confirmed, attempts 2
```

Windows Task Scheduler:

```text
Phase15AE-20260706-1030-IsolateTargetsLive: LastTaskResult 0
Phase15AE-20260706-1035-MonitoringGuard: LastTaskResult 0
Phase15AE-20260706-1635-FetchVerifyRestore: LastTaskResult 0
Phase15AE-20260706-1705-RestoreFailsafe: LastTaskResult 0
```

Restore state after the rollout:

```text
all 9 Cloud Run Jobs: TELEGRAM_MODE=dry_run
all 9 Cloud Run Jobs: LLM_RUN_CALL_BUDGET=2
all 9 Cloud Run Jobs: LLM_TIMEOUT_SECONDS=60
all 9 Cloud Run Jobs: --confirm-live-send removed
```

Operational decision:

```text
Core 3 limited scheduled live has one verified V2 PASS observation after the afternoon quality fix.
Broad scheduled Telegram live remains closed.
Next step is not automatic broad rollout; prepare the next controlled promotion decision.
```

## 2026-07-07 Second Observation Plan

A second V2 core 3 limited scheduled live observation was prepared after the 2026-07-06 PASS result.

Plan:

```text
report_json: outputs/phase15ae_limited_live_rollout/2026-07-07/phase15ae_limited_live_rollout_plan.json
report_md: outputs/phase15ae_limited_live_rollout/2026-07-07/phase15ae_limited_live_rollout_plan.md
overall_status: NEEDS_OPERATOR_APPROVAL
evidence_ready: true
target_job_count: 3
target briefings: morning_intraday_briefing, afternoon_briefing, closing_briefing
telegram_api_execution_by_cli: false
gcp_execution_by_cli: false
broad_live_telegram_closed: true
```

Precheck:

```text
gcloud_15ae_precheck.dry_run.ps1: PASS
target 3 Cloud Run env/secret/args guards: PASS
non-target 6 dry-run env/args guards: PASS
all Scheduler jobs: ENABLED
```

Windows Task Scheduler registration:

```text
task_path: \MarketSignalNoteV2\
Phase15AE-20260707-1030-IsolateTargetsLive: Ready, next run 2026-07-07 10:30 KST
Phase15AE-20260707-1035-MonitoringGuard: Ready, next run 2026-07-07 10:35 KST
Phase15AE-20260707-1635-FetchVerifyRestore: Ready, next run 2026-07-07 16:35 KST
Phase15AE-20260707-1705-RestoreFailsafe: Ready, next run 2026-07-07 17:05 KST
```

Current safety state after registration:

```text
all 9 Cloud Run Jobs: TELEGRAM_MODE=dry_run
all 9 Cloud Run Jobs: LLM_RUN_CALL_BUDGET=2
all 9 Cloud Run Jobs: LLM_TIMEOUT_SECONDS=60
all 9 Cloud Run Jobs: --confirm-live-send absent
```

Next required check:

```text
After 2026-07-07 17:05 KST, run the 2026-07-07 Windows task status script.
Then review the generated Phase 15AE verification report and restore state.
If this second observation also passes, decide whether to promote core 3 steady-state live or keep daily controlled rollouts.
```

## 2026-07-07 Result

The second V2 core 3 limited scheduled live observation did not pass because `closing_briefing` was blocked before Telegram send.

Verification report:

```text
report_json: outputs/phase15ae_limited_live_rollout/2026-07-07/phase15ae_limited_live_rollout_verification_report.json
report_md: outputs/phase15ae_limited_live_rollout/2026-07-07/phase15ae_limited_live_rollout_verification_report.md
overall_status: FAIL
target_count: 3
target_pass_count: 2
target_fail_count: 1
telegram_api_call_performed_count: 2
live_send_confirmed_count: 2
sent_attempt_count: 5
non_target_live_send_count: 0
scheduled_telegram_mode_mismatch_count: 0
scheduled_llm_budget_mismatch_count: 0
target_runtime_config_mismatch_count: 0
broad_live_telegram_closed: true
verification_calls_telegram_api: false
```

Target results:

```text
morning_intraday_briefing: PASS, completed, live, budget 8, sent, live confirmed, attempts 2
afternoon_briefing: PASS, completed, live, budget 8, sent, live confirmed, attempts 3
closing_briefing: FAIL, scheduled_status failed, live, budget 8, no Telegram send manifest
```

Failure classification:

```text
closing_briefing failed after collect/promote/persist_outputs.
durable_output_manifest status: completed
llm_trace: analysis_output, analyst_memo, final_briefing succeeded with GPT-4.1
llm_trace: Gemini review returned HTTP 503 provider_error, then GPT-4.1 review fallback succeeded
scheduled_job_error: Forbidden subscriber-facing phrase: data-gap phrase variant
Cloud Run log equivalent: Forbidden subscriber-facing phrase rendered as garbled Korean placeholders
root cause: final subscriber-facing text contained a forbidden data-gap phrase variant before Telegram send
```

Safety state:

```text
morning_intraday_briefing and afternoon_briefing were sent live.
closing_briefing was correctly blocked before Telegram API call.
non-target live send count remained 0.
16:35 fetch/verify/restore task returned LastTaskResult 1 because verification failed.
restore still ran and finished with exit code 0.
17:05 restore failsafe finished with exit code 0.
all 9 Cloud Run Jobs restored to TELEGRAM_MODE=dry_run
all 9 Cloud Run Jobs restored to LLM_RUN_CALL_BUDGET=2
all 9 Cloud Run Jobs restored to LLM_TIMEOUT_SECONDS=60
all 9 Cloud Run Jobs have --confirm-live-send absent
```

Next decision:

```text
Do not promote core 3 steady-state live yet.
Apply a closing_briefing final-text sanitizer/prompt fix for data-gap phrase variants.
Then run a closing_briefing dry-run/provider smoke before another limited live observation.
```

## Phase 15AQ Closing Gap Fix

The `closing_briefing` failure from 2026-07-07 was fixed and verified in dry-run provider smoke.

Fix:

```text
final_writer now rewrites plain Korean data-gap phrases before final Telegram rendering.
covered phrases include 데이터 공백, 수급 데이터 공백, 데이터 없음, 자료 없음, 확인 불가, 공식 데이터 부족, 수집 제한, 데이터 제한, 데이터 부재, 자료 부재, 확정 데이터.
regression test added: test_final_briefing_rewrites_closing_plain_data_gap_before_preview
```

Local verification:

```text
python -m unittest tests.test_phase5_pipeline.Phase5PipelineTests.test_final_briefing_rewrites_closing_plain_data_gap_before_preview: OK
python -m unittest tests.test_phase5_pipeline tests.test_telegram_renderer tests.test_quality_gate tests.test_telegram_sender: OK
python -m unittest: 316/316 OK
python -m market_briefing validate-samples: OK
python -m market_briefing eval-report: 70/70
python -m market_briefing collector-secrets --env-file .env: 20/20 ready
```

Deployment:

```text
image: asia-northeast3-docker.pkg.dev/marketsignalnote-v2/market-briefing/market-briefing-system-v2:phase15aq-closing-gap-fix-20260707
build_id: 32609eb1-835a-4f76-961d-66472f9aa451
digest: sha256:277f3026e60c1e027a13c20c4d422e8fe64af89500c660bc9f89f8073daadb0e
all 9 Cloud Run Jobs updated to the new image.
all 9 Cloud Run Jobs remained/restored to TELEGRAM_MODE=dry_run, LLM_RUN_CALL_BUDGET=2, LLM_TIMEOUT_SECONDS=60, no --confirm-live-send.
```

Closing provider smoke:

```text
execution: market-briefing-closing-briefing-t5wr7
llm_mode: live
telegram_mode: dry_run
llm_run_call_budget: 8
status: completed
quality_score: 100
professional_quality_score: 100
delivery_decision: send
dispatch_decision: ready_to_send
api_call_performed: false
forbidden scan: 데이터 공백/데이터 없음/자료 없음/확인 필요/확인 불가/공식 데이터 부족/매수 추천/매도 추천/목표가/손절가 all absent
```

Next decision:

```text
Core 3 steady-state live is still not promoted.
Generate and register the next controlled core 3 limited live observation after the closing smoke PASS.
```

## 2026-07-08 Controlled Observation Plan

A new controlled V2 core 3 limited scheduled live observation was prepared after the Phase 15AQ closing smoke passed.

Plan:

```text
report_json: outputs/phase15ae_limited_live_rollout/2026-07-08/phase15ae_limited_live_rollout_plan.json
report_md: outputs/phase15ae_limited_live_rollout/2026-07-08/phase15ae_limited_live_rollout_plan.md
overall_status: NEEDS_OPERATOR_APPROVAL
evidence_ready: true
target_job_count: 3
target briefings: morning_intraday_briefing, afternoon_briefing, closing_briefing
telegram_api_execution_by_cli: false
gcp_execution_by_cli: false
broad_live_telegram_closed: true
```

Precheck:

```text
gcloud_15ae_precheck.dry_run.ps1: PASS
target 3 Cloud Run env/secret/args guards: PASS
non-target 6 dry-run env/args guards: PASS
all Scheduler jobs: ENABLED
```

Windows Task Scheduler registration:

```text
task_path: \MarketSignalNoteV2\
Phase15AE-20260708-1030-IsolateTargetsLive: Ready, next run 2026-07-08 10:30 KST
Phase15AE-20260708-1035-MonitoringGuard: Ready, next run 2026-07-08 10:35 KST
Phase15AE-20260708-1635-FetchVerifyRestore: Ready, next run 2026-07-08 16:35 KST
Phase15AE-20260708-1705-RestoreFailsafe: Ready, next run 2026-07-08 17:05 KST
```

Current safety state after registration:

```text
all 9 Cloud Run Jobs use image tag phase15aq-closing-gap-fix-20260707
all 9 Cloud Run Jobs: TELEGRAM_MODE=dry_run
all 9 Cloud Run Jobs: LLM_RUN_CALL_BUDGET=2
all 9 Cloud Run Jobs: LLM_TIMEOUT_SECONDS=60
all 9 Cloud Run Jobs: --confirm-live-send absent
```

Next required check:

```text
After 2026-07-08 17:05 KST, run the 2026-07-08 Windows task status script.
Then review the generated Phase 15AE verification report and restore state.
If this observation passes, decide whether to run one more controlled observation or promote core 3 steady-state live.
```

## 2026-07-08 Result

The controlled V2 core 3 limited scheduled live observation did not pass.

Verification report:

```text
report_json: outputs/phase15ae_limited_live_rollout/2026-07-08/phase15ae_limited_live_rollout_verification_report.json
report_md: outputs/phase15ae_limited_live_rollout/2026-07-08/phase15ae_limited_live_rollout_verification_report.md
overall_status: FAIL
target_count: 3
target_pass_count: 1
telegram_api_call_performed_count: 1
live_send_confirmed_count: 1
sent_attempt_count: 3
non_target_live_send_count: 0
scheduled_telegram_mode_mismatch_count: 0
scheduled_llm_budget_mismatch_count: 0
target_runtime_config_mismatch_count: 0
broad_live_telegram_closed: true
verification_calls_telegram_api: false
```

Target results:

```text
morning_intraday_briefing: FAIL, repair_required, live, budget 8, blocked before Telegram API call
afternoon_briefing: PASS, completed, live, budget 8, sent, live confirmed, attempts 3
closing_briefing: FAIL, repair_required, live, budget 8, blocked before Telegram API call
```

Failure classification:

```text
The live rollout isolation, target runtime update, non-target guard, and restore flow worked.
morning_intraday_briefing was blocked by Quality Gate because final subscriber-facing text exposed an unverified-event handling problem.
The generated review instruction also suggested phrases such as "확인 필요", which must not be exposed directly to subscribers.
closing_briefing passed the safety Quality Gate, but analyst_review failed with professional_quality_score 82.
closing issue codes: TEMPLATE_LIKE_PHRASING, LACKS_SPECIFIC_NUMBERS, UNBALANCED_SCENARIOS.
```

Safety state:

```text
afternoon_briefing was the only live Telegram send.
morning_intraday_briefing and closing_briefing were correctly blocked before Telegram API call.
non-target live send count remained 0.
16:35 fetch/verify/restore returned LastTaskResult 1 because verification failed.
16:35 restore step finished with exit code 0.
17:05 restore failsafe finished with exit code 0.
all 9 Cloud Run Jobs restored to TELEGRAM_MODE=dry_run
all 9 Cloud Run Jobs restored to LLM_RUN_CALL_BUDGET=2
all 9 Cloud Run Jobs restored to LLM_TIMEOUT_SECONDS=60
all 9 Cloud Run Jobs have --confirm-live-send absent
all 9 Scheduler jobs are ENABLED
```

Next decision:

```text
Do not promote core 3 steady-state live yet.
Fix morning_intraday unverified-event final wording so internal confirmation status is translated into professional subscriber language.
Fix analyst review rewrite guidance so it does not recommend direct labels such as "확인 필요" in final text.
Strengthen closing_briefing final writing/review guidance to include specific verified scale, sharper closing-market conclusion, and differentiated base/risk scenarios.
Run targeted dry-run/provider smokes for morning_intraday_briefing and closing_briefing before another limited live observation.
```

## Phase 15AR Morning/Closing Review Guard Fix

Fix scope:

```text
final_writer now rewrites clear Korean unverified-event phrases before Telegram rendering.
Covered phrases include "공식 확인 전 단계", "미확정 재료", "추가 확인 중", and "verification".
The rewrite converts those labels into professional market-verification wording such as 거래대금 반응으로 검증할 관찰 재료.
analyst_review prompt now forbids recommending subscriber-facing labels such as "확인 필요" or "추가 확인 중".
analyst_review now treats LACKS_SPECIFIC_NUMBERS as a false-positive only when verified_facts has no numeric_values.
analyst_review now treats UNBALANCED_SCENARIOS as a false-positive only when distinct base/risk scenarios and checkpoints are already present.
```

Local verification:

```text
python -m unittest tests.test_phase5_pipeline.Phase5PipelineTests.test_final_briefing_rewrites_morning_intraday_unverified_event_language: OK
python -m unittest tests.test_phase5_pipeline.Phase5PipelineTests.test_analyst_review_prompt_forbids_raw_confirmation_label_recommendations: OK
python -m unittest tests.test_phase5_pipeline.Phase5PipelineTests.test_closing_review_false_positive_does_not_force_missing_numbers: OK
python -m unittest tests.test_phase5_pipeline tests.test_llm_routing tests.test_quality_gate tests.test_telegram_sender: 114/114 OK
python -m unittest: 319/319 OK
python -m market_briefing validate-samples: OK
python -m market_briefing eval-report: 70/70
python -m market_briefing collector-secrets --env-file .env: 20/20 ready
```

Next decision:

```text
Deploy a new dry_run Cloud Run image from this fix.
Run targeted provider smoke for morning_intraday_briefing and closing_briefing with TELEGRAM_MODE=dry_run.
Only if both smokes are completed and ready_to_send should another controlled core 3 limited live observation be generated.
Broad scheduled Telegram live remains closed.
```
