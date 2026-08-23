# Phase 15AV: KIS Trust Boundary Dry-run Deployment

## 목적

Phase 15AU Fix Pack 이미지를 모든 Cloud Run Job에 배포하되 Telegram live를 열지 않고, 장마감 source-enriched sample pipeline 진입 전의 배포·기동 경계를 검증한다.

## 로컬 게이트

```text
python -m unittest: 361/361 OK
python -m market_briefing validate-samples: OK
python -m market_briefing eval-report: 70/70
python -m market_briefing collector-secrets --env-file .env: 21/21 ready
closing sample: evidence_match true / quality 94 / professional 100
```

## Cloud Build

```text
build_id: 5fd173c5-d235-49bc-be5a-4c3812a4e1b3
image: asia-northeast3-docker.pkg.dev/marketsignalnote-v2/market-briefing/market-briefing-system-v2:phase15av-kis-trust-boundary-20260711-r1
digest: sha256:f74b8d643e0ac46fef55d8c29120fc5d00ecee0eb95d69cb7658de0ed09f1002
status: SUCCESS
upload_file_count: 244
secret/output/cache path included: false
```

## Cloud Run 배포

9개 Cloud Run Job 모두 새 이미지로 갱신했다.

최종 검증:

```text
jobs: 9/9 PASS
TELEGRAM_MODE: dry_run
LLM_RUN_CALL_BUDGET: 2
--confirm-live-send: absent
KIS_APP_KEY/KIS_APP_SECRET secret binding: present
Scheduler: 9/9 ENABLED
```

첫 update 명령에서 PowerShell의 쉼표 인자 해석 때문에 `TELEGRAM_MODE` 값이 잘못 합쳐졌다. post-deploy guard가 실행 전에 이를 감지했으며, 다음과 같이 하나의 quoted flag로 9개 Job을 즉시 교정했다.

```powershell
--update-env-vars="TELEGRAM_MODE=dry_run,LLM_RUN_CALL_BUDGET=2"
```

잘못된 상태에서 Cloud Run Job 또는 Telegram API는 실행되지 않았다.

## 비영업일 기동 Smoke

2026-07-11은 KRX 비영업일이므로 KIS `comp-program-trade-today`를 강제로 호출하지 않았다. 장마감 Job의 기존 `--due-only` 경로만 실행했다.

```text
execution: market-briefing-closing-briefing-wlkwc
execution_status: Completed
scheduled_job_status: skipped_not_due
schedule_due: false
calendar_gate: skipped_not_due
persist_outputs: completed
error_count: 0
Telegram mode: dry_run
collector/LLM/Telegram execution: none
```

GCS manifest:

```text
gs://marketsignalnote-v2-briefing-artifacts/scheduled_outputs/2026-07-11/closing_briefing/market-briefing-closing-briefing-wlkwc/scheduled_job_run_manifest.json
```

## 현재 결정

```text
Phase 15AV image deployment: PASS
Phase 15AV non-business-day startup smoke: PASS
closing source-enriched sample pipeline: pending
closing live-LLM dry-run: pending
closing Telegram live canary: NO-GO
broad scheduled Telegram live: NO-GO
```

## 2026-07-14 Pre-window Smoke Finding

첫 Fix Pack 이미지의 08:41 KST 수동 smoke가 날짜 캘린더만 검사해 미래 발송 시각을 `schedule_due=true`로 처리했다. Telegram은 `dry_run`이어서 API 호출은 없었지만, execution `market-briefing-closing-briefing-fncqv`의 산출물은 pre-window invalid evidence로 분류한다.

```text
due_only requires calendar_due=true AND time_due=true
send time 이전 실행은 skipped_not_due
pre-window 실행은 collection/LLM/Telegram에 진입하지 않음
manifest는 calendar_due, time_due, send_at_kst, evaluated_at_kst를 분리 기록
```

Cloud Build source에는 `.gcloudignore`를 적용해 `.env`, 키 메모, service-account 파일, `outputs/`를 제외한다.

## 2026-07-14 Time-gate Deployment

```text
image: phase15av-time-gate-20260714-r2
Cloud Build: SUCCESS
Cloud Run Jobs updated: 9/9
TELEGRAM_MODE: dry_run 9/9
LLM_RUN_CALL_BUDGET: 2 9/9
confirm-live-send: absent 9/9
```

Pre-window Cloud smoke:

```text
execution: market-briefing-closing-briefing-xsgrz
evaluated_at_kst: 2026-07-14 08:49:33+0900
calendar_due: true
time_due: false
schedule_due: false
status: skipped_not_due
steps: send_time_gate, persist_outputs
durable files: 2
collection/LLM/Telegram steps: not executed
```

다음 유효 증거는 2026-07-14 16:20 KST Scheduler가 생성한 새 execution namespace다.

## 2026-07-14/15 Mixed-market Follow-up

```text
2026-07-14 execution: market-briefing-closing-briefing-hjqqp
result: repair_required
quality/professional: 75/95
block: unsupported_liquidity_direction
Telegram API call: false

2026-07-15 execution: market-briefing-closing-briefing-mr6hg
result: completed
quality/professional: 95/95
block/warn/issues: 0/0/0
Telegram API call: false
```

7월 14일에는 KOSPI 외국인·기관·프로그램이 순매수였지만 KOSDAQ 외국인·프로그램은 순매도였다. 시장 범위가 생략된 장마감 첫 문장과 프로그램 체크포인트가 양시장 혼합 근거와 충돌했다.

보강:

```text
- KOSPI 근거로 만든 장마감 시장 성격에 KOSPI 범위를 명시
- 프로그램 방향 체크포인트에도 KOSPI 범위를 명시
- 양시장 방향이 엇갈리는 source-lock 회귀 테스트 추가
- 2026-07-14 실제 briefing_input 로컬 재생: quality/professional 95/95, send
```

Deployment:

```text
image: phase15aw-mixed-market-scope-20260715-r1
Cloud Build: SUCCESS
Cloud Run Jobs updated: 9/9
TELEGRAM_MODE=dry_run: 9/9
LLM_RUN_CALL_BUDGET=2: 9/9
confirm-live-send: absent 9/9
next verification: 2026-07-16 16:20 KST scheduled closing run
```

## 2026-07-14 Fix Pack Local Replay

2026-07-13 Cloud Run execution의 실제 `briefing_input.json`을 별도 로컬 출력 폴더에서 다시 실행했다.

```text
input: scheduled_outputs/2026-07-13/closing_briefing/market-briefing-closing-briefing-bf8c5/briefing_input.json
llm_mode: sample
evidence_match: true
quality_score: 95
professional_quality_score: 95
quality block/warn: 0 / 0
professional issue_codes: []
delivery_decision: send
Telegram parts: 1 / 4
Telegram API call: false
```

로컬 Fix Pack은 검증되었다. Cloud Run에는 아직 배포하지 않았으며 Telegram live는 계속 `NO-GO`다.

## 다음 실행 게이트

다음 KRX 영업일인 2026-07-13의 장마감 데이터 컷오프 `16:10 KST` 이후에만 다음을 실행한다.

```text
collector_mode=live
llm_mode=sample
telegram_mode=dry_run
LLM_RUN_CALL_BUDGET=2
briefing_type=closing_briefing
date_kst=2026-07-13
```

2026-07-11에 closing Job만 위 실행 모드로 미리 설정했다. 기존 Cloud Scheduler가 `2026-07-13 16:20 KST`에 자동 실행한다.

```text
closing Job collector mode: live
closing Job LLM mode: sample
closing Job Telegram mode: dry_run
closing Job call budget: 2
closing Job due-only: true
closing Scheduler: ENABLED, 20 16 * * 1-5, Asia/Seoul
non-closing Jobs: Telegram dry_run 유지
unsafe live Telegram Job count: 0
```

통과 조건:

```text
KIS source status=collected
KIS record_count=12
mapped_record_count=12
verified KIS data refs=12
quality schema PASS
Telegram API call=false
GCS durable output PASS
```

이 검증 전에는 provider-stable live-LLM dry-run 또는 Telegram live로 진행하지 않는다.

## 2026-07-13 Scheduled 실행 결과

```text
execution: market-briefing-closing-briefing-bf8c5
Scheduler: 2026-07-13 16:20 KST 정상 호출
KIS source status: collected
KIS raw records: 12
mapped records: 12
verified KIS data refs: 12
professional quality score: 100
quality score: 75
scheduled status: repair_required
Telegram API call: false
GCS durable output: completed, 36 files
```

수집·매핑·GCS·Telegram 안전 경계는 통과했다. 다만 source-enriched 입력에
`expected_analysis_output`이 없을 때 sample mode가 장마감 fixture의 순매수 문장을 그대로
사용해, 실제 KIS 순매도 근거와 충돌했다. Quality Gate는 이를
`unsupported_liquidity_direction` BLOCK으로 정상 차단했다.

## Phase 15AV Fix Pack

로컬 구현 범위:

```text
- source-enriched closing sample을 verified KOSPI 외국인·기관·프로그램 방향에 맞게 적응
- ETF/테마 근거가 없으면 fixture 섹터 방향을 복사하지 않음
- expected_evidence_pack이 비어 있으면 golden comparison 미적용으로 처리
- KIS retrieved_at은 실제 조회시각 보존
- KIS data_as_of_kst/published_at은 정규장 최종시각 15:30으로 기록
- provider business date와 대상 거래일 불일치 차단
- Telegram created_at_kst를 명시적 Asia/Seoul 시각으로 생성
```

현재 결정:

```text
KIS trust boundary: PASS
Phase 15AV Fix Pack local tests: PASS
Fix Pack Cloud Run deployment: pending
source-enriched closing sample Cloud Run rerun: pending
closing live-LLM dry-run: NO-GO until rerun PASS
closing Telegram live canary: NO-GO
broad scheduled Telegram live: NO-GO
```
