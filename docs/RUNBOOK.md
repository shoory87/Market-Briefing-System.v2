# Production Runbook

## 1. Purpose And Safety Boundary

이 문서는 MarketSignalNote V2의 정규 운영, 장애 판정, 복구, rollback 절차를 정의한다.
현재 운영 상태는 `CURRENT_OPERATIONAL_STATUS.md`, 완료 항목 정의는
`FINAL_COMPLETION_CHECKLIST.md`를 우선한다.

```text
자동매매/주문/계좌 기능: 금지
매수/매도/목표가/손절가 지시: 금지
secret 값 출력: 금지
공식 확인 없는 사실·숫자 생성: 금지
JSON artifact 직접 발송: 금지
최종 발송문: final_briefing.parts만 사용
```

실제 Telegram production 발송, 새 비용 리소스, lifecycle 삭제 정책, broad runtime
전환은 사용자 명시 승인 없이는 수행하지 않는다.

## 2. Current Runtime State - 2026-08-23 KST

```text
Cloud Run Jobs: 9
Cloud Scheduler Jobs: 9, 모두 ENABLED
collector mode: live
base LLM mode: sample
base LLM run budget: 2
base LLM retries: 0
Telegram mode: dry_run
confirm-live-send: absent
durable output: GCS
Dashboard revision: market-briefing-dashboard-00012-xcp, traffic 100%
Dashboard access: IAP-only, actions_enabled=false
Channel-release production acceptance final state: REVIEW_RESET
Subscriber Freshness pilot: CLOSED_VERIFIED, pilot Scheduler 0
```

기존 9개 Scheduler와 Job 안전 기본값은 복구됐다. Channel-release queue는
검토 상태와 create-only 감사 기록만 관리하며 외부 채널로 게시하지 않는다.
Subscriber custom-domain edge, 외부 게시, 새 Scheduler/IAM/GCS-prefix 권한,
Telegram production 범위 확대는 각각 별도 명시 승인 전까지 수행하지 않는다.

## 3. Delivery Schedule

모든 시각은 `Asia/Seoul` KST이며 데이터 컷오프는 발송 10분 전이다.

| Briefing | Send | Cutoff |
|---|---:|---:|
| 오전 | 08:00 | 07:50 |
| 오전장중 | 10:40 | 10:30 |
| 오후 | 12:30 | 12:20 |
| 오후장중 | 14:20 | 14:10 |
| 장마감 | 16:20 | 16:10 |
| 주말뉴스 | 다음 영업일 전날 07:40 | 07:30 |
| 주간 전략 | 다음 주 첫 영업일 전날 20:00 | 19:50 |
| 월간 전략 | 다음 달 첫 영업일 전날 20:00 | 19:50 |
| 시간외 | 20:30 | 20:20 |

휴장일과 due 여부는 `configs/market_calendar.example.json`과 `--due-only`가 함께
판정한다. 수동 조기 실행은 send time gate를 통과하지 못하면 `skipped_not_due`여야 한다.

## 4. Canonical Pipeline

```text
공식 뉴스/공시/지표/시장 데이터 수집
-> 중복 제거와 팩트 정리
-> 사건 단위 클러스터링
-> 클러스터별 투자 영향도 평가
-> analyst_memo 생성
-> 브리핑별 final_briefing 작성
-> Analyst Review + Quality Gate + regular repair
-> Telegram contract + idempotency + durable output
```

`analysis_output.json`과 `structured_briefing.json`은 내부 사고 artifact다.
`telegram_preview.txt`와 발송 후보는 `final_briefing.parts`에서만 렌더링한다.

## 5. Delivery Policy

정규 8종은 결방하지 않는다. BLOCK 또는 전문 품질 미달이면 원문을 보내지 않고
provider fallback과 사실 고정 repair를 수행한다. 새 숫자, 새 사실, 새 출처는 repair에서
추가할 수 없다.

시간외 브리핑은 조건부다.

```text
trigger 없음 -> do_not_send
quality < 85 -> do_not_send
professional/analyst < 88 -> do_not_send
unresolved BLOCK -> do_not_send
모든 조건 통과 -> send 후보
```

모든 Telegram 경로는 최대 parts, 금지 표현, source-number lock, idempotency를 통과해야 한다.
`dry_run`과 `preview`는 Telegram API를 호출하면 실패다.

## 6. Required Artifacts

성공한 scheduled namespace에는 최소 다음 증거가 있어야 한다.

```text
collection_manifest.json
briefing_input.json
evidence_pack.json
event_clusters.json
analysis_output.json
structured_briefing.json
analyst_memo.json
final_briefing.json
quality_review.json
analyst_review.json
llm_trace.json
telegram_preview.txt
telegram_send_manifest.json
scheduled_job_run_manifest.json
durable_output_manifest.json
```

scheduled, durable, Telegram manifest는 같은 execution namespace와 briefing/date를
가리켜야 한다. GCS object가 존재한다는 사실만으로 성공을 판정하지 않는다.

## 7. Operational Event

Cloud Run stdout에는 `market_briefing_operational_event.v1` JSON 한 줄을 남긴다.

```text
status/severity and due flag
collector/LLM/Telegram modes and run budget
LLM call count and safe limit categories
source status/record/required-gap counts
quality/professional scores
delivery and Telegram dispatch status
Telegram API call boolean
durable status/store
safe error categories
```

prompt, request/response, headers, credential, token, API key, 기사 전문, 로컬 경로,
GCS namespace, 예외 원문은 로그에 넣지 않는다.

## 8. Incident Actions

Dashboard와 자동 리포트의 한국어 원인·영향·복구 문구는
`configs/incident_action_catalog.example.json`을 단일 기준으로 사용한다.

| Signal | Impact | First Action | Recovery |
|---|---|---|---|
| `scheduled status=failed` | 해당 브리핑 미완료 | execution log와 manifest category 확인 | 원인 분류 후 동일 input dry-run |
| `source_required_gap_count>0` | 근거 품질 저하 | source status와 cutoff 확인 | 공식 source 재수집 후 새 namespace |
| `quota_exhausted`/`rate_limited` | provider 경로 제한 | cooldown과 fallback trace 확인 | 재시도 폭증 금지, provider reset 후 1종 smoke |
| `prompt_too_large` | 해당 step 호출 불가 | artifact stage 확인 | 사실 보존 prompt compaction 후 dry-run |
| `llm_budget_exceeded` | final step 전 중단 가능 | 실제 call count 확인 | budget 2를 full run에 사용하지 말고 승인된 override 사용 |
| quality `<85` | 안전/근거 부족 | BLOCK/WARN 확인 | regular repair 또는 source 보강 |
| professional/analyst `<88` | 전문성 부족 | issue code 확인 | analyst memo/final writer만 사실 고정 보정 |
| Telegram `partial_sent`/`failed` | 불완전 전달 또는 중복 위험 | 같은 namespace의 manifest, immutable origin/pin, 성공 ID, exact target을 조회 | `partial_sent` feature case만 IAP Dashboard에서 fresh one-part approval; 그 외 STOP |
| duplicate idempotency | 중복 위험 차단 | 기존 send manifest 확인 | 이미 발송됐다면 종료, 새 key 임의 생성 금지 |
| durable upload failure | 감사 증거 불완전 | GCS IAM/store 상태 확인 | Telegram live 중지, durable 복구 후 재검증 |
| manifest missing/mismatch | 성공 증거 불충분 | execution namespace 재조회 | 오래된 namespace를 증거로 사용하지 않음 |
| `skipped_not_due` | 정상 미실행 가능 | calendar/time gate 확인 | due가 맞으면 calendar 또는 send-time 결함 조사 |

정규 브리핑 실패는 `repair_then_send` 정책을 유지하지만, 증거와 품질 gate를 우회해 보내는
것을 의미하지 않는다. 시간외 실패는 `do_not_send`다.

## 8A. Telegram `partial_sent` Recovery

전체 계약은 [TELEGRAM_DELIVERY_CONTRACT.md](TELEGRAM_DELIVERY_CONTRACT.md), generated
resource 절차는 [PHASE18_DASHBOARD_OPERATIONS.md](PHASE18_DASHBOARD_OPERATIONS.md)를
따른다. recovery는 exactly-once, automatic, scheduled, CLI, raw Bot API 또는 수동 Telegram
경로가 아니다. Immutable transport-response evidence reconciliation과 approval-gated audit
repair는 shipped Dashboard surface다. Production은 여전히 default-disabled이며 plan-specific
enablement와 case-action 승인을 각각 받아야 한다.

### 8A.1 B6 default, authentication, and session gate

| Given | Dashboard observation | Operator action | Exact result / Telegram calls | Safe evidence |
| --- | --- | --- | --- | --- |
| feature default-disabled 또는 complete cloud bundle/service 없음 | `/operations/telegram-recovery-console` unavailable page; API 11 routes active authority 없음 | 조회에서 STOP; env를 임의 enable하지 않음 | HTTP `503`, `recovery_unavailable`; controls 없음; calls 0 | route, HTTP, approval/config gate만 기록 |
| IAP assertion 없음 | UI/API request | IAP login을 완료하고 UI를 새로 열음; POST replay 금지 | HTTP `401`, `authentication_required`, `WWW-Authenticate: Bearer`; calls 0 | code/time만, JWT/email 없음 |
| empty/oversize/검증 실패 IAP assertion 또는 claimed email mismatch | UI/API request | IAP session을 폐기하고 재인증 | HTTP `403`, `authentication_invalid`; calls 0 | code/time만 |
| duplicate IAP assertion | UI/API request | proxy/header 원인 수정 후 새 session | HTTP `400`, `ambiguous_authentication`; calls 0 | duplicate count만 |
| POST CSRF header/cookie missing, duplicate, empty 또는 mismatch | 어떤 POST도 body parse 전에 차단 | 인증된 GET으로 UI를 다시 열어 server cookie를 받고 form부터 재시작 | HTTP `403`, `request_forbidden`; reads/preview/coordinator/calls 0 | HTTP/code, secret/token 없음 |

production approval은 runtime field가 아니다. 승인 없이 generated enablement를 실행하지 않은
정상 관측값은 위 `503`이다. `PREFEATURE_READ_ONLY`는 active fixture에서
`controls_enabled=false`일 때의 UI presentation이며 default-disabled production `503`과 같다고
쓰지 않는다.

### 8A.2 B1 preview success and one-call confirmation

| Stage | Visible control / server action | Exact HTTP and state | Calls | Evidence |
| --- | --- | --- | ---: | --- |
| before preview | VERIFIED `ACTION_REQUIRED` detail에 **복구 범위 미리보기**만 표시; approval panel hidden | durable/API state `ACTION_REQUIRED` | 0 | case, original IDs, suffix context, integrity |
| preview | UI가 `{}`로 `POST /operations/telegram-recovery/{case_id}/request` | `200`; response `operation_kind=RECOVER_PART`, exact `authorized_part_index`, ordered `suffix_part_indexes`, `max_api_calls=1`; browser `data-state=APPROVAL_PENDING`, panel/confirm visible. Preview는 aggregate event를 append하지 않아 durable/API state는 아직 `ACTION_REQUIRED` | 0 | indexes/max/state; confirmation token은 기록 금지 |
| confirm | 같은 IAP actor가 **위험을 이해하고 한 part 확인**을 한 번 누름 | `200 ADVANCED|RECOVERED|CLOSED`, `429 RETRY_WAIT`, `409 RECONCILIATION_REQUIRED|REJECTED`, `410 STALE`, 또는 `503 UNAVAILABLE` | 이 fresh approval에서 최대 1 | HTTP/status, before/after IDs, call boolean/count |

429는 approval을 소비한다. `retry_at` 전 STOP하고, 이후에도 page reload -> fresh preview -> fresh
approval 순서만 허용한다. `CLOSED`는 target drift closure일 수 있으므로 발송 완료로 추정하지
않는다.

### 8A.3 B4 evidence-to-outcome matrix

| Missing/drift evidence | List/detail observation | Preview/confirm observation | Controls and disposition |
| --- | --- | --- | --- |
| catalog에 case 없음 | list `200`에서 case absent; exact detail `404 case_not_found` | known URL preview는 case aggregate도 없으면 `409 recovery_not_available` | detail control 없음; reconstruct 금지; calls 0 |
| catalog object 자체 missing 또는 cataloged aggregate missing | current reader의 list NotFound는 handled unavailable path가 없어 server `500`; detail maps NotFound to `404` | request-time aggregate/catalog read는 `409 recovery_not_available` | error page/control 없음; calls 0; incident escalation |
| owner object missing/mismatch | status reader가 owner를 읽지 않으므로 list/detail은 aggregate/audit가 valid하면 `200`이고 state control이 보일 수 있음 | preview initial-plan owner check가 `409 recovery_not_available` | approval panel hidden; preview error/refresh link; calls 0 |
| event object missing/mismatch | status reader는 envelope와 audit projection만 읽으므로 valid projection이면 `200`/control visible | preview initial-plan exact event read가 `409 recovery_not_available` | confirm control 생성 안 됨; calls 0 |
| pin document/object missing, corrupt, generation/hash mismatch | pins를 status reader가 읽지 않아 valid projection이면 `200`/control visible | preview evidence check가 `409 recovery_not_available` | approval panel hidden; calls 0 |
| corrupt aggregate/read outage | list `503`; detail `503 recovery_unavailable` | request-time read 결과 `409 recovery_not_available` | unavailable page 또는 preview error; calls 0 |
| deadline expired 또는 KST date crossed before preview | list/detail projection은 `200 ACTION_REQUIRED`일 수 있고 preview control visible | eligibility가 preview `409 recovery_not_available`; issued token expiry/confirm은 `410 STALE` | error/refresh; old token 폐기; calls 0 |
| final bounded evidence/pin, case generation/byte, owner 또는 catalog drift | initial list/detail 변화 없음 | preview returns `409 recovery_not_available`; final phase는 event objects를 reread하지 않음 | approval panel hidden; calls 0 |
| drift after successful preview, before confirm | browser는 `APPROVAL_PENDING` panel을 보유 | coordinator rebuild mismatch `410 STALE` 또는 typed reject/unavailable 결과 | token 폐기, reload; pre-call drift calls 0 |

`500` row는 현재 code의 exact uncaught list behavior이지 성공 상태가 아니다. operator는 retry
loop나 raw lookup을 하지 않고 incident로 escalate한다.

### 8A.4 B5 target/cause matrix

| Stage/cause | Exact response/state | Calls | Operator action |
| --- | --- | ---: | --- |
| preview-time bot/chat/normalized optional-thread fingerprint mismatch | HTTP `409 recovery_not_available`; durable `ACTION_REQUIRED` unchanged; approval 없음 | 0 | STOP; configuration repair 뒤 refresh하여 fresh preview만 허용; fingerprint/secret value 기록 금지 |
| preview-time credential source resolution/capture failure | authority returns no preview -> `409 recovery_not_available` | 0 | dependency owner에게 escalate; configuration repair 뒤 fresh UI session |
| confirm-time fingerprint drift after issued approval; closure append success | durable `CLOSED`, HTTP `200 CLOSED`, reason `target_drift_closed` | 0 | terminal STOP; completed send로 표시 금지 |
| confirm-time credential source resolution/capture failure | `503 UNAVAILABLE`; aggregate send outcome 없음 | 0 | token 폐기, dependency repair 뒤 durable state reread/reload |
| target-drift closure persistence failure/CAS conflict | HTTP `503 UNAVAILABLE`, close 미확정 | 0 | later confirm/send 금지; durable state를 reread하고 `CLOSED` 추정 금지 |

### 8A.5 B2 immutable evidence reconciliation

`RECONCILIATION_REQUIRED`에는 editable message-ID field가 없다. **권위 증거 조회**만 누른다.
성공 response 직후 outcome write 전에 create-only 저장된 exact case/attempt/part evidence가
유일한 positive source다.

| Stage | Exact request/result | Operator action | Telegram calls |
| --- | --- | --- | ---: |
| candidate GET | `GET /operations/telegram-recovery/{case_id}/reconciliation/evidence`: `200 CANDIDATE`, `404 ABSENT`, `409 STALE`, `422 INTEGRITY_FAILED`, `503 UNAVAILABLE` | 200에서 safe attempt/part, positive ID, CURRENT time, byte SHA-256/generation 검토; 나머지는 아래 disposition | 0 |
| preview | `POST /operations/telegram-recovery/{case_id}/reconciliation/preview`, body exactly `{evidence_reference}`; `200 ATTEST_REMOTE_SENT` + same reference/part/message ID + actor-bound token | reference/part/ID exact match 후에만 approval panel 사용 | 0 |
| confirm | `POST /operations/telegram-recovery/{case_id}/reconciliation/confirm`, body exactly `{confirmation_token,evidence_reference}`; `200 RECONCILED`, `409 REJECTED`, `410 STALE`, `503 UNAVAILABLE` | 한 번 click; 200이면 page reload 후 `RECOVERED` 확인 | 0 |

- `ABSENT`: 증거 없는 positive ID를 입력하거나 추정하지 않는다. case no-call STOP.
- `STALE`: candidate/approval/token을 모두 폐기하고 GET부터 다시 시작한다.
- `INTEGRITY_FAILED`: control lock; evidence/target/pin repair를 수동 시도하지 않는다.
- `UNAVAILABLE`: read-only retry-later; POST replay 금지.
- preview/confirm candidate mismatch나 409/410: UI가 authority를 폐기하고 authoritative GET을
  다시 수행한다. stale token/reference를 재사용하지 않는다.
- `RECONCILED`: server가 필요한 `PART_UNKNOWN`과 `REMOTE_SENT_ATTESTED`를 append한 결과다.
  raw Bot API, Telegram 앱, message URL/sequence, arbitrary/negative ID는 어떤 경우에도 source가
  아니다. back/reload/no-JS는 POST authority를 보존하거나 replay하지 않는다.

Evidence object는
`telegram_recovery_transport_evidence/v1/cases/{case_id}/attempts/{attempt_id}/parts/{part_index_2digit}-{part_id}.json`이고
create/get only다. evidence create가 성공 response 뒤 실패한 경우 transport를 반복하지 않으며
candidate `ABSENT`로 STOP/escalate한다.

### 8A.6 B3 approval-gated audit repair

Audit metadata workbench는 controls-enabled `ACTION_REQUIRED` + integrity unavailable detail에만
JS로 나타난다. `INTEGRITY_UNAVAILABLE` 자체는 send/reconcile call 0이며 repair candidate가
없으면 STOP한다. editable case/source/failure/repair/receipt field나 direct GCS/CLI path는 없다.

| Stage | Exact request/result | Operator action | Mutation/Telegram |
| --- | --- | --- | --- |
| candidate GET | `GET /operations/telegram-recovery/{case_id}/audit-repair`: `200 CANDIDATE`, `404 ABSENT`, `409 STALE_CONFLICT`, `422 INTEGRITY_UNREPAIRABLE`, `503 UNAVAILABLE` | 200에서 source/failure hash+generation, deterministic REPAIR/receipt ID, integrity를 검토 | reads only / 0 |
| preview | `POST /operations/telegram-recovery/{case_id}/audit-repair/preview`, body exactly `{candidate_reference}` + CSRF; `200` JSON fields are exactly `operation_kind`, `candidate_reference`, `repair_audit_event_id`, `receipt_id`, `confirmation_token`, `telegram_call_performed` | audit-metadata-only, Telegram 0 warning 확인 | mutation 0 / 0 |
| confirm | `POST /operations/telegram-recovery/{case_id}/audit-repair/confirm`, body exactly `{candidate_reference,confirmation_token}` | 한 번 click; server result대로 아래 분기 | create-only / 0 |

`REPAIR_AUDIT_STATUS`, `complete_exact_failed_audit_append`와 `AUDIT_FAILURE_REMNANT`는
candidate에서 derive한 server-side authority binding/static UI contract 값이다. Audit preview
JSON에 purpose나 missing-status field로 포함되지 않는다.

Eligibility는 catalog-backed exact case, canonical source audit와 matching failure remnant 정확히
하나, raw bytes/generation/hash 일치, deterministic REPAIR를 더하면 verifier PASS인 경우뿐이다.
foreign/duplicate/malformed/oversize/noncanonical/drift evidence는 authority가 아니다. 이미 exact
REPAIR가 있으면 canonical receipt가 빠진 resume만 eligible하다.

| Confirm result | Meaning and exact next action |
| --- | --- |
| `200 REPAIRED` | REPAIR 1/receipt 1. server projection을 fresh reload하여 `VERIFIED`, exact receipt ID, Telegram 0을 확인 |
| `202 RECEIPT_PENDING` | REPAIR 1/receipt 0. `VERIFIED` 성공 선언 금지; token 폐기; fresh candidate (`EVENT_APPENDED`) -> preview -> confirm |
| `200 ALREADY_REPAIRED` | resume가 missing canonical receipt를 완성. fresh projection에서 REPAIR 1/receipt 1 확인 |
| `409 STALE|REJECTED` | actor/replay/drift/tamper; authority 폐기하고 fresh GET 전 mutation 금지 |
| `503 UNAVAILABLE` | storage/integrity/receipt를 확정 못함; STOP, overwrite/delete/direct repair 금지 |

Canonical receipt schema는 `telegram_recovery_audit_repair_receipt.v1`이다. exact canonical bytes만
idempotent하다. duplicate keys, malformed/oversize/unknown field, whitespace/key-order/pretty/
escape/timestamp alternate encoding은 semantic equality와 무관하게 `UNAVAILABLE`이며 untouched로
보존한다. Event append 실패는 REPAIR 0/receipt 0, receipt outage는 REPAIR 1/receipt 0,
normal/resume은 REPAIR 1/receipt 1이다. REPAIR/receipt update/delete/rollback은 없다.

### 8A.7 B7/B8 generated receipts, rollback, and interruption

Shipped rollout order는 다음 exact artifact와 switch를 사용한다.

1. `gcloud_18_telegram_recovery_inspect.dry_run.ps1`
2. `gcloud_18_telegram_recovery_iam_enable.operator_run.ps1 -ConfirmRecoveryIam`
3. `gcloud_18_telegram_recovery_secret_bindings.operator_run.ps1 -ConfirmRecoverySecretBindings`
4. `gcloud_18_telegram_recovery_prepare.operator_run.ps1 -ConfirmRecoveryPreparation`
5. `gcloud_18_telegram_recovery_pre_enable_verify.dry_run.ps1`
6. `gcloud_18_telegram_recovery_activate.operator_run.ps1 -ConfirmRecoveryActivation -PreEnableReceiptSha256 <exact emitted sha256>`
7. `gcloud_18_telegram_recovery_verify.dry_run.ps1`
8. `gcloud_18_telegram_recovery_post_enable_verify.dry_run.ps1`

Prepare는 enabled=false baseline만 만들고 activation과 같은 invocation에서 true로 바꾸지 않는다.
Activation은 strict pre-enable receipt exact bytes/hash를 fresh verify한 뒤 별도 confirmation으로만
true를 쓴다.

| Artifact/control | Strict behavior | Success/failure result |
| --- | --- | --- |
| `telegram_recovery_iam_receipt.json` / schema `dashboard_telegram_recovery_iam_receipt.v2` | exact fingerprint/project/bucket/runtime member; allowlisted `bindings_added`, `roles_created` | valid ownership checkpoints only |
| `telegram_recovery_secret_binding_receipt.json` / schema `dashboard_telegram_recovery_secret_receipt.v3` | exact fingerprint/project/region/service/runtime member; per-secret `accessors_added`, per-env `service_refs_added`, preparation/rollback checkpoints | secret values never read; only added refs/accessors are removed |
| `telegram_recovery_deployment_receipt.json` / schema `dashboard_telegram_recovery_deployment_receipt.v3` | exact identity; allowlisted per-env `environment_added`; preparation attempted/completed and rollback checkpoint | preexisting exact env is never owned or removed |
| `telegram_recovery_activation_receipt.json` / schema `dashboard_telegram_recovery_activation_receipt.v2` | verified pre-enable false baseline, activation attempted/completed, rollback checkpoint | true is restored to false only when activation-owned; attempted failure already false is no-op |
| `telegram_recovery_pre_enable_receipt.json` / schema `dashboard_telegram_recovery_pre_enable_receipt.v2` | canonical binding inventory/hash plus exact disabled readiness | `-PreEnableReceiptSha256` must match exact bytes |
| rollback control | `gcloud_18_telegram_recovery_rollback.operator_run.ps1 -ConfirmRecoveryRollback` after separate production approval | no switch: nonzero before gcloud; success output `Receipt-scoped Telegram recovery rollback completed`, exit 0 |

Generated storage policy의 exact role은 다섯 개다: `marketBriefing.telegramRecoveryState`
(create/get/update), `marketBriefing.telegramRecoveryAuditCreate` (create),
`marketBriefing.telegramRecoveryAuditRead` (get), `marketBriefing.telegramRecoveryEvidence`
(create/get), `marketBriefing.telegramAuditRepair` (create/get). Evidence role은 transport-evidence
prefix만, repair role은 intent/claim/receipt 세 prefix만 허용하고 list/update/delete/wildcard는 없다.

All receipts missing means no owned deployment state: rollback exits 0, mutations 0. A missing individual
receipt grants no ownership for that class. Stale fingerprint, foreign/unknown/partial/duplicate/type-invalid
receipt exits nonzero before any gcloud call. Do not replace or repair a receipt manually. Immutable transport
evidence, audit REPAIR와 repair receipt는 generated deployment rollback 대상이 아니다.

| Receipt-owned current state | Classification/action |
| --- | --- |
| exact present role/binding/accessor or receipt-owned env/secret ref | eligible for its exact generated removal; fresh pre-mutation recheck required; then atomically clear only that ownership entry |
| activation attempted, completed=false, actual false | activation already absent/no-op; clear activation ownership checkpoint, then continue plan-owned preparation cleanup; no feature update |
| activation attempted/completed or crash-after-true, actual true | exact activation-owned restore `true -> false`, checkpoint, then remove only preparation `environment_added` keys |
| exact preexisting recovery env/secret ref | never appears in added-key receipt arrays; preserve unchanged during rollback |
| exact absent | no remove call; atomically clear only that receipt ownership entry |
| changed/foreign/ambiguous/duplicate role or binding | preflight/fresh recheck throws; STOP/escalate; target mutation 0 and ownership retained |
| pre-deploy role permission, storage binding, secret access/reference drift | deployment enable exits nonzero before Cloud Run update; `run services update` count 0 |

Interruption resume: inspect interruption restarts inspect; IAM/secret/preparation/activation or rollback
interruption reads strict versioned receipts and resumes only remaining ownership. Crash after activation
true but before completion is recovered from attempted ownership plus actual true. Crash after rollback
mutation but before checkpoint observes actual false/absent on rerun, clears stale ownership without repeating
the mutation, and continues. Verify interruption reruns read-only verify. Receipt ambiguity or TOCTOU drift
stops before the affected mutation. Raw cleanup is forbidden.

### 8A.8 B9 evidence and interruption during case action

- preview interruption: discard token; reload; fresh preview only if current state permits.
- confirm ambiguity/interruption: token을 재제출하거나 later part를 호출하지 않는다. durable
  `RECONCILIATION_REQUIRED`에서 8A.5 evidence GET부터 fresh flow를 시작한다.
- audit `RECEIPT_PENDING`: event 성공을 rollback하지 않는다. token을 폐기하고 8A.6의 fresh
  candidate -> preview -> confirm으로 receipt만 완성한다.
- 429 interruption: no call before `retry_at`; afterward fresh page/preview/approval.
- evidence captures case, UTC/KST time, approval ticket reference, before/after state, suffix/authorized
  indexes, max calls, HTTP/status, safe reason, call count and receipt hashes. Never capture JWT,
  CSRF/confirmation token, bot/chat/thread, payload or secret value.

## Phase 23 Subscriber Web operations

All Subscriber Web v1 lifecycle actions are deliberate Core actions. No step
sends a Telegram message, email, payment request, or social post automatically.

1. Invite: an authenticated Dashboard administrator creates a one-time Core
   invite, copies the displayed link once, and delivers it manually by private
   Telegram message. Do not retain the raw invite in notes or tickets. Retrying
   with the same idempotency key returns only the stable redacted outcome; it
   must never reveal or mint another token. A new idempotency key is a deliberate
   new invite command and must not be generated merely to recover a lost link.
2. Revoke: use the Dashboard/Core revoke-all control for the subscriber. Confirm
   the create-only audit result; if audit is pending, treat access as blocked and
   complete the recorded recovery rather than retrying an unknown command.
3. Withdrawal: request Core withdrawal with a reason code. Core must block the
   release first; `AUDIT_PENDING` remains fail-closed until its durable outcome
   is reconciled.
4. HMAC rotation: install a separately approved current key while retaining the
   prior named key only for bounded verification, verify new sessions, then
   retire the prior key by the approved secret-management process. Never put a
   key value in this runbook or generated evidence.
5. Fail-closed recovery: when Core, Firestore, publication validation, audit, or
   read-state is unavailable, return no protected bytes. Restore the dependency,
   verify the Core audit/read-state boundary, and only then reopen the affected
   service. Do not bypass Core with Web storage access.
6. CSRF and rate controls: logout and session revocation require the Web
   service's same-origin double-submit CSRF token. Do not weaken the origin or
   cookie checks to recover an operator action. Rate-limit responses retain a
   bounded `Retry-After`; wait for that window instead of rotating identities or
   retrying aggressively. The local in-memory limiter is single-process test and
   fallback protection only—production rollout requires a shared/distributed
   limiter and the separately approved Cloud Armor policy.

Phase 23 artifacts are review-only. Public deployment, DNS, IAM, Secret Manager
writes, image rollout, and external exposure require a separate approval.

## 9. Read-only Triage

다음 명령은 secret 값을 조회하지 않는다.

```powershell
gcloud run jobs executions list --job=<job> --region=asia-northeast3 --project=marketsignalnote-v2
gcloud scheduler jobs describe <scheduler> --location=asia-northeast3 --project=marketsignalnote-v2
gcloud storage ls "gs://marketsignalnote-v2-briefing-artifacts/scheduled_outputs/<date>/<briefing>/**"
gcloud logging read 'resource.type="cloud_run_job" AND jsonPayload.event_type="scheduled_briefing_run"' --project=marketsignalnote-v2 --limit=20
```

먼저 execution, scheduled manifest, durable manifest, Telegram manifest를 같은 namespace로
맞춘다. 콘솔 화면이나 마지막 execution 하나만 보고 성공을 추정하지 않는다.

## 10. Safe Rollback

운영 이상 시 목표 baseline은 다음과 같다.

```text
9개 Job: LLM_MODE=sample
9개 Job: LLM_RUN_CALL_BUDGET=2
9개 Job: TELEGRAM_MODE=dry_run
9개 Job args: --confirm-live-send 없음
9개 Scheduler: ENABLED, 단 명시적 단일 창 격리 중인 대상 제외
```

rollback은 해당 Phase가 생성한 operator script와 verify script를 함께 사용한다. 임의의
`gcloud run jobs update`를 복사해 실행하지 않는다. 복구 후 9개 Job 전체 env/args/image,
9개 Scheduler 상태, Telegram API call 0을 다시 확인한다.

## 11. Phase 15BB Closeout

2026-07-21 one-shot 종료 후 순서:

```text
1. gcloud_15bb_manifest_fetch.dry_run.ps1
2. gcloud_15bb_verify.dry_run.ps1
3. strict PASS 또는 실패 category 기록
4. gcloud_15bb_iam_cleanup.operator_run.ps1
5. closing Scheduler ENABLED 확인
6. temporary roles/run.developer 0 확인
7. 9개 base Job sample/budget2/dry_run 확인
```

cleanup은 성공 여부와 무관하게 수행하되, manifest를 지우거나 실패 증거를 덮어쓰지 않는다.

## 12. Validation And Escalation

코드 변경 후 필수 회귀:

```powershell
python -m unittest
python -m market_briefing validate-samples
python -m market_briefing eval-report
python -m market_briefing collector-secrets --env-file .env
```

사용자 개입이 필요한 경우:

```text
production Telegram 발송 또는 재발송
새 비용 리소스와 billing/quota 변경
GCS lifecycle/retention 삭제 정책
IAP 관리자 계정
Dashboard written spec 승인
provider 콘솔 credential/quota 조치
```

그 외 read-only 조사, dry-run, 테스트, 문서 보정은 에이전트가 수행한다.
