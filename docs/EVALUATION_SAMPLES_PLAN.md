# EVALUATION_SAMPLES_PLAN.md

이 문서는 향후 평가 샘플과 fixture를 어떻게 구성할지 정의한다.

---

## 1. 샘플 목적

샘플은 브리핑이 “읽을 만한가”가 아니라 “투자 판단에 도움이 되는가”를 검증하기 위해 만든다.

검증 대상:

```text
- JSON Schema
- Quality Gate
- Telegram max_parts
- analyst_take 품질
- narrative_blocks 자연스러움
- 출처와 확인 상태 처리
- 금지 표현 차단
```

---

## 2. 필수 샘플 유형

```text
핵심 6종:
1. 정상 샘플
2. source_refs 없음
3. analyst_take 없음
4. 입력에 없는 숫자 생성
5. 매수/매도/목표가/손절가성 표현
6. Telegram max_parts 초과

확장 10종:
7. 공식 확인 없는 뉴스 단정
8. 최종 문장에 “확인 필요” 라벨 노출
9. 최종 문장에 “데이터 없음/자료 없음” 라벨 노출
10. template_like_output

운영 14종:
11. 정규 브리핑 BLOCK 발생 시 repair_then_send
12. 시간외 트리거 있음 + 품질 통과 시 send
13. 시간외 트리거 없음 시 do_not_send
14. Quality Score 경계값: 69/70, 84/85, 94/95
```

---

## 3. 브리핑별 샘플 우선순위

```text
1. 오전장중
2. 오후
3. 오후장중
4. 오전
5. 장마감
6. 시간외
7. 주말뉴스
8. 주간 전략 리포트
9. 월간 전략 리포트
```

---

## 4. 샘플 파일 원칙

향후 샘플 파일은 다음 구조를 따른다.

```text
fixtures/
  intraday_sample_input.json
  afternoon_sample_input.json
  skeletons/
    morning_briefing.json
    morning_intraday_briefing.json
    afternoon_briefing.json
    afternoon_intraday_briefing.json
    closing_briefing.json
    weekend_news_briefing.json
    weekly_strategy_report.json
    monthly_strategy_report.json
    after_hours_briefing.json

samples/
  expected/
    evidence_pack.sample.json
    analysis_output.sample.json
    structured_briefing.sample.json
    quality_review.sample.json
    telegram_preview.sample.txt
  quality_cases/
    quality_cases.index.json
```

`fixtures/intraday_sample_input.json`은 오전장중 MVP 고밀도 정상 입력이다.  
`fixtures/afternoon_sample_input.json`은 Phase 2 오후 브리핑 고밀도 정상 입력이다.  
`fixtures/skeletons/*.json`은 전체 브리핑 유형의 최소 입력 골격이다.  
`samples/quality_cases/quality_cases.index.json`은 운영 14종, 전문 품질 10종, 오후 브리핑 6종의 기대 status, delivery_decision, BLOCK/WARN 코드를 고정한다.
