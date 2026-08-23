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
| Telegram `partial_sent`/`failed` | 불완전 전달 | idempotency claim과 attempt 확인 | 자동 재발송 금지, 승인된 복구만 수행 |
| duplicate idempotency | 중복 위험 차단 | 기존 send manifest 확인 | 이미 발송됐다면 종료, 새 key 임의 생성 금지 |
| durable upload failure | 감사 증거 불완전 | GCS IAM/store 상태 확인 | Telegram live 중지, durable 복구 후 재검증 |
| manifest missing/mismatch | 성공 증거 불충분 | execution namespace 재조회 | 오래된 namespace를 증거로 사용하지 않음 |
| `skipped_not_due` | 정상 미실행 가능 | calendar/time gate 확인 | due가 맞으면 calendar 또는 send-time 결함 조사 |

정규 브리핑 실패는 `repair_then_send` 정책을 유지하지만, 증거와 품질 gate를 우회해 보내는
것을 의미하지 않는다. 시간외 실패는 `do_not_send`다.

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
