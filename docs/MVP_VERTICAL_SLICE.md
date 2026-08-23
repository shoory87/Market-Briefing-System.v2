# MVP_VERTICAL_SLICE.md

## MVP 이름

V2 Vertical Slice MVP: 장중 흐름 브리핑 JSON → Telegram Preview

---

# 1. 왜 장중 흐름 브리핑부터인가?

장중 브리핑은 V2의 핵심 철학을 가장 잘 검증한다.

```text
- 뉴스보다 수급 우선
- 거래대금 중심 판단
- 외국인/기관 동반 수급 해석
- 프로그램 매매 해석
- 1~2분할 Telegram 출력
- 빠른 Quality Gate 필요
```

---

# 2. MVP 입력

Fixture JSON 파일 1개:

```text
fixtures/intraday_sample_input.json
```

이 fixture의 기준 시각은 오전장중 브리핑 데이터 컷오프인 `10:30`이다.  
발송 시각은 `DELIVERY_SCHEDULE.md`에 따라 `10:40`이다.

포함 데이터:

```text
raw_data.market_snapshot
raw_data.turnover_top
raw_data.liquidity_snapshot.foreign_flow
raw_data.liquidity_snapshot.institution_flow
raw_data.liquidity_snapshot.program_trade
raw_data.liquidity_snapshot.etf_theme_flows
raw_data.events
expected_evidence_pack
analysis_input
source_health
```

전체 브리핑 유형의 최소 입력 골격은 `fixtures/skeletons/*.json`에 둔다.  
MVP 구현은 고밀도 샘플인 `fixtures/intraday_sample_input.json`만 우선 사용한다.
`expected_evidence_pack`은 구현 입력이 아니라 검증용 기대값이다.

---

# 3. MVP 처리 흐름

```text
1. Fixture Data JSON 로드
2. raw_data와 analysis_input에서 Evidence Pack 생성
3. 생성된 Evidence Pack을 expected_evidence_pack 또는 samples/expected/evidence_pack.sample.json과 비교
4. 브리핑 유형별 라우팅으로 실제 LLM API 호출
5. Analysis JSON 생성
6. Output JSON 생성
7. Quality Gate 검증
8. Telegram plain text 렌더링
```

---

# 4. MVP 출력

```text
1. evidence_pack.json
2. analysis_output.json
3. structured_briefing.json
4. quality_review.json
5. analyst_review.json
6. telegram_preview.txt
```

기대 산출물 샘플은 다음 위치에 둔다.

```text
samples/expected/evidence_pack.sample.json
samples/expected/analysis_output.sample.json
samples/expected/structured_briefing.sample.json
samples/expected/quality_review.sample.json
samples/expected/analyst_review.sample.json
samples/expected/telegram_preview.sample.txt
```

---

# 5. analysis_output.json 필수 항목

```json
{
  "analyst_take": {
    "market_character": "",
    "core_judgment": "",
    "liquidity_quality": "",
    "sector_rotation_view": "",
    "program_trade_view": "",
    "next_1h_checkpoints": []
  },
  "narrative_blocks": []
}
```

---

# 6. MVP 성공 기준

```text
[ ] JSON Schema 통과
[ ] analyst_take 존재
[ ] narrative_blocks 존재
[ ] 실제 LLM API 호출 경로 존재
[ ] Telegram parts <= 2
[ ] 첫 5줄 안에 장중 결론 포함
[ ] 거래대금 해석 포함
[ ] 외국인/기관 수급 포함
[ ] 프로그램 매매 포함
[ ] template_like_output = false
[ ] 매수/매도 추천 표현 없음
[ ] 공식 확인 없는 뉴스는 내부 확인 필요 상태로 보존
[ ] 최종 문장에 “확인 필요”, “데이터 없음” 라벨 직접 노출 없음
[ ] Quality Score >= 85
[ ] professional_quality.score >= 88
[ ] judgment_refs 존재
```

운영 검수 케이스:

```text
samples/quality_cases/quality_cases.index.json
```

이 파일은 핵심 6종, 확장 10종, 운영 14종, 전문 품질 10종, 오후 브리핑 6종의 기대 결과를 정의한다.

---

# 7. MVP 이후 확장 순서

```text
1. 오후 브리핑 완료
2. 오후장중 브리핑
3. 오전 브리핑
4. 장마감 브리핑
5. 시간외 조건부 브리핑
6. 주말뉴스 브리핑
7. 주간 Telegram 요약
8. 주간 PDF
9. 월간 리포트
```
