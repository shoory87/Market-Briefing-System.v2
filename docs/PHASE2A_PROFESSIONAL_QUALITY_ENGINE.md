# PHASE2A_PROFESSIONAL_QUALITY_ENGINE.md

## 1. 목적

Phase 2A의 목적은 브리핑 종류를 늘리기 전에 `오전장중 MVP`가 전문 애널리스트 브리핑처럼 읽히도록 품질 엔진을 고정하는 것이다.

완료 기준은 단순 JSON 생성이 아니다.

```text
반복 실행해도 시장 성격, 수급의 질, 거래대금/ETF/프로그램 매매, 리스크, 다음 체크포인트가 전문적으로 드러나야 한다.
```

---

## 2. 적용 범위

첫 적용 대상:

```text
morning_intraday_briefing
```

Phase 2A가 안정된 뒤 다음 브리핑으로 확장한다.

```text
오후 → 오후장중 → 오전 → 장마감 → 주말뉴스 → 주간/월간
```

---

## 3. 산출물

Phase 2A부터 파이프라인 산출물은 다음을 포함한다.

```text
evidence_pack.json
analysis_output.json
structured_briefing.json
quality_review.json
analyst_review.json
telegram_preview.txt
```

`quality_review.json`에는 안전 Quality Gate와 별도로 `professional_quality` 객체가 포함된다.

`analyst_review.json`은 리뷰 모델 또는 결정론 평가기가 반환하는 전문 품질 리뷰 계약이다.

---

## 4. 전문 품질 기준

`professional_quality.score`는 `docs/EVALUATION_RUBRIC.md`의 100점 기준을 코드에서 검수 가능한 차원으로 연결한다.

```text
목적 적합성: 10
핵심 결론 선명도: 10
수급 해석: 15
거래대금·ETF·프로그램 반영: 10
산업·공급망·CAPEX 연결: 10
전문가 해석과 시장 성격 규정: 15
리스크 균형: 10
출처·확인 상태 처리: 8
Telegram 가독성: 7
금지 표현 없음: 5
```

운영 통과 기준:

```text
professional_quality.score >= 88
professional_quality.issue_codes == []
```

단, `quality_score`는 최종 운영 점수로 사용하며 안전 점수와 전문 품질 점수 중 더 낮은 쪽을 반영한다.

---

## 5. 주요 issue code

전문 품질 엔진은 다음 WARN 코드를 사용한다.

```text
professional_quality_below_threshold
weak_core_conclusion
no_market_character
weak_analyst_take
no_liquidity_quality_view
no_turnover_view
no_program_trade_view
weak_industry_linkage
generic_risk_comment
missing_judgment_refs
low_telegram_density
news_summary_dominant
weak_evidence_to_judgment
template_like_output
repeated_section_pattern
weak_checkpoints
```

BLOCK 이슈가 있으면 안전 이슈를 우선 표시하고, 전문 품질 약점은 `professional_quality.issue_codes` 안에 보존한다.

---

## 6. 판단-근거 연결

`structured_briefing.judgment_refs`는 핵심 판단과 근거를 연결한다.

```text
judgment_id
path
statement
source_refs
data_refs
rationale
```

모든 문장에 출처를 붙이는 것이 목적은 아니다.  
핵심 판단이 어떤 데이터와 출처에서 왔는지 추적 가능해야 한다.

---

## 7. 리뷰와 재작성 원칙

리뷰 모델 계약:

```text
schemas/analyst-review.schema.json
```

리뷰 결과는 다음만 반환한다.

```text
professional_quality_score
issue_codes
dimension_scores
rewrite_instructions
facts_locked
reviewer_summary
```

재작성은 다음 필드로 제한한다.

```text
analyst_take
narrative_blocks
telegram.parts
risk_notes
judgment_refs
```

재작성 시 금지:

```text
- 새 숫자 생성
- 출처 없는 주장 추가
- source_refs 또는 evidence_pack 사실 변경
- 매수/매도/목표가/손절가 표현
```

---

## 8. 검수 케이스

기존 운영 14종에 전문 품질 10종을 추가해 총 24종으로 관리한다.

```text
samples/quality_cases/quality_cases.index.json
```

추가 전문 품질 케이스:

```text
15. 전문 품질 정상 기준 통과
16. 시장 성격 규정 약함
17. 수급의 질 해석 부족
18. 프로그램 매매 해석 부족
19. 뉴스 요약 우세
20. 일반론 리스크
21. 체크포인트 구체성 부족
22. 판단-근거 연결 누락
23. 템플릿성 반복 문장
24. Telegram 정보 밀도 부족
```

검증 명령:

```powershell
python -m market_briefing eval-report
```

기대 결과:

```text
passed: 24/24
```

Phase 2 정규 브리핑 확장부터는 오후 브리핑 6종을 더해 총 30종을 관리한다.

```text
25. 오후 브리핑 정상 샘플
26. 오전 시나리오 불일치
27. 오전 시나리오 검증 누락
28. 거래대금 확산 판단 누락
29. 장마감 체크포인트 약함
30. 오후 브리핑 전문 품질 기준 미달
```

기대 결과:

```text
passed: 30/30
```
