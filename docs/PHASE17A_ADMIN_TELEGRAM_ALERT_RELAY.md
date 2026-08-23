# Phase 17A 관리자 Telegram 경보 릴레이

## 목적

Cloud Monitoring의 운영 경보 5종을 기존 Telegram Bot의 비공개 관리자
채팅으로 전달한다. 구독자 브리핑 발송 경로와 관리자 운영 경보 경로는
분리한다.

## 고정 흐름

```text
Cloud Logging
-> log-based metric 5종
-> Cloud Monitoring alert policy 5종
-> Pub/Sub notification channel
-> 인증된 Pub/Sub push
-> 비공개 Cloud Run 관리자 경보 릴레이
-> 비공개 관리자 Telegram 채팅
```

Cloud Run Service는 공개 호출을 허용하지 않는다. 전용 Pub/Sub push
service account만 `roles/run.invoker`를 갖는다.

## 안전 계약

- Pub/Sub 원문, HTTP header, request body를 산출물에 저장하지 않는다.
- Monitoring incident의 allowlist 필드만 파싱한다.
- incident URL은 HTTPS만 허용하고 query, fragment, userinfo를 제거한다.
- token, API key, Authorization, password, client secret 형태는
  `[redacted]`로 치환한다.
- `incident_id + state` 해시를 durable idempotency key로 사용한다.
- 중복 경보는 Telegram API를 다시 호출하지 않는다.
- 중복 방지 기록은
  `telegram_idempotency/admin_alert/` prefix 아래에 저장한다.
- 이전 전송이 실패한 기록은 GCS generation 조건부 갱신으로 한 번만
  재점유할 수 있다.
- oversized 또는 잘못된 payload는 Telegram을 호출하지 않고 ACK 처리해
  무한 재시도를 막는다.
- Telegram 또는 durable store 장애는 안전한 오류 분류만 반환한다.
- Secret 값, 관리자 Chat ID, Bot Token은 로그와 산출물에 남기지 않는다.

## 환경 설정

Secret Manager:

```text
TELEGRAM_BOT_TOKEN
TELEGRAM_ADMIN_CHAT_ID
```

일반 환경 변수:

```text
ADMIN_ALERT_IDEMPOTENCY_GCS_BUCKET
ADMIN_ALERT_IDEMPOTENCY_GCS_PREFIX=telegram_idempotency/admin_alert
ADMIN_ALERT_TIMEOUT_SECONDS=10
```

`TELEGRAM_ADMIN_CHAT_ID` 최초 Secret version 등록, IAM/Secret binding,
Cloud Run/Pub/Sub 배포에는 별도 사용자 승인이 필요하다.

## 검증 계약

읽기 전용 verifier는 다음을 정확히 확인한다.

- Cloud Run 공개 principal 없음
- `roles/run.invoker`가 전용 push service account 한 개와 정확히 일치
- runtime service account, max instances 1, concurrency 1
- Cloud Run Secret 참조가 Bot Token과 관리자 Chat ID 두 개와 정확히 일치
- Pub/Sub topic, push endpoint, OIDC service account, audience, 무기한 구독
- Monitoring Pub/Sub channel 한 개와 alert policy 5종의 정확한 binding
- Monitoring service agent의 topic publisher 권한
- Pub/Sub service agent의 push account token creator 권한
- relay service account의 Secret accessor 권한
- 관리자 경보 prefix에만 적용되는 GCS 조건부 objectUser 권한

검증 산출물에는 원시 GCP 응답을 저장하지 않고 불리언과 개수만 기록한다.
verifier는 Telegram API를 호출하지 않는다.

## 로컬 검증

```powershell
python -m unittest tests.test_admin_alert_contract
python -m unittest tests.test_admin_alert_relay
python -m unittest tests.test_admin_alert_app
python -m unittest tests.test_gcs_idempotency_retry
python -m unittest tests.test_phase17_admin_alert_plan
python -m unittest tests.test_phase17_admin_alert_closeout
```

테스트의 Telegram 경로는 주입된 fake transport를 사용한다.

## 계획 산출물

```powershell
python -m market_briefing phase17-admin-alert-plan `
  --project-id marketsignalnote-v2 `
  --region asia-northeast3 `
  --artifact-repository market-briefing `
  --image-tag phase17-admin-alert-20260725-r1 `
  --bucket-name marketsignalnote-v2-briefing-artifacts `
  --date-kst 2026-07-25
```

생성 파일:

```text
outputs/phase17_admin_alert_plan/2026-07-25/
  phase17_admin_alert_plan.json
  phase17_admin_alert_plan.md
  notification_channel.pubsub.json
  alert_policies.bound/*.json
  gcloud_17a_precheck.dry_run.ps1
  gcloud_17a_discover_register_admin_chat.operator_run.ps1
  gcloud_17a_register_admin_chat_secret.operator_run.ps1
  gcloud_17a_build.operator_run.ps1
  gcloud_17a_deploy.operator_run.ps1
  gcloud_17a_verify.dry_run.ps1
  gcloud_17a_private_alert_smoke.operator_run.ps1
  gcloud_17a_safety_restore.operator_run.ps1
```

계획 생성은 GCP를 변경하지 않고 Telegram API를 호출하지 않는다.
Build와 IAM/Secret 배포 스크립트는 분리되며 각각 명시 승인 switch가
없으면 중단한다. 배포 스크립트는 기존 리소스가 정확한 계약과 일치할
때만 재사용하고, 불일치하면 안전하게 중단한다.

비공개 smoke 스크립트도
`-ConfirmPrivateAdminAlertSmoke`가 없으면 중단한다. strict 배포 검증이
PASS인 경우에만 고유한 합성 incident를 Pub/Sub에 두 번 발행한다.
첫 번째 전달은 관리자 채팅에 한 번만 전송되고 두 번째 전달은 durable
idempotency로 차단되어야 한다. 스크립트는 Secret 값을 읽거나 Telegram
API를 직접 호출하지 않으며, 로그의 SHA-256 correlation digest와 안전한
상태 필드만 `phase17_admin_alert_smoke_report.json`에 저장한다.

관리자 Chat ID 최초 등록은 별도 승인 후 다음 스크립트로 수행한다.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File `
  "outputs\phase17_admin_alert_plan\2026-07-25\gcloud_17a_register_admin_chat_secret.operator_run.ps1" `
  -ConfirmSecretRegistration
```

입력값은 `Read-Host -AsSecureString`으로 마스킹되며 `.env`, 프로젝트 파일,
임시 파일, 명령 인자, 출력 artifact에 기록하지 않는다. 값은 표준입력으로
`gcloud secrets versions add --data-file=-`에 전달되고 메모리 해제 후 enabled
version 존재 여부만 확인한다. 이미 enabled version이 있으면 덮어쓰지 않고
중단한다.

Chat ID를 모르는 경우에는 다음 결합 스크립트를 우선 사용한다.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File `
  "outputs\phase17_admin_alert_plan\2026-07-25\gcloud_17a_discover_register_admin_chat.operator_run.ps1" `
  -ConfirmTelegramLookupAndSecretRegistration
```

이 스크립트는 기존 `TELEGRAM_BOT_TOKEN` Secret을 메모리에 한 번 읽고,
Telegram `getMe`를 한 번 호출해 설정된 봇의 공개 username과 정확한 private
chat 링크만 표시한다. 이어서 매 실행마다 새 `admin-alert-setup-<nonce>`
확인문구를 화면에 표시한다. 운영자가 그 문구를 표시된 봇의 private chat에
보낸 뒤 Enter를 누르면 최신 update 100개를 대상으로 Telegram `getUpdates`를
한 번만 호출한다.
`chat.type=private`인 고유한 대화방 한 곳만 허용하며, 확인된 숫자 Chat ID는
화면에 표시하지 않고 바로 `TELEGRAM_ADMIN_CHAT_ID` Secret version으로
등록한다. Bot Token, Chat ID, Telegram 원문 응답은 파일·로그·artifact에
저장하지 않는다.

승인된 smoke가 끝나면 다음 읽기 전용 명령으로 strict 배포 검증과 smoke
증거를 하나의 최종 판정으로 집계한다.

```powershell
python -m market_briefing phase17-admin-alert-closeout `
  --verification outputs\phase17_admin_alert_plan\2026-07-25\phase17_admin_alert_verification.json `
  --smoke-report outputs\phase17_admin_alert_plan\2026-07-25\phase17_admin_alert_smoke_report.json `
  --date-kst 2026-07-25
```

closeout 집계기는 GCP와 Telegram을 호출하지 않는다. 공개 principal 0,
alert policy 5/5 활성화·채널 binding, 비공개 테스트 경보 1회 발송,
중복 차단, Telegram API 호출 정확히 1회를 모두 만족해야 PASS다.

## 현재 상태

```text
local relay contract/tests: PASS
strict read-only verifier: PASS
private smoke: PASS
read-only closeout: PASS
deployment plan: DEPLOYED
Cloud Run relay deployment: PASS
Pub/Sub notification channel: 1/1 PASS
alert policies: 5/5 ACTIVE / CHANNEL BOUND / CONTRACT MATCH
private admin Telegram smoke: SENT 1 / DUPLICATE BLOCKED 1
admin Chat ID Secret: REGISTERED / VALUE NOT DISCLOSED
generated PowerShell parse: 8/8 PASS
Telegram API call during approved smoke: 1
```

2026-07-25 IAM/Secret 배포 후 read-only strict verifier는 공개 principal 0,
전용 runtime identity, 정확한 Secret 참조 2개, Pub/Sub OIDC 계약, channel
1/1, alert policy 5/5를 모두 확인했다. 초기 verifier가 정책 배열을 한
요소로 중첩해 1개로 잘못 집계하던 PowerShell 경계 오류도 수정했으며,
재검증 결과는 `PASS`다.

승인된 비공개 관리자 smoke는 합성 incident를 두 번 발행해 첫 경보만
Telegram으로 전송하고 두 번째 경보를 durable idempotency로 차단했다.
`phase17_admin_alert_smoke_report.json`과 read-only closeout이 모두
`PASS`이므로 Phase 17A는 완료 처리한다.
