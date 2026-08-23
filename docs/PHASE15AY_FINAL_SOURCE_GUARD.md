# Phase 15AY: Final Source Guard

## 목적

`final_briefing.parts`가 내부 JSON보다 더 넓은 인과관계나 확인 전 헤드라인 숫자를 새로 만들지 못하도록 최종 작성 단계와 Quality Gate를 함께 보강한다.

## 신규 BLOCK

```text
unsupported_event_causality
- judgment_refs에 같은 판단 근거가 없는데 공시·IR·뉴스가 시장 구조를 움직였다고 단정

unconfirmed_headline_numeric_replay
- needs_confirmation 헤드라인의 숫자와 고유 문맥을 최종 구독자 문장에 재노출
```

## 처리 흐름

```text
live final writer 응답
→ final source guard
→ 위반 시 현재 응답 거절
→ 다음 provider route 호출
→ 모든 route 위반 시 live FAIL
→ 통과한 문장도 Quality Gate와 Phase 11 safety report에서 재검수
```

deterministic/sample 문장으로 조용히 대체하지 않는다.

## False-positive 경계

```text
- `2차전지`와 같은 산업명의 숫자는 headline numeric replay로 보지 않음
- 헤드라인 숫자를 빼고 후속 공시·거래대금 확인 변수로 풀어 쓴 문장은 허용
- judgment_refs와 핵심 식별 토큰이 충분히 겹치는 공시·시간외 트리거 해석은 허용
- 단순 공시·뉴스 확인 문구는 인과 단정으로 보지 않음
```

## Live 결과

입력:

```text
outputs/phase15ax_live_llm_dry_run/2026-07-16/input/closing_briefing/briefing_input.json
```

선택 결과:

```text
outputs/phase15ay_final_source_guard/2026-07-16/results_r1
overall_status: PASS
quality_score: 98
deterministic professional_quality: 98
live analyst review: 92
quality BLOCK/WARN: 0/0
professional issue_codes: []
final safety issue_codes: []
LLM calls: 4/4 success
provider limit/error: 0
final parts: 2/4
event causality guard: PASS
unconfirmed headline numeric guard: PASS
```

## Telegram Dry-run

```text
send_mode: dry_run
dispatch_decision: ready_to_send
dispatch_status: ready
api_call_performed: false
live_send_confirmed: false
```

## 검증

```text
python -m unittest: 376/376 OK
python -m market_briefing validate-samples: OK
python -m market_briefing eval-report: 70/70
python -m market_briefing collector-secrets --env-file .env: 21/21 ready
```

## 다음 게이트

```text
Phase 15AZ: dry_run/budget2 Fix Pack deployment plan
1. 현재 Cloud Run 9개 Job 설정 read-only 확인
2. 새 이미지 build/push 계획 생성
3. 9개 Job의 dry_run/budget2 기본값 유지
4. closing 단일 provider smoke만 일시 budget 상향 후 즉시 복구
5. Telegram API 비호출과 GCS durable artifact 확인
```

Telegram live와 broad scheduled live는 별도 승인 전까지 NO-GO다.
