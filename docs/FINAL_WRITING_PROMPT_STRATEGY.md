# FINAL_WRITING_PROMPT_STRATEGY.md

이 문서는 최종 발송문 작성 프롬프트 전략을 정의한다.

핵심 원칙:

```text
analysis_output.json과 structured_briefing.json은 내부 JSON이다.
구독자에게 발송할 문장은 final_briefing.json에서 별도 작성한다.
```

---

## 1. 최종 작성 입력

최종 작성 모델은 다음 입력만 사용한다.

```text
master_context.json
evidence_pack.json
event_clusters.json
analysis_output.json
structured_briefing.json
analyst_memo.json
quality constraints
```

새 사실과 새 숫자는 만들 수 없다.

---

## 2. 브리핑별 프롬프트 분리

최종 작성 프롬프트는 9종을 분리한다.

```text
morning_briefing
morning_intraday_briefing
afternoon_briefing
afternoon_intraday_briefing
closing_briefing
weekend_news_briefing
weekly_strategy_report
monthly_strategy_report
after_hours_briefing
```

공통 금지 범위는 같지만, 첫 문단의 질문과 문장 밀도는 다르게 둔다.

---

## 3. 브리핑별 초점

| briefing_type | 최종 작성 초점 |
|---|---|
| morning_briefing | 전일 장마감 후 변화와 한국장 출발 방향 |
| morning_intraday_briefing | 장 초반 실제 수급·거래대금·프로그램 매매 |
| afternoon_briefing | 오전 시나리오 검증과 장마감 전 확인 조건 |
| afternoon_intraday_briefing | 장마감 전 수급 지속성과 변곡 가능성 |
| closing_briefing | 오늘 시장 구조와 다음 거래일 체크포인트 |
| weekend_news_briefing | 주말 사건을 월요일 장전 관점으로 압축 |
| weekly_strategy_report | 주간 구조와 다음 주 지속 가능 흐름 |
| monthly_strategy_report | 월간 구조와 다음 달 우선순위 재정렬 |
| after_hours_briefing | 정규장 이후 변화가 내일 전략을 바꿀 정도인지 판단 |

---

## 4. 최종 발송 invariant

```text
final_briefing.parts <= structured_briefing.telegram.max_parts
final_briefing.parts는 Telegram Preview의 직접 입력이다.
최종 문장에 “확인 필요”, “데이터 없음”, “자료 없음” 라벨을 직접 노출하지 않는다.
최종 작성 단계에서 새 숫자, 새 사실, 출처 없는 주장을 추가하지 않는다.
live final writer 응답이 closing 수급 source lock에 걸리면 provider route를 먼저
소진한다. 모든 route가 끝난 뒤에도 안전한 live 문장이 없을 때는 기존 structured
baseline이 final source guard와 liquidity source lock을 모두 독립 통과한 경우에만
정규 장마감 결방 방지용으로 사용한다. 검증되지 않은 sample 대체는 금지한다.
```

---

## 5. 검수 기준

Quality Gate는 다음을 추가로 확인한다.

```text
missing_master_context
missing_event_clusters
cluster_score_without_rationale
missing_analyst_memo
final_text_too_json_like
wrong_final_prompt_for_briefing
```
