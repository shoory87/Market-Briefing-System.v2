# Telegram Delivery Contract

이 문서는 정규 Telegram 발송과 `partial_sent` 수동 복구의 운영 계약이다. 구현,
Dashboard, runbook과 충돌하면 아래 fail-closed 규칙을 따른다. 운영 절차는
[RUNBOOK.md](RUNBOOK.md), machine envelope은
[telegram-partial-recovery.schema.json](../schemas/telegram-partial-recovery.schema.json),
검증 sample은
[telegram_partial_recovery.sample.json](../samples/expected/telegram_partial_recovery.sample.json)을
참조한다.

## 1. 발송 입력과 모드

실제 구독자 문장은 `final_briefing.parts`만 사용한다. sender와 복구 경로는 문장,
순서, 숫자, 출처를 재작성하지 않는다.

| mode | Telegram API | 목적 |
| --- | --- | --- |
| `preview` | 0회 | 사람이 읽는 미리보기 |
| `dry_run` | 0회 | 실제 payload와 manifest 검증 |
| `live` | 있음 | 명시적으로 승인된 production 발송 |

기본값은 `dry_run`이다. 정규 live 발송은 별도 production 승인과 기존 live 확인
경계를 모두 통과해야 한다. `parse_mode`는 none이고
`disable_web_page_preview=true`다.

## 2. 정규 발송 안전 조건

다음 조건이 모두 참이어야 live 후보가 된다.

- `final_briefing.json`, `quality_review.json`, `analyst_review.json`이 존재한다.
- `final_briefing.parts`는 1개 이상이며 양쪽 max-parts 제한 이하다.
- `facts_locked=true`, unresolved BLOCK 없음, `delivery_decision=send`다.
- 금지 라벨, 투자 지시, 입력에 없는 숫자나 사실이 없다.
- live 확인과 Telegram credential source가 준비됐다. secret 값은 artifact와 로그에
  남기지 않는다.

정규 8종의 `repair_then_send`는 `repair_required`이고 원문을 보내지 않는다. 시간외
브리핑은 trigger, quality 85, professional/analyst 88, issue-code/BLOCK, 최대 2 parts
조건을 모두 만족하지 않으면 `do_not_send`다.

각 part는 1부터 시작하는 순서대로 메시지 하나가 된다. 빈 part, 재정렬, 임의 key
교체는 금지다. 같은 idempotency key가 `sent` 또는 `partial_sent`이면 정규 sender
재실행은 0회 호출로 차단한다.

## 3. Manifest와 보안

정규 sender는
[telegram-send-manifest.schema.json](../schemas/telegram-send-manifest.schema.json)을
따르는 `telegram_send_manifest.json`을 남긴다. mode, decision/status, idempotency,
입력 artifact, part/attempt 결과, API-call 여부와 안전한 error category를 기록한다.
bot token, chat ID 원문, optional thread ID 원문, request/response body, header, credential
path, exception 원문은 기록하지 않는다.

`partial_sent`만으로 복구 권한이 생기지 않는다. 아래 origin evidence와 pin 문서가
정규 sender의 post-persistence 경계에서 완전히 생성된 경우에만 feature-created
case가 존재한다.

## 4. 복구 목적과 비보장

복구는 이미 성공한 prefix를 보존하고 **전체 남은 suffix를 원문의 마지막에 같은
순서로 이어 보내기 위한 수동 Dashboard 절차**다. 성공한 원래 Telegram message ID는
변경하거나 삭제하지 않고 새 성공 ID를 append한다.

이 기능은 end-to-end exactly-once를 보장하지 않는다. 한 fresh approval은 가장 낮은
eligible part에 대한 Telegram API 호출을 최대 1회만 허용한다. post-call 결과를
확정할 수 없으면 중복 방지를 위해 이후 호출을 차단한다.

다음 경로는 존재하지 않는다.

- 자동, scheduled, background 또는 CLI 복구
- 정규 sender 재실행이나 새 idempotency key를 이용한 우회
- Telegram 앱에서 수동 복사/재발송 또는 raw Bot API 호출
- negative/not-sent attestation
- Dashboard 밖에서 case, aggregate, pin, audit record를 재구성하는 절차

## 5. Immutable origin evidence와 eligibility

case 생성에는 다음 불변 증거가 모두 필요하다.

1. 고유 execution ID, production namespace, run directory, 원래 idempotency digest.
2. 원래 bot identity, chat identity, 공백 정규화된 optional thread identity,
   request options, part 수/순서/payload digest로 계산한 target fingerprint.
3. 정확히 7개 scheduled artifact와 별도 versioned-idempotency object의 object name,
   opaque generation, byte SHA-256 pin.
4. `partial_sent` aggregate와 원래 part별 certainty가 persistence 후 byte 단위로
   일치한다.
5. case catalog, owner, event stream, case envelope가 exact-point-read로 서로
   일치한다. list/blob scan은 권한 근거가 아니다.

복구 preview의 initial-plan 단계는 catalog, case, owner와 envelope에 열거된 각 event
object를 exact-point-read하고 pin document와 8개 pinned byte를 검증한다. 마지막 bounded
consistency 단계는 evidence/pins, case, owner, catalog를 다시 읽는다. event object는 이
마지막 단계에서 재조회하지 않는다. 두 단계에서 검증하는 generation/byte가 바뀌거나
누락/중복/손상/순서 불일치가 있으면 권한을 만들지 않는다.

eligible case는 다음을 모두 만족해야 한다.

- strict-positive이며 중복 없는 message ID를 가진 비어 있지 않은 연속 `SENT`
  prefix가 있다.
- 다음 part는 due `RETRYABLE_DEFINITE_FAILURE` 또는 `PROVEN_UNATTEMPTED`다.
- 그 뒤 모든 part는 `PROVEN_UNATTEMPTED`이고 gap 뒤 시도나 `SENT`가 없다.
- unresolved `UNKNOWN`, terminal failure, active approval/lease/prepared attempt가 없다.
- 현재 UTC가 원래 시작 이후이고 deadline 전이며 event time보다 뒤다.
- 현재 KST 날짜가 원래 시작의 KST 날짜와 같다.

case deadline은 `min(original_send_started_at + 30분, 다음 KST 자정)`이다. 따라서
**30분 이내 AND 같은 KST 날짜**가 모두 필요하다. deadline과 같은 시각은 만료다.

pre-feature run, missing aggregate/catalog/owner/event/pin, malformed or corrupt evidence,
원래 `UNKNOWN`, terminal failure, unknown case, integrity `UNAVAILABLE`은 모두 read-only다.
절대로 과거 manifest나 Telegram 화면에서 aggregate/pin을 재구성하지 않는다.

## 6. Target fingerprint와 drift

exact target fingerprint는 bot token identity, chat ID, 공백 제거 후 빈 값이면 absent로
정규화한 optional message thread ID, POST/request options, part count/order/payload digest를
포함한다. secret 원문 대신 digest만 durable evidence에 남긴다.

preview와 confirm은 credential source를 request time에 다시 resolve한다. 현재 target은
immutable origin fingerprint와 actor-bound intent fingerprint 양쪽에 constant-time exact
match해야 한다.

- **Preview-time mismatch**: bot/chat/normalized optional-thread fingerprint가 다르면 approval을
  만들지 않고 HTTP `409 recovery_not_available`을 반환한다. durable state는
  `ACTION_REQUIRED` 그대로이고 Telegram 호출은 0회다. STOP하고 configuration을 repair한 뒤
  page를 refresh하여 fresh preview부터 시작한다.
- **Confirm-time drift after issued approval**: closure event append가 성공한 경우에만 durable
  `CLOSED`, HTTP `200 CLOSED`, reason `target_drift_closed`다. Telegram 호출은 0회다. closure
  persistence가 실패하면 HTTP `503 UNAVAILABLE`이며 close를 추정하지 않고 durable state를
  다시 읽는다.

어느 stage에서도 target을 되돌리거나 fingerprint를 수동 수정하지 않는다. closed 또는
unavailable evidence를 보존한다.

## 7. Preview, approval, one-call authority

복구는 IAP 인증과 same-origin CSRF를 통과한 Dashboard에서만 수행한다.

1. `ACTION_REQUIRED` detail에서 preview를 요청한다. preview 자체는 0회 호출이다.
2. 서버는 전체 suffix의 part index, 이번에 허용되는 가장 낮은 part index,
   `max_api_calls=1`과 actor-bound token을 만든다.
3. 같은 IAP actor만 120초 이내이면서 case deadline 전에 confirm할 수 있다.
4. confirm은 plan을 서버에서 다시 만들고 generation/byte/catalog/case/owner/target를
   다시 검증한 후 approval, lease, pre-call audit, attempt fence를 append한다.
5. authority는 그 한 part에만 소비된다. 성공 후 다음 part는 페이지를 새로 읽고 새
   preview와 새 approval을 받아야 한다.

다른 actor, token 재사용, 중복 click, expiry, stale generation/byte, interleaved event,
active authority, malformed request는 4xx/503과 0회 호출이다. stale token을 다시
제출하지 않고 서버 상태를 새로 읽는다.

429가 확정적으로 반환되면 case는 `RETRY_WAIT`이고 `retry_at` 전 호출은 0회다.
`retry_at` 이후에도 이전 token/approval을 재사용하지 않는다. 새로 고침 후
`ACTION_REQUIRED`가 된 경우에만 fresh preview와 fresh approval로 다음 1회 round를
시작한다.

## 8. UNKNOWN과 immutable positive-response reconciliation

`UNKNOWN`은 "전송되지 않음"이 아니다. transport entry 후 timeout, connection/TLS/DNS,
3xx/5xx, malformed/truncated/contradictory response와 outcome persistence ambiguity는 실제
전달 가능성을 배제하지 못한다. feature-created `PART_UNKNOWN` 또는 정확히 일치하는
`TRANSPORT_CALL_STARTED`와 unresolved prepared attempt가 있으면
`RECONCILIATION_REQUIRED`가 된다. post-call ambiguity 뒤에는 어떤 later part도 호출하지
않으며 positive reconciliation 전까지 다음 send authority는 없다.

성공적인 one-shot Telegram response 직후, outcome/state mutation 전 서버는 redacted
`telegram_transport_response_evidence.v1`을 다음 deterministic key에 create-only 저장한다.

```text
telegram_recovery_transport_evidence/v1/cases/{case_id}/attempts/{attempt_id}/parts/{part_index_2digit}-{part_id}.json
```

증거는 exact case/attempt/part, strict-positive `telegram_message_id`, target fingerprint,
payload/options/pinned-object digest, origin ID, prepared case generation, UTC `created_at`만
포함한다. token, raw target/chat/thread/payload, request/response body와 secret은 없다. GCS
create는 `if_generation_match=0`이고 byte-identical conflict만 idempotent하다. exact point read는
observed generation과 byte SHA-256을 pin하며 list/update/delete surface는 없다. 증거 create가
실패하면 call은 반복하지 않고 `RECONCILIATION_REQUIRED`와 prepared fence를 유지한다.

IAP-authenticated `GET /operations/telegram-recovery/{case_id}/reconciliation/evidence`는 현재
case에서 exact attempt/part를 derive하여 임의 lookup 없이 다음 상태만 반환한다.

| HTTP | status | 권위/조치 |
| ---: | --- | --- |
| 200 | `CANDIDATE` | safe attempt/part, positive message ID, CURRENT timestamp, reference byte SHA-256/generation을 검토 |
| 404 | `ABSENT` | authoritative positive evidence 없음; STOP, no resend |
| 409 | `STALE` | current case/attempt/part와 불일치; approval 폐기 후 fresh read |
| 422 | `INTEGRITY_FAILED` | evidence/plan/target/pin integrity 실패; control lock, STOP |
| 503 | `UNAVAILABLE` | storage/config 확인 불가; read-only retry-later |

`CANDIDATE`일 때만 UI가 server reference를 closure memory에 보관한다. editable/raw message-ID
field는 없다. Preview body는 정확히 `{evidence_reference}`이고
`POST /operations/telegram-recovery/{case_id}/reconciliation/preview`는 `200`,
`operation_kind=ATTEST_REMOTE_SENT`, exact part/message ID/reference와 same-actor 120초 token을
반환한다. Confirm body는 정확히 `{confirmation_token,evidence_reference}`이고 route는
`POST /operations/telegram-recovery/{case_id}/reconciliation/confirm`이다. 두 POST는 CSRF를
요구하며 reference는
byte-for-byte 같아야 한다.

preview와 confirm은 evidence, case/attempt/part, positive ID, target/payload/options/origin/pins,
prepared generation, date/deadline, actor/token/expiry, reference byte hash/generation과 current
authority를 다시 검증한다. confirm은 필요한 `PART_UNKNOWN`과
`REMOTE_SENT_ATTESTED`/state artifact만 append한다. 결과는 `200 RECONCILED`, `409 REJECTED`,
`410 STALE`, `503 UNAVAILABLE`이고 reconciliation Telegram call은 항상 0회다. `200` 뒤에는
server state를 reload해 `RECOVERED`를 확인한다. 409/410 또는 candidate mismatch는 token과
approval을 폐기하고 evidence를 다시 읽는다.

증거가 없거나 unreadable/corrupt/stale이면 arbitrary ID, Telegram 앱, raw Bot API, message
URL/sequence 추정, negative/not-sent attestation으로 대체하지 않는다. case는 no-call 상태로
유지한다. back/reload는 POST를 replay하지 않고 JavaScript-disabled UI는 read-only다.

## 9. Audit integrity와 approval-gated repair

case 상태와 Dashboard metric은 event envelope와 create-only audit 문서의 완전한
projection이다. missing/extra/duplicate/out-of-order/mismatched audit, unpaired target check,
outcome-without-call, unresolved failure remnant는 `INTEGRITY_UNAVAILABLE`이다. send/reconcile
control은 숨겨지고 Telegram 호출은 0회다.

Audit repair는 발송 복구가 아니다. Dashboard workbench는 controls-enabled
`ACTION_REQUIRED`이면서 integrity unavailable인 detail에만 JS-enhanced로 나타난다. 다음을
모두 만족한 shipped `CANDIDATE`만 eligible하다.

- binding의 `purpose=complete_exact_failed_audit_append`,
  `missing_status_kind=AUDIT_FAILURE_REMNANT`, `operation_kind=REPAIR_AUDIT_STATUS`가 exact하다.
- catalog-backed exact case와 canonical case bytes/generation/hash가 있다.
- exact failure remnant가 하나이며 canonical source audit와 source event에 1:1로 대응한다.
- source/failure raw bytes, generation과 SHA-256이 deterministic object의 expected canonical
  document와 일치한다.
- deterministic `AuditEventKind.REPAIR`를 더했을 때 verifier가 통과하며, foreign/duplicate/
  malformed/noncanonical/oversize/ambiguous evidence가 없다.
- 이미 exact REPAIR가 있으면 동일 deterministic repair이고 canonical receipt만 빠진 resume
  candidate다.

`GET /operations/telegram-recovery/{case_id}/audit-repair`는 IAP 뒤 exact point reads만 하며
`200 CANDIDATE`, `404 ABSENT`, `409 STALE_CONFLICT`, `422 INTEGRITY_UNREPAIRABLE`,
`503 UNAVAILABLE`을 반환한다. safe candidate는 case ID, candidate reference, source/failure
ID·SHA-256·generation, deterministic repair/receipt ID와 `integrity=UNAVAILABLE|VERIFIED`만
노출한다. target, payload, transport, token, chat/thread와 secret은 없다.

`POST /operations/telegram-recovery/{case_id}/audit-repair/preview` body는 정확히
`{candidate_reference}`이고 CSRF와 same actor를 요구한다. 성공 `200`은
`operation_kind=REPAIR_AUDIT_STATUS`, same reference, repair/receipt ID, 120초 token과
`telegram_call_performed=false`를 반환하며 mutation은 0이다. Confirm body는 정확히
`{candidate_reference,confirmation_token}`이고 route는
`POST /operations/telegram-recovery/{case_id}/audit-repair/confirm`이다. confirm은 fresh canonical evidence,
actor, expiry, one-time create-only claim과 exact binding을 검증한 뒤 기존 Task 11 create-only
contract로 deterministic REPAIR 하나만 append한다. transport dependency가 없고 모든 결과의
Telegram call은 0회다.

| Confirm HTTP/status | Durable meaning | Operator disposition |
| --- | --- | --- |
| `200 REPAIRED` | REPAIR 1개와 canonical receipt 1개 생성 | fresh server projection이 `VERIFIED`임을 확인 |
| `202 RECEIPT_PENDING` | REPAIR는 생성됐지만 receipt는 없음 | 성공/VERIFIED로 선언 금지; token 폐기 후 fresh candidate -> preview -> confirm |
| `200 ALREADY_REPAIRED` | exact existing REPAIR에 missing canonical receipt를 생성했거나 exact canonical receipt가 확인됨 | fresh projection과 exact receipt ID 확인; REPAIR count는 1 |
| `409 STALE|REJECTED` | foreign actor, replay, drift, tamper 또는 stale binding | stale authority 폐기, fresh GET 전 mutation 금지 |
| `503 UNAVAILABLE` | read/claim/event/receipt integrity 또는 storage 결과를 안전하게 확정 못함 | STOP; object를 덮어쓰거나 삭제하지 않음 |

Receipt는 `telegram_recovery_audit_repair_receipt.v1`의 sole canonical serialized bytes이며
redacted IDs/digests/generations, actor pseudonym digest, UTC repaired time, `REPAIRED`만 가진다.
create-only exact point read이고 recursive duplicate key, malformed/oversize/unknown field,
leading/trailing whitespace, reordered keys, pretty separators, alternate escaping 또는 equivalent
UTC encoding도 canonical byte mismatch로 거부한다. noncanonical receipt는 그대로 보존하고
`UNAVAILABLE`로 STOP한다.

Rollback classification은 append 전 failure면 REPAIR 0/receipt 0, event append 뒤 receipt
outage면 REPAIR 1/receipt 0인 `RECEIPT_PENDING`, 정상/resume 완료면 REPAIR 1/receipt 1이다.
REPAIR와 receipt는 update/delete하지 않으며 rollback으로 제거하지 않는다. 직접 GCS 쓰기,
CLI/manual repair, automatic/scheduled/background repair와 repair를 resend authority로 사용하는
행위는 금지다.

## 10. Production enablement boundary

Production wiring은 기본 disabled다. `APP_ENV=cloud`,
`TELEGRAM_PARTIAL_RECOVERY_ENABLED=true`, complete durable/auth/credential/timeout config,
IAP와 CSRF가 모두 유효할 때만 executable route를 구성한다. evidence candidate나 audit-repair
service dependency까지 완전하지 않으면 active route도 `503 recovery_unavailable`로 fail
closed한다. generated IAM/secret/deployment artifacts는 review-only이며 생성 사실이 production
승인이 아니다.

Storage authority는 exact prefix의 다섯 role로 제한한다: state create/get/update, audit create
only, audit exact get only, transport evidence create/get only, audit-repair intent/claim/receipt
create/get only. evidence/repair role에는 list/update/delete가 없다. REPAIR event 자체는 기존
audit create/read role을 사용한다.

명시적 production 승인 후에도 inspect, IAM confirmation, secret-reference confirmation,
deployment confirmation, verify 순서를 각각 지킨다. optional thread secret은 실제로
사용할 때만 포함한다. secret value 조회/출력은 금지다. rollback은 생성 receipt에
기록된 exact deployment resource만 별도 확인으로 제거하며 changed/foreign/ambiguous state는
mutation 전에 STOP한다. recovery evidence, REPAIR event와 repair receipt는 rollback 대상이
아니다. 상세 절차는 [PHASE18_DASHBOARD_OPERATIONS.md](PHASE18_DASHBOARD_OPERATIONS.md)를
따른다.
