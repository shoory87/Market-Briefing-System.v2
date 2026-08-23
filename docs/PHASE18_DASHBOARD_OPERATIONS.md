# Phase 18 Dashboard Operations

## 목적

IAP로 인증된 단일 관리자가 PC와 모바일에서 9종 브리핑의 운영 상태를
조회하고, 서버에 고정된 명령만 안전하게 실행하도록 한다.

브라우저는 모델명, 환경변수, 호출 예산, Telegram 대상이나 임의 명령을
입력할 수 없다. 모든 조작은 서버의 operation catalog와 현재 runtime
fingerprint를 기준으로 다시 검증한다.

## 현재 상태

```text
local implementation: PASS
local responsive browser QA: PASS
Cloud Build/image deployment: PASS
minimal operations IAM: PASS
DASHBOARD_OPERATIONS_ENABLED: true
strict runtime verification: PASS
approved L1 sample operation: PASS
sample Telegram API calls: 0
enabled authenticated PC/mobile QA: PASS
L2 confirmation/reuse smoke: PASS
Phase 18 full closeout: PASS
```

2026-07-25 기준 Dashboard revision은
`market-briefing-dashboard-00010-qsj`이며 100% traffic을 받는다.
이미지 digest는
`sha256:536b5999efe512636c27b02d7687643b11b5b5c57ff2aaf6e82ef003892d96fb`
이다.

## 허용된 조작

- 9종 sample 실행
- 9종 실제 모델 dry-run
- 실패 실행 재시도
- 브리핑별 Scheduler 일시정지와 재개
- 전체 9종 안전 프로필 복구
- 핵심 3종 운영 프로필 적용
- 핵심 3종의 제한 실발송 실행

핵심 3종은 다음과 같다.

```text
morning_intraday_briefing
afternoon_briefing
closing_briefing
```

나머지 6종은 Telegram `dry_run`을 유지해야 한다.

## 권한과 안전 경계

- Dashboard service account에는 전용 최소 권한 custom role만 부여한다.
- 환경 override 실행에 필요한 `run.jobs.runWithOverrides`를 포함한다.
- Scheduler 재개는 `cloudscheduler.jobs.enable`로 처리한다.
- 감사 로그 bucket 권한은 create-only 조건부 binding이다.
- Dashboard Cloud Run Service의 최대 instance는 1이다.
- public principal은 0이며 IAP service agent만 invoker다.
- L2/L3 조작은 actor-bound 단일 사용 confirmation token을 요구한다.
- confirmation token TTL은 120초다.
- 실행 직전 runtime fingerprint와 live eligibility를 다시 검증한다.
- 감사 로그 기록이 실패하면 실제 GCP 조작을 시작하지 않는다.
- 실패 복구는 9종 safe profile을 기준으로 한다.
- Secret 값, credential path, raw provider payload는 기록하지 않는다.

## Sample operation smoke

2026-07-25에 `morning_briefing` L1 sample을 Dashboard에서 한 번 실행했다.

```text
request id: 2081459c8e05404396b904ab28a1b6a6
execution: market-briefing-morning-briefing-xx4kf
execution status: completed
LLM mode: sample
LLM call budget: 2
LLM calls: 0
LLM retries: 0
Telegram mode: dry_run
Telegram API calls: 0
quality score: 100
professional score: 100
analyst score: 100
durable output: completed
durable files: 33
audit transition: requested -> accepted
```

실행 override에서 `--due-only`와 `--confirm-live-send`만 제거했다.
그 결과 영업일이나 발송 시각과 무관하게 sample 파이프라인 전체가
실행되며, Job의 briefing type, schedule, output 경로는 그대로 유지된다.

Telegram manifest는 `send_mode=dry_run`,
`dispatch_status=ready`, `api_call_performed=false`,
`live_send_confirmed=false`, `attempt_count=0`을 기록했다.

증거:

```text
outputs/phase18_dashboard_operations/2026-07-25/dashboard_operations_verification.json
outputs/phase18_dashboard_operations/2026-07-25/dashboard_operations_sample_smoke_report.json
outputs/phase18_dashboard_operations/2026-07-25/dashboard_operations_sample_smoke_report.md
```

## Responsive QA

동일 operation UI를 로컬 enabled fixture에서 375, 768, 1280px로 검증했다.

```text
horizontal overflow: 0
console errors: 0
visible controls below 44px: 0
visible operation buttons: 50
```

인증된 production desktop에서 operation catalog, runtime state, sample
접수 화면을 확인했다. 최종 closeout에 필요한 authenticated production
mobile 검증과 L2 confirmation/reuse 검증은 별도 승인 단계로 남긴다.

## 전체 closeout 계약

Phase 18 전체 완료에는 다음 세 증거가 모두 필요하다.

1. `dashboard_operations_verification.json`
   - operations enabled
   - custom role과 create-only audit binding
   - public principal 0, IAP-only invoker
   - Cloud Run Job 9종, 비핵심 live 0
2. `dashboard_operations_authenticated_qa_report.json`
   - enabled production PC/mobile QA
   - 2단계 확인 UI
   - console error, horizontal overflow, Secret 노출, Telegram 호출 0
3. `dashboard_operations_production_smoke_report.json`
   - sample operation
   - single-use confirmation과 재사용 거부
   - create-only 감사 로그
   - duplicate send guard와 safe restore
   - Telegram API 호출 0, 비핵심 live 0

현재 승인 범위는 L1 sample까지였으므로 2, 3의 남은 항목을 PASS로
가정하지 않는다.

## 다음 승인 후보

```text
Phase 18 authenticated mobile QA: complete
Phase 18 L2 confirmation/reuse no-Telegram smoke: complete
Phase 18 closeout aggregator: complete
```

## 2026-07-25 Closeout Evidence

Phase 18 is closed with file-bound evidence in
`outputs/phase18_dashboard_operations_closeout/2026-07-25`.

- The deployed Dashboard L2 pause/resume operation for `morning_briefing`
  has create-only `requested -> confirmed -> accepted` audit evidence.
- The local no-network FastAPI route contract exercised the real confirmation
  route twice with the same transient token: first response `303`, replay
  response `409`, and exactly one executor call.
- The v3 production-smoke report hashes that contract, the UI capture, audit
  events, runtime snapshots, and duplicate-send guard artifact.
- The aggregated closeout is `PASS`; it performed no GCP mutation, Telegram
  API call, Secret output, or raw payload persistence.

This closeout does not authorize any new Telegram delivery scope. Phase 19
continues as the separately armed core-three scheduled-live rollout.

L2 smoke 대상과 복구 절차는 실행 전에 별도 계획과 사용자 승인을
요구한다. Phase 19 core-3 운영 설정을 임의로 변경하지 않는다.
