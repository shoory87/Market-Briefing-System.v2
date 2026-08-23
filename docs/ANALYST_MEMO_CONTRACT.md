# ANALYST_MEMO_CONTRACT.md

이 문서는 최종 브리핑 작성 전 애널리스트 해석 메모 계약을 정의한다.

애널리스트 메모는 구독자에게 직접 발송하는 문장이 아니다.  
최종 작성 모델이 전문 애널리스트처럼 사고하도록 만드는 중간 사고 산출물이다.

---

## 1. 처리 위치

```text
event_clusters.json
analysis_output.json
structured_briefing.json
→ analyst_memo.json
→ final_briefing.json
```

검증 가능한 schema:

```text
schemas/analyst-memo.schema.json
```

---

## 2. 필수 구성

```text
market_read
liquidity_read
event_cluster_read
scenario_notes
risk_notes
final_writer_instructions
evidence_constraints
```

---

## 3. 작성 원칙

애널리스트 메모는 다음 질문에 답해야 한다.

```text
- 오늘 시장 성격은 무엇인가?
- 실제 돈은 어디로 들어갔는가?
- 거래대금은 확산인가, 집중인가, 둔화인가?
- 프로그램 매매와 ETF 흐름이 판단을 강화하는가?
- 사건 클러스터 중 본문 우선순위가 높은 것은 무엇인가?
- 오후/마감/다음 거래일까지 무엇을 확인해야 하는가?
- 어떤 조건이면 기존 판단을 낮춰야 하는가?
```

---

## 4. 금지

```text
- 새 숫자 생성
- Evidence Pack 밖 사실 추가
- 매수/매도 추천
- 목표가/손절가
- 내부 라벨을 최종 문장에 그대로 쓰라고 지시
- 뉴스 요약만 나열하고 시장 판단 생략
```

---

## 5. 완료 기준

```text
- final_briefing.json은 analyst_memo.json 없이 생성하지 않는다.
- analyst_memo는 event_clusters와 judgment_refs를 함께 참조한다.
- facts_locked=true 원칙을 보존한다.
```
