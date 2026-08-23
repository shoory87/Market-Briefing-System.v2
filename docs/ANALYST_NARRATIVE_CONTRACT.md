# ANALYST_NARRATIVE_CONTRACT.md

## 1. 목적

이 문서는 V2 브리핑 시스템에서 JSON 출력이 고정 템플릿처럼 보이는 문제를 방지하고, 전문가의 시장 해석과 리서치 톤을 유지하기 위한 계약이다.

핵심 원칙:

```text
JSON은 문장 템플릿이 아니다.
JSON은 전문가 해석을 담는 구조화된 그릇이다.
```

---

# 2. 왜 이 문서가 필요한가?

LLM 출력을 JSON으로 강제하면 다음 장점이 있다.

```text
- 필수 섹션 검증
- Telegram 분할 수 검증
- 출처 확인
- Quality Gate 자동화
- PDF/Web 렌더링 재사용
```

하지만 잘못 설계하면 다음 문제가 생긴다.

```text
- 매일 같은 문장
- 슬롯 채우기식 브리핑
- 전문가 톤 약화
- 시장 해석보다 템플릿 문구 반복
- 구독자 피로도 상승
```

따라서 V2에서는 다음을 명확히 구분한다.

```text
고정할 것:
- 데이터 구조
- 필수 섹션
- 출처
- 내부 확인 상태
- 리스크
- 분할 수
- 품질 플래그

고정하지 않을 것:
- 한줄 결론의 표현
- 시장 성격을 설명하는 문체
- 전문가 해석의 논리 전개
- 섹터 로테이션에 대한 서술
- 리스크 균형감
- 장중/장마감 시장의 리듬감
- 확인 필요 상태를 풀어내는 문장
```

---

# 3. V2 출력 파이프라인

V2는 4단계 출력 구조를 사용한다.

```text
1. Data JSON
   원천 데이터, 수급, 뉴스, 공시, 지표

2. Analysis JSON
   전문가 해석, 시장 성격, 수급의 질, 리스크 시나리오

3. Output JSON
   Telegram/PDF/Web 렌더링용 구조

4. Renderer
   JSON을 자연스러운 전문 브리핑 문장으로 변환
```

---

# 4. 핵심 필드

## 4-1. analyst_take

브리핑의 전문가 판단을 담는다.

```json
{
  "analyst_take": {
    "market_character": "수급 확인형 반도체 주도 장세",
    "core_judgment": "상승률보다 거래대금과 외국인·기관 동반 수급이 핵심입니다.",
    "why_now": "HBM과 AI CAPEX 재료가 단기 테마가 아니라 실적 추정치 변화로 연결될 수 있기 때문입니다.",
    "what_changed": "전일과 달리 거래대금이 반도체 대형주에서 HBM 장비와 전력기기로 확산되고 있습니다.",
    "what_to_watch": [
      "외국인 현물 순매수가 반도체 대형주에 유지되는지",
      "기관 수급이 전력기기에 동반되는지",
      "프로그램 매매가 장 후반까지 지수를 보강하는지"
    ],
    "base_case": "AI 반도체 중심의 선별 장세 지속",
    "risk_case": "장 후반 프로그램 매도 전환 시 오전 주도주 차익실현",
    "confidence": "medium"
  }
}
```

## 4-2. narrative_blocks

브리핑의 자연스러운 문장 흐름을 담는다.

```json
{
  "narrative_blocks": [
    {
      "block_id": "opening_view",
      "role": "opening",
      "title": "오늘 시장 성격",
      "text": "오늘은 AI 반도체가 오른 날이라기보다, 외국인 수급이 반도체를 다시 시험한 날입니다."
    },
    {
      "block_id": "liquidity_quality",
      "role": "analysis",
      "title": "수급의 질",
      "text": "지수 상승 자체보다 중요한 것은 수급의 폭입니다. 대형 반도체로 거래대금이 몰렸지만, 후속주 확산이 제한된다면 장중 탄력은 짧아질 수 있습니다."
    }
  ]
}
```

## 4-3. style_directives

렌더링 시 문체를 안내한다.

```json
{
  "style_directives": {
    "tone": "professional_market_commentary",
    "avoid_template_like_phrases": true,
    "allow_analyst_metaphor": true,
    "sentence_rhythm": "short_then_explanatory",
    "telegram_density": "high_signal_low_noise"
  }
}
```

---

# 5. 나쁜 JSON 예시

```json
{
  "market_comment": "오늘 시장은 AI 반도체 중심으로 상승했습니다.",
  "risk_comment": "금리와 환율에 유의해야 합니다.",
  "strategy_comment": "관심 섹터를 확인하세요."
}
```

문제:

```text
- 매일 반복될 가능성이 높음
- 수급 해석 부족
- 전문가 견해 없음
- 구독자에게 도움이 되는 구체적 확인 포인트 없음
```

---

# 6. 좋은 JSON 예시

```json
{
  "one_line": "오늘 장은 AI 반도체가 강한 날이 아니라, 수급이 붙는 AI 반도체만 살아남는 장입니다.",
  "analyst_take": {
    "market_character": "AI 반도체 중심 수급 확인 장세",
    "core_judgment": "뉴스보다 거래대금과 외국인 현물 수급이 우선입니다.",
    "why_now": "HBM·AI CAPEX 재료는 단기 뉴스보다 실제 CAPEX와 공급망 연결성이 확인될 때 의미가 커집니다.",
    "what_to_watch": [
      "반도체 대형주 거래대금 유지",
      "HBM 장비·PCB 후속 확산",
      "전력 인프라로 ETF 자금이 유입되는지"
    ],
    "risk_case": "장 초반 갭 상승 후 거래대금이 줄면 단기 기대감으로 끝날 수 있습니다."
  },
  "narrative_blocks": [
    {
      "block_id": "opening",
      "role": "opening",
      "title": "시장 성격",
      "text": "오늘은 반도체 뉴스가 많은 날이 아니라, 그 뉴스에 실제 돈이 붙는지를 확인하는 날입니다."
    }
  ]
}
```

---

# 7. 브리핑별 analyst_take 필수 항목

## 오전 브리핑

```json
{
  "analyst_take": {
    "market_character": "",
    "core_judgment": "",
    "overnight_to_korea_link": "",
    "what_changed_since_close": "",
    "opening_30min_check": [],
    "risk_case": ""
  }
}
```

## 오전장중 브리핑

```json
{
  "analyst_take": {
    "market_character": "",
    "core_judgment": "",
    "liquidity_quality": "",
    "sector_rotation_view": "",
    "program_trade_view": "",
    "next_1h_checkpoints": []
  }
}
```

## 오후 브리핑

```json
{
  "analyst_take": {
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
}
```

## 오후장중 브리핑

```json
{
  "analyst_take": {
    "market_character": "",
    "core_judgment": "",
    "afternoon_flow_persistence": "",
    "program_trade_shift": "",
    "sector_leadership_status": "",
    "closing_watchpoints": []
  }
}
```

## 장마감 브리핑

```json
{
  "analyst_take": {
    "market_character": "",
    "core_judgment": "",
    "liquidity_quality": "",
    "sector_rotation_view": "",
    "what_matters_tomorrow": "",
    "base_case": "",
    "risk_case": ""
  }
}
```

## 주말뉴스 브리핑

```json
{
  "analyst_take": {
    "market_character": "",
    "core_judgment": "",
    "weekend_news_to_korea_link": "",
    "global_risk_view": "",
    "monday_opening_checkpoints": [],
    "risk_case": ""
  }
}
```

## 시간외 브리핑

```json
{
  "analyst_take": {
    "market_character": "",
    "core_judgment": "",
    "after_hours_change": "",
    "next_day_strategy_change": "",
    "trigger_reason": "",
    "what_to_watch_next": [],
    "risk_case": ""
  }
}
```

## 주간 리포트

```json
{
  "analyst_take": {
    "weekly_market_character": "",
    "sector_rotation_view": "",
    "liquidity_persistence": "",
    "what_carries_next_week": "",
    "what_fades_next_week": "",
    "risk_case": ""
  }
}
```

## 월간 리포트

```json
{
  "analyst_take": {
    "monthly_market_regime": "",
    "industry_cycle_view": "",
    "capital_flow_view": "",
    "capex_supply_chain_view": "",
    "next_month_priority": "",
    "base_case": "",
    "bull_case": "",
    "bear_case": ""
  }
}
```

---

# 8. Renderer 원칙

Renderer는 JSON을 그대로 복붙하지 않는다.  
Renderer는 `analyst_take`, `narrative_blocks`, `sections`를 조합해 자연스러운 브리핑 문장으로 만든다.

Renderer는 다음을 해야 한다.

```text
- 같은 섹션명 반복을 줄인다.
- 같은 문장 구조 반복을 피한다.
- 첫 10줄 안에 핵심 판단이 나오게 한다.
- Telegram에서는 압축한다.
- PDF에서는 자세히 풀어쓴다.
- source_refs는 필요한 위치에만 표시한다.
- “확인 필요”, “데이터 없음” 같은 내부 상태 라벨을 구독자 문장에 직접 노출하지 않는다.
- 확인되지 않았거나 근거가 제한적인 경우 한계와 관찰 포인트를 전문 문장으로 설명한다.
```

내부 상태와 구독자 문장의 관계는 다음처럼 처리한다.

```text
내부: verification_status = needs_confirmation
문장: 공식 확인 전이라 단정하기는 이르지만, 장중 수급 반응은 관찰 대상입니다.

내부: data_availability = limited
문장: 현재 확인 가능한 근거는 제한적이므로, 후속 공시와 거래대금 반응을 함께 봐야 합니다.
```

---

# 9. Quality Gate 추가 기준

다음 항목을 검사한다.

```text
[WARN] template_like_output
[WARN] repeated_section_pattern
[WARN] weak_analyst_take
[WARN] no_market_character
[WARN] no_liquidity_quality_view
[WARN] no_program_trade_view
[WARN] generic_risk_comment
[WARN] missing_judgment_refs
[WARN] news_summary_dominant
[WARN] weak_checkpoints
[WARN] professional_quality_below_threshold
[BLOCK] raw_data_gap_label
[BLOCK] raw_needs_confirmation_label
[BLOCK] missing_source_refs
[BLOCK] unsupported_numbers
[BLOCK] buy_sell_recommendation
```

---

# 10. 최종 원칙

```text
JSON은 형식을 고정한다.
전문가 해석과 문장 톤은 고정하지 않는다.
```

V2의 좋은 출력은 다음 조건을 만족해야 한다.

```text
1. JSON Schema를 통과한다.
2. Quality Gate를 통과한다.
3. 전문가의 견해가 살아 있다.
4. Telegram에서 지루하지 않다.
5. PDF로 확장 가능하다.
6. 출처와 확인 필요 정보가 명확하다.
7. 확인 필요 상태를 비전문가적 라벨이 아니라 자연스러운 애널리스트 문장으로 풀어낸다.
8. 핵심 판단은 `judgment_refs`로 근거 데이터와 연결된다.
9. `professional_quality.score >= 88`을 만족한다.
```
