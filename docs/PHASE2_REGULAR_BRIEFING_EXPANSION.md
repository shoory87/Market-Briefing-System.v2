# Phase 2 Regular Briefing Expansion

Phase 2의 목표는 `morning_intraday_briefing`에서 검증한 공통 파이프라인과 전문 품질 엔진을 정규 브리핑 전체로 확장하는 것이다.

첫 확장 대상은 `afternoon_briefing`으로 고정한다.

---

## 1. 적용 순서

```text
1. afternoon_briefing
2. afternoon_intraday_briefing
3. morning_briefing
4. closing_briefing
5. weekend_news_briefing
```

주간/월간 리포트는 Telegram 요약과 PDF 상세 산출물이 필요하므로 별도 Phase에서 확장한다.

---

## 2. 공통 파이프라인

정규 브리핑은 다음 흐름을 공유한다.

```text
fixture load
-> evidence_pack
-> analysis_output
-> structured_briefing
-> quality_review
-> analyst_review
-> telegram_preview
```

기존 `run_morning_intraday_pipeline`은 호환 alias로 유지하고, 신규 브리핑은 `run_briefing_pipeline`을 사용한다.

---

## 3. 오후 브리핑

목적:

```text
오전 시나리오가 오후 실제 수급과 거래대금으로 유지되는지 검증하고,
오전장을 요약한 뒤 오후장과 장마감까지의 대응 포인트를 정리한다.
```

필수 `analyst_take`:

```json
{
  "market_character": "",
  "core_judgment": "",
  "morning_flow_persistence": "",
  "liquidity_quality": "",
  "turnover_expansion_view": "",
  "sector_rotation_view": "",
  "program_trade_view": "",
  "what_to_watch": [],
  "afternoon_strategy_points": [],
  "risk_case": ""
}
```

Telegram 기준:

```text
label: [오후]
max_parts: 3
```

모델 라우팅:

```text
primary: Gemini 3.5 Flash
fallback: GPT-4.1 mini
```

---

## 4. 오후 브리핑 검수 케이스

Phase 2 첫 확장으로 다음 6종을 추가한다.

```text
25. 오후 브리핑 정상 샘플
26. 오전 시나리오 불일치
27. 오전 시나리오 검증 누락
28. 거래대금 확산 판단 누락
29. 장마감 체크포인트 약함
30. 오후 브리핑 전문 품질 기준 미달
```

전체 Eval 기준은 다음과 같다.

```text
운영 14종 + 전문 품질 10종 + 오후 브리핑 6종 = 총 30종
```

기대 결과:

```powershell
python -m market_briefing eval-report
```

```text
passed: 30/30
```

---

## 5. 완료 기준

`afternoon_briefing`은 다음 조건을 만족해야 한다.

```text
[x] fixture가 로드된다.
[x] evidence_pack가 expected_evidence_pack과 일치한다.
[x] analysis_output이 afternoon_briefing analyst_take 필드를 포함한다.
[x] structured_briefing schema를 통과한다.
[x] quality_score >= 85
[x] professional_quality.score >= 88
[x] professional_quality.issue_codes == []
[x] telegram.parts <= 3
[x] Telegram Preview에 [오후] 라벨이 있다.
[x] 오전 시나리오 검증 문장이 있다.
[x] 오후장/장마감 체크포인트가 있다.
[x] 매수/매도/목표가/손절가 표현이 없다.
[x] 입력에 없는 숫자 생성이 없다.
```

---

## 6. 다음 작업

`afternoon_intraday_briefing` 확장은 완료되었다.

주요 초점:

```text
[x] 오후 수급 유지 여부
[x] 프로그램 매매 변화
[x] 주도 섹터 지속성
[x] 장마감 전 변곡 가능성
[x] Telegram 1~2분할
```

검수 케이스:

```text
31. 오후장중 브리핑 정상 샘플
32. 오후 수급 지속성 판단 누락
33. 프로그램 매매 변화 판단 누락
34. 주도 섹터 지속성 판단 누락
35. 장마감 체크포인트 약함
```

전체 Eval 기준:

```text
운영 14종 + 전문 품질 10종 + 오후 브리핑 6종 + 오후장중 5종 = 총 35종
passed: 35/35
```

Phase 2B 데이터 수급 설정 골격은 완료되었다.

이후 `morning_briefing`과 `closing_briefing`을 공통 파이프라인에 연결했다.

검수 케이스:

```text
36. 오전 브리핑 정상 샘플
37. 야간 변수와 한국장 연결 누락
38. 첫 30분 체크포인트 누락
39. 장마감 브리핑 정상 샘플
40. 다음 거래일 핵심 변수 누락
41. 다음 거래일 기본 시나리오 누락
```

장마감까지의 Eval 기준:

```text
운영 14종 + 전문 품질 10종 + 오후 브리핑 6종 + 오후장중 5종 + 오전 3종 + 장마감 3종 = 총 41종
passed: 41/41
```

`weekend_news_briefing`도 공통 파이프라인에 연결했다.

검수 케이스:

```text
42. 주말뉴스 브리핑 정상 샘플
43. 주말 변수와 월요일 장전 연결 누락
44. 글로벌 리스크 해석 누락
45. 월요일 장전 체크포인트 누락
```

주말뉴스까지의 Eval 기준:

```text
운영 14종 + 전문 품질 10종 + 오후 브리핑 6종 + 오후장중 5종 + 오전 3종 + 장마감 3종 + 주말뉴스 4종 = 총 45종
passed: 45/45
```

`weekly_strategy_report`도 공통 파이프라인에 연결했다.

검수 케이스:

```text
46. 주간 전략 리포트 정상 샘플
47. 주간 시장 구조 해석 누락
48. 주간 섹터 로테이션 정리 누락
49. 다음 주 우선순위 누락
50. 다음 주 체크포인트 누락
```

주간 전략까지의 Eval 기준:

```text
운영 14종 + 전문 품질 10종 + 오후 브리핑 6종 + 오후장중 5종 + 오전 3종 + 장마감 3종 + 주말뉴스 4종 + 주간 전략 5종 = 총 50종
passed: 50/50
```

`monthly_strategy_report`도 공통 파이프라인에 연결했다.

검수 케이스:

```text
51. 월간 전략 리포트 정상 샘플
52. 월간 시장 구조 해석 누락
53. 산업 사이클 해석 누락
54. 월간 자금 흐름 해석 누락
55. 다음 달 우선순위 누락
56. 다음 달 체크포인트 누락
```

현재 전체 Eval 기준:

```text
운영 14종 + 전문 품질 10종 + 오후 브리핑 6종 + 오후장중 5종 + 오전 3종 + 장마감 3종 + 주말뉴스 4종 + 주간 전략 5종 + 월간 전략 6종 + 시간외 7종 = 총 63종
passed: 63/63
```

`after_hours_briefing`도 공통 파이프라인에 연결했다.

검수 케이스:

```text
57. 시간외 브리핑 정상 트리거 샘플
58. 시간외 트리거 없음 do_not_send
59. 시간외 트리거 해석 누락
60. 다음 거래일 전략 변화 해석 누락
61. NXT 시간외 거래 해석 누락
62. 오버나이트 리스크 해석 누락
63. 다음 거래일 체크포인트 누락
```

현재 전체 Eval 기준:

```text
운영 14종 + 전문 품질 10종 + 오후 브리핑 6종 + 오후장중 5종 + 오전 3종 + 장마감 3종 + 주말뉴스 4종 + 주간 전략 5종 + 월간 전략 6종 + 시간외 7종 = 총 63종
passed: 63/63
```

Phase 3 실제 데이터 수집 골격은 완료되었고, 다음 작업은 Phase 4 운영 자동화 골격이다.
