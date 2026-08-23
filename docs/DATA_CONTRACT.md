# DATA_CONTRACT.md

## 1. 목적

V2의 모든 브리핑은 입력 데이터 계약을 명확히 한다.  
LLM은 원천 데이터에 없는 숫자를 생성하지 않는다.

V2 데이터 계약은 단순히 원천 데이터를 전달하는 것이 아니라, 다음 3단계를 구분한다.

```text
1. Raw Data
2. Evidence Pack
3. Analysis Input
```

검증 가능한 schema:

```text
schemas/evidence-pack.schema.json
```

---

# 2. 공통 입력 객체

```json
{
  "as_of_kst": "2026-06-03 10:30",
  "briefing_type": "morning_intraday_briefing",
  "timezone": "Asia/Seoul",
  "delivery_schedule": {
    "send_at_kst": "2026-06-03 10:40",
    "data_cutoff_kst": "2026-06-03 10:30",
    "cutoff_rule": "send_at_kst - 10m",
    "schedule_type": "regular",
    "delivery_required": true,
    "quality_gate_mode": "repair_then_send"
  },
  "raw_data": {},
  "expected_evidence_pack": {},
  "analysis_input": {},
  "source_health": {}
}
```

`briefing_type`은 정규/비정규 발송 정책과 연결된다.
`as_of_kst`는 원칙적으로 `delivery_schedule.data_cutoff_kst`와 같아야 한다.

시간 출처 필드는 다음 의미를 가진다.

```text
published_at: 제공처가 표시한 발표·거래 기준시각
data_as_of_kst: 해당 값이 대표하는 시장 데이터 기준시각
retrieved_at: 시스템이 실제로 조회한 시각
```

`retrieved_at`은 감사 필드이므로 실제보다 이른 컷오프 시각으로 덮어쓰지 않는다. 공식 API가
정규장 종료 후에도 불변의 최종 장마감 값을 반환한다고 명시한 경우에만
`data_as_of_kst <= data_cutoff_kst < retrieved_at`을 허용한다. 이 경우 provider business
date 일치와 실제 `retrieved_at` 보존이 필수다.

```text
정규:
- morning_briefing
- morning_intraday_briefing
- afternoon_briefing
- afternoon_intraday_briefing
- closing_briefing
- weekend_news_briefing
- weekly_strategy_report
- monthly_strategy_report

비정규:
- after_hours_briefing
```

---

# 3. raw_data

원천 데이터 그대로 저장한다.

```json
{
  "market_snapshot": {},
  "turnover_top": [],
  "liquidity_snapshot": {
    "foreign_flow": {},
    "institution_flow": {},
    "foreign_institution_overlap": [],
    "program_trade": {},
    "etf_theme_flows": []
  },
  "events": [],
  "macro_snapshot": {},
  "stock_daily": [],
  "etf_flows": []
}
```

---

# 4. evidence_pack

LLM이 사용할 수 있는 검증된 근거 묶음이다.  
LLM은 evidence_pack 밖의 숫자를 생성하면 안 된다.

입력 fixture에 `expected_evidence_pack`이 있는 경우, 이는 구현 입력이 아니라 생성 결과 검증용 기대값이다.  
실제 파이프라인은 `raw_data`와 `analysis_input`에서 `evidence_pack.json`을 생성한다.

```json
{
  "verified_facts": [
    {
      "fact_id": "fact_001",
      "text": "KOSPI 거래대금은 전일 대비 증가했습니다.",
      "source": "KRX",
      "source_tier": "S",
      "verification_status": "confirmed",
      "numeric_values": []
    }
  ],
  "confirmed_events": [],
  "needs_confirmation": [],
  "unsupported_items": []
}
```

`source_health`는 수집 상태 문자열만 둘 수 있지만, 실제 수집기 단계에서는 소스별 등급도 함께 둘 수 있다.

```json
{
  "source_health": {
    "krx_market_snapshot": {
      "status": "ok",
      "source_tier": "S"
    },
    "investor_flow": {
      "status": "ok",
      "source_tier": "A"
    },
    "program_trade": {
      "status": "ok",
      "source_tier": "A"
    }
  }
}
```

`evidence_pack.verified_facts[].source_tier`는 가능한 경우 이 메타데이터에서 가져오며, 없으면 `unrated`로 둔다.

---

# 5. analysis_input

전문가 해석을 생성하기 위한 구조화 입력이다.

```json
{
  "market_context": {
    "market_character_candidate": "AI 반도체 중심 수급 확인 장세",
    "dominant_sectors": [],
    "weak_sectors": [],
    "macro_pressure": []
  },
  "liquidity_context": {
    "foreign_flow_view": "",
    "institution_flow_view": "",
    "overlap_view": "",
    "program_trade_view": "",
    "etf_flow_view": ""
  },
  "industry_context": {
    "ai_semiconductor": {},
    "power_infra": {},
    "shipbuilding_defense": {}
  },
  "risk_context": {
    "macro_risks": [],
    "sector_risks": [],
    "source_risks": []
  }
}
```

---

# 6. market_snapshot

```json
{
  "kospi": {
    "level": null,
    "change_pct": null,
    "trading_value_krw": null
  },
  "kosdaq": {
    "level": null,
    "change_pct": null,
    "trading_value_krw": null
  },
  "total_trading_value_krw": null,
  "market_character_candidate": ""
}
```

---

# 7. liquidity_snapshot

```json
{
  "foreign_flow": {
    "kospi_net_buy_krw": null,
    "kosdaq_net_buy_krw": null,
    "top_net_buy": []
  },
  "institution_flow": {
    "kospi_net_buy_krw": null,
    "kosdaq_net_buy_krw": null,
    "top_net_buy": []
  },
  "foreign_institution_overlap": [],
  "program_trade": {
    "kospi_net_buy_krw": null,
    "kosdaq_net_buy_krw": null,
    "direction": "neutral"
  },
  "etf_theme_flows": []
}
```

---

# 8. event

```json
{
  "event_id": "string",
  "headline": "string",
  "source": "DART",
  "source_tier": "S",
  "verification_status": "confirmed",
  "event_type": "disclosure",
  "sectors": [],
  "themes": [],
  "companies": [],
  "tickers": [],
  "score": 88,
  "url": "string",
  "published_at": "string"
}
```

---

# 9. 금지

```text
- 입력에 없는 수치 생성 금지
- 출처 없는 수급 해석 금지
- 확인 안 된 뉴스 단정 금지
- evidence_pack에 없는 사실을 확정 표현으로 쓰기 금지
```

---

# 10. 전문가 해석 허용 범위

LLM은 입력 데이터에 기반해 다음은 해석할 수 있다.

```text
- 시장 성격
- 수급의 질
- 섹터 로테이션
- 실적 연결 가능성
- 산업 구조 변화 가능성
- 리스크 시나리오
```

단, 해석은 반드시 다음 표현을 지킨다.

```text
가능성
확인 필요
관찰 필요
수급 확인 필요
공식 확인 전까지 단정 금지
```

위 표현은 내부 상태와 생성 가이드에 사용한다.  
Telegram/PDF/Web 최종 문장에서는 “확인 필요”, “데이터 없음” 같은 라벨을 그대로 노출하지 않고 전문 애널리스트 문장으로 변환한다.
