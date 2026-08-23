# Phase 17 Image Deployment

## 목적

로컬에 구현된 구조화 운영 이벤트와 안전한 오류 요약을 9개 Cloud Run Job에
배포하기 위한 이미지 전용 계획이다. 이 단계는 런타임 모드, Job 인자,
Scheduler, Telegram 발송 정책을 변경하지 않는다.

## 현재 상태

```text
status: SUPERSEDED_BY_LATER_VERIFIED_IMAGE
current image: phase15bb-program-direction-consistency-20260722-r5
jobs on current image: 9/9
structured operational events observed: true
Telegram API execution: false
```

기존 `phase17-operational-events-20260721-r1` 계획은 별도 실행하지 않았다. 이후
Phase 15BB r5 이미지가 같은 구조화 운영 이벤트 구현과 추가 품질 보강을 포함해 9개
Job에 배포됐고, 2026-07-24 Cloud Logging에서 실제 이벤트 수신을 확인했다. 따라서
오래된 Phase 17 전용 이미지 계획을 다시 실행하지 않는다.

## Hard Gate

다음 조건을 모두 만족해야 빌드 승인 단계로 이동할 수 있다.

1. Phase 15BB strict verification 완료
2. closing Scheduler `ENABLED`
3. closing Job의 임시 `roles/run.developer` binding 제거
4. 9개 Job 모두 `COLLECTOR_MODE=live`
5. 9개 Job 모두 `LLM_MODE=sample`
6. 9개 Job 모두 `LLM_RUN_CALL_BUDGET=2`
7. 9개 Job 모두 `TELEGRAM_MODE=dry_run`
8. 9개 Job 모두 `--due-only` 유지
9. 9개 Job 모두 동일한 현재 이미지 사용

하나라도 다르면 precheck와 이미지 갱신 스크립트가 중단한다.

## 산출물

기본 경로:

```text
outputs/phase17_image_deployment_plan/2026-07-21/
```

주요 파일:

```text
phase17_image_deployment_plan.json
phase17_image_deployment_plan.md
gcloud_17_image_precheck.dry_run.ps1
gcloud_17_build.operator_run.ps1
gcloud_17_update_images.operator_run.ps1
gcloud_17_image_verify.dry_run.ps1
gcloud_17_rollback_images.operator_run.ps1
```

## 승인 분리

- read-only precheck: 자동 실행 가능
- Cloud Build: 별도 사용자 승인 필요, `-ConfirmBuild` 필수
- 9개 이미지 전용 갱신: 별도 사용자 승인 필요, `-ConfirmImageUpdate` 필수
- 롤백: 별도 사용자 승인 필요, `-ConfirmRollback` 필수
- log metric 생성: 비용 리소스 승인 별도
- alert policy와 GCS lifecycle 적용: 별도 설계·승인

이미지 갱신 중 일부 Job에서 실패하면 이미 갱신된 Job을 이전 이미지로 자동
복구한다. 별도 롤백 스크립트는 현재 이미지와 대상 이미지가 섞인 부분 배포
상태도 복구할 수 있다.

## 금지

```text
Scheduler 변경
런타임 env 변경
Cloud Run Job args 변경
Cloud Run Job 즉시 실행
TELEGRAM_MODE=live 전환
Secret 값 조회 또는 출력
Phase 15BB 종료 전 빌드·배포
```

## 검증

```powershell
python -m unittest tests.test_phase17_image_deployment_plan
python -m market_briefing validate-samples
python -m market_briefing eval-report
```

이 이미지 계획은 후속 이미지로 대체되어 종료됐다. 신규 이미지 변경은 새로운 코드
변경과 별도 계획이 있을 때만 생성한다.

현재 로컬 검증 근거는 unit test `619/619`, Eval `70/70`, source readiness
`21/21`이다.
