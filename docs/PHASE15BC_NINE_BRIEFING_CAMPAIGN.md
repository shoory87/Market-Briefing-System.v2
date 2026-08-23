# Phase 15BC Nine-Briefing Integrated Dry-run

## 목적

Phase 15BC는 운영 브리핑 9종의 live provider 생성 결과와 Telegram `dry_run` 결과를 하나의 campaign report로 판정한다. 개별 smoke를 반복하는 대신 세 batch를 독립 실행하고 마지막에 9종 전체를 집계한다.

실제 Telegram API는 호출하지 않는다.

## 운영 9종과 Batch

```text
batch-1
- morning_briefing
- morning_intraday_briefing
- after_hours_briefing

batch-2
- afternoon_briefing
- closing_briefing
- weekly_strategy_report

batch-3
- afternoon_intraday_briefing
- weekend_news_briefing
- monthly_strategy_report
```

`urgent_news_briefing`은 현재 운영 완료 범위에 포함하지 않는다.

## 현재 상태

```text
[x] Phase 11 명시 선택 범위를 운영 9종으로 확장
[x] Phase 11 기본 5종 동작 유지
[x] batch 간 run-scoped provider cooldown 공유
[x] provider 결과가 성공한 유형만 Telegram dry_run으로 전달
[x] 세 batch 독립 산출물과 aggregate-only 경로
[x] 9종 누락·중복 coverage hard gate
[x] metadata-only live input과 collected source 0건 preflight 차단
[x] Quality 85 / Professional 88 / Analyst 88 판정
[x] final safety / required artifact / Telegram schema hard gate
[x] child status allowlist와 full artifact-map trust boundary
[x] provider/Telegram summary status와 result 행의 불일치·손상 구조 hard gate
[x] Telegram dry_run / policy match / secret non-exposure hard gate
[x] orphan·duplicate Telegram result와 summary API-count mismatch hard gate
[x] Telegram API 호출 감지 시 FAIL
[x] 한 batch 실패 후 다음 batch 계속 실행
[x] 검증된 live source input 9/9 생성 및 preflight PASS
[x] Phase 15BB strict verification 및 cleanup
[x] 실제 3개 provider batch 실행
[x] aggregate report 9/9 PASS
[ ] GCS durable artifact 9/9 운영 증거 확인
```

## 완료 결과 - 2026-07-24

```text
input: outputs/phase15bc_live_inputs/2026-07-20
closeout: outputs/phase15bb_cloud_task_retry/2026-07-24/phase15bb_closeout_report.json
report: outputs/phase15bc_nine_briefing_campaign/2026-07-20/phase15bc_nine_briefing_campaign_report.json
batch PASS: 3/3
briefing PASS: 9/9
required artifacts complete: 9/9
final safety failures: 0
Telegram manifest schema failures: 0
Telegram API calls: 0
```

Provider 무료 한도에 맞춰 batch 간 125초 간격과 `--retry-failed-only`를
사용했다. 이 재시도는 저장된 PASS 결과를 보존하고 `FAIL` 또는
`NEEDS_REVIEW` 결과만 다시 실행한다. Gemini 일일 quota 소진은 현재 run 동안
cooldown으로 유지하고 GitHub Models fallback을 사용했다. Weekend repair
프롬프트는 핵심 사실·판단·리뷰 정보만 남겨 8K 모델 요청 한도를 넘지 않도록
축소했다.

Phase 15BC는 local live-provider + Telegram `dry_run` 완료 증거다. GCS durable
artifact와 실제 Telegram production 전환은 Phase 15BD의 별도 승인 범위다.

## 실행 순서

Phase 15BB cleanup 완료 후 quota 상태에 맞춰 개별 batch를 실행한다.

```powershell
$closeout = "outputs\phase15bb_cloud_task_retry\2026-07-22\phase15bb_closeout_report.json"
python -m market_briefing phase15bc-nine-briefing-campaign --batch batch-1 --llm-max-retries 0 --phase15bb-closeout-report $closeout
python -m market_briefing phase15bc-nine-briefing-campaign --batch batch-2 --llm-max-retries 0 --phase15bb-closeout-report $closeout
python -m market_briefing phase15bc-nine-briefing-campaign --batch batch-3 --llm-max-retries 0 --phase15bb-closeout-report $closeout
python -m market_briefing phase15bc-nine-briefing-campaign --batch aggregate --llm-max-retries 0 --phase15bb-closeout-report $closeout
```

Provider 여유가 충분하면 한 번에 실행할 수 있다.

```powershell
$closeout = "outputs\phase15bb_cloud_task_retry\2026-07-22\phase15bb_closeout_report.json"
python -m market_briefing phase15bc-nine-briefing-campaign --batch all --llm-max-retries 0 --phase15bb-closeout-report $closeout
```

Phase 15BC CLI는 브리핑별 live provider 호출 budget을 기본 `6`으로 제한한다. `--llm-run-call-budget`은 `1` 이상만 허용하며 `0`(무제한)은 거부한다.

기본 입력은 다음 검증된 source-enriched 9종 live input이다.

```text
outputs/phase15bc_live_inputs/2026-07-20
```

다른 입력은 `--input-dir`로 지정한다.

## Input Preflight Evidence - 2026-07-20

```text
Python JSON parse: 9/9 PASS
collector_mode=live: 9/9
network_execution=executed: 9/9
structural/live issue codes: 0/0
Telegram API calls: 0
provider LLM calls: 0
```

## Authoritative Commands - 2026-07-22 Closeout

The Cloud Run steady-state budget of `2` is a low-cost diagnostic default and
cannot complete every live writing/review stage. Phase 15BC is an isolated
local campaign with Telegram fixed to `dry_run`, retries fixed to `0`, and a
hard per-briefing provider-call cap of `6`.

```powershell
$inputDir = "outputs\phase15bc_live_inputs\2026-07-20"
$outputDir = "outputs\phase15bc_nine_briefing_campaign"
$closeout = "outputs\phase15bb_cloud_task_retry\2026-07-22\phase15bb_closeout_report.json"

python -m market_briefing phase15bc-nine-briefing-campaign --input-dir $inputDir --output-dir $outputDir --env-file .env --batch batch-1 --llm-max-retries 0 --llm-run-call-budget 6 --phase15bb-closeout-report $closeout
python -m market_briefing phase15bc-nine-briefing-campaign --input-dir $inputDir --output-dir $outputDir --env-file .env --batch batch-2 --llm-max-retries 0 --llm-run-call-budget 6 --phase15bb-closeout-report $closeout
python -m market_briefing phase15bc-nine-briefing-campaign --input-dir $inputDir --output-dir $outputDir --env-file .env --batch batch-3 --llm-max-retries 0 --llm-run-call-budget 6 --phase15bb-closeout-report $closeout
python -m market_briefing phase15bc-nine-briefing-campaign --input-dir $inputDir --output-dir $outputDir --env-file .env --batch aggregate --llm-max-retries 0 --llm-run-call-budget 6 --phase15bb-closeout-report $closeout
```

Run and inspect one batch at a time. A batch failure does not authorize the
next batch automatically, and no command above can call the Telegram API.

`licensed_news_feeds` 6건은 계약 피드가 연결되기 전까지 `licensed_required`로 유지되는
의도된 비차단 source gap이다. PowerShell 5 `ConvertFrom-Json`은 외부 응답에 대소문자만
다른 키가 있으면 충돌할 수 있으므로, canonical 판정은 프로젝트 Python JSON loader와
Phase 15BC input preflight 결과를 사용한다.

## 판정

`PASS`:

- 세 batch와 9종 결과가 모두 존재한다.
- 입력마다 non-empty raw/source-health, collection manifest, 양의 source count,
  일관된 status count, collected source 1건 이상이 있다.
- 브리핑 유형의 누락과 중복이 없다.
- `quality_score >= 85`이다.
- Quality Gate professional score와 analyst review score가 각각 `>= 88`이다.
- 필수 artifact와 Telegram manifest schema가 모두 유효하다.
- provider/Telegram child status가 `PASS|NEEDS_REVIEW|FAIL` 계약 안에 있다.
- child summary의 `overall_status`가 누락·손상되거나 결과 행보다 심각한 상태를
  숨기면 FAIL/NEEDS_REVIEW가 campaign 판정에 보존된다.
- Phase 11 필수 artifact 전체가 존재하며 일부 파일만 있는 map을 통과시키지 않는다.
- Telegram child result가 `send_mode=dry_run`, `policy_match=true`,
  `secret_value_exposed=false`, `api_call_performed=false`다.
- provider에 없는 Telegram result, 중복 Telegram result, 또는 summary의 API 호출 수
  불일치는 숨기지 않고 campaign FAIL로 남긴다.
- 최종 문장 safety issue가 없다.
- Telegram API 호출 횟수가 0이다.

`NEEDS_REVIEW`:

- 실행은 완료됐지만 품질 점수, source gap, provider issue가 남아 있다.

`FAIL`:

- provider 또는 Telegram dry-run 실패가 있다.
- 9종 coverage가 불완전하다.
- 필수 artifact, final safety, Telegram schema hard gate가 실패한다.
- Telegram API 호출이 감지된다.

한 batch만 완료된 상태는 `IN_PROGRESS`이며 운영 PASS로 취급하지 않는다.

## 산출물

```text
outputs/phase15bc_nine_briefing_campaign/<date>/
  batches/<batch-id>/provider_report.json
  batches/<batch-id>/telegram_report.json
  phase15bc_nine_briefing_campaign_report.json
  phase15bc_nine_briefing_campaign_report.md
```

실제 production Telegram 전환은 Phase 15BC 범위가 아니며 별도 사용자 승인이 필요하다.

## Phase 15BB Closeout Hard Gate - 2026-07-22

실제 provider batch는 Phase 15BB closeout report가 없거나 `PASS`가 아니면 시작하지
않는다. 이 차단은 provider/Telegram 호출보다 먼저 실행된다. `aggregate`는 저장된
batch를 읽기만 하므로 새 provider 호출이 없고 closeout 인자를 요구하지 않는다.

권장 실행 예시:

```powershell
$closeout = "outputs\phase15bb_cloud_task_retry\2026-07-22\phase15bb_closeout_report.json"
python -m market_briefing phase15bc-nine-briefing-campaign --batch batch-1 --llm-max-retries 0 --phase15bb-closeout-report $closeout
python -m market_briefing phase15bc-nine-briefing-campaign --batch batch-2 --llm-max-retries 0 --phase15bb-closeout-report $closeout
python -m market_briefing phase15bc-nine-briefing-campaign --batch batch-3 --llm-max-retries 0 --phase15bb-closeout-report $closeout
python -m market_briefing phase15bc-nine-briefing-campaign --batch aggregate --llm-max-retries 0 --phase15bb-closeout-report $closeout
```

closeout report 날짜는 선택한 Phase 15BC input 날짜보다 오래될 수 없다. 현재 검증
input은 `2026-07-20`, closeout 기준일은 `2026-07-22`이다.
