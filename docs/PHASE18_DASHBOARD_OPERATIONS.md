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

## Telegram partial-sent recovery operations

이 절은 Tasks 1-17B에서 검증된 recovery, immutable response-evidence reconciliation과
audit-repair surface를 설명한다. local/loopback/real-browser gate가 PASS했다는 뜻이며 production
enablement/deployment 또는 case-action 승인이 아니다. 현재 권위 상태는
[CURRENT_OPERATIONAL_STATUS.md](CURRENT_OPERATIONAL_STATUS.md), delivery/state 계약은
[TELEGRAM_DELIVERY_CONTRACT.md](TELEGRAM_DELIVERY_CONTRACT.md), operator click 절차는
[RUNBOOK.md](RUNBOOK.md)를 따른다.

### Dashboard navigation and routes

IAP 인증 후 navigation의 **Telegram 복구**를 선택하거나
`/operations/telegram-recovery-console`을 연다. case를 선택하면
`/operations/telegram-recovery-console/{case_id}`다. UI는 target과 payload를 redacted로
유지하고 CSRF cookie/field를 same-origin으로 처리한다. JavaScript가 없으면 read-only다.

서버 route는 고정돼 있으며 operator가 curl/raw request로 대신 실행하지 않는다.

| Method/path | UI action | Telegram call |
| --- | --- | ---: |
| `GET /operations/telegram-recovery` | safe case list API | 0 |
| `GET /operations/telegram-recovery/status` | aggregate metric API | 0 |
| `GET /operations/telegram-recovery/{case_id}` | safe detail API | 0 |
| `POST .../{case_id}/request` | recovery preview `{}` | 0 |
| `POST .../{case_id}/confirm` | same-actor one-part confirm | 최대 1 |
| `GET /operations/telegram-recovery/{case_id}/reconciliation/evidence` | immutable positive-response candidate point read | 0 |
| `POST /operations/telegram-recovery/{case_id}/reconciliation/preview` | exact `{evidence_reference}` attestation preview | 0 |
| `POST /operations/telegram-recovery/{case_id}/reconciliation/confirm` | token + same evidence reference append | 0 |
| `GET /operations/telegram-recovery/{case_id}/audit-repair` | exact canonical repair candidate point reads | 0 |
| `POST /operations/telegram-recovery/{case_id}/audit-repair/preview` | `REPAIR_AUDIT_STATUS` preview | 0 |
| `POST /operations/telegram-recovery/{case_id}/audit-repair/confirm` | create-only REPAIR/receipt result | 0 |

UI/API state는 `ACTION_REQUIRED`, `EXECUTING`, `RETRY_WAIT`,
`RECONCILIATION_REQUIRED`, `RECOVERED`, `CLOSED`다. UI 전용 fail-closed state는
`PREFEATURE_READ_ONLY`, `INTEGRITY_UNAVAILABLE`다. unknown/missing state도 unavailable로
표시한다. `ACTION_REQUIRED`에는 send preview control이 있고, verified
`RECONCILIATION_REQUIRED`에는 editable ID 대신 JS-only evidence load control이 있다.
Controls-enabled `ACTION_REQUIRED` + integrity unavailable detail에만 JS-only audit metadata
workbench가 나타난다. no-JS/script failure와 다른 state는 read-only다.

Recovery preview machine fields는 `operation_kind=RECOVER_PART`, `case_id`,
`authorized_part_index`, `suffix_part_indexes`, `max_api_calls=1`, ephemeral
`confirmation_token`이다. UI는 suffix, authorized part와 warning만 표시하고 token을
operator evidence에 남기지 않는다. Reconciliation candidate는 exact identity,
`byte_sha256`, storage `generation`, positive ID와 `created_at`을 제공한다. Preview는
`operation_kind=ATTEST_REMOTE_SENT`, `case_id`, exact `part_index`, same
`evidence_reference`, positive ID, ephemeral token이다. Audit preview JSON fields는 정확히
`operation_kind`, `candidate_reference`, `repair_audit_event_id`, `receipt_id`,
`confirmation_token`, `telegram_call_performed`다. `REPAIR_AUDIT_STATUS`,
`complete_exact_failed_audit_append`, `AUDIT_FAILURE_REMNANT`는 candidate에서 derive한 server-side
authority binding/static UI contract 값이며 purpose/missing-status preview JSON field가 아니다.
Confirm body에는 server-issued token과 same reference 외 임의 part/message-ID/payload/target/source
field가 없다.

HTTP/status disposition은 다음으로 고정한다.

- `200 ADVANCED|RECOVERED|CLOSED`: durable result를 reload한다.
- `429 RETRY_WAIT`: `retry_at` 전 STOP; 이후 fresh preview/approval.
- `409 RECONCILIATION_REQUIRED`: later call STOP. Immutable evidence GET에서 `CANDIDATE`일
  때만 evidence-backed reconciliation을 시작한다.
- `404 ABSENT`, `409 STALE`, `422 INTEGRITY_FAILED`: reconciliation candidate authority 없음.
  arbitrary/manual ID 없이 STOP 또는 fresh GET.
- audit candidate `404 ABSENT`, `409 STALE_CONFLICT`, `422 INTEGRITY_UNREPAIRABLE`: repair
  authority 없음; direct GCS mutation 금지.
- audit confirm `200 REPAIRED|ALREADY_REPAIRED`: fresh verified projection/receipt 확인.
  `202 RECEIPT_PENDING`: fresh candidate/preview/confirm으로 resume; event rollback 금지.
- `409 REJECTED`: STOP, refresh; token 재사용 금지.
- `410 STALE`: expiry/actor/generation/byte/interleaving stale. STOP, refresh 후 fresh preview.
- preview-time target fingerprint mismatch: approval 없이 HTTP `409 recovery_not_available`,
  durable `ACTION_REQUIRED` unchanged, Telegram 0. Configuration repair 뒤 refresh/fresh preview.
- confirm-time drift after issued approval: closure append 성공 때만 durable `CLOSED`, HTTP
  `200 CLOSED`, `target_drift_closed`, Telegram 0. Closure persistence 실패는 `503 UNAVAILABLE`;
  durable state를 reread하고 close를 추정하지 않는다.
- `503 UNAVAILABLE`: dependency/integrity/target 확인 불가. STOP, 운영 복구 전 no-call.

### Generated enablement: inspect -> explicit confirms -> verify

Generator output은 plan/policy와 9개 PowerShell artifact다. plan status
`READY_FOR_REVIEW_NOT_EXECUTION`, `review_only=true`, mutation/secret-access/Telegram flags가
모두 false인지 먼저 확인한다. 실행 순서는 파일명과 무관하게 아래 stage 순서로 고정한다.

1. `gcloud_18_telegram_recovery_inspect.dry_run.ps1`
2. `gcloud_18_telegram_recovery_iam_enable.operator_run.ps1`
3. `gcloud_18_telegram_recovery_secret_bindings.operator_run.ps1`
4. `gcloud_18_telegram_recovery_prepare.operator_run.ps1`
5. `gcloud_18_telegram_recovery_pre_enable_verify.dry_run.ps1`
6. `gcloud_18_telegram_recovery_activate.operator_run.ps1`
7. `gcloud_18_telegram_recovery_verify.dry_run.ps1` (post-enable core verifier)
8. `gcloud_18_telegram_recovery_post_enable_verify.dry_run.ps1`
9. `gcloud_18_telegram_recovery_rollback.operator_run.ps1`

각 production mutation은 이 plan fingerprint와 exact project/region/service에 대한 별도 승인을
요구한다. generic Dashboard/Telegram 승인은 대체할 수 없다.

1. **Inspect**는 five-role exact permissions, five prefix-conditioned bindings, runtime service
   account, bucket/prefix, bot/chat/optional-thread refs와 accessor, service env, feature stage,
   IAP-only invoker를 함께 분류한다. IAM을 제외한 readiness는 유효하지 않다.
2. **IAM**은 `-ConfirmRecoveryIam`, **secret/reference**는
   `-ConfirmRecoverySecretBindings`로 각각 승인한다. secret value access/add는 금지다.
3. **Prepare disabled**는 `-ConfirmRecoveryPreparation`으로 실행한다. recovery env는
   `ABSENT`, `EXACT_SUBSET`, `EXACT_COMPLETE`, `WRONG`, `EXTRA`로 분류한다. absent/subset의
   exact missing entry만 채우며 `TELEGRAM_PARTIAL_RECOVERY_ENABLED=false`를 유지한다.
   wrong/extra/ambiguous state는 mutation 전에 STOP한다.
4. IAP를 실제 통과한 manual/fake route QA는 canonical
   `telegram_recovery_route_boundary_pre_enable.json`을 만든다. machine fields는 matching plan
   fingerprint, `stage=PRE_ENABLE`, unauthenticated `401|403`, authenticated disabled `503`,
   `authenticated_routes_executable=false`다. artifact가 없거나 불일치하면 STOP한다.
5. **Strict pre-enable verify**는 role/binding/secret/config/IAP/route를 다시 읽고
   `telegram_recovery_pre_enable_receipt.json` canonical bytes와 SHA-256을 출력한다.
6. **Activation**은 별도 `-ConfirmRecoveryActivation`과 출력된 exact
   `-PreEnableReceiptSha256`을 모두 요구한다. receipt canonical bytes를 검증하고 cloud state를
   fresh recheck한 뒤 오직 enabled flag만 true로 바꾼다. drift면 Cloud Run mutation 0이다.
7. IAP manual/fake QA가 matching `stage=POST_ENABLE`, unauthenticated `401|403`,
   `authenticated_routes_executable=true`인 post-enable route artifact를 만든 뒤 core verifier와
   post-enable verifier를 실행한다. 둘 다 PASS 전에는 rollout 성공이 아니다.

secret value, raw token/chat/thread, credential path, request/response body는 console capture,
receipt, ticket에 남기지 않는다.

Generated storage policy는 정확히 다섯 role을 포함한다.

| Role | Exact permissions/prefix purpose |
| --- | --- |
| `marketBriefing.telegramRecoveryState` | recovery prefix create/get/update CAS |
| `marketBriefing.telegramRecoveryAuditCreate` | audit prefixes create only |
| `marketBriefing.telegramRecoveryAuditRead` | audit prefixes exact get only |
| `marketBriefing.telegramRecoveryEvidence` | transport evidence prefix create/get only |
| `marketBriefing.telegramAuditRepair` | repair intent/claim/receipt 세 prefix create/get only |

Evidence/repair roles에는 list/update/delete가 없고 wildcard resource도 없다. Audit `REPAIR`는
별도 generated command가 아니라 enabled Dashboard의 same-actor IAP/CSRF route가 기존 audit
create role로 append한다. Intent/claim/receipt role은
`telegram_recovery_audit_repairs/v1/intents/`, `.../claims/`,
`telegram_recovery_audit_repair_receipts/v1/receipts/`에만 적용된다. 직접 GCS/CLI 호출은
여전히 금지다.

### Receipt-scoped rollback and interruption resume

Rollback은 별도 production approval과
`gcloud_18_telegram_recovery_rollback.operator_run.ps1 -ConfirmRecoveryRollback`을 요구한다.
정확한 receipt는 `telegram_recovery_iam_receipt.json`
(`dashboard_telegram_recovery_iam_receipt.v2`),
`telegram_recovery_secret_binding_receipt.json`
(`dashboard_telegram_recovery_secret_receipt.v3`),
`telegram_recovery_deployment_receipt.json`
(`dashboard_telegram_recovery_deployment_receipt.v3`),
`telegram_recovery_activation_receipt.json`
(`dashboard_telegram_recovery_activation_receipt.v2`)이다. preparation ownership과 activation
attempt/completion ownership은 서로 분리되며 각 mutation 전/후 atomic checkpoint를 유지한다.

모든 receipt가 없으면 owned state 0으로 exit 0/mutation 0이다. stale fingerprint,
foreign/unknown/partial/duplicate/type-invalid receipt는 nonzero로 종료하고 gcloud call 0이다.
receipt-owned exact-present resource만 fresh recheck 후 제거하고, exact-absent는 remove call 없이
ownership entry만 atomic clear한다. changed/foreign/ambiguous resource나 TOCTOU drift는 target
mutation 전에 STOP하고 ownership을 유지한다. pre-deploy role permission/storage binding/secret
access/reference drift도 Cloud Run update 전에 nonzero/mutation 0이다. 성공 출력은
`Receipt-scoped Telegram recovery rollback completed`이며 recovery event/audit evidence나
Telegram message를 삭제하지 않는다.

중단 후에는 명령을 blind rerun하지 않는다.

- inspect 중단: mutation 0; 새 inspect부터 시작.
- IAM/secret/preparation/activation 중단: valid receipt를 읽고 exact-owned checkpoint만 resume한다.
  receipt write가 불확실하면 rollback preflight가 분류할 때까지 다음 stage STOP.
- verify 중단: mutation 추가 없이 verify를 새로 실행.
- rollback 중단: 남은 receipt ownership으로 same rollback script를 resume. 완료된 exact
  absent item은 재호출하지 않는다.
- 어떤 단계든 receipt/schema/fingerprint가 불일치하면 manual gcloud cleanup을 하지 않고
  STOP한다.

Enablement와 rollback evidence에는 plan/receipt SHA-256, switch 이름, safe resource IDs,
exit status, verify state, mutation call count만 기록한다. 실제 Telegram/Cloud/secret 접근은
Task 17 문서 QA 범위 밖이며 여기서는 수행하지 않는다.
