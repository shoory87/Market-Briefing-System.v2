# Phase 17 Readiness Audit

## Authoritative Update - 2026-07-25

```text
log-based metrics: 5/5 applied
recommended GCS lifecycle: applied and matched
alert policies: 0/5
notification channel bindings: 0/5
admin Telegram relay local tests: PASS
admin Telegram deployment plan: READY_FOR_IAM_SECRET_APPROVAL
relay GCP mutation: not performed
admin Telegram API call: not performed
```

Phase 17의 남은 gate는
`docs/PHASE17A_ADMIN_TELEGRAM_ALERT_RELAY.md`를 따른다. 이전 본문의
`metrics 0/5`, `lifecycle not applied` 표기는 적용 전 historical snapshot이며
현재 상태로 사용하지 않는다.

## 목적

Phase 17은 운영 보안, 관측 가능성, 보존 정책을 증거 기반으로 마감하는 단계다.
이 문서는 2026-07-25 KST 기준 현재 상태와 남은 승인 경계를 기록한다.

## 현재 보안 기준

기존 read-only GCP 감사에서 다음 상태를 확인했다.

```text
project / Cloud Run Job / artifact bucket public principal: 0
runtime / scheduler service-account user-managed key: 0
Secret Manager public principal: 0
runtime secretAccessor binding: 15/15
repository secret-like value file: 0
temporary closing roles/run.developer binding: 0
Cloud Run Job safe default: 9/9
```

Cloud Run Job의 안전 기본값은 `sample`, LLM budget `2`, retries `0`,
Telegram `dry_run`, collector `live`, due-only다.

## Durable Storage

```text
bucket: marketsignalnote-v2-briefing-artifacts
location: ASIA-NORTHEAST3
uniform bucket-level access: true
public principal: 0
soft delete: 7 days
```

권장 lifecycle은 다음과 같다.

```text
scheduled_outputs/: 400 days
telegram_idempotency/: 400 days
smoke/, test/, tmp/: 30 days
retention lock: 변경하지 않음
soft delete: 현재 7일 유지
```

권장 lifecycle 파일은 생성됐지만 아직 bucket에 적용하지 않았다.

## Structured Event

모든 scheduled run은 `market_briefing_operational_event.v1` 이벤트를 남긴다.
이벤트에는 브리핑 유형, 실행 상태, source gap, LLM 제한 분류, 품질 점수,
Telegram dispatch 상태, durable output 상태처럼 안전한 운영 메타데이터만 포함한다.

다음 값은 이벤트와 관측 산출물에 저장하지 않는다.

```text
raw prompt
request payload
provider response body
HTTP headers
credential, token, API key
기사 전문
```

## Observability 구현

다음 5개 log-based metric 계약을 확정했다.

```text
market_briefing_scheduled_failures
market_briefing_provider_limits
market_briefing_source_gaps
market_briefing_quality_failures
market_briefing_telegram_failures
```

각 metric에 대응하는 Cloud Monitoring alert policy 5종과 read-only closeout
verifier도 구현했다. 알림 채널 값은 저장소나 생성 산출물에 기록하지 않는다.
운영자는 적용 시 승인된
`projects/<project>/notificationChannels/<channel-id>` 리소스 이름을 인자로
제공해야 한다.

메트릭, 알림 정책, lifecycle 변경은 서로 다른 operator script로 분리했다.
각 script는 명시 승인 switch가 없으면 중단한다.

```text
gcloud_17_create_log_metrics.operator_run.ps1
gcloud_17_create_alert_policies.operator_run.ps1
gcloud_17_apply_lifecycle.operator_run.ps1
```

읽기 전용 검증은 다음 파일로 실행한다.

```text
gcloud_17_runtime_snapshot.dry_run.ps1
gcloud_17_closeout_read_only.dry_run.ps1
```

## 실제 검증에서 수정한 문제

Cloud Logging은 structured JSON의 `severity`를 `jsonPayload.severity`가 아니라
최상위 `severity` 필드로 승격한다. 실제 Cloud Run 로그를 read-only로 확인한 뒤
scheduled failure metric filter를 최상위 필드 기준으로 수정했다.

Windows PowerShell 5의 `Set-Content -Encoding utf8`이 JSON에 BOM을 추가하는
문제도 발견했다. runtime snapshot과 임시 alert policy 파일은 UTF-8 no-BOM으로
기록하도록 수정했다.

5개 log filter는 실제 `gcloud logging read`에서 모두 문법 검증을 통과했다.

## 현재 GCP 상태

2026-07-25 read-only runtime snapshot 결과:

```text
custom log metrics: 0/5
alert policies: 0/5
notification channel bindings: 0/5
recommended lifecycle applied: false
GCP mutation by verifier: false
Telegram API call by verifier: false
```

따라서 현재 Phase 17 closeout은 `NEEDS_REVIEW`다. 이는 실패가 아니라 아직
사용자 승인이 필요한 비용·알림·삭제 정책 리소스를 만들지 않았다는 뜻이다.

## 산출물

```text
outputs/phase17_observability_plan/2026-07-25/
  phase17_observability_plan.json
  phase17_observability_plan.md
  alert_policies.recommended/*.json
  gcs_lifecycle.recommended.json
  gcloud_17_create_log_metrics.operator_run.ps1
  gcloud_17_create_alert_policies.operator_run.ps1
  gcloud_17_apply_lifecycle.operator_run.ps1
  gcloud_17_runtime_snapshot.dry_run.ps1
  gcloud_17_closeout_read_only.dry_run.ps1
  phase17_runtime_snapshot.json
  phase17_closeout_report.json

outputs/phase17_observability_closeout/2026-07-25/
  phase17_closeout_report.json
  phase17_closeout_report.md
```

## 완료 조건

Phase 17은 다음 조건을 모두 충족해야 `PASS`다.

```text
expected log metrics: 5/5
expected alert policies: 5/5
enabled alert policies: 5/5
approved notification channel binding: 5/5
recommended lifecycle match: true
GCP mutation by verifier: false
Telegram API call by verifier: false
```

## 승인 경계

다음은 자동으로 실행하지 않는다.

1. log-based metric 5종 생성
2. 운영 알림 채널 선택 또는 생성
3. alert policy 5종 생성
4. GCS lifecycle 적용
5. Dashboard Cloud Run Service 배포
6. Telegram production 전환

현재 다음 단일 승인 후보는 Phase 16 Dashboard read-only Cloud Run Service
배포다. Phase 17 리소스 적용은 알림 채널 리소스가 확정된 뒤 별도 승인을 받는다.

## 검증 결과

```text
python -m unittest: 636/636 OK
python -m market_briefing validate-samples: PASS
python -m market_briefing eval-report: 70/70
python -m market_briefing collector-secrets --env-file .env: 21/21 ready
Phase 17 PowerShell parse: 6/6
Phase 17 log filter syntax: 5/5
```

## 공식 기준

- [Cloud Logging counter metrics](https://docs.cloud.google.com/logging/docs/logs-based-metrics/counter-metrics)
- [Cloud Monitoring alert policies](https://docs.cloud.google.com/monitoring/alerts/policies-in-api)
- [gcloud monitoring policies create](https://docs.cloud.google.com/sdk/gcloud/reference/monitoring/policies/create)
- [Cloud Storage lifecycle](https://docs.cloud.google.com/storage/docs/managing-lifecycles)

## 2026-07-25 현재 상태

최신 read-only runtime snapshot 기준으로 log metrics 5종과 권장 GCS
lifecycle은 적용되어 있다. alert policy와 관리자 notification channel은 아직
생성되지 않아 closeout은 `NEEDS_REVIEW`다.

```text
log metrics: 5/5
recommended lifecycle: match
alert policies: 0/5
notification channel bindings: 0/5
GCP mutation by verifier: false
Telegram API call by verifier: false
```

Phase 17A 승인 전용 배포 묶음에는 실패 자동 복구를 추가했다. 배포 중 오류가
발생하면 Phase 17 전용 alert policy를 비활성화하고 다음 권한만 존재 여부를
확인한 뒤 제거한다.

- Relay service account의 두 Telegram Secret accessor
- `telegram_idempotency/admin_alert/` 전용 GCS 조건부 권한
- Pub/Sub push service account의 Cloud Run invoker
- Pub/Sub service agent의 token creator
- Monitoring service agent의 topic publisher

복구 과정은 Cloud Run Service, Pub/Sub topic/subscription, notification
channel, service account를 삭제하지 않는다. 삭제는 계속 별도 승인 범위다.
Secret 값을 읽거나 Telegram API를 호출하지 않는다. 생성 스크립트 6종은
PowerShell AST parse를 통과했다.
