# Phase 15AZ Fix Pack Deployment

## 목적

Phase 15AY 최종 source guard를 Cloud Run 9개 Job에 반영하기 위한 승인 분리형 배포 계획이다.

## 핵심 원칙

- 계획 CLI는 GCP, LLM, Telegram API를 호출하지 않는다.
- 9개 Job은 기존 환경변수, 실행 인자, Secret binding, Scheduler를 그대로 유지한다.
- 배포 변경 범위는 컨테이너 이미지뿐이다.
- 기본값은 전부 `TELEGRAM_MODE=dry_run`, `LLM_RUN_CALL_BUDGET=2`다.
- `closing_briefing`은 `LLM_MODE=sample`, 나머지 8종은 `LLM_MODE=live`를 유지한다.
- Telegram live와 broad scheduled live는 계속 금지한다.

## 순서

1. `phase15az-fix-pack-deployment-plan`으로 로컬 산출물을 만든다.
2. read-only precheck로 현재 9개 Job 상태를 검증한다.
3. 사용자 승인을 받은 뒤 새 이미지 하나를 빌드한다.
4. 사용자 승인을 받은 뒤 9개 Job의 이미지만 갱신한다.
5. read-only verify로 이미지와 기존 runtime 설정 보존을 확인한다.
6. 별도 승인을 받은 뒤 `closing_briefing` provider smoke를 실행한다.
7. smoke는 Telegram dry-run을 유지하고 `finally`에서 sample/budget2로 복구한다.

## 산출물

```text
phase15az_fix_pack_deployment_plan.json
phase15az_fix_pack_deployment_plan.md
gcloud_15az_precheck.dry_run.ps1
gcloud_15az_build.operator_run.ps1
gcloud_15az_update_image.operator_run.ps1
gcloud_15az_verify.dry_run.ps1
gcloud_15az_closing_provider_smoke.operator_run.ps1
gcloud_15az_restore_closing.operator_run.ps1
```

## 승인 경계

계획 생성과 read-only precheck는 실행할 수 있다. Cloud Build, Cloud Run Job 이미지 갱신, provider smoke는 각각 명시 승인을 받기 전에는 실행하지 않는다.

## 2026-07-16 Precheck 결과

```text
status: PASS
jobs: 9/9
current image: phase15aw-mixed-market-scope-20260715-r1
Telegram mode: dry_run 9/9
LLM call budget: 2 9/9
collector mode: live 9/9
closing LLM mode: sample
other eight LLM modes: live
due-only arg: present 9/9
GCP mutation: none
Telegram API call: none
```

Secret binding 항목이 `valueFrom`만 갖는 경우에도 값을 읽지 않고 건너뛰도록 precheck runtime test를 추가했다.

## Cloud Build Read-only Preflight

```text
project: marketsignalnote-v2
artifact repository: market-briefing / DOCKER / asia-northeast3
Cloud Build API: enabled
Artifact Registry API: enabled
target tag exists: false
latest observed build status: SUCCESS
GCP mutation: none
```

활성 계정은 로컬 gcloud에서 확인했지만 문서 산출물에는 계정 식별자를 저장하지 않는다.

## Cloud Build 결과

```text
status: SUCCESS
build id: 88170476-bd61-43e6-a4ec-f26278f25202
target tag: phase15az-final-source-guard-20260716-r1
digest: sha256:f882ce417f5b78f81a69dba9cc73b0fa9db61f1e272304d5cbf527f639fb4145
Cloud Run Job update: not performed
post-build existing runtime precheck: PASS 9/9
Scheduler mutation: none
Telegram API call: none
```

다음 승인 지점은 9개 Cloud Run Job의 이미지 전용 갱신이다.

## Cloud Run 이미지 전용 갱신 결과

```text
status: PASS
updated Jobs: 9/9
verified Jobs: 9/9
image digest: sha256:f882ce417f5b78f81a69dba9cc73b0fa9db61f1e272304d5cbf527f639fb4145
Telegram mode: dry_run 9/9
LLM call budget: 2 9/9
collector mode: live 9/9
closing LLM mode: sample
other eight LLM modes: live
due-only arg: present 9/9
Scheduler: ENABLED 9/9, mutation none
Telegram API call: none
```

다음 승인 지점은 `closing_briefing` 단일 provider smoke다. smoke 중에도 Telegram은 dry-run이며, 종료 시 sample/budget2로 복구한다.

## Closing Provider Smoke 결과

```text
status: PASS
execution: market-briefing-closing-briefing-g9kzv
pipeline status: completed
quality/professional/analyst: 98/98/98
quality BLOCK/WARN: 0/0
professional/analyst issue codes: 0/0
final parts: 2/4
LLM calls: 5, success 4, error 1
Gemini review: network_error
GitHub Models review fallback: success
quota/rate/token limit: 0/0/0
Telegram mode: dry_run
Telegram API call: false
durable output: completed, 36 files
schema checks: PASS 5/5
post-smoke runtime restore: PASS 9/9
closing restored mode: sample / budget2
```

Phase 15AZ 기술 검증은 완료됐다. 다음 운영 결정은 closing 정규 Scheduler에서 live LLM을 제한 활성화할지 여부다. Telegram live는 이 결정과 무관하게 계속 금지한다.

## 금지 범위

- Scheduler 생성, 수정, pause, resume
- Telegram live 전환 또는 `--confirm-live-send`
- Secret 값 읽기 또는 출력
- Job args 변경
- broad live 전환
