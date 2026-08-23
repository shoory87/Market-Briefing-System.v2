# PLANS.md

## Active Completion Plan 2026-07-22

```text
[x] build and deploy the safe-baseline fallback image to 9 Jobs
[x] post-deployment safe runtime guard PASS 9/9
[x] run one approved closing provider smoke with Telegram dry_run
[x] classify smoke failure as internal budget exhaustion, not provider quota
[x] apply one repair-capable 10-call budget contract to Phase 15AZ and 15BA
[x] regenerate both plans and pass read-only runtime/precheck validation
[x] run the separately approved budget-10 closing provider smoke
[x] classify the result: repair completed within budget, then source lock blocked a new marketless flow claim
[x] add closing-repair grounding regression and exact-artifact provider-free replay
[x] generate the immutable repair-grounding image deployment plan and pass 9/9 read-only precheck
[x] build and deploy `phase15bb-closing-repair-grounding-20260722-r2`
[x] verify 9/9 Jobs on the immutable image with sample/budget2/Telegram dry_run
[x] rerun one closing-only budget-10 provider smoke on the new image
[x] classify the result: grounding passed, but the live repair was content-no-op and analyst review remained 85
[x] add repair-effectiveness, exact duplicate cleanup, and reviewer truncation false-positive guards
[x] exact-artifact replay: duplicate true to false, analyst review 85 to 88, issue codes 3 to 0
[x] generate the immutable editorial-repair deployment plan and pass 9/9 read-only precheck
[x] build/deploy `phase15bb-closing-editorial-repair-20260722-r3`
[x] verify 9/9 Jobs on the editorial-repair image with sample/budget2/Telegram dry_run
[x] closing provider smoke on editorial-repair image reached final writer; primary source-lock rejection plus Gemini HTTP 503 classified
[x] add smoke-only max retries 1, restore retries 0, and accurate error-call reporting
[x] generate r4 provider-resilience image plan and pass 9/9 read-only precheck
[x] build/deploy `phase15bb-closing-provider-resilience-20260722-r4`
[x] verify r4 on 9/9 Jobs with sample/budget2/retries0/Telegram dry_run
[x] pass one r4 closing-only provider smoke at quality/professional/analyst 98/98/92
[x] validate 9 schemas, source/liquidity locks, duplicate checks, Telegram dry_run, and 36-file GCS output
[x] classify KRX HTTP 403 gaps and confirm KIS official API alternatives supplied quote and 12 liquidity records
[x] fix the multi-market program direction summary overwrite and pass 566/566 regression
[x] build/deploy the program-direction consistency fix image and pass 9/9 runtime guard
[x] harden the Cloud Tasks scheduled contract to budget10/retries1 and safe retries0
[x] pass 570/570 regression after scheduled-contract and closeout hardening
[x] guarantee task/Scheduler/IAM cleanup and retries0 evidence even after strict failure
[x] generate the 2026-07-23 closing-only plan and pass script/current-state prechecks
[x] refuse the expired 2026-07-23 candidate without any GCP mutation
[x] generate the 2026-07-24 candidate and pass 13/13 script plus 9/9 runtime prechecks
[x] create the approved 2026-07-24 closing-only Cloud Tasks scheduled rerun
[x] register the 16:45 KST automatic strict closeout and cleanup heartbeat
[x] strictly verify the 2026-07-24 scheduled closing namespace
[x] produce Phase 15BB closeout PASS with safe runtime 9/9
[ ] run Phase 15BC batches 1-3 and aggregate 9/9
[x] Phase 15BD approval-gated core 3 rollout planner
[ ] controlled Telegram rollout approval
[~] Dashboard V1 local implementation and mobile/desktop QA complete; deployment pending
[ ] Phase 17 production closeout
```

Current safety boundary: all nine base Jobs stay
`sample / budget2 / retries0 / Telegram dry_run`. Closing provider smoke,
bounded retries, GCS verification, and safe restore are covered by the active
standing approval. A new scheduled one-shot still requires explicit approval
because it changes Scheduler/Cloud Tasks state.

Dashboard progress:

```text
[x] Stage 1 typed manifest model
[x] Stage 1 GCS read-only reader and repository
[x] actual GCS compatibility verification: 10/10 namespaces parsed
[x] Stage 2 FastAPI/Jinja overview and run detail
[~] Stage 3 action center, safe profiles, Cloud Run/audit adapters complete; runtime enablement pending
[x] Stage 4 seven-day history, 60-second cache, stale fallback, and safe final-text comparison
[~] Stage 4 responsive/browser QA complete; deployment security/performance pending
[~] Stage 5 read-only Cloud Run/IAP deployment plan and signed identity guard complete; execution pending
```

## Current Completion Plan 2026-07-21

```text
[~] Phase 15BB runtime failure 분류·cleanup·local fix 완료, 수정 이미지 재검증 대기
[x] Phase 15BC 9종 통합 dry-run campaign 도구 구현
[x] Phase 15BC live source input 9/9 재생성 및 preflight PASS
[x] Phase 15BC saved-batch aggregate closeout provenance hard gate
[ ] Phase 15BC 실제 3개 provider batch와 aggregate 판정
[ ] Phase 15BD 제한 production Telegram rollout과 3영업일 안정화
[ ] Phase 16 Dashboard V1 사용자 승인·구현·배포·QA
[ ] Phase 17 production closeout
```

상세 완료 기준은 `FINAL_COMPLETION_CHECKLIST.md`를 우선한다.

## Phase 15 Current Plan

Durable delivery storage before scheduled Telegram live:

```text
[x] Pause Cloud Scheduler during Phase 15 development to avoid live collector/LLM quota drift.
[x] Restore readable README, AGENTS, PROJECT_GUIDELINES, and DELIVERY_SCHEDULE.
[x] Add scheduled-briefing-job env fallback regression test.
[x] Add durable idempotency store interface.
[x] Add file-backed idempotency store for tests/local simulation.
[x] Add GCS-backed idempotency store skeleton using GCS JSON API.
[x] Wire Telegram sender to claim durable idempotency before live API call.
[x] Create/select GCS bucket for idempotency and output artifacts.
[x] Grant Cloud Run runtime service account bucket object access.
[x] Redeploy Cloud Run Jobs with TELEGRAM_IDEMPOTENCY_STORE=gcs.
[x] Run Cloud Run dry-run smoke after redeploy.
[x] Add durable output artifact upload for scheduled_job_run_manifest and briefing outputs.
[x] Redeploy Cloud Run Jobs with DURABLE_OUTPUT_STORE=gcs.
[x] Verify durable output GCS manifest from Cloud Run not-due smoke.
[x] Run one limited scheduled Telegram live smoke.
[x] Verify GCS idempotency duplicate blocking from Cloud Run.
[x] Add execution-scoped durable output namespace to prevent rerun overwrite.
[x] Generate Phase 15E Scheduler resume plan and guard scripts.
[x] Verify status script: all Scheduler jobs paused and all Cloud Run env guards pass.
[x] Operator approval to run dry-run Scheduler resume script.
[x] Run dry-run Scheduler resume script.
[x] Verify post-resume Scheduler status.
[x] Generate Phase 15G first-window monitoring plan and read-only scripts.
[x] Run pre-window monitoring check.
[x] Add Phase 15H downloaded manifest verifier.
[x] Run Phase 15H verifier in pre-window state.
[x] Add Phase 15I pre-live security gate.
[x] Run Phase 15I in current pre-live state.
[x] Run Phase 15T network-error hardening and redeploy all 9 Cloud Run Jobs.
[x] Run one controlled afternoon_briefing end-to-end Cloud Run dry-run with temporary budget 8.
[x] Restore afternoon_briefing LLM_RUN_CALL_BUDGET to 2 after the smoke.
[x] Run Phase 15H strict verification for the afternoon_briefing smoke.
[x] Run Phase 15I pre-live security gate for the afternoon_briefing smoke.
[x] Run one controlled closing_briefing end-to-end Cloud Run dry-run with temporary budget 8.
[x] Restore closing_briefing LLM_RUN_CALL_BUDGET to 2 after the smoke.
[x] Run Phase 15H strict verification for the closing_briefing smoke.
[x] Run Phase 15I pre-live security gate for the closing_briefing smoke.
[x] Run afternoon_intraday_briefing as a third one-briefing Cloud Run dry-run target.
[x] Harden afternoon_intraday template_like_output false-positive handling.
[x] Build and deploy the Phase 15W hardened image to all 9 Cloud Run Jobs.
[x] Rerun afternoon_intraday_briefing after the hardening.
[x] Restore all Cloud Run Jobs to TELEGRAM_MODE=dry_run and LLM_RUN_CALL_BUDGET=2.
[ ] Monitor 2026-06-14 07:40 KST weekend_news_briefing scheduled dry-run.
[ ] Monitor 2026-06-14 20:00 KST weekly_strategy_report scheduled dry-run.
[ ] Rerun Phase 15H with --strict-after-window after both scheduled windows.
[ ] Rerun Phase 15I after Phase 15H strict PASS.
[x] Run a second single-briefing Cloud Run dry-run confirmation before any broad live decision.
[x] Decide whether to run one more single-briefing confirmation or a limited multi-briefing dry-run batch.
[x] Generate a provider-safe next rerun plan from the latest Phase 15W provider-blocked report.
[x] Wait for provider reset and rerun afternoon_intraday_briefing once.
[x] If work must continue before provider reset, use sample/no-network verification instead of live LLM Cloud Run execution.
[x] Generate Phase 15AA broad live approval checklist from the current PASS evidence.
[x] Generate Phase 15AB limited scheduled dry-run batch plan for 2026-06-19.
[x] Run Phase 15AB precheck script before the target windows.
[x] Run Phase 15AB isolate-targets operator script only after confirming the precheck.
[x] Run Phase 15AB pre-window monitoring/fetch check.
[x] Run Phase 15H non-strict pre-window verification for Phase 15AB.
[x] Run Phase 15I pre-window security gate for Phase 15AB.
[x] Monitor Phase 15AB target windows after 2026-06-19 10:40/12:30/16:20 KST and fetch GCS manifests.
[x] Run Phase 15H strict verification for Phase 15AB after the target windows.
[x] Run Phase 15I security gate for Phase 15AB after strict Phase 15H.
[x] Run Phase 15AB restore script after the batch window.
[x] Generate provider-safe rerun plan for the Phase 15AB afternoon_briefing provider limit block.
[x] Wait for provider reset and rerun afternoon_briefing only.
[x] Run Phase 15AC strict Phase 15H after afternoon_briefing rerun.
[x] Run Phase 15AC Phase 15I after strict Phase 15H PASS.
[x] Confirm post-rerun runtime remains Scheduler ENABLED, TELEGRAM_MODE=dry_run, LLM_RUN_CALL_BUDGET=2.
[x] Generate Phase 15AD limited Telegram live canary plan for morning_intraday_briefing on 2026-06-22.
[x] Run Phase 15AD precheck script before live canary execution.
[x] Classify failed Phase 15AD operator attempt jx78f and confirm no Telegram API call was made.
[x] Bind TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID Secret Manager env vars to the target Cloud Run Job.
[x] Harden Phase 15AD precheck to require Telegram secret env bindings, not only enabled secret versions.
[x] Add Phase 15AD operator cutoff-time guard before the live canary execute command.
[x] Replace stale Phase 15H/15I post-canary guidance with phase15ad-live-canary-verification.
[x] Harden Phase 15AD Telegram manifest matching by scheduled/durable execution namespace.
[x] Bind TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID Secret Manager env refs to all 9 Cloud Run Jobs.
[x] Explicitly approve and run the Phase 15AD operator live canary script for the single target.
[x] Fetch Phase 15AD canary manifests and run phase15ad-live-canary-verification after the canary.
[x] Generate Phase 15AE limited scheduled live rollout plan for the three core briefings on 2026-06-23.
[x] Run Phase 15AE precheck script before any limited live rollout.
[x] Explicitly approve and run the Phase 15AE isolate-targets-live operator script.
[x] Monitor Phase 15AE target windows and fetch manifests.
[x] Run phase15ae-limited-live-rollout-verification --strict-after-rollout.
[x] Run Phase 15AE restore script and confirm all jobs are back to dry_run defaults.
[x] Add Phase 15AE rollout-state guard fix pack after the failed scheduled live attempt.
[x] Generate the next guarded limited live rerun plan for 2026-06-24.
[x] Run the 2026-06-24 Phase 15AE read-only precheck.
[x] Register Windows Task Scheduler automation for 2026-06-24 Phase 15AE.
[x] Let the registered 2026-06-24 10:30 Windows task run the guarded isolate-targets-live operator script.
[x] Confirm the registered 2026-06-24 10:35 Windows task runs the monitoring guard before the first target window.
[x] Monitor Phase 15AE 2026-06-24 target windows and fetch manifests.
[x] Run phase15ae-limited-live-rollout-verification --strict-after-rollout for 2026-06-24.
[x] Run Phase 15AE 2026-06-24 restore script and confirm all jobs are back to dry_run defaults.
[x] Add Phase 15AE confirm-live-send args fix pack after the 2026-06-24 policy block.
[x] Generate the next guarded limited live rollout plan from the updated confirm-live-send args code.
[x] Register Windows Task Scheduler automation for the 2026-06-26 guarded limited live rollout after explicit approval.
[x] Let the registered 2026-06-26 Windows tasks run.
[x] Check the 2026-06-26 Windows task status after the rollout window.
[x] Verify Phase 15AE 2026-06-26 limited scheduled live rollout PASS.
[x] Decide to run one more core 3 live day before core 3 steady-state scheduled live.
[x] Generate Phase 15AE guarded limited live rollout plan for 2026-06-29.
[x] Register Windows Task Scheduler automation for the 2026-06-29 core 3 live day.
[x] Run post-registration review-work for the 2026-06-29 plan and identify Windows safety blockers.
[x] Unregister the existing 2026-06-29 Windows tasks before applying the safety fix pack.
[x] Add Phase 15AE Windows safety fix pack: full-date manifest fetch, non-target env/args guards, wrapper exit-code propagation, and late-run guard.
[x] Regenerate the 2026-06-29 Phase 15AE plan from the safety fix pack.
[x] Re-register the 2026-06-29 Windows Task Scheduler automation.
[x] Let the registered 2026-06-29 Windows tasks run.
[x] Check the 2026-06-29 Windows task status after the rollout window.
[x] Verify Phase 15AE 2026-06-29 limited scheduled live rollout result.
[x] Add Phase 15AF provider/quality resilience fix pack after 2026-06-29 provider failures.
[x] Build and deploy the Phase 15AF image to Cloud Run with all jobs staying dry_run/budget2 by default.
[x] Run one controlled morning_intraday_briefing dry-run provider smoke after Phase 15AF deploy.
[x] Run one controlled afternoon_briefing dry-run provider smoke after provider capacity is available.
[x] Add Phase 15AE target live script timeout hardening: LLM_TIMEOUT_SECONDS=120 for target jobs and restore to 60.
[x] Generate Phase 15AG provider capacity decision report from Phase 15AF smoke evidence.
[x] Generate the next guarded limited live rollout plan for 2026-06-30.
[x] Run the 2026-06-30 Phase 15AE read-only precheck.
[x] Register Windows Task Scheduler automation for the 2026-06-30 guarded limited live rollout.
[x] Let the registered 2026-06-30 Windows tasks run.
[x] Check the 2026-06-30 Windows task status after the rollout window.
[x] Verify Phase 15AE 2026-06-30 limited scheduled live rollout result.
[x] Add Phase 15AH/15AI afternoon quality and Telegram manifest fix pack after the 2026-06-30 result.
[x] Generate the 2026-07-01 guarded core 3 retry plan after afternoon provider smoke PASS.
[x] Run the 2026-07-01 Phase 15AE read-only precheck.
[x] Register Windows Task Scheduler automation for the 2026-07-01 guarded limited live rollout.
[x] Let the registered 2026-07-01 Windows tasks run.
[x] Check the 2026-07-01 Windows task status after the rollout window.
[x] Verify Phase 15AE 2026-07-01 limited scheduled live rollout PASS.
[x] Decide to run one more core 3 live observation day before steady-state core 3 live.
[x] Generate the 2026-07-02 guarded core 3 stability rerun plan.
[x] Run the 2026-07-02 Phase 15AE read-only precheck.
[x] Register Windows Task Scheduler automation for the 2026-07-02 guarded limited live rollout.
[ ] Let the registered 2026-07-02 Windows tasks run.
[ ] Check the 2026-07-02 Windows task status after the rollout window.
[ ] Verify Phase 15AE 2026-07-02 limited scheduled live rollout result.
[ ] Decide whether core 3 steady-state scheduled live is acceptable.
[ ] Broad scheduled Telegram live decision.
[x] Verify the 2026-07-10 core 3 limited live rollout: morning_intraday and afternoon sent; closing blocked by live analyst review.
[x] Confirm the 2026-07-10 closing failure was a direction contradiction, not a provider limit.
[x] Implement Phase 15AT closing direction-aware normalization.
[x] Implement one bounded facts-locked regular live repair cycle.
[x] Preserve initial analyst review and regular repair manifest when repair runs.
[x] Run the original 2026-07-10 closing input through a local live provider smoke with no Telegram API call.
[x] Build and deploy the Phase 15AT r8 image with all 9 Cloud Run Jobs remaining dry_run/budget2.
[x] Run Cloud Run closing_briefing provider smokes with Telegram dry_run; confirm source-lock, repair fallback, and safe provider-limit failure.
[ ] Decide whether a closing-only limited live canary is required.
[ ] Reconsider core 3 steady-state live only after the closing canary decision.
```

Current GCP scheduler status:

```text
Cloud Scheduler jobs exist and are ENABLED.
Cloud Run Jobs are redeployed with TELEGRAM_MODE=dry_run,
TELEGRAM_IDEMPOTENCY_STORE=gcs, and DURABLE_OUTPUT_STORE=gcs.
All 9 Cloud Run Jobs have TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID Secret Manager env refs bound.
Latest Phase 15AD precheck script passed the target env guard and Telegram secret binding guard.
Phase 15AD deliberate live canary execution: market-briefing-morning-intraday-briefing-49wcn completed.
Phase 15AD verifier: PASS, live_send_confirmed true, Telegram API call observed from manifests 1, sent_attempt_count 2.
The 2026-06-22 morning_intraday GCS prefix still contains prior jx78f/znlvh artifacts for audit; the verifier matched the 49wcn execution namespace.
Phase 15AE limited live rollout plan: outputs/phase15ae_limited_live_rollout/2026-06-23/phase15ae_limited_live_rollout_plan.json.
Phase 15AE result: NEEDS_OPERATOR_APPROVAL, evidence_ready true, target_job_count 3, target briefings morning_intraday_briefing/afternoon_briefing/closing_briefing, CLI GCP execution false, Telegram API execution false.
Phase 15AE precheck: PASS. Target 3 Cloud Run env guards passed, Telegram secret binding guards passed, target schedulers ENABLED.
Phase 15AE isolate-targets-live operator script: executed. Target 3 Cloud Run Jobs are TELEGRAM_MODE=live and LLM_RUN_CALL_BUDGET=8; non-target 6 Scheduler jobs are PAUSED.
Latest durable output smoke execution: market-briefing-morning-intraday-briefing-9q7qh.
Verified GCS prefix: gs://marketsignalnote-v2-briefing-artifacts/scheduled_outputs/2026-06-13/morning_intraday_briefing/
Latest limited live smoke execution: market-briefing-phase15d-live-smoke-l8hxv.
Duplicate block execution: market-briefing-phase15d-live-smoke-dhdrp.
Run-scoped artifact image digest: sha256:b5d80d1c0c37f5ccd8a34f96b9183a4e8d6c13ea4b516313a73401383ccb625a.
Phase 15E resume plan: outputs/phase15e_scheduler_resume_plan/2026-06-13/phase15e_scheduler_resume_plan.json.
Phase 15E status check: 9/9 Scheduler PAUSED, 9/9 Cloud Run env guard passed.
Phase 15F resume execution: 9/9 Scheduler ENABLED.
Phase 15F calendar gate check: 2026-06-13 due jobs 0; 2026-06-14 due jobs weekend_news_briefing and weekly_strategy_report.
Phase 15G monitoring plan: outputs/phase15g_first_window_monitoring/2026-06-14/phase15g_first_window_monitoring_plan.json.
Phase 15G pre-window check: target Scheduler jobs ENABLED, 2026-06-14 GCS artifacts pending as expected.
Phase 15H verifier: outputs/phase15h_first_window_verification/2026-06-14/phase15h_first_window_verification_report.json.
Phase 15H pre-window result: NEEDS_REVIEW because scheduled/durable manifests are not created yet; Telegram API call count remains 0.
Phase 15I security gate: outputs/phase15i_pre_live_security_gate/2026-06-14/phase15i_pre_live_security_gate_report.json.
Phase 15I current result: NEEDS_REVIEW, secret finding count 0, broad_live_ready false because Phase 15H is not PASS yet.
Phase 15T deployment image digest: sha256:8e61e644b1c6651458a6a76e85f153f56fa0aa09f1a919dd200b0d208ce8546c.
Phase 15U afternoon smoke execution: market-briefing-afternoon-briefing-9cxdt.
Phase 15U result: Cloud Run completed, durable output completed, Telegram dry_run ready_to_send, api_call_performed false.
Phase 15U quality/professional/analyst_review scores: 94/98/94.
Phase 15U Phase 15H strict result: PASS.
Phase 15U Phase 15I result: PASS, secret finding count 0, broad_live_ready true.
Phase 15V closing smoke execution: market-briefing-closing-briefing-qx8bt.
Phase 15V result: Cloud Run completed, durable output completed, Telegram dry_run ready_to_send, api_call_performed false.
Phase 15V quality/professional scores: 97/97.
Phase 15V Phase 15H strict result: PASS.
Phase 15V Phase 15I result: PASS, secret finding count 0, broad_live_ready true.
Phase 15W initial afternoon_intraday smoke execution: market-briefing-afternoon-intraday-briefing-s6t78.
Phase 15W initial result: Cloud Run failed because GitHub fallback analysis self-flagged template_like_output=true after Gemini 503.
Phase 15W hardening image digest: sha256:5b750e2c4ed10fd67a14a7f6e17154cbb9f5ab6cf3c7b3bc25ea46d6269a4fb1.
Phase 15W after-fix execution: market-briefing-afternoon-intraday-briefing-xzpqs.
Phase 15W after-fix result: analysis/memo/final fallback reached success, analyst_review blocked by GitHub 429 and Gemini cooldown.
Phase 15W Phase 15H result: NEEDS_REVIEW, provider_limit_blocked_count 1, Telegram API call count 0.
Phase 15W Phase 15I result: NEEDS_REVIEW, secret finding count 0, broad_live_ready false.
Phase 15X provider-safe next plan: outputs/phase15x_provider_safe_next_plan/2026-06-18/phase15l_provider_rerun_plan.json.
Phase 15X result: NEEDS_OPERATOR_ACTION, provider_blocked_count 1, recommended_first_job afternoon_intraday_briefing, ready_to_run_now false.
Phase 15X decision: do not execute more live LLM Cloud Run jobs until provider reset; broad live remains closed.
Phase 15Y sample/no-network verification: outputs/phase15y_no_network_verification_final/2026-06-18.
Phase 15Y result: 8 completed regular/sample outputs, after_hours correctly skipped as do_not_send, Telegram API call count 0.
Phase 15Z afternoon_intraday provider-reset rerun: first run reached live LLM but failed quality at 82/82 due weak industry linkage; after prompt/normalization/final-contract hardening and redeploy, execution market-briefing-afternoon-intraday-briefing-x6lp5 completed.
Phase 15Z result: quality/professional/analyst_review scores 94/95/95, Telegram dry_run ready_to_send, api_call_performed false, Phase 15H strict PASS, Phase 15I PASS.
Phase 15AA approval checklist: outputs/phase15aa_live_approval_checklist/2026-06-18/phase15aa_live_approval_checklist.json.
Phase 15AA result: NEEDS_OPERATOR_APPROVAL, evidence_ready true, 5/5 checks PASS, Telegram API execution false, live_transition_allowed_by_this_report false.
Phase 15AB limited scheduled dry-run batch plan: outputs/phase15ab_limited_scheduled_dry_run_batch/2026-06-19/phase15ab_limited_scheduled_dry_run_batch.json.
Phase 15AB result: PASS plan only; target briefings morning_intraday_briefing, afternoon_briefing, closing_briefing; estimated max provider calls 24; CLI GCP execution false; Telegram API execution false.
Phase 15AB precheck: PASS; target 3 Cloud Run Jobs passed dry_run/gcs/LLM_RUN_CALL_BUDGET=2 guards before isolation.
Phase 15AB isolate-targets operator script: executed after 2026-06-18 20:56 KST. Target schedulers are ENABLED; non-target schedulers are PAUSED.
Phase 15AB current target env: morning_intraday_briefing, afternoon_briefing, closing_briefing all TELEGRAM_MODE=dry_run, LLM_RUN_CALL_BUDGET=8, DURABLE_OUTPUT_STORE=gcs, TELEGRAM_IDEMPOTENCY_STORE=gcs.
Phase 15AB pre-window monitoring/fetch: run from user-provided log in C:\Users\kimse\Desktop\2.md; no 2026-06-19 GCS artifacts yet, expected before target windows.
Phase 15AB pre-window Phase 15H: NEEDS_REVIEW, job_count 3, missing scheduled/durable manifests 3/3, Telegram API call count 0, strict_after_window false.
Phase 15AB pre-window Phase 15I: NEEDS_REVIEW, secret finding count 0, broad_live_ready false because Phase 15H is not strict PASS yet.
Phase 15AB after-window monitoring/fetch: fetched scheduled and durable manifests for all 3 target jobs.
Phase 15AB strict Phase 15H: NEEDS_REVIEW, status_counts PASS 2 / NEEDS_REVIEW 1 / FAIL 0, provider_limit_blocked_count 1, Telegram API call count 0.
Phase 15AB strict details: morning_intraday_briefing PASS, closing_briefing PASS, afternoon_briefing NEEDS_REVIEW because rate_limited blocked generation before send_telegram.
Phase 15AB Phase 15I after strict check: NEEDS_REVIEW, secret finding count 0, broad_live_ready false.
Phase 15AB restore: completed; all 9 Scheduler jobs ENABLED again; target 3 Cloud Run Jobs restored to TELEGRAM_MODE=dry_run, LLM_RUN_CALL_BUDGET=2, DURABLE_OUTPUT_STORE=gcs, TELEGRAM_IDEMPOTENCY_STORE=gcs.
Phase 15AC provider-safe rerun plan: outputs/phase15ac_afternoon_provider_rerun_plan/2026-06-19/phase15l_provider_rerun_plan.json.
Phase 15AC result: NEEDS_OPERATOR_ACTION, provider_blocked_count 1, recommended_first_job afternoon_briefing, Telegram API execution false.
Phase 15AC afternoon rerun: executed Cloud Run job market-briefing-afternoon-briefing with --date-kst 2026-06-19, TELEGRAM_MODE=dry_run, execution-level LLM_RUN_CALL_BUDGET=8. Execution market-briefing-afternoon-briefing-2qspf completed successfully.
Phase 15AC rerun trace: 4 LLM calls, Gemini primary success for generation steps, GitHub Models review success, provider_limit_blocked_count 0.
Phase 15AC strict Phase 15H: PASS, status_counts PASS 3 / NEEDS_REVIEW 0 / FAIL 0, Telegram API call count 0, provider_limit_blocked_count 0.
Phase 15AC Phase 15I: PASS, secret finding count 0, broad_live_ready true. This still does not enable broad live without explicit operator approval.
Phase 15AC runtime verification: all 9 Scheduler jobs ENABLED; target Cloud Run Jobs remain TELEGRAM_MODE=dry_run, LLM_RUN_CALL_BUDGET=2, DURABLE_OUTPUT_STORE=gcs, TELEGRAM_IDEMPOTENCY_STORE=gcs.
Phase 15AD limited Telegram live canary plan: outputs/phase15ad_live_canary_plan/2026-06-22/phase15ad_live_canary_plan.json.
Phase 15AD result: NEEDS_OPERATOR_APPROVAL, evidence_ready true, target morning_intraday_briefing at 10:40 KST, CLI GCP execution false, Telegram API execution false.
Phase 15AD scripts: precheck/fetch/monitoring are dry-run/read-only; execute script is operator_run and requires explicit approval before any Telegram live send.
Phase 15AD precheck: PASS from operator output; Cloud Run env guard passed, Scheduler ENABLED, Telegram secret versions present, and no 2026-06-22 GCS artifacts yet as expected before the canary.
Phase 15AD verification correction: post-canary verification now uses phase15ad-live-canary-verification because Phase 15H/15I are dry-run/pre-live gates and would reject the intentional live Telegram API call.
Phase 15AD first operator attempt: execution market-briefing-morning-intraday-briefing-jx78f failed with scheduled status blocked.
Phase 15AD first attempt result: pipeline quality/professional scores 94/95, delivery_decision send, durable_output completed, but Telegram send was blocked_by_policy before API call.
Phase 15AD first attempt root cause: TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID Secret Manager versions existed, but the Cloud Run Job did not have those secret env vars bound.
Phase 15AD first attempt Telegram proof: telegram_send_manifest send_mode live, dispatch_status blocked, api_call_performed false, attempt_count 0, missing_secret.
Phase 15AD runtime fix: target Cloud Run Job market-briefing-morning-intraday-briefing now has TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID secretRef bindings while default TELEGRAM_MODE remains dry_run and LLM_RUN_CALL_BUDGET remains 2.
Phase 15AD hardened precheck: regenerated and rerun; env guard PASS and Telegram secret binding guard PASS.
Phase 15AD rerun rule: do not rerun live canary early. Prefer 2026-06-22 after the 10:30 KST cutoff and after the automatic 10:40 dry-run window settles, or pause/coordinate Scheduler deliberately.
Phase 15AD deliberate canary: executed after the 2026-06-22 10:30 KST cutoff. Execution market-briefing-morning-intraday-briefing-49wcn completed successfully.
Phase 15AD post-canary verification: PASS. scheduled/durable/telegram manifests found, Telegram send_mode live, dispatch_status sent, api_call_performed true, live_send_confirmed true, sent_attempt_count 2.
Phase 15AD safety boundary: verifier did not call Telegram; broad scheduled Telegram live remains closed.
Phase 15AE limited scheduled live rollout plan: generated for 2026-06-23, target 3, estimated max provider calls 24, operator approval required.
Phase 15AE generated scripts: precheck is read-only, isolate-targets-live is operator_run and mutates only target 3 to TELEGRAM_MODE=live while pausing non-target schedulers, restore returns target 3 to TELEGRAM_MODE=dry_run and LLM_RUN_CALL_BUDGET=2.
Phase 15AE precheck execution: completed. morning_intraday/afternoon/closing env guard PASS and Telegram secret binding guard PASS.
Phase 15AE isolate-targets-live execution: completed. morning_intraday/afternoon/closing are live with LLM_RUN_CALL_BUDGET=8; morning/afternoon_intraday/weekend_news/weekly/monthly/after_hours schedulers are PAUSED.
Phase 15AE safety boundary: operator script changed GCP Scheduler/Cloud Run state but did not call Telegram directly; broad scheduled Telegram live remains closed.
Phase 15AE scheduled live rollout result: FAIL. The three target scheduled executions ran with TELEGRAM_MODE=dry_run and LLM_RUN_CALL_BUDGET=2, not the intended live/budget 8 rollout state.
Phase 15AE Telegram result: Telegram API call count 0, live send confirmed 0, non-target live send 0.
Phase 15AE restore: completed. All 9 Scheduler jobs are ENABLED and all Cloud Run Jobs are back to TELEGRAM_MODE=dry_run, LLM_RUN_CALL_BUDGET=2.
Phase 15AE fix pack: generated scripts now re-check target live/budget state after mutation and during monitoring; verifier records scheduled_llm_budget_mismatch separately.
Phase 15AE guarded rerun plan for 2026-06-24: generated at outputs/phase15ae_limited_live_rollout/2026-06-24/phase15ae_limited_live_rollout_plan.json.
Phase 15AE 2026-06-24 precheck: PASS. Target 3 Cloud Run env guards passed and Telegram secret binding guards passed. No GCP mutation or Telegram API call was performed.
Phase 15AE 2026-06-24 Windows Task Scheduler automation: registered. Tasks are Ready for 10:30 isolate, 10:35 monitoring guard, 16:35 fetch/verify/restore, and 17:05 restore failsafe.
Phase 15AE 2026-06-24 scheduled execution: target 3 ran with TELEGRAM_MODE=live and LLM_RUN_CALL_BUDGET=8. Pipelines completed with delivery_decision send, but Telegram was blocked_by_policy because scheduled Cloud Run Job args did not include --confirm-live-send.
Phase 15AE 2026-06-24 Telegram result: api_call_performed 0, live_send_confirmed 0, non-target live send 0.
Phase 15AE 2026-06-24 restore: completed; restore failsafe also completed. All 9 Cloud Run Jobs are back to TELEGRAM_MODE=dry_run and LLM_RUN_CALL_BUDGET=2.
Phase 15AE confirm-live-send args fix pack: target live update now adds --confirm-live-send to scheduled job args; restore removes it; precheck/monitoring/restore guard the args state.
Phase 15AE next guarded plan: generated for 2026-06-26 at outputs/phase15ae_limited_live_rollout/2026-06-26/phase15ae_limited_live_rollout_plan.json.
Phase 15AE 2026-06-26 Windows Task Scheduler automation: registered after user approval. Tasks are Ready for 10:30 isolate, 10:35 monitoring guard, 16:35 fetch/verify/restore, and 17:05 restore failsafe.
Phase 15AE 2026-06-26 result: PASS. Target 3 scheduled live sends completed and were confirmed from manifests.
Phase 15AE 2026-06-26 Telegram result: api_call_performed_count 3, live_send_confirmed_count 3, sent_attempt_count 4, non_target_live_send_count 0.
Phase 15AE 2026-06-26 quality: morning_intraday 94/100, afternoon 94/98, closing 97/97.
Phase 15AE 2026-06-26 restore: completed. All 9 Cloud Run Jobs are back to TELEGRAM_MODE=dry_run, LLM_RUN_CALL_BUDGET=2, and no --confirm-live-send arg; all Scheduler jobs ENABLED.
Phase 15AE 2026-06-29 stability run: generated and registered. Windows tasks are Ready for 10:30 isolate, 10:35 monitoring guard, 16:35 fetch/verify/restore, and 17:05 restore failsafe.
Phase 15AE 2026-06-29 runtime before task execution: all 9 Cloud Run Jobs are TELEGRAM_MODE=dry_run, LLM_RUN_CALL_BUDGET=2, and no --confirm-live-send arg.
Phase 15AE 2026-06-29 review-work: FAILED before fix because manifest fetch was target-only, non-target Cloud Run env/args guards were incomplete, Windows wrappers could mask child failures, and the 10:30 live task allowed StartWhenAvailable late execution.
Phase 15AE 2026-06-29 Windows safety fix pack: existing tasks unregistered, plan regenerated, manifest fetch expanded to all 9 briefing prefixes, precheck/monitoring/restore now guard all relevant target/non-target env and args, wrappers propagate child exit codes, and the 10:30 isolate wrapper refuses execution outside 2026-06-29 10:25:00..10:34:59 KST.
Phase 15AE 2026-06-29 Windows Task Scheduler automation: re-registered. The 10:30 live-isolation task has StartWhenAvailable=false; monitoring/fetch-verify-restore/failsafe keep StartWhenAvailable=true.
Phase 15AE 2026-06-29 current runtime after safety fix pack: all 9 Cloud Run Jobs are TELEGRAM_MODE=dry_run, LLM_RUN_CALL_BUDGET=2, and no --confirm-live-send arg.
Phase 15AE 2026-06-29 scheduled live rollout result: FAIL. Target runtime state was correct, but provider failures stopped 2/3 target pipelines before send_telegram.
Phase 15AE 2026-06-29 target results: morning_intraday_briefing FAIL, afternoon_briefing FAIL, closing_briefing PASS.
Phase 15AE 2026-06-29 Telegram result: api_call_performed_count 1, live_send_confirmed_count 1, sent_attempt_count 2, non_target_live_send_count 0.
Phase 15AE 2026-06-29 root cause: morning_intraday Gemini primary returned HTTP 503 and fallback analysis self-flagged template_like_output=true; afternoon Gemini primary returned HTTP 503 and GitHub fallback returned HTTP 429. Closing completed and sent live.
Phase 15AE 2026-06-29 restore: completed. The 16:35 fetch/verify/restore task returned 1 because verification failed, but restore exited 0. The 17:05 restore failsafe also exited 0.
Phase 15AE 2026-06-29 post-run runtime: all 9 Cloud Run Jobs are TELEGRAM_MODE=dry_run, LLM_RUN_CALL_BUDGET=2, and no --confirm-live-send arg; all 9 Scheduler jobs are ENABLED.
Phase 15AF deployment: image digest sha256:91ca258e67a8d5ae1faa72dfa05a26a63a71f211818e38169900dc733a08af06 deployed to 9/9 Cloud Run Jobs; post-deploy runtime guard 9/9 PASS with dry_run, LLM_RUN_CALL_BUDGET=2, durable GCS stores, Telegram secret refs, and no --confirm-live-send arg.
Phase 15AF morning_intraday smoke: execution market-briefing-morning-intraday-briefing-nqnhq completed with TELEGRAM_MODE=dry_run and execution budget 8; Phase 15H strict PASS, Phase 15I PASS, quality_score 94, professional_quality_score 94, Telegram API call false, provider_limit_blocked_count 0.
Phase 15AF afternoon smoke: first execution market-briefing-afternoon-briefing-zvcjl failed on Gemini 503 plus GitHub read timeout; retry execution market-briefing-afternoon-briefing-54rh6 completed with TELEGRAM_MODE=dry_run, LLM_RUN_CALL_BUDGET=8, LLM_TIMEOUT_SECONDS=120, Phase 15H strict PASS, Phase 15I PASS, quality_score 94, professional_quality_score 98, Telegram API call false, provider_limit_blocked_count 0.
Phase 15AG provider capacity decision: outputs/phase15ag_provider_capacity_decision/2026-06-29/phase15ag_provider_capacity_decision.json, overall_status READY_FOR_LIMITED_LIVE_PLAN, evidence_ready true, gcp_execution false, telegram_api_execution false, broad_live_allowed_by_this_report false.
Phase 15AE 2026-06-30 guarded limited live rollout plan: outputs/phase15ae_limited_live_rollout/2026-06-30/phase15ae_limited_live_rollout_plan.json, overall_status NEEDS_OPERATOR_APPROVAL, evidence_ready true, target 3, estimated max provider calls 24, target LLM_TIMEOUT_SECONDS 120, restore LLM_TIMEOUT_SECONDS 60, broad live closed.
Phase 15AE 2026-06-30 precheck: PASS. Target 3 and non-target 6 Cloud Run env/args guards passed; target Telegram secret binding guards passed; schedulers are ENABLED before registration.
Phase 15AE 2026-06-30 Windows Task Scheduler automation: registered and Ready for 10:30 isolate, 10:35 monitoring guard, 16:35 fetch/verify/restore, and 17:05 restore failsafe.
Phase 15AE decision after 2026-06-29: do not promote core 3 steady-state live yet. The next allowed step is a guarded limited live rollout plan with explicit operator approval, not broad live.
Broad scheduled Telegram live: still closed.
```

Latest Phase 15H verification:

```text
python -m unittest -> 241 tests OK
python -m market_briefing validate-samples -> OK
python -m market_briefing eval-report -> 70/70
python -m market_briefing collector-secrets --env-file .env -> 20/20 ready
gcloud scheduler jobs list -> 9/9 ENABLED
phase15e status guard -> 9 Scheduler ENABLED, 9 Cloud Run env guards passed
phase15g pre-window scripts -> completed without Telegram API execution
phase15h pre-window verifier -> NEEDS_REVIEW, Telegram API call count 0, strict_after_window false
phase15i pre-live security gate -> NEEDS_REVIEW, secret_finding_count 0, broad_live_ready false
phase15u afternoon_briefing smoke -> Cloud Run completed, durable output completed, Telegram API call count 0
phase15u phase15h strict verifier -> PASS, provider_limit_blocked_count 0
phase15y sample/no-network verification -> 9 manifests generated, 8 completed, after_hours skipped, Telegram API call count 0
phase15z afternoon_intraday_briefing smoke -> Cloud Run completed after quality hardening, durable output completed, Telegram API call count 0
phase15z phase15h strict verifier -> PASS, provider_limit_blocked_count 0
phase15z phase15i security gate -> PASS, secret finding count 0, broad_live_ready true but broad live still requires explicit operator approval
phase15aa live approval checklist -> NEEDS_OPERATOR_APPROVAL, evidence_ready true, pass_count 5, Telegram API execution false, live transition still requires explicit operator approval
phase15ab limited scheduled dry-run batch plan -> PASS, target_job_count 3, target date 2026-06-19, Telegram API execution false
phase15ab precheck/isolate -> precheck PASS; target 3 enabled with budget 8 dry_run; non-target 6 paused during the batch
phase15ab pre-window verification -> Phase 15H NEEDS_REVIEW due missing 2026-06-19 manifests before target windows; Phase 15I NEEDS_REVIEW, secret finding count 0
phase15ab after-window strict verification -> Phase 15H NEEDS_REVIEW, PASS 2 / NEEDS_REVIEW 1 / FAIL 0, afternoon_briefing rate_limited, Telegram API call count 0
phase15ab restore -> all 9 Scheduler jobs ENABLED, target 3 restored to LLM_RUN_CALL_BUDGET=2 and TELEGRAM_MODE=dry_run
phase15ac rerun plan -> NEEDS_OPERATOR_ACTION, recommended_first_job afternoon_briefing
phase15ac afternoon rerun -> execution market-briefing-afternoon-briefing-2qspf completed, Phase 15H PASS 3/3, Phase 15I PASS, Telegram API call count 0, broad live still requires explicit operator approval
phase15ad live canary plan -> NEEDS_OPERATOR_APPROVAL, target morning_intraday_briefing on 2026-06-22 10:40 KST, generated only, Telegram API call count 0
phase15ad precheck -> env guard PASS, Scheduler ENABLED, secrets present, no target-date GCS artifacts yet
phase15ad verifier -> added dedicated post-canary verifier expecting send_mode=live, api_call_performed=true, live_send_confirmed=true for exactly one target
phase15ad first operator attempt jx78f -> FAIL/blocked_by_policy due missing Telegram secret env binding, api_call_performed false, attempt_count 0
phase15ad secret binding fix -> target Cloud Run Job now has TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID secretRef bindings; default TELEGRAM_MODE remains dry_run
phase15ad hardened precheck rerun -> env guard PASS, Telegram secret binding guard PASS
phase15ad deliberate canary -> execution market-briefing-morning-intraday-briefing-49wcn completed; phase15ad verifier PASS; live_send_confirmed true; sent_attempt_count 2
phase15ae limited live rollout plan -> NEEDS_OPERATOR_APPROVAL, target 3 on 2026-06-23, generated only, Telegram API execution false
phase15ae precheck -> PASS, target 3 env guard PASS, Telegram secret binding guard PASS, operator live script not executed
phase15ae isolate-targets-live -> executed, target 3 live/budget 8, non-target 6 paused, broad live still closed
phase15u phase15i pre-live security gate -> PASS, secret_finding_count 0, broad_live_ready true
phase15v closing_briefing smoke -> Cloud Run completed, durable output completed, Telegram API call count 0
phase15v phase15h strict verifier -> PASS, provider_limit_blocked_count 0
phase15v phase15i pre-live security gate -> PASS, secret_finding_count 0, broad_live_ready true
phase15w afternoon_intraday initial smoke -> Cloud Run failed at analysis due template_like_output self-flag
phase15w code hardening -> unittest 272 OK, validate-samples OK, eval-report 70/70
phase15w after-fix smoke -> Cloud Run failed at analyst_review due provider rate/quota limit, Telegram API call count 0
phase15w phase15h strict verifier -> NEEDS_REVIEW, provider_limit_blocked_count 1
phase15w phase15i pre-live security gate -> NEEDS_REVIEW, secret_finding_count 0, broad_live_ready false
phase15x provider-safe rerun plan -> NEEDS_OPERATOR_ACTION, recommended_first_job afternoon_intraday_briefing, ready_to_run_now false
```

## Phase 14B Current Plan

Container / deployment command hardening:

```text
[x] Dockerfile added for Python CLI Cloud Run Job runtime.
[x] .dockerignore excludes .env, outputs, logs, caches, and local key files.
[x] scheduled-briefing-job CLI added as the Cloud Run Job runtime entrypoint.
[x] phase14b-deployment-hardening CLI added.
[x] container_build_plan.dry_run.json is generated.
[x] cloud_run_jobs.hardened.dry_run.json is generated.
[x] cloud_scheduler_jobs.hardened.dry_run.json is generated.
[x] gcloud_commands.dry_run.ps1 is generated for review.
[x] staged Phase 14C scripts are generated as gcloud_01 through gcloud_06.
[x] generated commands use Secret Manager names only; secret values are not serialized.
[x] generated commands verify enabled Secret Manager versions before deploy.
[x] scheduler cron expressions come from automation_schedule send_time_kst.
[x] scheduled live Telegram delivery remains blocked until durable idempotency is implemented.
[x] scheduled-briefing-job no longer treats repair_required/blocked/partial_sent as completed.
[x] optional/non-secret values are excluded from required Secret Manager version checks: KIS_ACCESS_TOKEN, SEC_USER_AGENT, TELEGRAM_MESSAGE_THREAD_ID.
[x] create-style setup, secret, service-account, and scheduler commands are guarded with describe-first checks.
```

Current Phase 14B command:

```powershell
python -m market_briefing phase14b-deployment-hardening --date-kst 2026-06-13 --output-dir outputs\phase14b_deployment_hardening --env-file .env --llm-mode live --collector-mode live --telegram-mode dry_run
```

Current Phase 14B result:

```text
overall_status: PASS
command_plan_ready: True
job_count: 9
cloud_run_job_count: 9
scheduler_job_count: 9
gcp_execution: False
telegram_api_execution: False
```

Scheduled-job local smoke:

```text
python -m market_briefing scheduled-briefing-job --briefing-type morning_intraday_briefing --date-kst 2026-06-03 --output-dir outputs\phase14b_scheduled_job_smoke --collector-mode planned --llm-mode sample --telegram-mode dry_run --due-only
status: completed
step_count: 4
```

Next:

```text
1. Add/confirm non-secret GCP metadata in .env for marketsignalnote-v2.
2. Review gcloud_commands.dry_run.ps1.
3. Add enabled GCP Secret Manager versions for required secrets before deploy.
4. Until GEMINI_API_KEY is stored, use the Phase 14C infra smoke plan with --llm-mode sample.
5. Phase 14C: execute only setup/build/deploy commands after operator confirmation.
6. Run one manual Cloud Run Job smoke before creating Scheduler jobs.
7. Implement GCS or Firestore Telegram idempotency before broad scheduled live delivery.
8. Keep Cloud Scheduler registration and broad Telegram live delivery closed until a limited Cloud Run Job smoke passes.
```

## Phase 14 Current Plan

Scheduler / Cloud Run deployment dry-run:

```text
[x] phase14-deployment-dry-run CLI added.
[x] automation_plan.json is written under the Phase 14 output set.
[x] cloud_run_jobs.dry_run.json is generated for all selected briefing jobs.
[x] cloud_scheduler_jobs.dry_run.json is generated for all selected briefing jobs.
[x] phase14_deployment_dry_run_report.json and .md are generated.
[x] Dry-run records network_execution=False, gcp_execution=False, telegram_api_execution=False.
[x] Scheduler specs use Asia/Seoul and keep calendar_gate_required=true.
[x] Secret values are not written; only environment variable names are recorded.
```

Current Phase 14 result:

```text
date_kst: 2026-06-13
overall_status: NEEDS_REVIEW
job_count: 9
due_job_count: 0
cloud_run_job_count: 9
scheduler_job_count: 9
deployment_ready: False
missing_deployment_keys:
  - GCP_PROJECT_ID
  - CLOUD_RUN_IMAGE
  - CLOUD_RUN_SERVICE_ACCOUNT
  - CLOUD_SCHEDULER_SERVICE_ACCOUNT
```

Latest verification:

```text
python -m unittest -> 218 tests OK
python -m market_briefing validate-samples -> OK
python -m market_briefing eval-report -> 70/70
python -m market_briefing collector-secrets --env-file .env -> 20/20 ready
```

Previous next items now handled by Phase 14B:

```text
[x] Phase 14B: container/deployment command hardening.
[x] Dockerfile strategy selected.
[x] Secret Manager mapping prepared without writing secret values.
[ ] Cloud Run deployment and Cloud Scheduler registration remain closed until Phase 14C.
```

## Phase 13D Current Plan

Telegram limited live smoke:

```text
[x] phase13-live-smoke CLI added.
[x] The command selects one ready_to_send Phase 13C result by default.
[x] The selected run_dir is copied into outputs/phase13d_live_smoke before live mode.
[x] live mode still requires --confirm-live-send.
[x] Missing TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID blocks the send before any API call.
[x] A blocked live smoke writes phase13_live_smoke_report.json and phase13_live_smoke_report.md.
[x] Real live smoke sent one ready_to_send briefing to Telegram.
[x] Duplicate-send/idempotency check blocked a repeated live send before API call.
```

Current live smoke result:

```text
briefing_type: morning_intraday_briefing
overall_status: PASS
dispatch_decision: ready_to_send
dispatch_status: sent
api_call_performed: True
attempt_count: 1
manifest_schema_valid: True
secret_value_exposed: False
```

Next:

```text
1. Prepare Phase 14 scheduler/deployment planning.
2. Decide local scheduler dry-run -> Cloud Run job shape -> Cloud Scheduler timing.
3. Keep broad scheduled live delivery closed until Phase 14 dry-run passes.
```

Duplicate-send/idempotency result:

```text
duplicate_run_dir: outputs/phase13d_duplicate_check/2026-06-07/morning_intraday_briefing_20260612_235816
dispatch_decision: blocked_by_policy
dispatch_status: blocked
api_call_performed: False
attempt_count: 0
error_summary: duplicate_send
```

## Phase 13C Completed Plan

Telegram operating dry-run:

```text
[x] phase13-telegram-dry-run CLI added.
[x] Existing Phase 10 run directories are copied to a separate Phase 13C output directory before manifest generation.
[x] Original Phase 10 artifacts are not overwritten.
[x] 9/9 Telegram dry-run manifests were generated.
[x] Manifest schema validation passed.
[x] Telegram API calls remained disabled in dry_run mode.
[x] Secret values are not written to the manifest or Phase 13C report.
```

Latest Phase 13C result:

```text
input_dir: outputs/phase10_sample_dry_run/2026-06-07
output_dir: outputs/phase13_telegram_dry_run
overall_status: PASS
status_counts: {'PASS': 9, 'NEEDS_REVIEW': 0, 'FAIL': 0}
dispatch_decision_counts: {'repair_required': 7, 'ready_to_send': 1, 'do_not_send': 1}
api_call_performed_count: 0
operator_review_required_count: 8
```

Latest verification:

```text
python -m unittest -> 202 tests OK
python -m market_briefing validate-samples -> OK
python -m market_briefing eval-report -> 70/70
python -m market_briefing collector-secrets --env-file .env -> 20/20 ready
```

Next:

```text
Completed by Phase 13D. Proceed to Phase 14 scheduler/deployment planning.
```

## Phase 13B Current Plan

Telegram sender implementation:

```text
[x] Actual subscriber text is final_briefing.parts only.
[x] send modes are preview, dry_run, and live.
[x] dry_run is the default; live requires explicit confirmation and Telegram secrets.
[x] regular briefings use repair_required for unsafe repair_then_send outputs instead of raw live send.
[x] after_hours_briefing remains conditional and uses do_not_send when trigger/quality/BLOCK criteria fail.
[x] every delivery attempt writes telegram_send_manifest.json.
[x] telegram-send-manifest.schema.json and sample are validated by validate-samples.
[x] send-telegram CLI added.
[x] preview/dry_run do not call Telegram API.
[x] live mode calls Telegram API only with --confirm-live-send.
[x] part attempts, retry, duplicate-send protection, and error_summary are recorded.
```

Next:

```text
Completed by Phase 13C and Phase 13D. Proceed to Phase 14 scheduler/deployment planning.
```

## Phase 12 Historical Plan

Phase 12 source-policy decision:

```text
[x] licensed_news_feeds:licensed_required is a normal non-blocking policy status before a valid contract exists.
[x] It does not create source_gap_codes, phase12_required=true, or NEEDS_REVIEW by itself.
[x] The collector still must not fetch licensed content, infer missing facts, or store paywalled article bodies before a contract exists.
[x] Other source statuses such as planned, missing_secret, source_error, and provider failures remain source gaps.
```

Next:

```text
1. Run regression tests after the source-policy update.
2. Move to Phase 13 Telegram actual send module, or open a separate licensed feed onboarding phase if a contract is acquired.
3. Keep provider capacity/monolithic live reruns as operational validation, not Phase 11 quality blockers.
```

Latest verification:

```text
python -m unittest -> 196 tests OK
python -m market_briefing validate-samples -> OK
python -m market_briefing eval-report -> 70/70
python -m market_briefing collector-secrets --env-file .env -> 20/20 ready
```

## Phase 11F Historical Plan

Phase 11 acceptance decision:

```text
[x] Phase 11 is accepted as stable based on split-batch live evidence.
[x] Monolithic selected 5-type live run is not required for Phase 11 completion under free-tier provider limits.
[x] Provider quota/rate/cooldown failures remain classified in llm_trace/report, not hidden by deterministic fallback.
[x] licensed_news_feeds:licensed_required was left for Phase 12 source-policy clarification.
```

```text
[x] LLM HTTP/provider errors classified as quota_exhausted/rate_limited/prompt_too_large/etc.
[x] LlmRouter run-scoped cooldown prevents repeated provider/model calls after limit failures.
[x] analysis/memo/final/review live flows avoid same-step retries for non-retryable provider limit errors.
[x] Phase 11 CLI supports --briefing-types and --llm-max-retries for lightweight smoke runs.
[x] Phase 11 report includes llm_limit_summary and invalid_input classification.
[x] Regenerate clean Phase 11 live briefing_input files for the selected 5 briefing types.
[x] Run one-briefing Phase 11F live smoke with --llm-max-retries 0.
[x] Run selected 5-briefing Phase 11F live dry-run.
```

Current result:

```text
Phase 12 policy note:
- Historical Phase 11 report lines may show NEEDS_REVIEW only because licensed_news_feeds was licensed_required.
- Regenerated reports should treat licensed_news_feeds:licensed_required as non-blocking until contract.
- Other source gaps remain phase12_required candidates.
```

```text
Clean input directory: outputs/phase11_ready_inputs/2026-06-08
Clean input JSON parse: 5/5 valid
One-briefing smoke: NEEDS_REVIEW, success_count 1/1
Five-briefing dry-run: FAIL, PASS 1/5
Five-briefing PASS: afternoon_briefing
LLM limit summary: rate_limited=1, provider_cooldown=6, prompt_too_large=0
Phase 11L split batch follow-up:
- morning/afternoon batch completed with success_count 2/2
- afternoon_briefing PASS with quality/professional 94/98
- morning_briefing quality/professional 98/98; licensed_news_feeds:licensed_required is now non-blocking by Phase 12 policy
- closing/weekly/monthly batch completed pipeline for 3/3
- closing_briefing and monthly_strategy_report quality/professional 95/95
- weekly_strategy_report initially failed because delivery candidate fields exposed "확인 필요"
- structured_briefing delivery-label sanitizer and full-sentence market_character rendering fix added
- weekly one-type live recheck was blocked by GitHub 429 and Gemini 503 at final_briefing, so provider recovery is required for final live verdict
- weekly core-quality rerun completed after conclusion signal normalization
- weekly_strategy_report quality/professional improved from 86/86 to 97/97
- closing/weekly strategy batch now has closing 97/97 and weekly 97/97; monthly failed at analysis_output due GitHub 429 + Gemini 503
- monthly one-type retry also failed due the same provider state, not schema or writing-quality regression
- monthly one-type rerun later completed with quality/professional 97/97 and no quality issue
- selected 5-type rerun still failed because provider quota/rate state cascaded: morning GitHub/Gemini limit, weekly review quota/rate limit, monthly provider cooldown
- morning one-type retry immediately after selected 5 also failed due GitHub 429 + Gemini quota_exhausted
Regression after Phase 11L follow-up fix: python -m unittest 184 OK, validate-samples OK, eval-report 70/70, collector-secrets 20/20 ready
```

Next:

```text
1. Move past Phase 11 quality hardening.
2. Continue with Phase 13 Telegram send module or licensed feed onboarding if a contract exists.
3. If a monolithic selected 5-type live run is required later, handle it as provider-capacity/scheduler work, not Phase 11 quality work.
```

## Phase 11G Current Plan

```text
[x] Morning Gemini fallback uses compact analysis contract.
[x] Closing/weekly/monthly Gemini fallback uses compact strategy analysis contract.
[x] Weekly/monthly analysis, memo, final, and review prompts use tighter long-form compaction limits.
[x] HTTP/read timeout is classified as LLM network_error and appears in llm_trace/report.
[x] Phase 11 target analysis_output must be Korean analyst prose.
[x] Closing contract includes sector/industry breadth and conditional risk trigger requirements.
[x] Focused closing_briefing live smoke completed.
```

Current result:

```text
Output: outputs/phase11g_live_smoke_closing_contract/2026-06-08
closing_briefing status: NEEDS_REVIEW
success_count: 1/1
quality_score: 77
professional_quality_score: 77
llm_limit_summary: all zero
Remaining issues: weak_core_conclusion, generic_risk_comment, professional_quality_below_threshold
Regression: python -m unittest 176 OK, validate-samples OK, eval-report 70/70, collector-secrets 20/20 ready
```

Next:

```text
1. Phase 11H: closing_briefing rewrite loop or prompt tightening for core_judgment/risk_case. [completed]
2. Phase 11I: weekly_strategy_report one-type live smoke after Phase 11G compaction.
3. Phase 11J: monthly_strategy_report one-type live smoke after Phase 11G compaction.
```

## Phase 11H Current Plan

```text
[x] closing_briefing core_judgment quality-signal normalization added.
[x] closing_briefing risk_case conditional-language normalization added.
[x] closing what_to_watch can be promoted to tomorrow_checkpoints when needed.
[x] case-specific closing template_like_output false positives can be auto-corrected after safeguards.
[x] Focused closing_briefing live smoke completed.
```

Current result:

```text
Output: outputs/phase11h_live_smoke_retry/2026-06-08
closing_briefing report status: NEEDS_REVIEW because licensed_news_feeds remains licensed_required
pipeline success_count: 1/1
quality_score: 100
professional_quality_score: 100
delivery_decision: send
telegram_parts: 2
llm_limit_summary: all zero
professional_issue_codes: []
Regression: python -m unittest 178 OK, validate-samples OK, eval-report 70/70, collector-secrets 20/20 ready
```

Next:

```text
1. Phase 11I: weekly_strategy_report one-type live smoke. [completed]
2. Phase 11I-2: weekly_strategy_report quality tuning. [completed]
3. Phase 11J: monthly_strategy_report one-type live smoke. [completed]
4. Phase 11K: monthly_strategy_report quality tuning. [completed]
5. Phase 11L: selected 5-type live dry-run.
```

## Phase 11I Current Plan

```text
[x] weekly_strategy_report clean input JSON verified.
[x] weekly_strategy_report one-type live smoke executed.
[x] llm_trace and report inspected.
[x] No structural code fix required for Phase 11I smoke.
```

Current result:

```text
Output: outputs/phase11i_live_smoke/2026-06-08
weekly_strategy_report status: NEEDS_REVIEW
pipeline success_count: 1/1
quality_score: 77
professional_quality_score: 77
delivery_decision: repair_then_send
telegram_parts: 2
phase12_required: true
llm_limit_summary: network_error=1, all other categories zero
professional_issue_codes: generic_risk_comment, weak_industry_linkage, professional_quality_below_threshold
```

Next:

```text
1. Phase 11I-2 weekly quality tuning. [completed]
2. Run monthly_strategy_report one-type live smoke. [completed]
3. Re-run selected 5-type live dry-run after monthly is stable.
```

## Phase 11I-2 Current Plan

```text
[x] weekly_strategy_report analysis contract strengthened for industry/supply-chain/CAPEX/earnings/policy linkage.
[x] weekly_strategy_report risk_case contract strengthened with conditional invalidation language.
[x] weekly live analysis normalization adds an industry verification lens without inventing unsupported leadership.
[x] weekly live analysis normalization turns generic risk into a conditional risk trigger.
[x] weekly template_like_output false-positive correction added with safeguards.
[x] weekly final writing contract strengthened.
[x] weekly one-type live smoke rerun completed.
```

Current result:

```text
Output: outputs/phase11i2_weekly_quality_smoke_retry/2026-06-08
weekly_strategy_report status: NEEDS_REVIEW only because licensed_news_feeds remains licensed_required
pipeline success_count: 1/1
quality_score: 97
professional_quality_score: 97
analyst_review professional_quality_score: 92
delivery_decision: send
telegram_parts: 2
phase12_required: true
llm_limit_summary: all zero
professional_issue_codes: []
```

Regression:

```text
python -m unittest -> 179 tests OK
python -m market_briefing validate-samples -> OK
python -m market_briefing eval-report -> 70/70
python -m market_briefing collector-secrets --env-file .env -> 20/20 ready
```

Next:

```text
1. Phase 11J: monthly_strategy_report one-type live smoke. [completed]
2. Phase 11K: monthly industry-cycle/capital-flow/priority reset quality tuning. [completed]
3. Phase 11L: selected 5-type Phase 11 live dry-run. [attempted; provider 503/429 blocked full pass]
```

## Phase 11J/11K Current Plan

```text
[x] monthly_strategy_report one-type live smoke executed.
[x] monthly_strategy_report weak_core_conclusion classified.
[x] LLM trace now records artifact_stage/component for easier live failure diagnosis.
[x] professional_quality purpose_fit now uses briefing-type-specific terms.
[x] monthly core_judgment quality normalization added.
[x] monthly risk_case conditional normalization added.
[x] monthly one-type live smoke rerun completed.
```

Current result:

```text
Output: outputs/phase11k_monthly_quality_smoke_retry/2026-06-08
monthly_strategy_report status: NEEDS_REVIEW only because licensed_news_feeds remains licensed_required
pipeline success_count: 1/1
quality_score: 95
professional_quality_score: 95
delivery_decision: send
telegram_parts: 2
llm_limit_summary: all zero
professional_issue_codes: []
```

Regression:

```text
python -m unittest -> 182 tests OK
python -m market_briefing validate-samples -> OK
python -m market_briefing eval-report -> 70/70
python -m market_briefing collector-secrets --env-file .env -> 20/20 ready
```

Next:

```text
1. Phase 11L: selected 5-type live dry-run rerun.
2. If provider 503/429 persists, run smaller batches to avoid run-scoped cooldown cascading across report types.
3. If morning/afternoon/closing/weekly/monthly remain stable, move past Phase 11 quality hardening.
4. Remaining NEEDS_REVIEW from licensed_news_feeds is a Phase 12/source policy item, not a Phase 11 quality failure.
```

## Phase 11L Current Plan

```text
[x] Selected 5-type live dry-run attempted.
[x] llm_trace artifact_stage confirmed in the report.
[x] closing_briefing stayed stable at quality/professional 100.
[x] provider 503/429/cooldown failure pattern classified.
[x] analyst_memo baseline backfill fixed after afternoon fallback omitted event_cluster_read.
```

Current result:

```text
Output: outputs/phase11l_selected5_live_dry_run/2026-06-08
overall_status: FAIL
success_count: 1/5
closing_briefing: NEEDS_REVIEW only because licensed_news_feeds remains licensed_required; quality/professional 100
morning_briefing: FAIL because primary self-flagged template_like_output and Gemini fallback returned 503
afternoon_briefing: FAIL because Gemini memo returned 503 and GPT fallback omitted event_cluster_read; code backfill fix applied
weekly_strategy_report: FAIL because Gemini review returned 503 and GPT review returned 429
monthly_strategy_report: FAIL because GPT primary was skipped by run-scoped cooldown after weekly 429 and Gemini fallback returned 503
```

Regression:

```text
python -m unittest -> 183 tests OK
python -m market_briefing validate-samples -> OK
python -m market_briefing eval-report -> 70/70
python -m market_briefing collector-secrets --env-file .env -> 20/20 ready
```

Next:

```text
1. Re-run Phase 11L when provider demand cools down.
2. Prefer two batch commands if provider pressure continues:
   python -m market_briefing phase11-live-llm-dry-run --input-dir outputs\phase11_ready_inputs\2026-06-08 --output-dir outputs\phase11l_batch_morning_afternoon --env-file .env --briefing-types morning_briefing,afternoon_briefing --llm-max-retries 0
   python -m market_briefing phase11-live-llm-dry-run --input-dir outputs\phase11_ready_inputs\2026-06-08 --output-dir outputs\phase11l_batch_strategy --env-file .env --briefing-types closing_briefing,weekly_strategy_report,monthly_strategy_report --llm-max-retries 0
```

## Phase 11E Current Plan

Gemini/GitHub Models quota 문제로 Phase 11 live dry-run이 중단되지 않도록 `analyst_review` 단계의 provider fallback을 보강했다.

```text
[x] analyst_review live 호출 순서 review -> fallback -> primary 적용
[x] 동일 provider/model/credential 조합 중복 호출 방지
[x] review credential missing 시 backup route 사용
[x] review provider 429/LlmError 시 backup route 사용
[x] all route fail 시 live mode에서 AnalystReviewError 유지
[x] analyst-review schema validation 유지
[x] closing_briefing analysis contract / compact prompt / normalization 보강
[x] weekly_strategy_report analysis contract / compact prompt / normalization 보강
[x] monthly_strategy_report analysis contract / compact prompt / normalization 보강
[x] 세 브리핑 analyst_memo writer instruction 분리
[x] 세 브리핑 final_writing_contract 분리
[x] mocked live retry/fallback 테스트 추가
[x] official_news_rss: BOK/FSC official RSS configured
[x] bok_ecos: base rate, call rate, Korea 5Y yield, USD/KRW series configured
[x] data_go_kr_market_data: FSC stock price and KRX listed item endpoints configured
[x] company_ir: major official IR page registry configured
[x] sec_filings: SEC submissions metadata collector implemented
[x] mapping/tests/docs updated
```

Historical next after Phase 11E/Phase 12:

```text
1. 전체 검증 명령 재실행
2. Phase 11B/11E live dry-run 재실행
3. llm_trace.json에서 review error 후 backup success 기록 확인
4. 5종 actual live score and issue_codes 확인
5. Phase 12 source-enriched briefing_input으로 재연결 확인
```

이 문서는 현재 작업 계획과 다음 착수 순서를 기록한다.

---

## 1. 현재 확정 계획

Phase 0 코딩 전 전체 운영 브리핑 설계는 완료되었다.  
Phase 1 Python CLI 기반 장중 MVP 검증도 완료되었다.  
Phase 2A 전문 애널리스트 품질 엔진 고도화도 완료되었다.  
Phase 2 정규/비정규 브리핑 확장, Phase 3 데이터 수집 골격, Phase 4 운영 자동화 골격도 완료되었다.  
현재 계획은 Phase 13B Telegram sender 구현 완료 상태를 기준으로, Phase 13C 운영 dry-run으로 넘어가는 것이다.

목표:

```text
collector record를 `market_snapshot`, `liquidity_snapshot`, `macro_snapshot`, `after_hours_snapshot`의 해석 가능한 세부 필드로 승격한다.
```

포함:

```text
- professional_quality.score 100점 기준
- analyst-review JSON 계약
- judgment_refs 판단-근거 연결
- analyst_review.json 산출물
- 운영 14종 + 전문 품질 10종 + 오후 브리핑 6종 Eval 리포트
- 전문 품질 기준 미달 시 재작성 지시
- master_context.json
- event_clusters.json
- analyst_memo.json
- final_briefing.json
- telegram_preview.txt를 final_briefing.parts에서 렌더링
- DART / Naver 뉴스 / KRX / FRED / BLS / Alpha Vantage / ECOS / KIS / data.go.kr / NXT / RSS collector
- `missing_secret`, `source_error`, `planned`, `collected` 상태 계약
- KIS 조회 전용 원칙
- `briefing_input.json`
- `promote-collection` CLI
- automation-plan의 run command를 `briefing_input.json` 기준으로 전환
- `configs/source_dataset_mapping.example.json`
- source별 explicit field mapping
- `collector-secrets` CLI
- 매핑 메타데이터와 검증 테스트
- `phase10-sample-dry-run` CLI
- `phase10_sample_dry_run_report.json`
- `phase10_sample_dry_run_report.md`
```

제외:

```text
- Telegram live smoke
- Cloud Run 배포
- git init 또는 원격 저장소 연결
- 관리자 대시보드
- GCS/Firestore 저장
- source별 실제 series/endpoints 확정
- 전체 브리핑 live dry-run
```

---

## 2. 현재 구현 상태

현재 구현 상태는 다음이다.

```text
Phase 2 정규 브리핑 확장
첫 확장 대상: afternoon_briefing 완료
둘째 확장 대상: afternoon_intraday_briefing 완료
Phase 2B 데이터 수급 설정 골격: 완료
셋째 확장 대상: morning_briefing 완료
넷째 확장 대상: closing_briefing 완료
다섯째 확장 대상: weekend_news_briefing 완료
여섯째 확장 대상: weekly_strategy_report 완료
일곱째 확장 대상: monthly_strategy_report 완료
여덟째 확장 대상: after_hours_briefing 완료
아홉째 작업: Phase 3 데이터 수집 골격 완료
열째 작업: Phase 4 운영 자동화 골격 완료
열한째 작업: Phase 5 마스터 컨텍스트와 최종 브리핑 작성 파이프라인 완료
열두째 작업: Phase 6 전체 공식 데이터 collector 확장 완료
열세째 작업: Phase 7 수집 후보 산출물의 정식 briefing input 승격 완료
열네째 작업: Phase 8 source별 세부 데이터셋 매핑 고도화 완료
열다섯째 작업: Phase 9A 고신뢰 뉴스 source 보강 완료
열여섯째 작업: Phase 9B 9개 브리핑 전체 live collector dry-run 완료
열일곱째 작업: Phase 10 live 수집 데이터 기반 sample LLM dry-run 완료
열여덟째 작업: Phase 11 선별 live LLM 작성 경로 및 split-batch 안정화 완료
열아홉째 작업: Phase 12 source-policy/licensed_news_feeds 비차단 정책 확정 완료
스무째 작업: Phase 13A Telegram 발송 계약 확정 완료
스물한째 작업: Phase 13B Telegram sender 구현 완료
다음 대상: Phase 13C 운영 dry-run
```

완료 작업 단위:

```text
1. 오후 브리핑 fixture와 analyst_take 필수 필드 확정
2. 오후 브리핑 Evidence Pack 생성
3. 오후 브리핑 Analysis Output 생성
4. Structured Briefing 조립
5. Quality Gate + professional_quality 검증
6. Telegram Preview 렌더링
7. 오후 전용 Eval 6종 추가
8. 오후장중 fixture와 analyst_take 필수 필드 확정
9. 오후장중 Evidence Pack/Analysis/Structured Briefing 연결
10. 오후장중 Eval 5종 추가
11. source_registry.example.json 추가
12. source-plan CLI 추가
13. source_health 템플릿 기준 추가
14. 오전 fixture와 analyst_take 필수 필드 확정
15. 오전 Evidence Pack/Analysis/Structured Briefing 연결
16. 오전 Eval 3종 추가
17. 장마감 fixture와 analyst_take 필수 필드 확정
18. 장마감 Evidence Pack/Analysis/Structured Briefing 연결
19. 장마감 Eval 3종 추가
20. 주말뉴스 fixture와 analyst_take 필수 필드 확정
21. 주말뉴스 Evidence Pack/Analysis/Structured Briefing 연결
22. 주말뉴스 Eval 4종 추가
23. 주간 전략 fixture와 analyst_take 필수 필드 확정
24. 주간 전략 Evidence Pack/Analysis/Structured Briefing 연결
25. 주간 전략 Eval 5종 추가
26. 월간 전략 fixture와 analyst_take 필수 필드 확정
27. 월간 전략 Evidence Pack/Analysis/Structured Briefing 연결
28. 월간 전략 Eval 6종 추가
29. 시간외 fixture와 analyst_take 필수 필드 확정
30. 시간외 Evidence Pack/Analysis/Structured Briefing 연결
31. 시간외 조건부 발송 trigger를 Quality Gate에 연결
32. 시간외 Eval 7종 추가
33. collect-sources CLI 추가
34. collection_manifest.json 생성 기준 추가
35. raw_data/{source_id}.json 로컬 snapshot 골격 추가
36. Phase 3 source_health/output_keys 검증 추가
37. automation_schedule.example.json 추가
38. automation-plan CLI 추가
39. automation_plan.json dry-run 실행 계획 추가
40. 브리핑별 cutoff/fixture/delivery_mode/Cloud Run handoff hint 검증 추가
41. market_calendar.example.json 추가
42. automation-plan --due-only와 --llm-mode live 옵션 추가
43. master_context.example.json 추가
44. event_clusters.json 사건 단위 클러스터링 추가
45. analyst_memo.json 최종 작성 전 메모 단계 추가
46. final_briefing.json 최종 발송 후보 문장 추가
47. Telegram Preview를 final_briefing.parts 기준으로 렌더링
48. Phase 5 검수 7종 추가
49. source_registry를 Phase 6 전체 제공처 기준으로 확장
50. collect-sources --collector-mode planned|live 추가
51. DART/Naver/RSS 뉴스·공시 collector 추가
52. KRX/NXT 공식 페이지 snapshot collector 추가
53. KIS 조회 전용 quote collector 추가
54. FRED/BLS/Alpha Vantage/ECOS macro collector 추가
55. data.go.kr generic OpenAPI collector 추가
56. provider별 mock 정규화 테스트 추가
57. 수집 raw snapshot을 raw_data/evidence_pack/event_clusters 후보 산출물로 연결
58. collection run directory를 briefing_input.json으로 승격
59. promote-collection CLI 추가
60. automation-plan run command를 briefing_input.json 기준으로 전환
```

PR-002부터 PR-012까지는 Phase 1 기준으로 구현·검증 완료했다.  
Phase 2A 품질 엔진은 전문 품질 검수 기준을 추가했다.  
Phase 2 첫 slice는 `afternoon_briefing`을 공통 파이프라인에 연결했다.  
Phase 2 둘째 slice는 `afternoon_intraday_briefing`을 공통 파이프라인에 연결했다.
Phase 2 셋째 slice는 `morning_briefing`을 공통 파이프라인에 연결했다.
Phase 2 넷째 slice는 `closing_briefing`을 공통 파이프라인에 연결했다.
Phase 2 다섯째 slice는 `weekend_news_briefing`을 공통 파이프라인에 연결했다.
Phase 2 여섯째 slice는 `weekly_strategy_report`를 공통 파이프라인에 연결했다.
Phase 2 일곱째 slice는 `monthly_strategy_report`를 공통 파이프라인에 연결했다.
Phase 2 여덟째 slice는 `after_hours_briefing`을 공통 파이프라인과 조건부 발송 판단에 연결했다.
Phase 3 데이터 수집 골격은 `collect-sources` CLI로 `collection_manifest.json`과 `raw_data/{source_id}.json`을 생성하도록 연결했다.
Phase 4 운영 자동화 골격은 `automation-plan` CLI로 브리핑별 dry-run/live-ready 실행 계획과 영업일/휴장일 due 판단을 생성하도록 연결했다.
Phase 5 최종 작성 파이프라인은 `master_context.json`, `event_clusters.json`, `analyst_memo.json`, `final_briefing.json`을 생성하고 Telegram Preview를 최종 발송문 기준으로 렌더링하도록 연결했다.

---

## 3. MVP 성공 기준

```text
[x] JSON Schema 통과
[x] analyst_take 존재
[x] narrative_blocks 존재
[x] Telegram parts <= 2
[x] 첫 5줄 안에 장중 결론 포함
[x] 거래대금 해석 포함
[x] 외국인/기관 수급 포함
[x] 프로그램 매매 포함
[x] template_like_output = false
[x] 매수/매도 추천 표현 없음
[x] 공식 확인 없는 뉴스는 내부 확인 필요 상태로 보존
[x] 최종 문장에 “확인 필요”, “데이터 없음” 라벨 직접 노출 없음
[x] Quality Score >= 85
[x] professional_quality.score >= 88
[x] judgment_refs 존재
[x] 기존 Phase 2 기준 eval-report 63/63 통과
[x] eval-report 70/70 통과
[x] Phase 6 provider mock tests 통과
[x] collect-sources run directory에 event_clusters.json 후보 생성
[x] briefing_input.json 기반 run CLI 실행 통과
[x] Phase 10 sample dry-run 9/9 실행 완료
[x] Phase 11 live LLM 작성 경로 구현
[x] unittest 134 tests 통과
```

---

## 4. 확장 순서

MVP 이후 확장 순서:

```text
1. 오전장중 브리핑 MVP 안정화
2. 오후 브리핑 완료
3. 오후장중 브리핑 완료
4. 오전 브리핑 완료
5. 장마감 브리핑
6. 시간외 조건부 브리핑
7. 주말뉴스 브리핑
8. 주간 전략 리포트 Telegram 요약
9. 주간 전략 리포트 PDF 상세
10. 월간 전략 리포트
```
---

## Phase 9A 완료: 고신뢰 국내외 뉴스 소스 포함

이번 작업에서 다음을 완료했다.

```text
[x] 국내 주요 언론 RSS source 분리
[x] 해외 고신뢰 공개 RSS source 분리
[x] Google News RSS 사건 발견 source 추가
[x] Reuters/Bloomberg/FT/WSJ 계약형 피드 placeholder 추가
[x] 언론/Naver/Google 뉴스는 needs_confirmation과 event clustering 중심으로 처리
[x] RSS collector feed별 메타데이터 보존
[x] licensed_required 상태 계약 추가
```

Historical next candidates at that point:

```text
1. Phase 11 선별 브리핑 live LLM dry-run
2. ECOS/data.go.kr/official_news_rss/company_ir/sec_filings 세부 매핑
3. Phase 10 NEEDS_REVIEW 브리핑 품질/근거 보완
4. Telegram 실제 발송 모듈
5. Cloud Run Job + Scheduler 배포
```

## Phase 10 완료: live 수집 데이터 기반 sample LLM dry-run

이번 작업에서 다음을 완료했다.

```text
[x] outputs/phase9b_live_fixpack/2026-06-07의 9개 briefing_input.json을 입력으로 사용
[x] --llm-mode sample 기준으로 9개 브리핑 생성 파이프라인 실행
[x] master_context/evidence_pack/event_clusters/analysis_output/structured_briefing/analyst_memo/final_briefing/quality_review/analyst_review/telegram_preview 생성 확인
[x] phase10_sample_dry_run_report.json 생성
[x] phase10_sample_dry_run_report.md 생성
[x] 실제 GPT/Gemini 호출 없음
[x] Telegram 실제 발송 없음
```

현재 결과:

```text
overall_status: NEEDS_REVIEW
PASS: 1
NEEDS_REVIEW: 8
FAIL: 0
success_count: 9/9
phase11_required_count: 8
```

## Phase 11 구현: 품질 구조 보강 + 선별 live LLM dry-run

이번 작업에서 다음을 완료했다.

```text
[x] analyst_memo live 생성 경로 추가
[x] final_briefing live 작성 경로 추가
[x] live mode에서 analysis/memo/final/review 모두 live LLM 경로 호출
[x] sample mode deterministic 동작 유지
[x] llm_trace.json 생성
[x] phase11-live-llm-dry-run CLI 추가
[x] phase11_live_llm_dry_run_report.json 생성
[x] phase11_live_llm_dry_run_report.md 생성
[x] source gap을 FAIL이 아니라 phase12_required로 분류
```

현재 live dry-run 결과:

```text
overall_status: FAIL
PASS: 0
NEEDS_REVIEW: 2
FAIL: 3
success_count: 2/5
phase12_required_count: 4
```

분류:

```text
morning_briefing: NEEDS_REVIEW
afternoon_briefing: NEEDS_REVIEW
closing_briefing: FAIL
weekly_strategy_report: FAIL
monthly_strategy_report: FAIL
```

Historical next candidates at that point:

```text
1. Phase 11B provider quota/rate-limit 해소 후 live dry-run 재실행
2. Phase 11C afternoon_briefing live 품질 재검증
3. Phase 11C morning_briefing 품질 issue code 보강 여부 확정
4. Phase 12 source gap 보완
5. Telegram 실제 발송 모듈
6. Cloud Run Job + Scheduler 배포
```

## Phase 11C-1 완료: afternoon_briefing 품질 보강

이번 작업에서 다음을 완료했다.

```text
[x] afternoon_briefing analysis live prompt 전용 계약 추가
[x] morning scenario validation 판단 필수화
[x] turnover_expansion_view 판단 필수화
[x] close_checkpoints 성격의 오후/마감 조건 필수화
[x] live analysis 결과에서 오후 브리핑과 무관한 analyst_take 필드 제거
[x] final writing prompt에 afternoon 전용 writing contract 추가
[x] 관련 테스트 추가
```

검증:

```text
python -m unittest -> 136 tests OK
python -m market_briefing validate-samples -> OK
python -m market_briefing eval-report -> 70/70
```

남은 확인:

```text
provider quota 회복 후 afternoon_briefing live dry-run 재실행
quality_score >= 85, professional_quality_score >= 88 확인
```

## Phase 11C-2 완료: 코드 리뷰 반영

이번 작업에서 다음을 완료했다.

```text
[x] final_briefing.parts를 Quality Gate BLOCK 검사 대상에 포함
[x] 최종 발송문 금지 표현/원시 라벨/출처 없는 숫자 검사 추가
[x] afternoon_briefing live analysis 필수 필드 누락 시 fallback/retry 처리
[x] afternoon_briefing 필수 narrative_blocks 누락 시 fallback/retry 처리
[x] 관련 테스트 추가
```

검증:

```text
python -m unittest -> 138 tests OK
python -m market_briefing validate-samples -> OK
python -m market_briefing eval-report -> 70/70
```

다음 작업 후보:

```text
1. provider quota 회복 후 Phase 11B/11C live 재실행
2. afternoon_briefing 품질 점수 개선 확인
3. morning_briefing 품질 보강 여부 확정
4. Phase 12 source gap 보완
```

## Phase 11C-3 완료: afternoon live 재검증과 fail-fast 보강

이번 작업에서 다음을 완료했다.

```text
[x] afternoon_briefing 단독 live 재검증
[x] weak_industry_linkage 대응을 위해 industry/CAPEX/supply-chain/earnings sensitivity 연결 prompt 보강
[x] template_like_output=true live analysis 응답을 성공으로 처리하지 않고 retry/fallback 대상으로 전환
[x] 낮은 품질 응답이 repair_then_send로 넘어가지 않도록 fail-fast 기준 강화
[x] 관련 테스트 추가
```

확인된 live 결과:

```text
1차: quality_score 84, professional_quality_score 84, weak_industry_linkage
2차: quality_score 72, template_like_output=true
3차: Gemini quota 429, GPT fallback template_like_output=true로 실패
```

검증:

```text
python -m unittest -> 139 tests OK
python -m market_briefing validate-samples -> OK
python -m market_briefing eval-report -> 70/70
```

현재 판정:

```text
afternoon_briefing은 품질 기준이 강화된 상태다.
template_like_output=true 응답은 더 이상 통과하지 않는다.
현재 실패는 live 응답 품질 또는 provider quota 문제이며, sample 파이프라인/스키마/기본 검수는 유지 통과한다.
```

다음 작업 후보:

```text
1. Gemini quota 회복 후 afternoon_briefing live 재실행
2. GPT fallback용 afternoon analysis prompt를 더 짧고 강하게 분리
3. analysis 단계 live review/rewrite loop 도입
4. morning_briefing 품질 보강 여부 확정
5. Phase 12 source gap 보완
```

## Phase 11C-4 완료: GPT fallback prompt 분리와 afternoon PASS

이번 작업에서 다음을 완료했다.

```text
[x] afternoon_briefing + github_models_gpt fallback 전용 compact analysis prompt 추가
[x] primary/Gemini prompt와 sample mode 동작 유지
[x] fallback prompt profile을 analysis.afternoon.gpt_fallback.compact.v1로 고정
[x] core_judgment에 핵심/수급/거래대금 중심의 결론 밀도 기준 추가
[x] risk_case에 약해지면/둔화하면/전환되면 기반 조건형 리스크 기준 추가
[x] 관련 테스트 추가
```

live 확인:

```text
outputs/phase11c_afternoon_live_check_5
route: github_models_gpt fallback
quality_score: 94
professional_quality_score: 98
professional_quality.issue_codes: []
delivery_decision: send
telegram_parts: 1
```

검증:

```text
python -m unittest -> 142 tests OK
python -m market_briefing validate-samples -> OK
python -m market_briefing eval-report -> 70/70
```

현재 판정:

```text
afternoon_briefing은 Phase 11C 품질 보강 기준을 통과했다.
남은 source_tier_unrated_fixture 경고는 Phase 12 source gap 보완 대상이다.
```

다음 작업 후보:

```text
1. morning_briefing live 결과 재확인 및 품질 보강 여부 확정
2. Phase 11B 5종 live dry-run 재실행
3. Phase 12 source gap 보완
```

## Phase 11C-5 완료: morning_briefing 품질 보강

이번 작업에서 다음을 완료했다.

```text
[x] morning_briefing live 결과 재확인
[x] morning_briefing 전용 analysis 계약 추가
[x] morning_briefing + github_models_gpt primary compact prompt 추가
[x] 오전 전용 analyst_take 필드 normalization 추가
[x] opening_30min_check 최소 2개 조건 강제
[x] opening_direction / overnight_to_korea_link / opening_30min_check narrative block 강제
[x] 확인 필요 / 데이터 없음 / 자료 없음 / 공식 데이터 부족 / 판단 유보류 문구 fail-fast
[x] template_like_output self-flag false positive 보정
[x] morning final writing contract 추가
```

초기 live 결과:

```text
outputs/phase11c_morning_live_check_1
quality_score: 65
professional_quality_score: 65
block_issues: raw_needs_confirmation_label
professional_quality.issue_codes:
- weak_core_conclusion
- generic_risk_comment
- no_opening_30min_check
- professional_quality_below_threshold
```

보강 후 확인:

```text
전체 run: Gemini review quota 429로 완료 보류
GPT live 생성 경로만 분리 확인:
quality_score: 98
professional_quality_score: 98
delivery_decision: send
professional_quality.issue_codes: []
telegram_parts: 2
```

현재 판정:

```text
morning_briefing은 생성 품질 보강 기준을 통과했다.
이후 Phase 11은 split-batch live evidence 기준으로 안정화 완료 처리한다.
```

Historical next candidates before split-batch acceptance:

```text
1. Gemini/GitHub Models quota reset 이후 Phase 11B/11E 5종 live dry-run 재실행
2. closing_briefing / weekly_strategy_report / monthly_strategy_report 실제 live score와 issue_codes 확인
3. Phase 12 source-enriched briefing_input 기반 재연결 확인
```
## Phase 15J Provider-Limit Dry-Run Stabilization

Status:

```text
[x] Local code hardening completed for afternoon_briefing risk evaluation.
[x] afternoon_intraday_briefing compact live analysis prompt added.
[x] after_hours_briefing live analysis contract and compact prompt added.
[x] Local validation passed: unittest, validate-samples, eval-report 70/70.
[x] Cloud image rebuilt and 9 Cloud Run Jobs updated.
[ ] Phase 15H strict PASS.
[ ] Phase 15I pre-live security gate PASS.
[ ] Broad scheduled Telegram live approval.
```

Latest Cloud Run dry-run result:

```text
date prefix: 2026-06-17
artifact root: outputs/cloudrun_smoke/2026-06-17/post_compact_patch
afternoon_briefing: failed at analysis_output due Gemini quota_exhausted + GitHub Models rate_limited.
afternoon_intraday_briefing: failed at analysis_output due Gemini quota_exhausted + GitHub Models rate_limited.
after_hours_briefing: failed at analysis_output due GitHub Models rate_limited + Gemini quota_exhausted.
telegram_api_call_performed: false
```

Next decision options:

```text
1. Wait for Gemini/GitHub provider reset and rerun only the 3 blocked jobs.
2. Add provider-limit tolerant dry-run classification so Phase 15H can distinguish infrastructure failure from external LLM quota/rate limits.
3. Keep broad Telegram live closed until Phase 15H strict PASS, Phase 15I PASS, and explicit operator approval.
```

## Phase 15J Fix Pack Completion

Status:

```text
[x] Fix after_hours do_not_send regression risk.
[x] Stop normalization from creating missing after_hours_trigger.
[x] Stop normalization from inventing default after-hours strategy/NXT/overnight/checkpoint claims.
[x] Tighten generic_risk_comment evaluator to require trigger + pivot + consequence.
[x] Add Phase 15H provider_limit_blocked NEEDS_REVIEW classification.
[x] Verify local regression: unittest 252 OK, validate-samples OK, eval-report 70/70.
[x] Run provider-limit verification against post_compact_patch manifests.
[x] Build and deploy Phase 15J fix image to all 9 Cloud Run Jobs.
[x] Verify all 9 Cloud Run Jobs remain TELEGRAM_MODE=dry_run with GCS durable output and idempotency.
[x] Run Phase 15I against the latest Phase 15J provider-limit verification report.
[ ] Rerun 3 blocked Cloud Run jobs after provider reset.
[ ] Rerun Phase 15H strict-after-window on a complete downloaded manifest set.
[ ] Rerun Phase 15I after Phase 15H strict PASS.
```

Latest provider-limit verification:

```text
output: outputs/phase15j_provider_limit_verification/2026-06-16
overall_status: NEEDS_REVIEW
provider_limit_blocked_count: 3
telegram_api_call_performed_count: 0
fail_count: 0
```

Latest deployed fix image:

```text
cloud build: da5a2910-ba61-4012-9095-57622edae7aa
digest: sha256:afbd92375e3467ae55d9fce4dd4246d1d43dd292b6777af889176f761deb2f3b
jobs updated: 9/9
runtime safety check: TELEGRAM_MODE=dry_run on all 9 jobs
```

Latest pre-live security gate:

```text
output: outputs/phase15j_pre_live_security_gate/2026-06-16
overall_status: NEEDS_REVIEW
secret_finding_count: 0
broad_live_ready: False
reason: Phase 15H is provider-limit NEEDS_REVIEW, not strict PASS.
```

## Phase 15K Provider Rerun Check

Status:

```text
[x] Operator reran afternoon_briefing, afternoon_intraday_briefing, after_hours_briefing.
[x] Confirmed all 3 failures are still dry_run and Telegram API call count is 0.
[x] Confirmed durable GCS artifacts are persisted.
[x] Classified rerun failures with Phase 15H: FAIL 0, NEEDS_REVIEW 6, provider_limit_blocked_count 3.
[x] Ran Phase 15I against the Phase 15K report: broad_live_ready False.
[x] Added conservative after_hours_briefing template_like_output false-positive correction.
[x] Verified regression: unittest 254 OK, validate-samples OK, eval-report 70/70.
[x] Rebuild and redeploy the Phase 15K fix image to all 9 Cloud Run Jobs.
[x] Verify all 9 Cloud Run Jobs remain TELEGRAM_MODE=dry_run with GCS durable output and idempotency.
[ ] Rerun after_hours_briefing only after provider quota/capacity is available.
[ ] Rerun complete Phase 15H strict-after-window on a complete manifest set.
```

Latest Phase 15K outputs:

```text
phase15h: outputs/phase15k_provider_rerun_check/2026-06-17/phase15h_first_window_verification_report.json
phase15i: outputs/phase15k_provider_rerun_check/2026-06-17/phase15i_pre_live_security_gate_report.json
provider_limit_blocked_count: 3
telegram_api_call_performed_count: 0
broad_live_ready: False
```

Latest deployed Phase 15K fix image:

```text
cloud build: c9390755-f09e-4f4a-92a8-744f2213e5a9
digest: sha256:dd273bb7446511b21c761cefbec62b0da534c48332a417bac43522ff6bde840f
jobs updated: 9/9
runtime safety check: TELEGRAM_MODE=dry_run on all 9 jobs
```

## Phase 15L Provider-limit Aware Rerun Plan

Status:

```text
[x] Add phase15l-provider-rerun-plan CLI.
[x] Generate rerun plan from Phase 15K Phase 15H report without executing GCP/LLM/Telegram calls.
[x] Recommend after_hours_briefing as the first single-job rerun.
[x] Hold Gemini-primary afternoon jobs until Gemini quota reset/capacity is available.
[x] Generate dry-run PowerShell script with gcloud execute commands commented out.
[ ] Execute after_hours_briefing single-job dry-run when operator is ready.
[ ] Fetch after_hours manifest and rerun Phase 15H/15I.
[ ] Execute afternoon jobs only after Gemini quota reset/capacity is available.
```

Latest Phase 15L outputs:

```text
phase15l: outputs/phase15l_provider_rerun_plan/2026-06-17/phase15l_provider_rerun_plan.json
rerun_script: outputs/phase15l_provider_rerun_plan/2026-06-17/gcloud_13_provider_limit_aware_rerun.dry_run.ps1
overall_status: NEEDS_OPERATOR_ACTION
recommended_first_job: after_hours_briefing
telegram_api_execution: False
```

## Phase 15M After-hours Single Rerun

Status:

```text
[x] Execute after_hours_briefing as a single Cloud Run dry-run.
[x] Confirm Telegram remained dry_run and Telegram API call count stayed 0.
[x] Confirm primary GitHub Models response was still rejected as template_like_output=true.
[x] Confirm Gemini fallback returned provider_error HTTP 503 high demand.
[x] Download scheduled manifest, durable manifest, and llm_trace for execution 99qw5.
[x] Add after_hours no-trigger prompt hardening.
[x] Drop trigger-only fields when no after_hours_trigger exists.
[x] Allow case-specific no-trigger analysis to clear template_like_output false-positive.
[x] Verify regression: unittest 258 OK, validate-samples OK, eval-report 70/70.
[x] Rebuild and redeploy the Phase 15M fix image to all 9 Cloud Run Jobs.
[x] Verify all 9 Cloud Run Jobs remain TELEGRAM_MODE=dry_run with GCS durable output and idempotency.
[x] Rerun after_hours_briefing once after deploy.
[x] Confirm after_hours_briefing completed successfully with do_not_send/skipped and Telegram API call false.
[x] Update Phase 15H to treat after_hours do_not_send/skipped as an expected conditional no-send result.
[x] Rebuild and redeploy the Phase 15H conditional no-send verifier update.
```

Latest Phase 15M artifact:

```text
downloaded_manifests: outputs/phase15m_after_hours_single_rerun/2026-06-17/downloaded_manifests
execution: market-briefing-after-hours-briefing-99qw5
status: failed
reason: primary template_like_output=true, fallback Gemini 503 provider_error
telegram_api_call_performed: false
```

Latest deployed Phase 15M fix image:

```text
cloud build: 482fb07e-78f4-47e6-84e9-9cd91ff12d22
digest: sha256:d5c28e51980e44ce10fc69472f9657f3b244dde92a012fcb127a2718b7e60250
jobs updated: 9/9
runtime safety check: TELEGRAM_MODE=dry_run on all 9 jobs
```

Post-deploy after-hours rerun:

```text
execution: market-briefing-after-hours-briefing-f9rjh
scheduled_job_status: skipped
telegram_dispatch_decision: do_not_send
telegram_dispatch_status: skipped
telegram_api_call_performed: false
phase15h status_counts: PASS 1 / NEEDS_REVIEW 5 / FAIL 0
broad_live_ready: False
```

## Phase 15N Afternoon Single Rerun

Status:

```text
[x] Execute afternoon_briefing as a single Cloud Run dry-run.
[x] Confirm Telegram remained dry_run and Telegram API call count stayed 0.
[x] Confirm GCS durable artifacts were written for the failed execution.
[x] Download scheduled manifest, durable manifest, and llm_trace for execution n6dfd.
[x] Classify the failure as provider availability/limit, not broad Telegram readiness.
[x] Run Phase 15H/15I against the downloaded afternoon manifest.
[ ] Rerun afternoon_briefing only after provider capacity/quota is available.
[ ] Do not run afternoon_intraday_briefing until the afternoon provider route is stable.
```

Latest Phase 15N artifact:

```text
downloaded_manifests: outputs/phase15n_afternoon_single_rerun/2026-06-17/downloaded_manifests
execution: market-briefing-afternoon-briefing-n6dfd
status: failed
reason: primary Gemini 503 high demand, fallback GitHub Models 429 rate_limited
telegram_api_call_performed: false
```

Latest Phase 15N verification:

```text
phase15h: outputs/phase15n_afternoon_single_rerun/2026-06-17/phase15h_first_window_verification_report.json
phase15i: outputs/phase15n_afternoon_single_rerun/2026-06-17/phase15i_pre_live_security_gate_report.json
provider_limit_blocked_count: 1
telegram_api_call_performed_count: 0
broad_live_ready: False
```

Next decision:

```text
Stop immediate reruns for Gemini-primary afternoon jobs while provider capacity is unavailable.
Choose either provider capacity/quota adjustment or a later one-job retry window.
Broad scheduled Telegram live remains closed.
```

## Phase 15O LLM Run Call Budget Guard

Status:

```text
[x] Add RuntimeConfig.llm_run_call_budget.
[x] Add LLM_RUN_CALL_BUDGET to .env.example.
[x] Add CLOUD_RUN_LLM_RUN_CALL_BUDGET=2 as the Cloud Run scheduled dry-run default.
[x] Stop LlmRouter before client creation when actual provider calls reach the run budget.
[x] Record budget-blocked calls as status=skipped and error_category=llm_budget_exceeded in llm_trace.json.
[x] Include llm_budget_exceeded in Phase 11 limit summaries.
[x] Include llm_budget_exceeded in Phase 15H provider_limit_blocked NEEDS_REVIEW classification.
[x] Generate Phase 14B budget-aware deployment plan.
[x] Build and push a new image.
[x] Update all 9 Cloud Run Jobs with the new image and LLM_RUN_CALL_BUDGET=2.
[x] Verify all 9 Cloud Run Jobs remain TELEGRAM_MODE=dry_run with GCS durable output and idempotency.
[x] Execute one after_hours_briefing smoke and confirm provider calls stop after 2.
[x] Run Phase 15H/15I against the budget smoke manifest.
```

Latest Phase 15O deployment:

```text
cloud build: c41cf416-2f57-439b-b954-734df3051022
digest: sha256:61a7e26c73bc5a8fadcdee80cf890673c080f62b33ef6ed37d23c48ad341310f
jobs updated: 9/9
runtime safety check: TELEGRAM_MODE=dry_run, DURABLE_OUTPUT_STORE=gcs, TELEGRAM_IDEMPOTENCY_STORE=gcs, LLM_RUN_CALL_BUDGET=2
```

Latest Phase 15O artifacts:

```text
deployment_plan: outputs/phase15o_llm_call_budget_deployment_plan/2026-06-17
downloaded_manifests: outputs/phase15o_llm_call_budget_smoke/2026-06-17/downloaded_manifests
execution: market-briefing-after-hours-briefing-kzwsm
status: failed by intentional llm_budget_exceeded guard
actual provider calls: 2
telegram_api_call_performed: false
phase15h: outputs/phase15o_llm_call_budget_smoke/2026-06-17/phase15h_first_window_verification_report.json
phase15i: outputs/phase15o_llm_call_budget_smoke/2026-06-17/phase15i_pre_live_security_gate_report.json
broad_live_ready: False
```

Next decision:

```text
Use budget-limited single-job live dry-runs for provider diagnostics.
Do not expect full final_briefing completion while LLM_RUN_CALL_BUDGET=2.
Raise the budget only for an explicitly approved quality completion run.
Broad scheduled Telegram live remains closed.
```

## Phase 15P Phase14B Durable Readiness Guard

Status:

```text
[x] Add Phase14B cloud_run_durable_storage_ready readiness check.
[x] Require TELEGRAM_IDEMPOTENCY_STORE=gcs for Cloud Run scheduled dry-runs.
[x] Require TELEGRAM_IDEMPOTENCY_GCS_BUCKET or GCS_BUCKET.
[x] Require DURABLE_OUTPUT_STORE=gcs for Cloud Run scheduled dry-runs.
[x] Require DURABLE_OUTPUT_GCS_BUCKET or GCS_BUCKET.
[x] Make Phase14B overall_status NEEDS_REVIEW when durable GCS readiness is false.
[x] Add report Markdown durable storage readiness and issue output.
[x] Add regression test for missing GCS durable settings.
[x] Add non-secret GCS runtime metadata to .env.
[x] Regenerate Phase14B plan and confirm PASS with GCS settings.
```

Latest Phase 15P artifacts:

```text
output: outputs/phase15p_phase14b_readiness_guard/2026-06-17
phase14b overall_status: PASS
command_plan_ready: True
cloud_run_durable_storage_ready: True
cloud_run_job_count: 9
scheduler_job_count: 9
```

Verification:

```text
python -m unittest: 262 tests OK
python -m market_briefing validate-samples: OK
python -m market_briefing eval-report: 70/70
```

Next decision:

```text
Phase14B deploy scripts are usable only when cloud_run_durable_storage_ready=True.
Continue with the next lower-priority review fix: budget diagnostic ordering or non-negative budget validation.
Broad scheduled Telegram live remains closed.
```

## Phase 15Q LLM Budget Diagnostics Guard

Status:

```text
[x] Move LLM_RUN_CALL_BUDGET check after missing_credential detection.
[x] Move LLM_RUN_CALL_BUDGET check after provider_cooldown detection.
[x] Keep LLM_RUN_CALL_BUDGET check before client creation and provider API call.
[x] Reject negative LLM_DAILY_BUDGET_LIMIT.
[x] Reject negative LLM_RUN_CALL_BUDGET.
[x] Reject negative CLOUD_RUN_LLM_RUN_CALL_BUDGET in Phase14B.
[x] Add regression tests for budget not masking missing_credential.
[x] Add regression tests for budget not masking provider_cooldown.
[x] Build and deploy updated image to all 9 Cloud Run Jobs.
[x] Verify all 9 Cloud Run Jobs remain dry_run/gcs/budget=2.
```

Latest Phase 15Q deployment:

```text
cloud build: 968fdfdf-d7e6-4e9e-b660-297c5adb3017
digest: sha256:e30022c6997295de6b69d3e7d90ce64838237cafad4efe68355d264766aadb2c
jobs updated: 9/9
runtime safety check: TELEGRAM_MODE=dry_run, DURABLE_OUTPUT_STORE=gcs, TELEGRAM_IDEMPOTENCY_STORE=gcs, LLM_RUN_CALL_BUDGET=2
```

Verification:

```text
python -m unittest: 267 tests OK
python -m market_briefing validate-samples: OK
python -m market_briefing eval-report: 70/70
```

Next decision:

```text
Provider diagnostics are now less likely to be hidden by the run-call budget.
Continue one-briefing-at-a-time provider smoke only when needed.
Broad scheduled Telegram live remains closed.
```

## Phase 15R Afternoon Budget-Limited Provider Smoke

Status:

```text
[x] Verify afternoon_briefing Cloud Run env remains dry_run/gcs/live with LLM_RUN_CALL_BUDGET=2.
[x] Execute one manual Cloud Run dry-run smoke for afternoon_briefing.
[x] Download GCS durable artifacts for the failed execution.
[x] Inspect llm_trace and confirm actual provider calls stopped at the run budget.
[x] Run Phase 15H strict verification against the downloaded manifest.
[x] Run Phase 15I pre-live security gate against the Phase 15H report.
[ ] Decide whether to keep budget=2 diagnostics or approve a higher-budget quality completion smoke.
```

Latest Phase 15R artifacts:

```text
execution: market-briefing-afternoon-briefing-fxtjm
downloaded_manifests: outputs\phase15r_afternoon_budget_smoke\2026-06-17\downloaded_manifests
phase15g_compat_report: outputs\phase15r_afternoon_budget_smoke\2026-06-17\phase15g_afternoon_budget_smoke_plan.json
phase15h: outputs\phase15r_afternoon_budget_smoke\2026-06-17\phase15h_first_window_verification_report.json
phase15i: outputs\phase15r_afternoon_budget_smoke\2026-06-17\phase15i_pre_live_security_gate_report.json
```

Result:

```text
Cloud Run status: failed
failure class: intentional llm_budget_exceeded guard
actual provider calls: 2
Gemini primary analysis_output: provider_error HTTP 503 high demand
GitHub Models fallback analysis_output: success
analyst_memo primary/fallback: skipped by llm_budget_exceeded
durable_output_status: completed
durable_file_count: 16
telegram_api_call_performed: false
```

Latest Phase 15R verification:

```text
phase15h overall_status: NEEDS_REVIEW
phase15h strict_after_window: True
phase15h provider_limit_blocked_count: 1
phase15h telegram_api_call_performed_count: 0
phase15i overall_status: NEEDS_REVIEW
phase15i secret_finding_count: 0
phase15i broad_live_ready: False
```

Next decision:

```text
For provider diagnostics, keep one-briefing-at-a-time smoke with LLM_RUN_CALL_BUDGET=2.
For end-to-end live quality completion, explicitly approve a higher per-run budget before retrying.
Broad scheduled Telegram live remains closed.
```

## Phase 15S Afternoon Higher-Budget E2E Dry-run Smoke

Status:

```text
[x] Temporarily raise afternoon_briefing LLM_RUN_CALL_BUDGET from 2 to 6.
[x] Execute one afternoon_briefing Cloud Run dry-run smoke.
[x] Download GCS durable artifacts for execution bzv94.
[x] Confirm final_briefing fallback path reached success before analyst_review budget exhaustion.
[x] Run Phase 15H/15I against budget 6 artifacts.
[x] Temporarily raise afternoon_briefing LLM_RUN_CALL_BUDGET from 6 to 8 for one retry.
[x] Execute one afternoon_briefing Cloud Run dry-run smoke.
[x] Download GCS durable artifacts for execution gm56r.
[x] Run Phase 15H/15I against budget 8 artifacts.
[x] Restore afternoon_briefing LLM_RUN_CALL_BUDGET to 2.
[ ] Harden raw network error classification before another higher-budget retry.
```

Budget 6 result:

```text
execution: market-briefing-afternoon-briefing-bzv94
date_kst: 2026-06-17
temporary budget: 6
Cloud Run status: failed
actual provider trace: Gemini 503 three times, GitHub Models fallback success three times
pipeline reached: final_briefing fallback success
pipeline stopped at: analyst_review because LLM_RUN_CALL_BUDGET=6 was exhausted
durable_output_status: completed
telegram_api_call_performed: false
phase15h overall_status: NEEDS_REVIEW
phase15h provider_limit_blocked_count: 1
phase15i broad_live_ready: False
```

Budget 8 result:

```text
execution: market-briefing-afternoon-briefing-gm56r
date_kst: 2026-06-18
temporary budget: 8
Cloud Run status: failed
actual provider trace: Gemini analysis_output primary provider_error HTTP 503
pipeline stopped at: raw IncompleteRead(0 bytes read, 126 more expected)
durable_output_status: completed
telegram_api_call_performed: false
phase15h overall_status: FAIL
phase15h provider_limit_blocked_count: 0
phase15i broad_live_ready: False
```

Current safe runtime state:

```text
afternoon_briefing LLM_RUN_CALL_BUDGET: 2
TELEGRAM_MODE: dry_run
DURABLE_OUTPUT_STORE: gcs
TELEGRAM_IDEMPOTENCY_STORE: gcs
Broad scheduled Telegram live: closed
```

Next decision:

```text
Implement a network-error hardening pass before another high-budget Cloud Run retry.
Specifically, raw IncompleteRead-style provider/network failures should be classified as network_error and preserved in llm_trace.
Do not open broad scheduled Telegram live.
```

## Phase 15T LLM Network Error Hardening

Status:

```text
[x] Classify http.client.IncompleteRead as LlmError(error_category=network_error).
[x] Classify connection-style HTTP transport errors as network_error.
[x] Preserve raw network exceptions in LlmRouter llm_trace entries.
[x] Extend Phase15H provider/transport NEEDS_REVIEW classification to network_error.
[x] Add regression tests for IncompleteRead classification.
[x] Re-run Phase15H against the Phase 15S gm56r artifact and confirm NEEDS_REVIEW.
[x] Run Phase15I against the reclassified report and confirm broad_live_ready=false.
[x] Build and push the Phase 15T hardened image.
[x] Update all 9 Cloud Run Jobs with the hardened image.
[x] Verify all 9 Cloud Run Jobs remain dry_run/gcs/budget=2.
```

Latest Phase 15T artifacts:

```text
phase15h: outputs\phase15t_network_error_hardening\2026-06-18\phase15h_first_window_verification_report.json
phase15i: outputs\phase15t_network_error_hardening\2026-06-18\phase15i_pre_live_security_gate_report.json
```

Verification:

```text
python -m unittest tests.test_llm_routing tests.test_phase15h_first_window_verification: 69 tests OK
python -m unittest: 270 tests OK
python -m market_briefing validate-samples: OK
python -m market_briefing eval-report: 70/70
```

Deployment:

```text
cloud build: a639ff8d-fe6e-4cc0-b30e-90f4cba7832a
image digest: sha256:8e61e644b1c6651458a6a76e85f153f56fa0aa09f1a919dd200b0d208ce8546c
jobs updated: 9/9
runtime safety check: TELEGRAM_MODE=dry_run, DURABLE_OUTPUT_STORE=gcs, TELEGRAM_IDEMPOTENCY_STORE=gcs, LLM_RUN_CALL_BUDGET=2
```

Next decision:

```text
Rerun one afternoon_briefing dry-run only, with TELEGRAM_MODE=dry_run and a controlled temporary LLM_RUN_CALL_BUDGET.
If provider transport fails again, confirm llm_trace records network_error instead of raw IncompleteRead.
Broad scheduled Telegram live remains closed.
```

## Phase 15AH Afternoon Live Rollout Fix Pack

Scope:

```text
1. Make telegram_send_manifest.live_send_confirmed mean an actual successful live Telegram send.
2. Strengthen afternoon_briefing weak_core_conclusion handling.
3. Recheck afternoon_briefing with local dry-run and selected live LLM smoke.
4. Decide whether the core 3 limited live rollout should be retried.
```

Implemented:

```text
telegram_send_manifest.live_send_confirmed now requires send_mode=live, api_call_performed=true, and dispatch_status=sent.
Blocked live attempts, including repair_required, no longer count as live_send_confirmed.
afternoon_briefing final writing contract now requires the first sentence to carry the morning scenario verdict, driver, and close implication.
afternoon_briefing analysis contract now requires analyst_take.core_judgment to front-load the morning scenario verdict, driver, and close implication.
afternoon_briefing live analysis normalization now front-loads core_judgment and rewrites generic risk into a conditional close-risk sentence using existing analyst_take material only.
```

Verification:

```text
python -m unittest -> 304 tests OK
python -m market_briefing validate-samples -> OK
python -m market_briefing eval-report -> 70/70

local sample dry-run:
outputs/phase15ah_afternoon_dry_run_after_fix/2026-06-30/afternoon_briefing
quality_score: 94
professional_quality_score: 98
analyst_review issue_codes: []
telegram_send_manifest: dry_run, ready_to_send, api_call_performed=false, live_send_confirmed=false
```

Live LLM smoke:

```text
first live LLM smoke before the normalizer hardening completed pipeline but remained NEEDS_REVIEW:
quality_score: 74
professional_quality_score: 74
issue_codes: generic_risk_comment, professional_quality_below_threshold, weak_core_conclusion

second live LLM smoke after the normalizer hardening stopped before quality review because of provider state:
Gemini primary analysis_output: provider_error HTTP 503 high demand
GitHub fallback analysis_output: network_error read timeout
quota_exhausted: 0
rate_limited: 0
prompt_too_large: 0
```

Decision:

```text
Do not retry the core 3 limited scheduled live rollout yet.
Next retry should wait for a clean afternoon_briefing provider smoke or run a fresh controlled provider smoke when Gemini/GitHub status is stable.
Broad scheduled Telegram live remains closed.
```

## Phase 15AI Afternoon Provider Smoke Pass And Core 3 Retry Plan

Scope:

```text
Deploy the Phase 15AH/15AI fix pack to Cloud Run in dry_run mode.
Re-run a single afternoon_briefing provider smoke.
If the single smoke passes, generate a fresh core 3 limited live retry plan.
Do not perform a Telegram live API call from this step.
```

Implemented:

```text
professional_quality risk balance now accepts source-specific downside language such as program selloff leading to index downside expansion.
afternoon_briefing live analysis normalization now treats risk text without a conditional pivot as insufficient and prepends a facts-locked conditional risk sentence.
Regression tests were added for both cases.
```

Verification:

```text
python -m unittest -> 306 tests OK
python -m market_briefing validate-samples -> OK
python -m market_briefing eval-report -> 70/70
```

Cloud Run deployment:

```text
cloud build: fa58d88a-2117-4ae4-af51-41e4d8880897
image digest: sha256:61a74f48e1d528682990c59518aff7da38954e04dcd9f08628cbf0192ff8a3fa
jobs updated: 9/9
runtime safety check: TELEGRAM_MODE=dry_run, LLM_RUN_CALL_BUDGET=2, no --confirm-live-send
```

Afternoon provider smoke:

```text
execution: market-briefing-afternoon-briefing-6pcpf
status: completed
quality_score: 98
professional_quality_score: 98
quality_issue_codes: []
analyst_review_issue_codes: []
telegram_dispatch_decision: ready_to_send
telegram_dispatch_status: ready
telegram_api_call_performed: false
live_send_confirmed: false
llm_calls: 4
```

Core 3 retry plan:

```text
target date: 2026-07-01 KST
plan_json: outputs\phase15ae_limited_live_rollout\2026-07-01\phase15ae_limited_live_rollout_plan.json
plan_md: outputs\phase15ae_limited_live_rollout\2026-07-01\phase15ae_limited_live_rollout_plan.md
overall_status: NEEDS_OPERATOR_APPROVAL
evidence_ready: true
target briefings: morning_intraday_briefing, afternoon_briefing, closing_briefing
estimated_max_provider_calls: 24
telegram_api_execution: false
broad_live_telegram_closed: true
```

Next decision:

```text
Review the 2026-07-01 Phase 15AE operator scripts before any live action.
If approved, use only the generated limited-live operator path.
Broad scheduled Telegram live remains closed.
```

Precheck update:

```text
2026-07-01 precheck script: PASS
target job env/secret/args guards: PASS
non-target dry_run env/args guards: PASS
all Scheduler jobs: ENABLED
Windows task registration status: not registered yet
10:30 live-isolation wrapper guard: allows only 2026-07-01 10:25:00..10:34:59 KST
16:35 fetch/verify wrapper: restore runs in finally
17:05 restore failsafe wrapper: present
```

Windows task registration:

```text
registered_at: 2026-06-30 KST
Phase15AE-20260701-1030-IsolateTargetsLive: Ready, next_run=2026-07-01 10:30 KST, StartWhenAvailable=false
Phase15AE-20260701-1035-MonitoringGuard: Ready, next_run=2026-07-01 10:35 KST
Phase15AE-20260701-1635-FetchVerifyRestore: Ready, next_run=2026-07-01 16:35 KST
Phase15AE-20260701-1705-RestoreFailsafe: Ready, next_run=2026-07-01 17:05 KST
LastTaskResult=267011 is the initial not-yet-run state for these newly registered tasks.
```

2026-07-01 result:

```text
verification_report: outputs\phase15ae_limited_live_rollout\2026-07-01\phase15ae_limited_live_rollout_verification_report.json
overall_status: PASS
target_pass_count: 3/3
telegram_api_call_performed_count: 3
live_send_confirmed_count: 3
sent_attempt_count: 7
non_target_live_send_count: 0
broad_live_telegram_closed: true
restore_state: all 9 Cloud Run Jobs dry_run, LLM_RUN_CALL_BUDGET=2, no --confirm-live-send; all Scheduler jobs ENABLED
```

2026-07-02 stability rerun:

```text
plan_json: outputs\phase15ae_limited_live_rollout\2026-07-02\phase15ae_limited_live_rollout_plan.json
overall_status: NEEDS_OPERATOR_APPROVAL
evidence_ready: true
target briefings: morning_intraday_briefing, afternoon_briefing, closing_briefing
precheck: PASS
windows tasks: registered and Ready for 10:30, 10:35, 16:35, 17:05 KST on 2026-07-02
current runtime after registration: all 9 Cloud Run Jobs remain dry_run, LLM_RUN_CALL_BUDGET=2, no --confirm-live-send
next required check: after 2026-07-02 17:05 KST run the 2026-07-02 Windows task status script and inspect the verification report
```

## Phase 15AT Closing Consistency and Regular Repair

Implemented:

```text
closing program/investor direction consistency normalization
verified-fact liquidity direction BLOCK and sign-aware Evidence Pack wording
one-cycle regular repair with review -> fallback -> primary provider routing
deterministic initial BLOCK review to preserve call budget
partial repair overlay for omitted required fields
source-lock neutralization when directional liquidity facts are absent
Telegram analyst_review.passed hard gate
```

Verification and deployment:

```text
python -m unittest: 339/339 OK
validate-samples: OK
eval-report: 70/70
collector-secrets: 20/20 ready
Cloud Build: 99240456-20cc-488b-8982-3849e264ef1b
image digest: sha256:8dd21102d27a0a637601f4369bff324d167f0590775aa83df7c7565dd6e1075c
jobs updated: 9/9
final precheck: PASS, all jobs dry_run / budget 2 / no confirm-live-send
```

Current decision:

```text
Phase 15AT code and safety deployment: complete.
Phase 15AT live provider acceptance: pending because final reviewer hit Gemini 503 and GitHub Models 429.
Telegram API calls during Phase 15AT provider smokes: 0.
Broad live and closing live canary: NO-GO.
Next: Phase 15AU source completeness and provider-stable closing single dry-run.
```

## Phase 15AU Closing Source Completeness

Implemented:

```text
KIS official read-only closing liquidity collector
KOSPI/KOSDAQ foreign, institution, individual, financial-investment, fund and program records
explicit provider-value and KRW multiplier audit fields
detailed investor and ETF source-lock
attributed KOSDAQ institution/program evidence facts
```

Verification:

```text
python -m unittest: 352/352 OK
validate-samples: OK
eval-report: 70/70
collector-secrets: 21/21 ready
source-only KIS smoke: collected, records 12, mapped 12, data refs 12
LLM API call: false
Telegram API call: false
```

Current decision:

```text
Phase 15AU local/source acceptance: complete
Cloud Run deployment: pending Phase 15AV
closing live canary and broad live: NO-GO
```

## Phase 15AU Fix Pack 2026-07-11

Completed:

```text
confirmed and attributed primary liquidity evidence only
today-only KIS program collection guard
actual retrieval timestamp preservation
market/entity/theme-aware closing source-lock
KIS registry and 12-record completeness validation
fixture source metadata alignment
module split for focused collector/evidence responsibilities
```

Verification:

```text
python -m unittest: 361/361 OK
validate-samples: OK
eval-report: 70/70
collector-secrets: 21/21 ready
closing sample: evidence_match true, quality 94, professional 100, Telegram API false
```

Next gate:

```text
Phase 15AV may deploy only with TELEGRAM_MODE=dry_run and LLM_RUN_CALL_BUDGET=2.
The first source-enriched closing Cloud Run execution must use a current KST business date because the program endpoint is today-only.
Telegram live and broad scheduled live remain closed.
```

## Phase 15AV Deployment 2026-07-11

Completed:

```text
Cloud Build 5fd173c5-d235-49bc-be5a-4c3812a4e1b3 SUCCESS
image digest sha256:f74b8d643e0ac46fef55d8c29120fc5d00ecee0eb95d69cb7658de0ed09f1002
9/9 Cloud Run Jobs updated
9/9 Jobs verified at Telegram dry_run / budget 2 / no confirm-live-send
9/9 Scheduler jobs ENABLED
non-business-day closing startup smoke skipped_not_due / errors 0
Telegram API call false
```

Pending:

```text
2026-07-13 16:10 KST 이후 closing source-enriched sample pipeline
12 KIS records, 12 mapped records and 12 data refs verification
provider-stable closing live-LLM dry-run only after sample PASS
```

Scheduled verification state:

```text
closing Job is armed for automatic 2026-07-13 16:20 KST execution
collector_mode=live / llm_mode=sample / telegram_mode=dry_run / budget=2
no local PowerShell window is required for execution
post-window manifest verification remains pending
```

## Phase 15AV Post-window Fix Pack 2026-07-14

```text
Observed execution: market-briefing-closing-briefing-bf8c5
KIS trust boundary: PASS (12 raw / 12 mapped / 12 verified refs)
Durable GCS output: PASS (36 files)
Telegram API: false
Pipeline status: repair_required because sample fixture direction opposed live KIS facts
```

Fix Pack sequence:

```text
[x] source-aware deterministic closing sample analysis
[x] empty golden evidence comparison semantics
[x] KIS regular-session data_as_of provenance
[x] explicit KST Telegram manifest timestamp
[ ] full local regression verification
[ ] dry_run/budget2 Cloud Build and 9-job image update
[ ] closing source-enriched sample rerun
[ ] provider-stable closing live-LLM decision after rerun PASS
```

Telegram live and broad scheduled live remain NO-GO.

Local replay result:

```text
[x] full local unit/schema/eval/secret-presence gates
[x] actual 2026-07-13 closing input strict JSON parse
[x] actual input sample replay: quality 95 / professional 95
[x] evidence_match=true / delivery_decision=send / Telegram 1 part
[x] no quality BLOCK/WARN and no professional issue codes
[ ] build the Fix Pack image
[ ] update Cloud Run Jobs without changing dry_run/budget2 safety defaults
[ ] verify one post-deployment scheduled closing execution
```

Pre-window time-gate follow-up:

```text
[x] reproduce same-day early manual execution at 08:41 KST
[x] verify no Telegram API call occurred
[x] add due_only = calendar_due AND time_due
[x] add regression test preventing collection before send_at_kst
[x] add .gcloudignore and verify sensitive upload hits=0
[ ] rebuild and deploy the time-gate image with dry_run/budget2
[ ] verify the 2026-07-14 16:20 KST Scheduler namespace only
```

Deployment update:

```text
[x] build phase15av-time-gate-20260714-r2
[x] update all 9 Cloud Run Jobs
[x] preserve dry_run/budget2 and remove live confirmation from all jobs
[x] Cloud pre-window guard smoke: skipped_not_due with 2 manifest files
[ ] after 2026-07-14 16:25 KST, inspect Scheduler execution and GCS manifests
```

Mixed-market scope Fix Pack:

```text
[x] identify the 2026-07-14 unsupported direction root cause
[x] require KOSPI scope on KOSPI-only aggregate flow claims
[x] require KOSPI scope on the directional program checkpoint
[x] add failing-first mixed-market regression test
[x] actual 2026-07-14 input replay passes at 95/95
[x] full local regression 366/366
[ ] build and deploy the Fix Pack image with dry_run/budget2
[ ] verify the next 16:20 KST scheduled closing run
```

Deployment result:

```text
[x] build phase15aw-mixed-market-scope-20260715-r1
[x] deploy to 9/9 Cloud Run Jobs
[x] retain TELEGRAM_MODE=dry_run and LLM_RUN_CALL_BUDGET=2
[ ] inspect the 2026-07-16 post-window Cloud Run and GCS manifests
```

## Phase 15AX: Closing Live LLM Dry-run

```text
[x] 2026-07-16 scheduled closing input strict parse and source verification
[x] analyst_memo prompt token-limit compaction
[x] source-grounded closing regular repair
[x] closing live analysis pre-grounding and call-count reduction
[x] closing final writer fact-lock contract
[x] r6 quality/professional/live-review 98/98/92
[x] r6 LLM 4/4 success, provider limit 0
[x] r6 issue codes and quality BLOCK/WARN empty
[x] Telegram dry-run ready_to_send, API false
[x] Phase 15AY event-causality and unconfirmed-headline numeric guard
[x] full final regression after Phase 15AY: 376/376, Eval 70/70
[ ] dry_run/budget2 Cloud Run Fix Pack deployment plan
```

Operational boundary:

```text
Telegram live: not approved
broad scheduled live: not approved
Cloud Run deployment/config change: not performed in Phase 15AX
```

## Phase 15AY: Final Source Guard

```text
[x] final source guard 모듈 분리
[x] unsupported event causality BLOCK
[x] unconfirmed headline numeric replay BLOCK
[x] provider fallback 연결
[x] Quality Gate/Phase 11 report 이중 검수
[x] weekly/after-hours false positive 회귀 보강
[x] closing live r1 98/98/92 PASS
[x] Telegram dry-run ready, API false
[ ] Phase 15AZ deployment plan

## Phase 15AZ: Fix Pack Deployment Plan

```text
[x] add approval-gated image-only deployment planner
[x] preserve closing sample and other eight live LLM modes
[x] preserve all jobs at Telegram dry_run and budget 2
[x] add read-only precheck and verify scripts
[x] add closing provider smoke with mandatory restore
[x] run read-only precheck against the nine deployed Jobs: PASS 9/9
[x] operator-approved Cloud Build SUCCESS
[x] operator-approved nine-job image-only update PASS
[x] verify runtime preservation and Scheduler state
[x] operator-approved closing provider smoke PASS
[x] restore closing to sample/budget2 and verify 9/9 Jobs
[ ] decide whether to open one limited scheduled closing live-LLM dry-run window

## Phase 15BA: Scheduled Closing Live-LLM Dry-run

```text
[x] approval received
[x] KRX holiday correction: 2026-07-17 -> 2026-07-20
[x] calendar regression coverage
[x] closing-only prepare and restore scripts
[x] Windows one-shot registration with no-overwrite guard
[x] strict scheduled namespace verifier
[x] register 2026-07-20 tasks: Ready 4/4
[x] build and deploy the KRX holiday calendar hotfix image to 9 Jobs
[x] regenerate Phase 15BA expected-image scripts in place; task replacement not required
[x] post-hotfix Cloud Run/Scheduler precheck PASS
[ ] execute and verify the scheduled window
```

No Cloud Build, Cloud Run update, Scheduler mutation, or Telegram API call is authorized by plan generation.

## Phase 15BB: Cloud-native Closing Retry

```text
[x] diagnose Phase 15BA missed prepare: Windows host slept through the window
[x] confirm Cloud Scheduler executed closing with sample/budget2/dry_run
[x] confirm Telegram API call count 0
[x] identify live/budget2 scheduled failures across regular briefings
[x] add Cloud Tasks one-shot execution-override planner
[x] add all-job sample/budget2/dry_run normalization plan
[x] add strict manifest verification and IAM cleanup scripts
[x] add closing-only Scheduler isolation to prevent duplicate 16:20 executions
[x] generate 2026-07-21 local plan
[x] read-only readiness: Cloud Tasks API disabled, queue missing, override role absent
[x] regression: unittest 406/406, validate-samples OK, eval 70/70
[x] approve and run safe-default normalization
[x] post-normalization precheck PASS 9/9
[x] preserve image, live collector, due-only, and 15 secret bindings per Job
[x] confirm 9/9 Schedulers remain ENABLED
[x] approve and run Cloud Tasks setup
[x] enable Cloud Tasks API and create RUNNING queue with maxAttempts=1
[x] grant roles/run.developer to the scheduler service account on closing Job only
[x] fix expected-missing gcloud probe under PowerShell Stop mode
[x] regression: unittest 407/407, validate-samples OK, eval 70/70
[x] approve closing Scheduler isolation and create one-shot closing task
[x] verify closing Scheduler PAUSED and non-target Schedulers ENABLED 8/8
[x] verify task schedule 2026-07-21 16:20 KST and no immediate execution
[x] execute one-shot and fetch the scheduled/durable manifests
[x] resume closing Scheduler and remove temporary override role
[x] classify strict failure as unsupported_liquidity_direction false positive
[x] add and verify the local liquidity source-lock fix pack
[ ] build/deploy the fix image and rerun one isolated closing dry-run
[ ] phase15bb_closeout_report.json PASS
```

Telegram live와 broad scheduled live는 계속 `NO-GO`다.

## Phase 15BC And Phase 17 Parallel Readiness

```text
[x] Phase 15BC source-enriched live input 9/9 생성
[x] Phase 15BC input preflight PASS, issue codes 0
[~] Phase 15BB strict verification FAIL classified; cleanup and local fix completed
[ ] Phase 15BC provider batches 1-3 and aggregate
[x] Phase 17 read-only IAM/secret/source-license audit
[x] Phase 17 retention and observability recommendation documented
[x] Phase 17 safe scheduled operational event implemented
[x] Phase 17 source/provider-limit/quality/delivery fields tested
[x] Phase 17 metric/lifecycle plan generated
[x] Phase 17 read-only GCP precheck PASS
[x] Replace draft runbook with current production runbook
[x] Add schema-validated 12-item incident action catalog
[x] Phase 17 safe image-only deployment plan and partial rollback guard generated
[x] Phase 17 deployment precheck blocks before Phase 15BB closeout
[ ] Phase 17 temporary IAM cleanup verification
[ ] Phase 17 Cloud Run image deployment with structured events
[ ] Phase 17 approved log metric and alert implementation
[ ] Phase 17 retention/lifecycle approval and implementation
```

## Active Gate Update - 2026-07-22 Pre-Window

```text
[x] Phase 15BB closing one-shot scheduled for 2026-07-22 16:20 KST
[x] closing Scheduler PAUSED; non-target Schedulers remain enabled
[x] Cloud Task scheduleTime verified as 2026-07-22T07:20:00Z
[x] Phase 15BC live source-enriched inputs valid 9/9
[x] Phase 15BC aggregate provenance hard gate implemented
[x] Phase 15BD non-mutating approval planner implemented
[x] Phase 15I now checks .gitignore, .dockerignore, and .gcloudignore
[x] regression: unittest 553/553, validate-samples OK, eval 70/70
[x] collector readiness 21/21, compileall OK, no-excuse audit clean
[ ] Phase 15BB strict closeout after the 16:20 KST window
[ ] Phase 15BC provider batches 1-3 and aggregate 9/9
[ ] fresh Phase 15I report from current strict evidence
[ ] Phase 15BD operator approval for first controlled Telegram day
```

No early one-shot execution is allowed. The 16:45 KST heartbeat performs the
read-only inspection and strict verification, restores the closing Scheduler,
removes temporary IAM, and confirms all nine Jobs are back at sample mode,
budget 2, and Telegram `dry_run` before Phase 15BC can begin.

## Active Gate Update - 2026-07-22 Closeout

```text
[x] one-shot triggered at 16:20 KST
[x] manifests fetched and strict verifier executed
[ ] strict verification PASS: failed before final artifacts
[x] root cause classified: GPT 429 then unsafe Gemini liquidity direction
[x] closing Scheduler restored to ENABLED
[x] temporary closing roles/run.developer removed
[x] all 9 Jobs restored/verified at sample, budget 2, Telegram dry_run
[x] source-locked regular closing baseline fail-safe implemented locally
[x] actual 2026-07-22 input sample replay: quality 95 / professional 95 / send
[x] regression: unittest 554/554, validate-samples OK, eval 70/70
[x] approved Cloud Build and 9-Job image-only update
[x] safe-baseline post-deployment runtime guard PASS 9/9
[x] 2026-07-23 scheduled closing candidate generated and read-only precheck PASS
[x] Phase 15BA plan no longer infers operator approval
[x] pre-registration Windows task status reports NOT_REGISTERED 4/4
[x] closing-only provider smoke attempted with Telegram dry_run; no API send
[x] root cause classified as repair-path budget contract mismatch
[ ] repair-capable budget 10 contract and scripts
[ ] closing-only provider smoke rerun with explicit budget 10 approval
[ ] operator approval for 2026-07-23 Windows task registration
[ ] isolated closing verification rerun and Phase 15BB closeout PASS
[ ] Phase 15BC provider batches 1-3
```

Deployment candidate:

```text
output: outputs/phase15bb_source_locked_fallback_deployment/2026-07-22
target image: phase15bb-closing-safe-baseline-20260722-r1
plan: DEPLOYED
read-only runtime precheck: PASS 9/9
PowerShell parse: PASS 6/6
image update scope: image only, 9 Jobs
Telegram live flags: 0
Cloud Build: 0ac92da1-2023-469e-8707-24fa9d796cea / SUCCESS
deployed digest: sha256:b17b6f5ee2fc845fc09508645a0a00f540276a98f4d552c50b1f2e2c5368f2e8
post-update runtime guard: PASS 9/9
```

```text
closeout heartbeat: deleted after completion
Cloud Build upload files: 401
unauthorized sensitive upload hits: 0
.env.example placeholder: intentionally included
```

## Current Work - 2026-07-25

```text
[x] Phase 16 Dashboard Cloud Build
[x] Phase 17 observability/lifecycle plan hardening
[x] five alert-policy templates without stored notification channel
[x] separate approval-gated metric/alert/lifecycle scripts
[x] read-only runtime snapshot and closeout verifier
[x] actual Cloud Logging severity alignment
[x] PowerShell UTF-8 no-BOM compatibility
[x] immutable Dashboard digest deployment contract
[x] runtime identity project-role/key guards and single-admin IAP verifier
[x] full regression 638/638, samples PASS, eval 70/70, collectors 21/21
[ ] Phase 16 Dashboard read-only Cloud Run Service deployment approval
[ ] Phase 17 operator resources and closeout PASS
[ ] Phase 15BD controlled production rollout evidence
```

## Phase 16 Final Closeout - 2026-07-25

```text
[x] custom OAuth and single-admin IAP login
[x] immutable r5 Dashboard image deployed
[x] four-stage run timeline and explicit detail action
[x] Korean-aware wrapping and beginner-readable quality labels
[x] versioned static assets
[x] authenticated overview/history/detail QA
[x] 375/768/1280 no-overflow checks
[x] dual visual QA PASS
[x] strict deployment verifier PASS
[x] unittest 646/646, samples PASS, eval 70/70, collectors 21/21
```

Phase 16 is complete. Next work is Phase 17 metric/lifecycle closeout and the
private administrator Telegram alert path. IAM, Secret values, and external
publication remain separate approval boundaries.

Phase 17 actual GCP snapshot is `NEEDS_REVIEW`: metric 0/5, alert policy
0/5, notification-channel binding 0/5, recommended lifecycle not applied.
The verifier made no GCP mutation and no Telegram API call.

## Historical Gate Update - 2026-07-21

```text
[x] Phase 15BB closeout plan/snapshot/verifier 구현
[x] Phase 15BB closeout 전용 테스트 및 Phase 15BC 진입 차단 테스트
[x] Phase 15BB read-only closeout plan 산출물 생성
[x] 16:20 one-shot execution과 manifest fetch
[x] strict FAIL 원인 분류: unsupported_liquidity_direction 오탐
[x] closing Scheduler resume와 임시 roles/run.developer 제거
[x] 9개 base Job safe runtime 복구 확인
[x] local fix pack과 469/469 회귀 검증
[x] all_sample 배포 계획 생성과 GCP read-only precheck 9/9 PASS
[ ] 수정 이미지 build/deploy와 closing 단일 재검증
[ ] phase15bb_closeout_report.json PASS
[ ] Phase 15BC provider batch 1-3 실행
[ ] Phase 15BC aggregate 9/9 판정
```

Phase 15BC aggregate baseline은 `IN_PROGRESS`, batch `0/3`, briefing `0/9`,
Telegram API call `0`으로 확인했다. 2026-07-21 16:45 KST 자동 후속 작업은
Phase 15BB closeout PASS 이후 `batch-1`까지만 실행하고 자체검토한다.

Phase 15BC provider 실행은 `phase15bb_closeout_report.json=PASS`가 아니면 코드에서
차단한다. 실제 Telegram production 전환은 계속 별도 사용자 승인 사항이다.

완료: `market_briefing/cli.py`의 2,500줄 이상 단일 모듈을 2026-07-22에 명령군별
parser와 handler 모듈로 분리했다. 공개 진입점 `market_briefing.cli:main`과
`python -m market_briefing`, 37개 명령 순서·옵션·출력·종료 코드는 유지한다.
`collect/promote`와 `automation/scheduled-job` registrar도 분리해 전체 CLI Python
파일을 200 pure LOC 이하로 맞췄다.
## Active Plan - 2026-07-25

1. [complete] Phase 17A relay local regression, strict verifier, approval-gated
   private smoke, read-only closeout aggregator, generated PowerShell 5/5
   parsing, and read-only precheck.
2. [complete] Register `TELEGRAM_ADMIN_CHAT_ID` without value disclosure.
3. [complete] Build and deploy the private relay, apply exact IAM/Secret
   bindings, and bind alert policies 5/5.
4. [complete] Send one private administrator test alert, prove duplicate
   blocking, and complete the read-only Phase 17A closeout.
5. Continue with Dashboard operations controls and core-3 operation.

## Phase 18 Dashboard Operations Update - 2026-07-25

1. [complete] Fixed 9-briefing server-side operation catalog and core-3 boundary.
2. [complete] Read-only runtime inventory, audit-first coordinator, safe recovery.
3. [complete] Two-step PC/mobile UI and local no-network browser QA.
4. [complete] Approval-separated Phase 18 scripts and read-only GCP precheck.
5. [complete] Cloud Build and image-only Dashboard update.
6. [complete] Authenticated production read-only regression.
7. [complete] Minimal operation IAM and feature enablement.
8. [complete] Strict verifier safe JSON output and three-evidence closeout
   contract.
   Current enabled runtime verification is PASS.
9. [pending] Enabled authenticated PC/mobile QA.
10. [complete] One L1 morning_briefing sample operation smoke.
11. [pending] L2 two-step confirmation, duplicate confirmation rejection,
    duplicate-send guard and safety-restore smoke.
12. [pending] Phase 18 closeout.

Current repository verification is unittest 753/753, samples PASS, eval 70/70,
collectors 21/21, no-excuse 0. Phase 17A PowerShell parses 8/8 and Phase 18
PowerShell parses 6/6. The approved Phase 17A relay deployment changed only its
declared GCP/IAM resources. Strict verification made no Telegram call and did
not read or persist Secret values.
The corrected deployment serves revision
`market-briefing-dashboard-00010-qsj` at 100% traffic with operations enabled.
The sample execution `market-briefing-morning-briefing-xx4kf` completed with
quality/professional/analyst 100/100/100, 33 durable files, Telegram dry-run,
API calls 0, and requested-to-accepted create-only audit evidence.

## Final Regression Closeout Tooling - 2026-07-25

1. [complete] Execute the full unittest suite without persisting raw output.
2. [complete] Execute sample schema validation and Eval 70+.
3. [complete] Execute Collector readiness 21+ without persisting Secret values.
4. [complete] Verify authoritative completion, handoff, plan, and roadmap docs.
5. [complete] Emit `final_regression_report.json/md` with safe counts only.
6. [complete] Current authoritative report regenerated: 748/748, 70/70,
   collectors 21/21, documentation sync PASS.

## Phase 19 Core-3 Rollout - 2026-07-25

1. [complete] Day 1 plan and exact-date safety scripts generated.
2. [complete] Read-only 9-Job and 9-Scheduler baseline precheck.
3. [complete] Windows strict-closeout fallback registered without execution.
4. [complete] Day 1 core-three runtime and exact-date schedulers armed.
5. [waiting] Execute the three scheduled windows on `2026-07-27 KST`.
6. [waiting] Strict manifest verification and guaranteed safe restore.
7. [pending] Generate Day 2 only after Day 1 strict PASS.
8. [pending] Generate Day 3 only after Day 2 strict PASS.

The non-target six remain on sample mode, call budget 2, zero retries, and
Telegram dry-run. Phase 19 does not change IAM or Secrets.

## Phase 18 IAM Safety Hardening - 2026-07-25

1. [complete] Split deployment script models and IAM script builders into
   focused modules below 250 pure lines.
2. [complete] Add reverse-order rollback for partial IAM/feature activation.
3. [complete] Remove the exact create-only audit bucket binding during safety
   restore.
4. [complete] Remove the Dashboard audit bucket environment variable during
   safety restore.
5. [complete] Check every restore mutation exit status.
6. [complete] Regenerate the Phase 18 bundle with immutable tag
   `dashboard-operations-20260725-r1`.
7. [complete] Parse all six generated PowerShell files without errors.
8. [complete] Execute IAM activation.

IAM activation is now complete. The generated role uses
`cloudscheduler.jobs.enable` for resume and includes
`run.jobs.runWithOverrides` for fixed sample overrides. Re-running the script
does not claim ownership of bindings that predated the run.

## Phase 18 IAM Activation and L1 Sample Smoke - 2026-07-25

1. [complete] Create/update the exact custom Dashboard operator role.
2. [complete] Bind the Dashboard service account and create-only audit role.
3. [complete] Enable Dashboard operations with max instance 1.
4. [complete] Deploy immutable corrected image and verify 100% traffic.
5. [complete] Strict runtime verification PASS.
6. [complete] Run one `morning_briefing` L1 sample from the Dashboard.
7. [complete] Verify completed pipeline, 33 durable files and 100/100/100
   quality.
8. [complete] Verify audit `requested -> accepted`.
9. [complete] Verify provider calls 0 and Telegram API calls 0.
10. [pending] Enabled authenticated mobile QA.
11. [pending] Separately approved L2 confirmation/reuse/safety smoke.
12. [pending] Phase 18 closeout.

## Phase 17A Failure Recovery Hardening - 2026-07-25

1. [complete] Refresh the read-only Phase 17 runtime snapshot.
2. [complete] Confirm log metrics 5/5 and recommended lifecycle match.
3. [complete] Classify alert policies 0/5 and channel bindings 0/5 as the only
   Phase 17 closeout gaps.
4. [complete] Add an approval-gated, non-deleting IAM safety restore.
5. [complete] Invoke safety restore automatically after a deployment-stage
   failure.
6. [complete] Disable Phase 17 policies and remove only dedicated bindings.
7. [complete] Keep all resource deletion outside the generated recovery path.
8. [complete] Add masked, no-file administrator Chat ID Secret registration.
9. [complete] Refuse overwrite when an enabled admin Chat ID version exists.
10. [complete] Add a one-call private-chat discovery and direct Secret
    registration path.
11. [complete] Keep Bot Token, Chat ID, and raw Telegram response out of
    output artifacts.
12. [complete] Regenerate and parse Phase 17A PowerShell 8/8.
13. [complete] Register the private administrator Chat ID Secret version and
    execute Phase 17A IAM/Secret deployment.
14. [complete] Fix PowerShell top-level JSON array handling in the strict
    verifier and confirm channel 1/1 plus alert policies 5/5.
15. [complete] Run one private administrator alert smoke and the read-only
    closeout.

The deployed relay strict verification is `PASS`. Secret values were neither
printed nor persisted. The approved smoke sent one synthetic administrator
alert, blocked its duplicate, and the Phase 17A closeout is `PASS`.

## Active Plan - 2026-07-31 Day 3 Reschedule

1. [complete] Protect local OAuth credential JSON across Git, Docker, and
   Cloud Build upload ignore contracts; Phase 15I focused regression 10/10.
2. [complete] Record that the 2026-07-31 arm deadline expired with no live run.
3. [complete] Confirm the nine-Job safe baseline and nine enabled Schedulers by
   read-only GCP precheck.
4. [complete] Generate the 2026-08-03 Phase 15BD approval plan and Phase 19
   Day 3 plan without external mutation.
5. [complete] Parse all six generated PowerShell scripts and rerun the new
   read-only precheck.
6. [complete] Read-only automation inventory: no Phase 19 Codex closeout
   automation; only stale `Phase19-20260727-1705-StrictCloseout` Windows task.
7. [complete] Register and verify the 2026-08-03 16:40 one-shot Codex closeout
   heartbeat `phase19-day3-strict-closeout` without running closeout early.
8. [complete] Register and verify Windows fallback
   `Phase19-20260803-1705-StrictCloseout` for 2026-08-03 17:05 with
   `StartWhenAvailable`, `WakeToRun`, and a read-only-precheck wrapper that
   exits as a safe no-op when restore is already complete and otherwise runs
   the generated confirmed closeout.
9. [complete] Obtain separate explicit operator approval and arm Day 3 before
   10:30 KST on 2026-08-03. Post-arm target 3/3, non-target 6/6, Scheduler 9/9,
   exact-date 3/3, and zero early execution checks passed. Current state is
   `ARMED_WAITING_FOR_WINDOWS`.
10. [waiting] Run the three core windows, strict 3/3 closeout, and all-nine safe
   restore.
11. [pending] Regenerate the final regression and completion reports.

Core-three live scope remains closed until step 9. Non-target six briefings
remain Telegram dry-run, and no IAM or Secret mutation is authorized.

## Active Plan - 2026-08-01 Publication And Channel Expansion

1. [complete] Phase A publication model, safety and durable artifact builder.
2. [complete] Phase A standalone HTML/PDF adapters and isolated publisher image.
3. [complete] Phase A immutable create-only worker, deterministic partial retry,
   and manifest-last boundary.
4. [complete] Phase A Dashboard library/detail/report/download with strict asset
   validation, cloud IAP fail-closed and create-only access audit.
5. [complete] Phase A focused 112/112, full 850/850, browser 6/6, real Chromium
   PDF 3-page and security boundary verification.
6. [complete] Phase A documentation synchronization and local PASS record.
7. [complete] Write the separate Phase B Instagram package implementation plan
   from the approved design.
8. [complete] Execute Phase B by TDD; focused 166/166, full 908/908, final-image
   weekly 12/monthly 15 card smoke, browser 6/6 and security review PASS.
9. [complete] Write and execute the separate Phase C YouTube package plan;
   focused 237/237, full 974/974, final-image weekly/monthly package smoke,
   Windows/Linux exact bytes, browser 6/6, security scan and independent review PASS.

Phase A, Phase B and Phase C performed zero GCP mutations, zero external
publications and zero YouTube/Instagram/Telegram API calls. Phase C generates a
reviewable downloadable package only; automatic video generation, posting,
upload and scheduling remain excluded. Phase D subscriber web publishing is a
separate Goal and approval gate.

## Active Plan - 2026-08-18 Operational Recovery and Subscriber Pilot

1. [complete] Restore the overdue Phase 15AB isolation: all nine Scheduler
   states are enabled and all nine Job profiles are sample/budget2/retries0/
   Telegram dry-run with GCS durable/idempotency stores.
2. [complete] Close the `2026-08-10` Core-3 evidence loop: date-scoped GCS
   manifests were fetched locally, Phase 15H strict verification passed `3/3`,
   and Phase 15I passed `5/5` with zero Telegram API calls and zero secret
   findings.
3. [complete] Reconcile operational ownership: the retained Windows closeout
   tasks are historical one-shot records only; every future isolated batch is
   blocked until a same-day primary heartbeat and later exact-date Windows
   fallback are registered and read-only verified with a named owner and expiry.
4. [complete] Refresh the Subscriber Web Stage 9E read-only preflight against
   the recovered all-nine baseline. The 2026-08-18 report confirmed no legacy
   Scheduler or Admin Alert reuse, but correctly required reapproval because
   the prior expiry had passed.
5. [complete] Close the expired bounded Subscriber Web pilot using its proven
   2026-08-18 ownership contract. The dedicated Scheduler, Core invoker,
   Storage condition/settings, and service account were removed on 2026-08-22;
   no future Subscriber pilot is armed. Any new pilot requires new explicit
   Scheduler/IAM/GCS-prefix authority, owner, rollback plan, and expiry.

## Current Operations Update - 2026-08-22

1. [complete] The expired 2026-08-18 Subscriber Freshness pilot is closed.
   Its dedicated Scheduler, Core invoker, exact Storage condition, three Core
   settings, and dedicated service account are verified absent; the nine legacy
   briefing Schedulers remain intact.
2. [complete] A `marketsignalnote-v2`-scoped recurring monthly budget of
   KRW 5,000 alerts default billing recipients at 50%, 90%, and 100% of actual
   spend. This is notification-only and does not cap or stop resource use.
3. [complete_local] The Dashboard channel-release queue now records the local
   manual-review sequence `NEEDS_REVIEW -> APPROVED -> REVIEW_RESET` for an
   immutable weekly/monthly publication package. The end-to-end fake-store
   verification preserved all package asset checksums, produced three
   create-only release/audit records, and observed zero external-channel calls
   and zero Scheduler mutations. Final-fix coverage passed 102 focused tests
   and 1,238 full-discovery tests. Instagram/YouTube release availability now
   validates every manifested asset, release history rejects every
   non-deterministic UUID-v5 edge, and post-release audit failure records one
   typed create-only redacted outcome through the successful release store at
   the exact `channel_release_audit_recovery/` identity prefix, without reusing
   the unavailable audit store or retrying the release. Redacted evidence:
   `output/channel-release-queue/channel-release-queue-verification.json`.
   The required static boundary scan found zero matches and returned native
   `rg` exit code `1`, the expected no-match result.
4. [complete_local] The default Dashboard factory now creates the separate
   create-only `GcsChannelReleaseStore` from the configured artifact bucket
   only when the existing IAP/audit services are available. This preserves the
   Dashboard artifact store as read-only while making the reviewed queue
   injectable into the production app composition. Cloud-mode factory coverage
   proves that both the repository and transition service receive the same
   dedicated create-only store, while no-audit configuration constructs none.
   The focused factory and queue regression suite passed 83 tests; no cloud
   configuration was changed.
5. [complete] The Dashboard channel-release queue is deployed on Cloud Run
   revision `market-briefing-dashboard-00012-xcp` at 100% traffic from the
   immutable `sha256:3d395…ba43` image. The Dashboard service account has two
   exact conditional `roles/storage.objectCreator` bindings, limited to
   `channel_releases/` and `channel_release_audit_recovery/`; its existing
   bucket-wide `objectViewer`, IAP-only invoker, disabled actions, operations
   setting, and audit bucket were preserved. Authenticated browser QA rendered
   the actual `수동 배포 검토` panel for the 2026-08-03 verified weekly package
   without submitting a review request. Evidence:
   `output/channel-release-queue/channel-release-queue-deployment-20260823.json`.
   The local gcloud default project differs from this target, so every deploy
   and verification command used explicit project and region flags.
6. [complete] Production acceptance performed one IAP-authenticated manual
   review sequence for the 2026-08-03 verified weekly package:
   `NEEDS_REVIEW -> APPROVED -> REVIEW_RESET`. It created three immutable
   release records and three accepted audit events with one unchanged package
   checksum; no audit-recovery record was needed. The final Dashboard state is
   review-reset, ready for a later human review request. Evidence:
   `output/channel-release-queue/channel-release-queue-production-acceptance-20260823.json`.
7. [boundary] The deployed queue still does not publish to Instagram, YouTube,
   Telegram, email, or a public subscriber surface. The tested review request,
   approval, and reset actions recorded only Dashboard/GCS state; Scheduler
   count remained nine and no related Pub/Sub topic was created.
