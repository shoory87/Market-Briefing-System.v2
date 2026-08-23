# PRD.md

## 1. 제품 목적

투자 브리핑 시스템 V2는 시장 데이터를 단순 요약하지 않고, 실제 투자 판단에 도움이 되는 구조화된 브리핑을 생성한다.

V2의 핵심은 다음이다.

```text
구조는 JSON으로 안정화한다.
문장은 전문가 리포트처럼 살아 있게 한다.
```

---

# 2. 사용자 문제

투자자는 매일 너무 많은 뉴스와 공시, 수급 데이터를 접한다.  
그러나 실제로 중요한 것은 다음이다.

```text
- 오늘 돈이 어디로 들어왔는가
- 외국인과 기관은 무엇을 샀는가
- 거래대금이 증가했는가
- 뉴스가 실적·공급망·CAPEX로 연결되는가
- 단순 테마인지 구조적 성장인지
```

---

# 3. 제품 원칙

1. 뉴스보다 실제 자금 흐름을 우선한다.
2. 단기 뉴스보다 구조적 성장, CAPEX, 공급 부족, 실적 연결성을 우선한다.
3. 사실·해석·추정·확인 필요 상태를 내부 JSON에서 분리한다.
4. Telegram은 간결하게, PDF는 상세하게 작성한다.
5. 모든 LLM 출력은 JSON으로 검증한다.
6. JSON은 고정 문장 템플릿이 아니라 전문가 해석을 담는 구조다.
7. 모든 정규 브리핑은 반드시 analyst_take를 포함한다.
8. 브리핑은 반복적인 고정 문구처럼 보이면 안 된다.
9. 정규 브리핑은 결방하지 않으며, 위험 문구는 자동 수정·재생성·전문 문장 보정 후 발송한다.
10. 비정규 브리핑은 조건부 발송한다.

---

# 3-1. 발송 시간 요구사항

발송 시간 기준은 `DELIVERY_SCHEDULE.md`를 따른다.  
모든 시간은 `Asia/Seoul` KST 기준이며, 데이터 컷오프는 발송 시간 10분 전이다.

| 브리핑 | 발송 시간 | 데이터 컷오프 |
|---|---:|---:|
| 오전 | 08:00 | 07:50 |
| 오전장중 | 10:40 | 10:30 |
| 오후 | 12:30 | 12:20 |
| 오후장중 | 14:20 | 14:10 |
| 장마감 | 16:20 | 16:10 |
| 주말뉴스 | 다음 영업일 전날 07:40 | 07:30 |
| 주간 전략 리포트 | 다음 주 첫 영업일 전날 20:00 | 19:50 |
| 월간 전략 리포트 | 다음 달 첫 영업일 전날 20:00 | 19:50 |
| 시간외 | 20:30 | 20:20 |

시간외 브리핑은 `20:20` 컷오프 기준으로 트리거, Quality Score, unresolved BLOCK 여부를 판정한다.

---

# 4. 주요 브리핑 유형

## 오전 브리핑

```text
목적: 전날 장마감 후부터 당일 오전까지의 주요 뉴스, 미국장, 경제지표, 빅테크, 국제정세를 종합해 한국장 출발 방향을 판단한다.
1차 모델: GPT-4.1
백업/검수: Gemini 3.5 Flash
출력: Telegram 2~4분할
필수: analyst_take, overnight_to_korea_link, opening_30min_check
발송: 영업일 정규 고정
```

## 오전장중 브리핑

```text
목적: 장 초반 실제 수급·거래대금·주도 섹터를 확인해 오전 시나리오의 유효성을 점검한다.
1차 모델: Gemini 3.5 Flash
백업: GPT-4.1 mini
출력: Telegram 1~2분할
필수: analyst_take.liquidity_quality
발송: 영업일 정규 고정
```

## 오후 브리핑

```text
목적: 장중 실제 수급과 거래대금을 통해 오전 시나리오가 맞는지 검증하고, 오전장을 요약하며, 오후장과 장마감까지의 대응 전략 포인트를 정리한다.
1차 모델: Gemini 3.5 Flash
백업: GPT-4.1 mini
출력: Telegram 1~3분할
필수: analyst_take.morning_flow_persistence, turnover_expansion_view, afternoon_strategy_points
발송: 영업일 정규 고정
```

## 오후장중 브리핑

```text
목적: 오후 들어 수급·프로그램 매매·주도 섹터가 유지되는지 확인하고 장마감 전 변곡 가능성을 점검한다.
1차 모델: Gemini 3.5 Flash
백업: GPT-4.1 mini
출력: Telegram 1~2분할
필수: analyst_take.afternoon_flow_persistence, program_trade_shift
발송: 영업일 정규 고정
```

## 장마감 브리핑

```text
목적: 오늘 시장 전체를 정리하고, 정규장 마감 후 최종 수급·거래대금·섹터 구조를 해석하며, 다음 거래일 필요한 체크포인트 및 전략을 정리한다.
1차 모델: GPT-4.1
백업/검수: Gemini 3.5 Flash
출력: Telegram 2~4분할
필수: analyst_take.liquidity_quality, sector_rotation_view, what_matters_tomorrow
발송: 영업일 정규 고정
```

## 주말뉴스 브리핑

```text
목적: 주말~휴장일 사이의 국내외 주요 뉴스와 국제정세를 월요일 장전 관점으로 압축한다.
1차 모델: Gemini 3.5 Flash
백업: GPT-4.1 mini
출력: Telegram 1~2분할
필수: analyst_take.weekend_news_to_korea_link, monday_opening_checkpoints
발송: 정규 고정
```

## 주간 전략 리포트

```text
목적: 한 주간 시장 구조와 섹터 로테이션을 정리하고, 다음 주에도 이어질 가능성이 높은 흐름을 선별한다.
1차 모델: GPT-4.1
백업: Gemini 3.5 Flash
출력: Telegram 요약본 + PDF 상세본
필수: analyst_take.sector_rotation_view, liquidity_persistence
발송: 주말 또는 영업일 전날 정규 고정
```

## 월간 전략 리포트

```text
목적: 월간 시장 구조, 산업 사이클, 자금 흐름, 이벤트 성과를 종합해 다음 달 투자 우선순위를 재정렬한다.
1차 모델: GPT-4.1
백업: Gemini 3.5 Flash
출력: Telegram 요약본 + PDF 상세본
필수: analyst_take.industry_cycle_view, capital_flow_view, risk_scenarios
발송: 주말 또는 영업일 전날 정규 고정
```

## 시간외 브리핑

```text
목적: 정규장 이후 공시, 실적, NXT 시간외 거래, 미국 선물, 환율, 금리, 원자재, 지정학 이슈 등으로 인해 내일 전략을 바꿀 만한 변화가 있는지 파악한다.
1차 모델: GPT-4.1 mini
백업: Gemini 3.5 Flash
출력: Telegram 1~2분할
필수: analyst_take.after_hours_change, next_day_strategy_change, trigger_reason
발송: 영업일 비정규 조건부
```

## 정규 브리핑 공통 완료 기준

```text
1. 핵심 판단
2. 근거
3. 시나리오
4. 다음 체크포인트
```

---

# 5. MVP 범위

V2 MVP는 전체 시스템이 아니다.

MVP는 다음 하나의 흐름만 검증한다.

```text
샘플 입력 데이터
→ Analysis JSON 생성
→ Output JSON 생성
→ Quality Gate 검증
→ Telegram plain text 렌더링
```

---

# 6. 비기능 요구사항

```text
- JSON Schema 검증 가능
- analyst_take 필수
- Quality Gate 자동화 가능
- template-like output 감지 가능
- PR 단위 개발 가능
- 테스트 샘플 기반 평가 가능
- 모델 fallback 설계 포함
- 사람이 읽는 .md 기준서와 시스템용 JSON 계약 분리
```
