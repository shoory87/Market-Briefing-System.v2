# Phase 15AX: Closing Live LLM Dry-run

## 목적

2026-07-16 scheduled closing 수집 산출물을 실제 LLM 경로에 연결해 장마감 브리핑의 생성, 검수, 최종 문장, Telegram dry-run까지 검증한다.

이번 단계는 Telegram 실제 발송이나 Cloud Run 설정 변경을 포함하지 않는다.

## 입력과 안전 경계

```text
input: outputs/phase15ax_live_llm_dry_run/2026-07-16/input/closing_briefing/briefing_input.json
as_of_kst: 2026-07-16 16:10
briefing_type: closing_briefing
LLM retry: 0
Telegram mode: dry_run
Telegram API call: forbidden
```

## 보강 내용

```text
[x] analyst_memo live prompt를 provider token limit 안으로 압축
[x] closing verified liquidity facts를 정규 repair에서 보존
[x] 근거가 없을 때만 기존 방향 중립화 경로 사용
[x] 외국인·기관·개인·프로그램 수급 원문 숫자와 시장 범위 보존
[x] closing final writer의 숫자 단위 변환·ETF 방향 생성·리스크 극성 반전 금지
[x] live closing 분석 직후 source grounding 적용
[x] 불필요한 memo/final 재생성과 regular repair 왕복 제거
```

## 실행 이력

```text
r1: analyst_memo prompt가 GitHub Models token limit 초과
r2: prompt limit 해소, 외부 provider timeout 발생
r3: pipeline 성공, 최종 전문성 78점으로 NEEDS_REVIEW
r4: source-grounded repair 적용, deterministic professional 98점, final writer가 근거 없는 ETF 유입을 추가해 NEEDS_REVIEW
r5: GitHub Models 429와 Gemini 503으로 외부 provider FAIL
r6: PASS
```

## 최종 결과

```text
overall_status: PASS
quality_score: 98
deterministic professional_quality: 98
live analyst review: 92
quality BLOCK/WARN: 0/0
professional issue_codes: []
final safety issue_codes: []
delivery_decision: send
final parts: 4/4
LLM calls: 4/4 success
provider limit/error: 0
source gap: 0
facts_locked: true
unsupported numbers: false
unsupported liquidity direction: false
forbidden label/expression hits: 0
```

최종 근거:

```text
outputs/phase15ax_live_llm_dry_run/2026-07-16/results_r6/unknown-date/phase11_live_llm_dry_run_report.json
outputs/phase15ax_live_llm_dry_run/2026-07-16/results_r6/2026-07-16/closing_briefing
```

## Telegram Dry-run

```text
send_mode: dry_run
dispatch_decision: ready_to_send
dispatch_status: ready
api_call_performed: false
live_send_confirmed: false
```

## 남은 리스크

최종 작성 모델이 공식 이벤트와 시장 구조 사이의 인과를 근거보다 넓게 서술하거나, 확인 전 헤드라인의 숫자를 전문 문장에 다시 노출할 가능성이 남아 있다. 이번 r6는 Quality Gate와 live analyst review를 통과했지만, 운영 배포 전 이 두 항목을 별도 final-text guard로 보강한다.

## 다음 승인 후보

```text
Phase 15AY: final causality and unconfirmed-headline guard
1. judgment_refs 없는 공시·IR·뉴스 인과 단정 차단
2. needs_confirmation 헤드라인의 숫자 재노출 차단
3. closing sample/mock/live-safe regression 추가
4. 전체 회귀 통과 후 dry_run/budget2 Fix Pack 배포 계획 생성
5. Cloud Run closing provider smoke는 Telegram dry_run으로만 수행
```

Broad scheduled Telegram live는 계속 별도 승인 대상으로 유지한다.

## Phase 15AY 후속 결과

위 남은 리스크는 `docs/PHASE15AY_FINAL_SOURCE_GUARD.md`에서 보강됐으며, 동일 입력 live 재검증은 `98/98/92`, 최종 2분할, source guard 이슈 0으로 PASS했다.
