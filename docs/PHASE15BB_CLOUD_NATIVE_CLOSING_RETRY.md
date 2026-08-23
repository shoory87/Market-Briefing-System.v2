# Phase 15BB Cloud-native Closing Retry

## Scheduled Recheck 2026-07-22

```text
deployed image: phase15bb-liquidity-source-lock-20260721-r1
deployed digest: sha256:e08af79df3a17eb6e4f89360f282015bd3339c1a5e94f900adb76de75a1ab944
provider smoke: market-briefing-closing-briefing-pk2mx PASS
quality / professional / analyst: 98 / 98 / 98
provider fallback: Gemini review network error -> GPT success
Telegram API calls: 0
base runtime: sample / budget2 / Telegram dry_run
scheduled task: phase15bb-closing-20260722
scheduled time: 2026-07-22 16:20 KST
scheduled override: live / budget6 / Telegram dry_run
closing Scheduler: PAUSED
non-target Schedulers: ENABLED 8/8
temporary roles/run.developer: closing Job only
post-normalization precheck: PASS 9/9
follow-up: 2026-07-22 16:45 KST heartbeat
```

Phase 15BB remains open until strict manifest verification passes and cleanup
restores the closing Scheduler and removes the temporary IAM binding.

## 목적

Phase 15BA가 Windows 절전으로 예약 시각을 놓친 문제를 제거하고, `closing_briefing`의 제한 live-LLM dry-run을 GCP 안에서 한 번만 실행한다.

## Phase 15BA 결과

```text
target date: 2026-07-20
Cloud Scheduler 16:20 trigger: executed
Windows prepare task: missed because the host was asleep
scheduled runtime: sample / budget2 / Telegram dry_run
strict verification: FAIL
Telegram API calls: 0
post-window closing precheck: PASS
```

Windows 호스트는 `2026-07-20 21:43 KST`에 절전에서 복귀했다. `StartWhenAvailable=false`인 prepare는 안전하게 차단됐고, restore/fetch/failsafe만 `21:49 KST`에 지연 실행됐다.

## 운영 문제

2026-07-20 정규 5종은 `LLM_MODE=live`와 `LLM_RUN_CALL_BUDGET=2` 조합으로 실행되어 모두 최종 작성 전에 `llm_budget_exceeded`로 종료됐다. budget 2는 provider 진단에는 적합하지만 전체 정규 브리핑 생성 기본값으로 사용할 수 없다.

## Phase 15BB 구조

```text
9개 기본 Job
sample / budget2 / Telegram dry_run

closing 1회 실행
Cloud Tasks one-shot HTTP task
-> 기존 closing Scheduler만 일시 pause
-> Cloud Run jobs.run execution override
-> live / budget6 / Telegram dry_run
-> Job 기본 설정은 변경하지 않음
```

Cloud Run 실행 override는 해당 Execution에만 적용되며 Job 정의에는 남지 않는다. Cloud Scheduler보다 one-shot 실행에는 Cloud Tasks가 적합하다.

공식 근거:

- https://docs.cloud.google.com/run/docs/execute-jobs
- https://cloud.google.com/sdk/gcloud/reference/tasks/create-http-task
- https://docs.cloud.google.com/scheduler/docs/creating

## 승인 경계

계획 생성과 read-only 상태 확인에 이어 9개 Job 안전 기본값 정규화까지 완료됐다. 나머지 변경은 아직 실행하지 않았다.

```text
1. [완료] 9개 Job을 sample / budget2 / Telegram dry_run으로 정규화
2. [완료] post-normalization precheck 9/9 PASS
3. [완료] Cloud Tasks API 활성화
4. [완료] Phase 15BB queue 생성, max-attempts=1
5. [완료] 기존 scheduler service account에 closing Job 범위 roles/run.developer 임시 부여
6. [완료] 중복 sample 실행 방지를 위해 기존 closing Scheduler만 일시 pause
7. [완료] 2026-07-21 16:20 KST one-shot task 생성
8. 실행 후 strict verification
9. closing Scheduler resume 및 임시 roles/run.developer binding 제거
```

각 operator script는 별도 승인을 받은 뒤 순서대로 실행한다. 계획 생성 CLI는 GCP, LLM, Telegram API를 호출하지 않는다.

## 현재 Readiness

```text
plan: READY_FOR_APPROVAL
target date: 2026-07-21 KST
safe-default normalization: completed 9/9
post-normalization precheck: PASS 9/9
base runtime: sample / budget2 / Telegram dry_run
collector mode / due-only: live / enabled 9/9
secret bindings: preserved 15 per Job
schedulers: ENABLED 9/9
Cloud Tasks API: enabled
Phase 15BB queue: RUNNING, maxAttempts=1
job-scoped roles/run.developer binding: closing Job only
non-target roles/run.developer binding: absent 8/8
closing Scheduler: PAUSED for isolated window
non-target Schedulers: ENABLED 8/8
one-shot task: phase15bb-closing-20260721 scheduled at 2026-07-21 16:20 KST
base closing runtime: sample / budget2 / Telegram dry_run
Windows Task Scheduler dependency: none
Telegram live: NO-GO
broad scheduled live: NO-GO
unit tests: 407/407
eval cases: 70/70
```

Setup 첫 실행에서는 PowerShell의 `$ErrorActionPreference='Stop'`이 존재하지 않는 queue probe를 조기 종료시키는 문제가 확인됐다. expected-missing probe에서만 오류 정책을 일시 완화하고 종료 코드를 보존하도록 수정했으며, 회귀 테스트와 생성 스크립트 parser 검증 후 재실행에 성공했다.

실제 Phase 15BB plan과 합성 성공 namespace를 연결한 strict verifier 호환성 검사도 `PASS`, issue code 0으로 통과했다. verifier는 대상일 `16:19~16:35 KST`의 closing namespace 한 개만 인정하며, 정규 closing Scheduler는 해당 창에서 중복 실행을 막기 위해 격리돼 있다.

## 산출물

```text
outputs/phase15bb_cloud_task_retry/2026-07-21/
  phase15bb_cloud_task_plan.json
  phase15bb_cloud_task_plan.md
  cloud_run_override_request.json
  gcloud_15bb_current_state.dry_run.ps1
  gcloud_15bb_normalize_defaults.operator_run.ps1
  gcloud_15bb_post_normalization_precheck.dry_run.ps1
  gcloud_15bb_cloud_tasks_setup.operator_run.ps1
  gcloud_15bb_isolate_closing_scheduler.operator_run.ps1
  gcloud_15bb_schedule_one_shot.operator_run.ps1
  gcloud_15bb_status.dry_run.ps1
  gcloud_15bb_manifest_fetch.dry_run.ps1
  gcloud_15bb_verify.dry_run.ps1
  gcloud_15bb_iam_cleanup.operator_run.ps1
```

## 완료 기준

```text
scheduled status: completed
LLM mode / budget: live / 6
Telegram mode: dry_run
Telegram API call: false
quality score >= 85
professional score >= 88
analyst review score >= 88
BLOCK/WARN/issue codes: 0
durable output: completed
9개 기본 Job: sample / budget2 / Telegram dry_run
temporary roles/run.developer binding: removed
closing Scheduler: resumed
```

## Closeout Evidence Gate - 2026-07-21

Phase 15BB는 one-shot 실행 성공만으로 완료 처리하지 않는다. 아래 네 조건을 모두
확인한 `phase15bb_closeout_report.json`이 `PASS`여야 다음 단계로 이동한다.

1. scheduled/durable manifest strict verification `PASS`
   - `strict_after_window=true`가 report에 보존돼야 한다.
2. closing Scheduler `ENABLED`
3. 임시 closing `roles/run.developer` binding 제거
4. 운영 9개 Job이 모두 `sample / budget2 / Telegram dry_run / collector live / due-only`

생성된 읽기 전용 산출물:

```text
outputs/phase15bb_cloud_task_retry/2026-07-21/
  phase15bb_closeout_plan.json
  phase15bb_closeout_plan.md
  gcloud_15bb_closeout_snapshot.dry_run.ps1
  phase15bb_closeout_verify.dry_run.ps1
```

`phase15bb_closeout_verify.dry_run.ps1`은 GCP 상태를 변경하지 않는다. strict report가
생성되고 cleanup이 완료된 뒤 runtime snapshot을 읽어 closeout report를 만든다.
실제 Telegram API도 호출하지 않는다.

최신 구현 검증:

```text
python -m unittest: 464/464 OK
validate-samples: OK
eval-report: 70/70
collector-secrets readiness: 21/21
PowerShell AST parse errors: 0
generated mutation/secret/Telegram forbidden hits: 0
independent review findings: closed
```

## 2026-07-22 Scheduled Result And Source-Locked Fallback Fix

The Cloud Task triggered the isolated closing execution exactly at 16:20 KST.
The execution failed before final artifacts were complete.

```text
execution: market-briefing-closing-briefing-6cx8d
Cloud Run result: failed, exit code 2
collection: 17 sources, 248 records, required gaps 0
GitHub Models final writer: HTTP 429 rate_limited
Gemini final writer fallback: response received
fallback validation: unsupported_liquidity_direction
strict verification: FAIL, required_artifact_missing
Telegram API call: false
```

Safety cleanup completed regardless of the failure:

```text
closing Scheduler: ENABLED
temporary closing roles/run.developer: absent
safe base Jobs: 9/9 sample / budget2 / Telegram dry_run
```

The local fix keeps the liquidity validator strict. When every live final-writer
route is exhausted by provider failure or an unsafe liquidity claim, the regular
closing briefing may use the existing structured baseline only after that
baseline independently passes both the final source guard and the closing
liquidity source lock. An unsafe baseline still raises `FinalBriefingError`.

The actual 2026-07-22 collected input completed a provider-free replay with
quality 95, professional quality 95, source issue codes 0, liquidity issue 0,
and Telegram parts 1/4. Deployment and another isolated scheduled verification
remain approval-gated; Phase 15BC stays closed until closeout is `PASS`.

### 2026-07-22 Safe-Baseline Image Deployment

The operator-approved fix image was built and deployed after the failed
scheduled closeout.

```text
Cloud Build: 0ac92da1-2023-469e-8707-24fa9d796cea / SUCCESS
image: phase15bb-closing-safe-baseline-20260722-r1
digest: sha256:b17b6f5ee2fc845fc09508645a0a00f540276a98f4d552c50b1f2e2c5368f2e8
image-only Cloud Run update: 9/9
post-update runtime guard: 9/9 PASS
safe state: sample / budget2 / Telegram dry_run / collector live / due-only
provider smoke performed: false
Telegram API call: false
Scheduler mutation: false
```

The next hard gate is a separately approved closing-only provider smoke with
Telegram kept in `dry_run`. Deployment alone does not close Phase 15BB and does
not open Phase 15BC.

### 2026-07-22 Safe-Baseline Provider Smoke

The approved closing-only smoke ran as
`market-briefing-closing-briefing-cdvmd` and failed without a Telegram API call.
The deployed source-locked fallback worked, but the six-call budget was too
small for the regular repair contract.

```text
initial quality/professional/analyst: 98/98/82
analyst issues: REPETITIVE_TEXT, TELEGRAM_TRUNCATION, TEMPLATE_LIKE_PHRASING
actual provider calls: 6/6
regular repair analysis: success
repaired analyst memo: skipped, llm_budget_exceeded
durable output: completed, 34 files
Telegram API call: false
post-smoke safe runtime: 9/9 sample / budget2 / Telegram dry_run
```

This is not a provider quota or credential failure. The repair-capable budget
must cover the initial generation path and one complete repair path. The rerun
remains separately approval-gated.

The shared regular-briefing repair budget is now fixed at `10`: up to five
calls for initial generation/review and up to five for one complete repair
generation/review path. Phase 15AZ's closing smoke and Phase 15BA's scheduled
closing plan both consume this shared contract. Their regenerated scripts and
read-only guards pass, but no budget-10 provider rerun or Windows task
registration has been performed.

### 2026-07-22 Budget-10 Provider Smoke

The separately approved rerun executed as
`market-briefing-closing-briefing-vnt62`. The 10-call contract removed the
previous budget blocker: one full regular repair path ran with eight successful
provider calls, one Gemini HTTP 503 fallback error, and no budget-limit error.
The repaired analysis then introduced a marketless foreign net-buy sentence
while verified foreign flow was mixed between KOSPI and KOSDAQ. The
deterministic source lock correctly returned `unsupported_liquidity_direction`
and blocked Telegram delivery.

```text
initial quality/professional/analyst: 98/98/82
final quality/professional: 75/75
status: repair_required
Telegram API call: false
durable output: completed, 44 files
post-smoke safe runtime: 9/9 sample / budget2 / Telegram dry_run
```

The local fix detects a newly unsupported direction after any closing repair
and re-grounds the repaired analysis with verified market-specific liquidity
facts. An exact replay of the `vnt62` artifacts changed the source-lock result
from unsupported to supported; its provider-free reviewed-artifact replay
passed at 98/98/98 with BLOCK 0, delivery `send`, and one Telegram part. Full
regression passes 557/557. The immutable
deployment candidate is `phase15bb-closing-repair-grounding-20260722-r2`; build,
image-only deployment, and another smoke remain separate approval gates.

### 2026-07-22 Repair-Grounding Image Deployment

The operator-approved immutable image was built and deployed image-only to all
nine Cloud Run Jobs.

```text
Cloud Build: a10bcd8e-8db7-48ec-8146-fa8a612aebce / SUCCESS
image: phase15bb-closing-repair-grounding-20260722-r2
digest: sha256:355d2c04ba79fd9331adc75a7e655eafdac00b90000e302ebe81955f082aa408
image-only update: 9/9
post-update runtime guard: 9/9 PASS
safe runtime: sample / budget2 / Telegram dry_run / collector live / due-only
provider smoke: not performed
Telegram API call: false
Scheduler mutation: false
```

The next hard gate is one separately approved closing-only provider smoke with
live LLM budget 10 and Telegram kept in `dry_run`.

### 2026-07-22 Repair-Grounding Provider Smoke

The approved smoke ran as `market-briefing-closing-briefing-rsrjg` on the
repair-grounding image. The previous source-lock failure did not recur, and
there was no budget or quota exhaustion. Two Gemini final-writer fallback
attempts returned HTTP 503, while the primary GPT path and both analyst-review
calls completed.

```text
initial quality/professional/analyst: 98/98/82
final quality/professional/analyst: 98/98/85
repair status: not_ready
unsupported_liquidity_direction: absent
Telegram API call: false
durable output: completed, 44 files
post-smoke safe runtime: 9/9 sample / budget2 / Telegram dry_run
```

The repair changed only `analysis_flags`; the final structured and send-text
artifacts were byte-identical to the initial artifacts. One exact duplicate
program-trade sentence therefore remained. The reviewer also returned a
Telegram truncation issue even though the persisted final artifacts contain no
literal truncation marker. Phase 15BB remains open, and the scheduled closing
candidate must not be registered until a repair-effectiveness and editorial
normalization fix passes another isolated smoke.

### 2026-07-22 Editorial Repair Fix Pack

The fix now treats an editorial repair that changes only metadata as a no-op
and tries the next unique route. Exact duplicate sentences are removed from
both repaired analysis and the structured Telegram copy while retaining
paragraph boundaries. Analyst-review prompt compaction no longer inserts an
output-like truncation marker into a complete Telegram part. Reviewer code
variants such as `TELEGRAM_TRUNCATED`, `TRUNCATED_TELEGRAM`,
`REPETITIVE_PHRASING`, and `TEMPLATE_LIKE_FLOW` are removed only when objective
artifact checks prove that the claimed defect is absent.

Provider-free replay of `market-briefing-closing-briefing-rsrjg` produced:

```text
duplicate: true -> false
Telegram paragraphs after cleanup: 5
analyst review: 85 -> 88
analyst review passed: true
final issue codes: []
```

Full verification passes 565/565 unit tests, sample validation, 70/70 eval
cases, collector readiness 21/21, and the nine-file structural audit with zero
violations. The immutable deployment candidate is
`phase15bb-closing-editorial-repair-20260722-r3`. Its read-only runtime precheck
passes 9/9 and all six generated PowerShell scripts parse. Cloud Build
`8f070f0e-23f1-4d74-a0b5-c1093e85ff90` completed successfully and the image was
applied image-only to all nine Jobs at digest
`sha256:7a94371241bb1de80a2d40534cf47212ca700edfc24943f7fd46ee9d8c5b51f7`.
The post-update runtime guard passes 9/9 with every base Job still on
sample/budget2/Telegram dry_run. Provider smoke remains a separate approval
gate; no Scheduler mutation or Telegram API call occurred.

### 2026-07-22 Editorial-Repair Provider Smoke

The approved smoke ran as `market-briefing-closing-briefing-g9wlx` on the exact
editorial-repair digest. Collection completed with 17 sources, 157 records, and
zero required gaps. The GPT analysis, memo, and final-writer calls succeeded,
but the final text was correctly rejected as `unsupported_event_causality`.
The Gemini final-writer fallback then returned HTTP 503. This was not a quota,
rate, token-limit, collection, image, or runtime-restore failure.

The durable namespace contains 26 files. Telegram remained dry_run and all nine
base Jobs were restored to sample/budget2/retries0/Telegram dry_run. The trace
contains four real provider calls; the operational summary bug that counted
only `success` and the unused status `failed` is corrected to count actual
`error` calls.

The smoke contract now permits one bounded retry while retaining the hard call
budget of 10. The operator script temporarily sets `LLM_MAX_RETRIES=1`, restores
it to 0 in `finally`, and the 9/9 guard checks the restored value. Verification
passes 565/565 unit tests, sample validation, 70/70 eval cases, and collector
readiness 21/21. A rerun remains a separate provider-call approval gate.

The runtime reporting correction must be deployed before the retry becomes
authoritative Phase 15BB evidence. The immutable candidate is
`phase15bb-closing-provider-resilience-20260722-r4`. Its generated scripts parse
6/6, the current r3 safe-state precheck passes 9/9, Python compilation passes,
and the Cloud Build upload list contains all required changed files with zero
forbidden paths. Cloud Build and the nine-Job image-only update remain an
explicit approval gate.

Cloud Build `1fcb7722-ca93-4051-a59b-3df25152ea8f` completed successfully for
the r4 candidate at digest
`sha256:befcd816ed0d3c3ddcad590c50e5d3517e98d088f8a50f7c6fae26f1f015eac7`.
The image-only update completed on all nine Jobs. Post-update verification is
9/9 PASS with sample mode, budget 2, retries 0, Telegram dry_run, collector
live, and due-only retained. No Job execution, provider call, Scheduler
mutation, or Telegram API call occurred. The next gate is one separately
approved r4 closing provider smoke with budget 10 and retries 1.

## 2026-07-21 Runtime Result And Fix Pack

One-shot은 `live / budget 6 / Telegram dry_run`으로 실행됐으며 provider quota, rate,
token limit 오류는 없었다. provider 호출 6회와 GCS durable 저장 38개는 성공했다.
최종 상태는 `repair_required`였고 strict verification과 closeout은 `FAIL`이다.

원인은 KOSPI와 KOSDAQ 방향이 엇갈린 정상 문장에서 쉼표 앞의 시장 문맥을 잃고,
정확한 혼합시장 사실도 단일 혼합 방향으로 판정한
`unsupported_liquidity_direction` 오탐이다. Telegram API는 호출되지 않았다.

Cleanup 결과:

```text
closing Scheduler: ENABLED
temporary closing roles/run.developer: absent
safe base Jobs: 9/9
```

Local fix pack:

1. 투자자·프로그램 복합문은 쉼표 앞 시장 문맥을 보존한다.
2. `KOSPI 순매수, KOSDAQ 순매도`처럼 근거와 일치하는 시장별 문장은 허용한다.
3. ETF 테마 나열은 쉼표 기준으로 계속 분리해 테마별 방향 잠금을 유지한다.
4. closing grounding은 혼합시장 구간에서 모든 방향 주장에 `KOSPI`를 유지한다.
5. live final writer가 시장 한정자를 제거하면 결과를 거절하고 fallback route로 넘긴다.

동일 입력을 수정 코드로 재평가한 결과는 `quality 98`, `professional 98`, issue code
0, delivery `send`다. 전체 검증은 `unittest 469/469`, `validate-samples OK`,
`eval 70/70`, collector readiness `21/21`이다.

`all_sample` runtime profile로 image-only 배포 계획을 재생성했고 GCP read-only
precheck는 9/9 PASS다. target image
`phase15bb-liquidity-source-lock-20260721-r1`은 아직 build하지 않았다.

수정 이미지를 배포하고 isolated closing dry-run을 다시 통과하기 전까지 Phase 15BB는
완료 처리하지 않으며 Phase 15BC와 Telegram production은 계속 차단한다.

## 2026-07-22 Provider-Resilience r4 Smoke

The bounded r4 smoke completed successfully as
`market-briefing-closing-briefing-lrbnk` on the exact deployed digest.

```text
runtime: live / budget10 / retries1 / Telegram dry_run
quality / professional / analyst: 98 / 98 / 92
final parts: 1/4
provider calls: 7/10
provider errors: Gemini final writer HTTP 503 x2
quota/rate/token-limit errors: 0
schema validation: 9/9 PASS
source/liquidity/editorial issue codes: 0
Telegram API calls: 0
durable output: completed, 36 files
safe restore: 9/9 sample / budget2 / retries0 / Telegram dry_run
```

Four KRX official webpage collectors returned HTTP 403. No replacement facts
were inferred. The same run collected two official KIS quote records and all
twelve confirmed KIS investor/program records, so the final market-specific
liquidity claims remained source locked. The KRX failures remain visible as
required source gaps and must not be silently relabeled as collected.

Both GPT final-writer attempts were rejected by the closing safety path and both
Gemini attempts returned HTTP 503. The final writer used the existing baseline
only because it independently passed the final source guard and the closing
liquidity source lock. The persisted final text also passed duplicate,
prohibited-label, part-count, and Telegram dry-run checks.

Artifact review found a separate mapping inconsistency: when KOSPI program
trading was positive and a later KOSDAQ record was negative, the shared legacy
`program_trade.direction` field was overwritten to `net_sell`. Market-specific
numeric fields were correct, so the delivered sentence remained safe. The local
fix now keeps that summary KOSPI-first regardless of the later KOSDAQ record;
the full regression is 566/566.

The r4 smoke is `PASS`, but Phase 15BB closeout remains open. This direct smoke
started outside the strict 16:19-16:35 KST scheduled window. Current cleanup is
already safe: the closing Scheduler is `ENABLED`, temporary run-developer IAM is
absent, and all nine base Jobs are on safe defaults. The remaining hard gate is
a new scheduled closing namespace on the consistency-fix image, followed by
strict verification and the read-only closeout report.

### Program-Direction Consistency r5 Deployment

The local mapping correction was built as
`phase15bb-program-direction-consistency-20260722-r5` and deployed image-only to
all nine Cloud Run Jobs.

```text
Cloud Build: 26ca52c7-abc2-4dfa-a5b2-aef6006a3fbe / SUCCESS
digest: sha256:6d00b508401604d932a658f14f71ff870cd64f6c1be18dbeaa4898c27b4d3683
image update: 9/9
post-deployment guard: 9/9 PASS
runtime: sample / budget2 / retries0 / Telegram dry_run / collector live / due-only
provider calls: 0
Telegram API calls: 0
Scheduler or Secret mutation: 0
```

The Phase 15BB implementation and direct provider smoke are now ready. The only
remaining closeout evidence is one new closing-only scheduled namespace in the
strict window, which requires explicit approval because it mutates the
Scheduler/Cloud Tasks isolation state.

### 2026-07-23 Scheduled Candidate Readiness

The Cloud Tasks planner now carries the same bounded runtime contract that
passed the r4 provider smoke. The one-shot override is
`live / budget10 / retries1 / Telegram dry_run`; the persistent nine-Job base
state remains `sample / budget2 / retries0 / Telegram dry_run`. The generated
PowerShell precheck also rejects any base Job whose retry value is not zero.

```text
plan: outputs/phase15bb_cloud_task_retry/2026-07-23/phase15bb_cloud_task_plan.json
plan status: READY_FOR_APPROVAL
PowerShell parse: PASS 13/13
current image: r5 on 9/9 Jobs
safe runtime state: PASS 9/9
closing Scheduler: ENABLED
temporary roles/run.developer: absent
one-shot task phase15bb-closing-20260723: absent
secret-pattern hits in generated artifacts: 0
regression: 570/570
```

Plan generation and preflight were read-only. No Scheduler, Cloud Tasks, IAM,
Secret, Job execution, provider, or Telegram API mutation was performed. One
explicit approval covers the later closing-only Scheduler pause, temporary
job-scoped IAM grant, one-shot creation, strict verification, Scheduler resume,
and IAM cleanup; repeated approval prompts are not required inside that bundle.

The generated closeout wrapper refuses to run before 16:45 KST. Its `finally`
path normalizes all nine Jobs, removes any remaining one-shot task, resumes the
closing Scheduler, removes temporary IAM, and runs the safe-state precheck even
when manifest fetch or strict verification fails. The closeout snapshot now
also requires `LLM_MAX_RETRIES=0` for every Job.

### 2026-07-24 Replacement Candidate

The 2026-07-23 16:20 KST registration window expired without approval. The
past-task guard was respected: no Scheduler, Cloud Tasks, IAM, Job, provider,
Telegram, or Secret mutation occurred. A fresh business-day candidate was
generated for 2026-07-24 using the same r5 image and bounded contract.

```text
plan status: READY_FOR_APPROVAL
target: closing_briefing only, 2026-07-24 16:20 KST
runtime: live / budget10 / retries1 / Telegram dry_run
PowerShell parse: PASS 13/13
safe runtime precheck: PASS 9/9
one-shot task phase15bb-closing-20260724: absent
secret-pattern hits: 0
GCP and Telegram execution during preparation: 0
```

The operator approved the complete closing-only registration and automatic
recovery bundle. The task was created on 2026-07-23 at 19:30 KST.

```text
task: phase15bb-closing-20260724
scheduleTime: 2026-07-24T07:20:00Z (16:20 KST)
closing Scheduler: PAUSED
non-target Schedulers: ENABLED 8/8
temporary roles/run.developer: closing Job only, 1/1
base Jobs: safe 9/9
Telegram mode: dry_run
immediate Cloud Run execution: 0
Telegram API calls: 0
closeout heartbeat: phase-15bb-7-24-closeout, ACTIVE
closeout time: 16:45 KST
```

The heartbeat runs the failure-safe closeout wrapper. It must delete any
remaining Task, restore all nine Jobs to sample/budget2/retries0/dry_run,
resume the closing Scheduler, remove temporary IAM, fetch GCS evidence, run
strict verification, and generate the closeout report regardless of run result.

### 2026-07-24 Strict Closeout Result

The one-shot executed as `market-briefing-closing-briefing-2cn6j` and completed
successfully in 1 minute 42 seconds. The failure-safe wrapper then fetched the
GCS namespace, passed strict verification, normalized all nine Jobs, resumed
the closing Scheduler, removed temporary IAM, and produced a PASS closeout
report.

```text
execution: market-briefing-closing-briefing-2cn6j
strict verification: PASS
quality / professional / analyst: 98 / 98 / 92
LLM calls: 4, errors 0
final parts: 4/4
Telegram: dry_run, API call false, live confirmed false
durable output: completed, 36 files
collected sources: 16/17
licensed placeholder: licensed_news_feeds 1
artifact JSON parse: PASS 18/18
artifact schema validation: PASS 9/9
prohibited final-text hits: 0
one-shot Task after cleanup: absent
closing Scheduler after cleanup: ENABLED
temporary roles/run.developer after cleanup: absent
safe Jobs after cleanup: 9/9 sample / budget2 / retries0 / dry_run
Phase 15BB closeout: PASS
```

An apparent PowerShell parse failure during independent inspection was traced
to Windows PowerShell 5.1 default decoding of UTF-8 without BOM. Parsing the
same artifacts with Python and with `Get-Content -Encoding UTF8` passed. No GCS
artifact corruption occurred.

Phase 15BC may now begin. Telegram production remains closed and still requires
separate explicit approval.
