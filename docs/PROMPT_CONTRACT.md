# PROMPT_CONTRACT.md

이 문서는 LLM 프롬프트의 입력, 출력, 금지 범위를 정의한다.

---

## 1. 프롬프트 계층

```text
System Prompt
→ Task Prompt
→ Master Context
→ Evidence Pack
→ Event Clusters
→ Analyst Memo
→ Final Writing Prompt
→ Output Contract
→ Quality Gate Instruction
```

---

## 2. System Prompt 기준

System Prompt는 변하지 않는 원칙을 담는다.

```text
- 브리핑은 매수·매도 추천이 아니다.
- 목표가, 손절가, 자동 매매 표현은 금지한다.
- 입력에 없는 숫자를 생성하지 않는다.
- 공식 확인 없는 뉴스는 단정하지 않는다.
- JSON 계약을 따른다.
- 전문가 문장으로 쓰되 고정 템플릿처럼 쓰지 않는다.
```

---

## 3. Task Prompt 기준

Task Prompt는 브리핑 유형별 목적을 담는다.

```text
- briefing_type
- purpose
- reader_question
- max_parts
- required analyst_take fields
- required checkpoints
```

---

## 4. Evidence Pack 기준

Evidence Pack은 LLM이 사용할 수 있는 근거다.

```text
- verified_facts
- confirmed_events
- needs_confirmation
- unsupported_items
```

LLM은 Evidence Pack 밖의 숫자를 만들지 않는다.

---

## 4-1. Master Context 기준

마스터 컨텍스트는 모든 프롬프트가 공유하는 상위 기준이다.

```text
- JSON 결과는 최종 브리핑이 아니다.
- 구독자 발송문은 final_briefing에서 별도 작성한다.
- 뉴스 요약보다 사건 클러스터와 수급 해석을 우선한다.
- 금지 표현과 출처 정책을 모든 단계에 동일하게 적용한다.
```

---

## 4-2. Event Clusters 기준

개별 뉴스 점수보다 사건 단위 묶음을 우선한다.

```text
- 같은 사건의 중복 뉴스는 하나의 클러스터로 묶는다.
- 투자 영향도 점수는 클러스터에 붙인다.
- 점수에는 근거 설명이 있어야 한다.
```

---

## 4-3. Analyst Memo 기준

최종 작성 전에는 애널리스트 해석 메모를 만든다.

```text
- 시장 성격
- 수급의 질
- 사건 클러스터 우선순위
- 시나리오
- 리스크
- 최종 작성 지시
```

---

## 4-4. Final Writing Prompt 기준

최종 작성 프롬프트는 브리핑 유형별로 다르게 둔다.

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

최종 작성 단계에서도 새 사실과 새 숫자는 만들지 않는다.

---

## 5. 금지 출력

```text
- 매수하세요
- 매도하세요
- 목표가
- 손절가
- 비중 확대/축소 지시
- 데이터 없음
- 확인 필요만 반복
- 출처 없는 수치
- 공식 확인 없는 뉴스 단정
```

---

## 6. 필수 출력

정규 브리핑은 다음을 포함한다.

```text
- 핵심 판단
- 근거
- 시나리오
- 다음 체크포인트
- analyst_take
- narrative_blocks
```

시간외 브리핑은 추가로 다음을 포함한다.

```text
- trigger_reason
- next_day_strategy_change
- delivery_decision 근거
```
