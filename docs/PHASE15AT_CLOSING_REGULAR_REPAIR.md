# Phase 15AT: Closing Consistency and Regular Repair

## 목적

2026-07-10 제한 live rollout에서 `closing_briefing`은 생성과 Quality Gate를 통과했지만 live analyst review가 시장 성격과 프로그램 매매 방향의 모순을 발견해 발송이 차단됐다.

Phase 15AT의 목적은 다음 두 가지다.

```text
1. 장마감 시장 성격이 실제 수급 방향과 반대로 정규화되지 않게 한다.
2. 정규 live 브리핑의 analyst review가 미달이면 사실을 고정한 자동 복구를 1회 수행한다.
```

## 확인된 원인

기존 장마감 정규화는 프로그램 매매, 수급, 반도체가 함께 언급되면 실제 방향과 무관하게 `프로그램 매도 중심` 시장 성격을 만들 수 있었다.

2026-07-10 산출물에는 다음 모순이 있었다.

```text
market_character: 프로그램 매도 중심
core_judgment: 외국인·기관 매수 지속
program_trade_view: 프로그램 매수 우위
```

Provider 호출은 모두 성공했으며 원인은 quota나 network가 아니었다.

## 구현 계약

장마감 정규화:

```text
- core_judgment, liquidity_quality, program_trade_view에서 관측 방향을 계산한다.
- 매수 우위면 매수 중심 시장 성격을 사용한다.
- 매도 우위면 매도 중심 시장 성격을 사용한다.
- 방향이 혼재하면 중립적인 프로그램 매매·수급 확인 문장을 사용한다.
- risk_case의 조건부 반대 방향은 관측 방향으로 사용하지 않는다.
- KRX/공식 기록을 설명하는 메타 문구는 analyst_take와 narrative_blocks에서 제거한다.
```

정규 브리핑 자동 복구:

```text
- llm_mode=live이고 schedule_type=regular인 경우만 적용한다.
- after_hours_briefing에는 적용하지 않는다.
- Quality Gate 또는 analyst review가 미달일 때만 실행한다.
- review route를 사용해 analysis_output 전체를 1회 재작성한다.
- 사실, 숫자, 출처, 사건, 섹터, 인과관계는 추가하지 않는다.
- repaired analysis부터 structured briefing, memo, final briefing, quality review, analyst review를 다시 생성한다.
- 재검수 후에도 미달이면 추가 반복 없이 Telegram sender가 차단한다.
- Quality Gate BLOCK은 live reviewer 호출 없이 deterministic review로 repair에 전달한다.
- repair provider는 review -> fallback -> primary 순서로 전환하고 동일 route는 중복 호출하지 않는다.
- provider가 필수 필드를 생략하면 원본의 누락 필드를 보존한 뒤 계약을 다시 검증한다.
```

Source-lock 보강:

```text
- availability_snapshot_only는 수급 방향 근거로 사용하지 않는다.
- verified fact가 없는 외국인·기관·프로그램 방향 단정은 BLOCK이다.
- verified numeric flow의 부호와 반대인 비조건부 방향 문장도 BLOCK이다.
- 음수 net-buy 값은 Evidence Pack에서 순매도로 서술한다.
- source-lock BLOCK repair는 방향 단정 대신 다음 거래일 검증 조건으로 중립화한다.
- analyst_review.passed가 true가 아니면 Telegram sender가 차단한다.
```

## 호출 예산

정상 live 생성은 일반적으로 4 calls다.

```text
analysis -> analyst_memo -> final_briefing -> analyst_review
```

자동 복구가 실행되면 성공 경로 기준 최대 8 calls다. Quality Gate BLOCK은 초기 live reviewer를 생략한다.

```text
initial analysis/memo/final 3
-> deterministic BLOCK review 0
-> regular_briefing_repair 1
-> repaired memo 1
-> repaired final 1
-> repaired review 1
```

repair provider 실패 후 백업 성공 1회를 포함하면 8 calls다. BLOCK이 아닌 live reviewer 미달 경로에서 provider 실패까지 겹치면 9 calls가 필요하므로, 제한 smoke에서만 budget 10 사용 여부를 별도 승인한다. 기본 Job budget은 2를 유지한다.

## 추가 산출물

복구가 실행된 경우에만 다음 파일을 생성한다.

```text
analyst_review.initial.json
regular_repair_manifest.json
```

`regular_repair_manifest.json`은 prompt, payload, response body, credential을 저장하지 않는다. 전후 점수, issue code, 상태, attempt count만 보존한다.

## 검증 결과

```text
python -m unittest: 339/339 OK
python -m market_briefing validate-samples: OK
python -m market_briefing eval-report: 70/70
python -m market_briefing collector-secrets --env-file .env: 20/20 ready
```

Cloud Run 배포:

```text
build_id: 99240456-20cc-488b-8982-3849e264ef1b
image: phase15at-closing-source-lock-20260710-r8
digest: sha256:8dd21102d27a0a637601f4369bff324d167f0590775aa83df7c7565dd6e1075c
jobs_updated: 9/9
final_precheck: PASS
Cloud Run defaults: TELEGRAM_MODE=dry_run, LLM_RUN_CALL_BUDGET=2
```

2026-07-10 closing 단일 provider smoke에서 확인한 사항:

```text
- availability snapshot을 방향 근거로 사용한 최초 출력은 BLOCK 처리됨
- deterministic initial review와 1회 repair가 실행됨
- repair provider 503 시 GPT fallback이 실제 작동함
- source-lock neutralization이 analysis_output에 반영됨
- repair 후에도 BLOCK이면 Telegram dispatch_status=blocked 유지
- analyst_review.passed=false가 sender error_summary에 반영됨
- 모든 실행에서 Telegram API call=false
```

최신 r8 execution `market-briefing-closing-briefing-xc7fv`는 최종 reviewer 단계에서 Gemini 503과 GitHub Models 429가 동시에 발생해 `failed`로 종료됐다. deterministic live-review fallback은 금지되어 있으므로 이는 코드 PASS가 아니라 외부 provider 제한으로 분류한다.

## 운영 경계

```text
- broad scheduled Telegram live는 계속 닫혀 있다.
- 현재 Cloud Run 기본값은 dry_run, LLM_RUN_CALL_BUDGET=2다.
- Phase 15AT r8 이미지는 9개 Job 전체에 배포됐다.
- closing live Telegram canary는 승인하지 않는다.
- 다음 단계는 Phase 15AU source completeness와 provider-stable closing 재검증이다.
- KRX investor/program/ETF의 availability snapshot을 실제 방향 데이터로 오인하지 않는다.
```
