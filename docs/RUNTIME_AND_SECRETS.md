# RUNTIME_AND_SECRETS.md

## Phase 17 관리자 Telegram 경보

## Subscriber Firestore boundary (planned runtime configuration)

Subscriber Core uses the dedicated Firestore database named by the non-secret
`FIRESTORE_DATABASE` runtime setting (for example, a dedicated
`subscriber-state` database). The public Subscriber Web service has no
Firestore IAM and must call Core over its authenticated service boundary.

The Core runtime service account is limited to subscriber-state document
read/write access in that dedicated database. It does not receive broad project
owner permissions, service-account key files, or Firestore access to unrelated
databases. HMAC key material is provided only to Core through managed secret
injection; Firestore documents retain keyed HMAC values, never raw invite or
session secrets. Actual project IDs, service-account identities, database
values, and secret values are intentionally not recorded here.

The dedicated database uses only these deterministic top-level collections:
`subscribers`, `invites`, `sessions`, `publication_releases`,
`activity_views`, `lifecycle_outcomes`, and `subscriber_rate_limits`. Lifecycle outcome documents hold a
hashed command identity and bounded status metadata only; they must never hold
raw invite/session tokens or HMAC key material. Document paths are constructed
only from this fixed allowlist and validated opaque identifiers.

Subscriber Core's cloud configuration must inject the Firestore-backed
`FirestoreSubscriberRateLimiter` using the same explicit `FIRESTORE_DATABASE`.
Its `subscriber_rate_limits/{rule}-{sha256_subject}` documents contain only
bounded timezone-aware event timestamps; raw IP/session subjects are never
persisted. `InMemorySubscriberRateLimiter` remains local-only: constructing
`SubscriberCoreServices(app_env="cloud")` with it fails closed. The adapter's
fake-Firestore transaction contract is verified in
`output/subscriber-web/stage5-distributed-rate-limit-qa.json`; real provider
validation remains a separate rollout gate.

구독자 발송 채팅과 운영 관리자 경보 채팅은 분리한다.

```text
TELEGRAM_BOT_TOKEN: 기존 Bot Secret 재사용
TELEGRAM_ADMIN_CHAT_ID: 비공개 관리자 채팅 ID Secret
ADMIN_ALERT_IDEMPOTENCY_GCS_BUCKET: 운영 artifact bucket
ADMIN_ALERT_IDEMPOTENCY_GCS_PREFIX=telegram_idempotency/admin_alert
ADMIN_ALERT_TIMEOUT_SECONDS=10
```

`TELEGRAM_ADMIN_CHAT_ID` 실제 값은 `.env.example`, 문서, 출력 artifact,
로그에 쓰지 않는다. 최초 Secret version 등록과 Cloud Run relay IAM/Secret
binding은 별도 사용자 승인 후 수행한다. 관리자 경보 중복 기록은 기존
`telegram_idempotency/` 400일 lifecycle 안에 보관한다.

승인된 최초 등록은 Phase 17A의
`gcloud_17a_register_admin_chat_secret.operator_run.ps1`을 사용한다. 이
스크립트는 마스킹 입력을 표준입력으로 Secret Manager에 전달하며 프로젝트
파일이나 임시 파일을 만들지 않는다. 기존 enabled version은 덮어쓰지 않는다.
스크립트 생성과 구문 검증은 Secret 변경 승인이 아니며, 실행에는
`-ConfirmSecretRegistration`이 반드시 필요하다.

숫자 Chat ID를 아직 모르면
`gcloud_17a_discover_register_admin_chat.operator_run.ps1`을 사용한다. 이
승인 전용 스크립트는 기존 Bot Token Secret을 일시적으로 읽어 Telegram
`getMe`와 `getUpdates`를 각각 한 번 호출한다. 먼저 설정된 봇의 공개
username과 private chat 링크를 표시하고, 실행 중 표시되는 새
`admin-alert-setup-<nonce>`를 해당 chat에 보냈을 때만 숫자 ID를 출력 없이
직접 Secret Manager에 등록한다. 실행에는
`-ConfirmTelegramLookupAndSecretRegistration`이 필요하다.

## Phase 15 Durable Delivery Settings

Cloud Run scheduled Telegram live delivery requires durable idempotency storage.

LLM dry-run call budget:

```text
LLM_RUN_CALL_BUDGET=0    # no per-run cap, local default
CLOUD_RUN_LLM_RUN_CALL_BUDGET=2    # scheduled dry-run smoke default
```

`LLM_RUN_CALL_BUDGET` limits actual provider call attempts within one briefing
pipeline run. Phase 14B deployment planning maps
`CLOUD_RUN_LLM_RUN_CALL_BUDGET` into Cloud Run job env as
`LLM_RUN_CALL_BUDGET`. Budget-blocked attempts are recorded as
`llm_budget_exceeded` in `llm_trace.json` and do not create another provider API
call. Both values must be non-negative integers.

LLM HTTP transport failures such as timeout, connection reset, and
`IncompleteRead` are classified as `network_error`. The router records them in
`llm_trace.json` with provider/model/step metadata so Cloud Run scheduled
dry-runs can distinguish provider transport instability from infrastructure or
Telegram safety failures.

Local preview and dry-run:

```text
TELEGRAM_IDEMPOTENCY_STORE=local
REQUIRE_DURABLE_TELEGRAM_IDEMPOTENCY=false
```

Cloud Run scheduled live:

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

`GCS_BUCKET` can be used as a fallback bucket value for both Telegram
idempotency and durable output storage. The Cloud Run runtime service account
needs object permissions on the selected bucket.

For Phase 15G monitoring, `GCS_BUCKET`, `DURABLE_OUTPUT_GCS_BUCKET`, or the
`--durable-output-bucket` CLI override must point to the scheduled output
artifact bucket. This is non-secret runtime metadata.

```text
market-briefing-run@marketsignalnote-v2.iam.gserviceaccount.com
roles/storage.objectAdmin
```

`TELEGRAM_IDEMPOTENCY_STORE=firestore` is planned but not implemented yet.

Durable scheduled output storage:

```text
DURABLE_OUTPUT_STORE=local       # default, no remote artifact upload
DURABLE_OUTPUT_STORE=file        # deterministic local test/store simulation
DURABLE_OUTPUT_STORE=gcs         # Cloud Run scheduled artifact storage
DURABLE_OUTPUT_FILE_DIR=<path>   # only for file mode
DURABLE_OUTPUT_GCS_BUCKET=<bucket name>
DURABLE_OUTPUT_GCS_PREFIX=scheduled_outputs
DURABLE_OUTPUT_RUN_ID=<optional explicit namespace>
```

When `DURABLE_OUTPUT_STORE=gcs`, Cloud Run uploads scheduled job artifacts such
as `scheduled_job_run_manifest.json`, generated briefing JSON/TXT/MD/CSV/log
outputs, and `durable_output_manifest.json` to:

```text
gs://<bucket>/<prefix>/<date_kst>/<briefing_type>/<execution_or_run_id>/
```

Cloud Run Jobs provide `CLOUD_RUN_EXECUTION`; the durable output store uses it
as the run namespace so retries, duplicate-send checks, and manual smoke runs do
not overwrite each other's artifacts. Local tests can use `DURABLE_OUTPUT_RUN_ID`
to simulate the same behavior.

이 문서는 실행 환경, 환경 변수, secret 관리 기준을 정의한다.

---

## 1. 기본 원칙

```text
로컬 CLI: .env
GitHub 단계: GitHub Secrets
GCP 운영 단계: Secret Manager
```

실제 API 키와 토큰은 저장소에 커밋하지 않는다.  
저장소에는 `.env.example`만 둔다.

---

## 2. 로컬 환경 변수

필수:

```text
GITHUB_MODELS_TOKEN
GEMINI_API_KEY
```

선택:

```text
MODEL_GPT_STRATEGIST
MODEL_GPT_MINI
MODEL_GEMINI_FLASH
MODEL_GEMINI_LITE
LLM_MAX_RETRIES
LLM_TIMEOUT_SECONDS
LLM_DAILY_BUDGET_LIMIT
LLM_RUN_CALL_BUDGET
OUTPUT_DIR
LOG_LEVEL
```

공식 데이터 collector:

```text
DART_API_KEY
NAVER_CLIENT_ID
NAVER_CLIENT_SECRET
KRX_API_KEY
FRED_API_KEY
BLS_API_KEY
ALPHA_VANTAGE_API_KEY
ECOS_API_KEY
KIS_APP_KEY
KIS_APP_SECRET
KIS_ACCESS_TOKEN
DATA_GO_KR_SERVICE_KEY
SEC_USER_AGENT
COLLECTOR_TIMEOUT_SECONDS
```

`BLS_API_KEY`와 `KIS_ACCESS_TOKEN`은 선택값이다.  
KIS는 조회 전용 시세 API만 사용하며 주문·계좌·자동매매 secret 또는 endpoint는 만들지 않는다.
Cloud Run 배포에서는 `KIS_ACCESS_TOKEN`을 필수 Secret Manager version으로 요구하지 않는다. 런타임에서 `KIS_APP_KEY`와 `KIS_APP_SECRET`으로 조회용 access token을 발급하고 로컬 cache에 보관한다.
`SEC_USER_AGENT`는 API key가 아니라 SEC EDGAR 요청용 앱/연락처 식별 문자열이므로 Secret Manager가 아닌 plain env로 주입한다.

Telegram sender:

```text
TELEGRAM_BOT_TOKEN
TELEGRAM_CHAT_ID
TELEGRAM_MESSAGE_THREAD_ID
REQUIRE_DURABLE_TELEGRAM_IDEMPOTENCY
TELEGRAM_IDEMPOTENCY_STORE
```

`TELEGRAM_MESSAGE_THREAD_ID`는 Telegram topic/forum 채팅을 사용할 때만 필요하다.  
`preview`와 `dry_run`은 Telegram API를 호출하지 않으므로 token이 없어도 실행 가능해야 한다. `live` 모드에서만 `TELEGRAM_BOT_TOKEN`과 `TELEGRAM_CHAT_ID`를 필수로 본다.
`TELEGRAM_MESSAGE_THREAD_ID`는 일반 채널 또는 일반 그룹 발송에는 필요하지 않다. forum topic/supergroup thread로 보낼 때만 plain env로 지정한다.

Cloud Run Scheduler 기반 live 발송은 durable idempotency가 필요하다. `APP_ENV=cloud`이면 이 요구사항은 강제로 켜진다.  
현재 `TELEGRAM_IDEMPOTENCY_STORE=local`은 로컬 제한 smoke에는 사용할 수 있지만, Cloud Run의 `/workspace/outputs`는 ephemeral이므로 정규 스케줄 live 발송에는 충분하지 않다. GCS 또는 Firestore 기반 idempotency 저장소가 구현되기 전까지 Cloud Run scheduled live Telegram 발송은 차단한다.

GCP deployment metadata:

```text
GCP_PROJECT_ID
GCP_REGION
ARTIFACT_REPOSITORY
CLOUD_RUN_IMAGE_NAME
CLOUD_RUN_IMAGE_TAG
CLOUD_RUN_IMAGE
CLOUD_RUN_SERVICE_ACCOUNT
CLOUD_SCHEDULER_REGION
CLOUD_SCHEDULER_SERVICE_ACCOUNT
CLOUD_RUN_OUTPUT_DIR
CLOUD_RUN_TASKS
CLOUD_RUN_MAX_RETRIES
CLOUD_RUN_TASK_TIMEOUT
CLOUD_RUN_CPU
CLOUD_RUN_MEMORY
GCS_BUCKET
FIRESTORE_DATABASE
```

Dashboard V1의 비밀값이 아닌 런타임 설정은 다음과 같다.

```text
DASHBOARD_GCS_BUCKET: durable briefing artifact bucket
DASHBOARD_GCS_PREFIX: scheduled_outputs
DASHBOARD_ACTIONS_ENABLED: default false
DASHBOARD_AUDIT_GCS_BUCKET: create-only audit bucket, action enablement 시 필수
DASHBOARD_IAP_AUDIENCE: Direct Cloud Run IAP signed JWT audience
GCP_REGION: Cloud Run Job region
```

`DASHBOARD_ACTIONS_ENABLED=true`는 Direct Cloud Run IAP, 허용 관리자 계정,
create-only audit IAM, 대상 Job별 `run.jobs.runWithOverrides` 최소 권한이 모두 검증된
배포에서만 허용한다. `APP_ENV=cloud`에서는 `X-Goog-IAP-JWT-Assertion`의 서명,
issuer, audience를 검증하지 못한 dry-run 요청을 차단한다. 평문 이메일 헤더만으로는
실행하지 않는다. 이 설정들은 API key가 아니며 Secret Manager에 넣지 않는다.

위 값은 Phase 14 dry-run에서 배포 준비도를 판단하기 위한 메타데이터다. service account key 파일이나 secret 값 자체는 저장소에 두지 않는다.

---

## 3. 금지

```text
- .env 커밋
- API 키를 문서에 직접 기록
- Telegram token을 샘플 JSON에 기록
- GCP service account key 파일 커밋
- 로그에 secret 출력
```

---

## 4. GitHub 단계

GitHub 저장/관리/리뷰 단계에서는 다음을 GitHub Secrets로 관리한다.

```text
GITHUB_MODELS_TOKEN
GEMINI_API_KEY
DART_API_KEY
NAVER_CLIENT_ID
NAVER_CLIENT_SECRET
FRED_API_KEY
BLS_API_KEY
KRX_API_KEY
ALPHA_VANTAGE_API_KEY
ECOS_API_KEY
KIS_APP_KEY
KIS_APP_SECRET
DATA_GO_KR_SERVICE_KEY
SEC_USER_AGENT
TELEGRAM_BOT_TOKEN
TELEGRAM_CHAT_ID
TELEGRAM_MESSAGE_THREAD_ID
```

GitHub Actions를 도입하기 전까지는 secret을 쓰는 자동 실행을 만들지 않는다.  
PR 리뷰 단계에서는 fixture와 mock 또는 제한된 dry-run을 우선 사용한다.

---

## 5. GCP 운영 단계

Cloud Run + Scheduler 단계에서는 GCP Secret Manager를 사용한다.

```text
Cloud Scheduler
→ Cloud Run Job
→ Secret Manager에서 secret 주입
→ GCS/Firestore 저장
```

서비스 계정은 최소 권한 원칙을 따른다.

```text
- Secret accessor
- GCS target bucket read/write
- Firestore run metadata read/write
```

Telegram live 발송을 Cloud Run에서 수행할 때도 bot token과 chat id는 Secret Manager에서 주입한다. `telegram_send_manifest.json`에는 secret 값 자체를 기록하지 않는다.
Phase 14B의 generated deploy script는 Secret Manager 이름만 사용하며, deploy 전에 각 secret에 enabled version이 있는지 확인하는 명령을 포함한다. 실제 secret 값 추가는 GCP Console 또는 `gcloud secrets versions add`로 운영자가 직접 수행한다.

---

## 6. 출력 저장

초기 로컬:

```text
outputs/
```

운영 확장:

```text
GCS: 원본/산출물 아카이브
Firestore: 실행 상태와 메타데이터
```

`outputs/`는 저장소에 커밋하지 않는다.
---

## Collector 산출물 secret 마스킹

collector는 provider 호출에 API key나 token을 사용하더라도 `raw_data`, `briefing_input`, `collection_manifest`에 실제 secret 값을 남기지 않는다.

저장되는 record URL의 다음 query parameter는 `<secret>`으로 마스킹한다.

```text
crtfc_key
api_key
apikey
serviceKey
registrationkey
appkey
appsecret
authorization
access_token
```

`.env`, `.env.*`, `outputs/`는 git에 포함하지 않는다. 단, outputs를 로컬에서 공유하거나 리뷰할 가능성이 있으므로 record URL 자체도 secret-safe여야 한다.

## Phase 23 Subscriber Web/Core runtime boundary

Subscriber Web and Subscriber Core are separate services. The public Web service
has no Firestore, publication-object, audit-object, or HMAC-secret access. The
private Core service alone receives the minimum Firestore read/write, immutable
publication-object read, and create-only audit-object permissions. Dashboard has
only authenticated Core invocation and receives no direct subscriber Firestore,
publication storage, or audit storage permission.

Only value-free names are permitted in configuration: `subscriber-invite-hmac-current`,
`subscriber-invite-hmac-previous`, `subscriber-session-hmac-current`, and
`subscriber-session-hmac-previous`. Their values must never appear in source,
generated plans, logs, or evidence. Telegram Bot, email, payment, and social
provider secrets are not part of Subscriber Web v1.

The Web and Core images require immutable digest inputs at a separately approved
operator rollout. Mutable tags, default Cloud Run URLs, public Core invokers, and
shared Web/Core service identities are prohibited.

The Phase 23 in-memory rate limiter is single-process and provides only local
test/fallback enforcement. Production rollout must supply a shared/distributed
limiter for subscriber-keyed Core buckets plus the separately approved Cloud
Armor edge policy. Neither the local limiter nor its tests establish distributed
or cloud enforcement.

## KIS access token cache

KIS 조회 collector는 `KIS_APP_KEY`, `KIS_APP_SECRET`으로 access token을 발급받는다.  
연속 live dry-run에서 토큰 발급 제한을 피하기 위해 token은 runtime collector cache에 임시 저장한다.

```text
outputs/.collector_cache/kis/
```

이 cache는 secret에 해당하므로 공유·커밋하지 않는다. `.gitignore`의 `outputs/` 규칙에 따라 저장소 대상이 아니다.  
브리핑 산출물인 `collection_manifest.json`, `raw_data/*.json`, `briefing_input.json`에는 실제 token 값을 쓰지 않는다.
