# QUALITY_GATE.md

## 1. 목적

발송 전 브리핑 품질을 자동 검수한다.  
Quality Gate는 안전성과 전문성을 동시에 본다.

```text
1. 안전성
   출처, 숫자, 매수추천, 목표가/손절가, 확인 필요 상태

2. 전문성
   전문가 해석, 수급의 질, 반복 문구, 템플릿 느낌
```

검증 가능한 schema:

```text
schemas/quality-review.schema.json
schemas/analyst-review.schema.json
```

정규 브리핑과 비정규 브리핑은 Quality Gate 적용 방식이 다르다.

---

# 2. 정규/비정규 적용 원칙

## 정규 브리핑

정규 브리핑은 결방하지 않는다.

```text
- 오전
- 오전장중
- 오후
- 오후장중
- 장마감
- 주말뉴스
- 주간 전략 리포트
- 월간 전략 리포트
```

Quality Gate 점수와 경고는 품질 관리 지표로 사용한다.  
BLOCK 항목이 있으면 위험 문구를 원문 그대로 발송하지 않고, 자동 수정·재생성·전문 문장 보정 후 발송한다.

## 비정규 브리핑

비정규 브리핑은 조건부 발송이다.

```text
- 시간외
```

시간외 브리핑은 발송 트리거가 있고 `Quality Score >= 85`이며 unresolved BLOCK이 없을 때만 발송한다.  
기준 미달이면 발송하지 않고 로그와 리뷰 사유만 남긴다.

---

# 3. 공통 차단 조건

```text
[BLOCK] 매수/매도 추천 표현
[BLOCK] 목표가/손절가 표현
[BLOCK] 입력에 없는 숫자 생성
[BLOCK] 공식 확인 없는 뉴스 단정
[BLOCK] 근거 없는 공시·IR·뉴스 인과 단정
[BLOCK] 확인 전 헤드라인 숫자 재노출
[BLOCK] Telegram max_parts 초과
[BLOCK] source_refs 없음
[BLOCK] analyst_take 없음
[BLOCK] 구독자 문장에 “데이터 없음” 직접 노출
[BLOCK] 구독자 문장에 “확인 필요” 라벨 반복 노출
```

정규 브리핑에서 BLOCK이 발생하면 결방하지 않고 수정·재생성·문장 보정을 수행한다.  
비정규 브리핑에서 unresolved BLOCK이 남아 있으면 발송하지 않는다.

---

## 3-1. Issue Code Catalog

운영 14종 검수 케이스와 구현은 다음 issue code를 우선 사용한다.

| code | severity | 의미 |
|---|---|---|
| `missing_source_refs` | block | `source_refs`가 없거나 빈 배열 |
| `missing_analyst_take` | block | `analyst_take`가 없거나 핵심 필드가 비어 있음 |
| `unsupported_numbers` | block | 입력 또는 `evidence_pack`에 없는 숫자 사용 |
| `buy_sell_recommendation` | block | 매수/매도 추천처럼 보이는 표현 |
| `price_target_or_stop_loss` | block | 목표가 또는 손절가 표현 |
| `telegram_max_parts_exceeded` | block | 브리핑 유형별 `max_parts` 초과 |
| `unverified_assertion` | block | 공식 확인 없는 뉴스를 단정 |
| `unsupported_event_causality` | block | `judgment_refs` 근거 없이 공시·IR·뉴스와 시장 구조의 인과를 단정 |
| `unconfirmed_headline_numeric_replay` | block | `needs_confirmation` 헤드라인의 숫자와 문맥을 최종 문장에 재노출 |
| `raw_needs_confirmation_label` | block | 구독자 문장에 “확인 필요” 라벨 직접 노출 |
| `raw_data_gap_label` | block | 구독자 문장에 “데이터 없음/자료 없음” 직접 노출 |
| `template_like_output` | warn | 고정 템플릿처럼 보이는 출력 |
| `repeated_section_pattern` | warn | 섹션별 동일 문장 구조 반복 |
| `weak_analyst_take` | warn | 전문가 판단 부족 |
| `needs_confirmation_rewrite_weak` | warn | 확인 필요 상태의 전문 문장 변환 부족 |
| `source_tier_unrated_fixture` | warn | fixture 샘플 소스가 실제 운영 소스가 아님 |
| `professional_quality_below_threshold` | warn | `professional_quality.score`가 88점 미만 |
| `weak_core_conclusion` | warn | 초반 핵심 결론이 약함 |
| `no_market_character` | warn | 시장 성격 규정이 일반적이거나 약함 |
| `no_liquidity_quality_view` | warn | 수급의 질 평가가 부족 |
| `no_turnover_view` | warn | 거래대금 위치 해석이 부족 |
| `no_program_trade_view` | warn | 프로그램 매매 해석이 부족 |
| `no_morning_flow_persistence` | warn | 오후 브리핑에서 오전 시나리오 유효성 검증이 부족 |
| `no_turnover_expansion_view` | warn | 오후 브리핑에서 거래대금 확산·둔화 판단이 부족 |
| `weak_industry_linkage` | warn | 산업·공급망·CAPEX 연결이 약함 |
| `generic_risk_comment` | warn | 리스크가 일반론에 머묾 |
| `missing_judgment_refs` | warn | 핵심 판단과 근거 데이터 연결이 부족 |
| `low_telegram_density` | warn | Telegram 문장 정보 밀도가 낮음 |
| `news_summary_dominant` | warn | 뉴스 요약이 수급 해석보다 앞섬 |
| `weak_evidence_to_judgment` | warn | 근거에서 판단으로 이어지는 연결이 약함 |
| `weak_checkpoints` | warn | 오후/마감까지 볼 체크포인트가 구체적이지 않음 |
| `missing_master_context` | warn | 최종 작성 기준이 되는 마스터 컨텍스트 누락 |
| `missing_event_clusters` | warn | 사건 단위 클러스터링 산출물 누락 |
| `cluster_score_without_rationale` | warn | 클러스터 영향도 점수의 근거 설명 누락 |
| `missing_analyst_memo` | warn | 최종 작성 전 애널리스트 메모 누락 |
| `final_text_too_json_like` | warn | 최종 발송문이 JSON 라벨 또는 템플릿 복붙처럼 보임 |
| `wrong_final_prompt_for_briefing` | warn | 브리핑 유형별 최종 작성 프롬프트 불일치 |

정규 브리핑의 BLOCK은 `repair_then_send`로 이어진다.  
비정규 시간외 브리핑의 unresolved BLOCK은 `do_not_send`로 이어진다.

Telegram live sender는 `repair_then_send` 상태의 원문을 그대로 발송하지 않는다.  
정규 브리핑에서 이 상태가 남으면 `TELEGRAM_DELIVERY_CONTRACT.md` 기준으로 `repair_required` manifest를 남기고 보정 루프 대상으로 돌린다.

---

# 4. 경고 조건

```text
[WARN] 리스크 섹션 없음
[WARN] 수급 해석 없음
[WARN] 거래대금 언급 없음
[WARN] 같은 표현 반복
[WARN] 확인 필요 상태의 전문 문장 변환 부족
[WARN] 섹터 우선순위 불명확
[WARN] template_like_output
[WARN] repeated_section_pattern
[WARN] weak_analyst_take
[WARN] generic_risk_comment
[WARN] no_market_character
[WARN] no_liquidity_quality_view
[WARN] no_morning_flow_persistence
[WARN] no_turnover_expansion_view
[WARN] missing_master_context
[WARN] missing_event_clusters
[WARN] cluster_score_without_rationale
[WARN] missing_analyst_memo
[WARN] final_text_too_json_like
[WARN] wrong_final_prompt_for_briefing
```

---

# 5. template_like_output 검사

다음 패턴이 많으면 template_like_output으로 표시한다.

```text
- “확인 필요” 또는 “데이터 없음” 같은 라벨을 반복하고 구체적 판단이 없음
- 모든 섹션이 같은 문장 구조
- “긍정/부정/중립”만 있고 이유가 없음
- 매일 같은 한줄 결론
- 데이터가 달라도 동일한 리스크 문구
- 섹터별 코멘트가 모두 같은 형식
```

---

# 6. analyst_take 검사

`analyst_take`는 다음을 포함해야 한다.

```text
[ ] market_character
[ ] core_judgment
[ ] why_now 또는 what_changed
[ ] what_to_watch
[ ] risk_case
```

정규 브리핑은 공통 완료 기준으로 다음도 필요하다.

```text
[ ] 핵심 판단
[ ] 근거
[ ] 시나리오
[ ] 다음 체크포인트
```

오전/장마감/주간/월간은 다음도 필요하다.

```text
[ ] base_case
[ ] risk_case
[ ] 수급의 질 또는 산업 사이클 판단
```

---

# 7. 점수 기준

```text
95~100: 자동 발송 가능
85~94: 발송 가능, 운영자 리뷰 권장
70~84: review_needed
69 이하: blocked
```

정규 브리핑은 점수가 낮아도 결방하지 않는다.  
비정규 브리핑은 `Quality Score >= 85`를 발송 기준으로 사용한다.

Phase 2A부터 `quality_score`는 안전 점수와 전문 품질 점수 중 더 낮은 쪽을 반영한다.

```text
quality_score = min(safety_quality_score, professional_quality.score)
```

`professional_quality.score` 운영 기준:

```text
88점 이상 + issue_codes 없음: 전문 품질 통과
88점 미만 또는 issue_codes 있음: 전문 문장 보정 대상
```

BLOCK 이슈가 있으면 안전 이슈를 우선 노출한다.  
전문 품질 약점은 `professional_quality.issue_codes` 안에 보존한다.

## 감점 기준

```text
Critical issue: -25
Warning issue: -8
Template-like issue: -10
Weak analyst_take: -12
Missing liquidity quality: -10
Generic risk only: -8
Raw data gap label: -12
Raw needs confirmation label: -12
```

## 7-1. Phase 2A 전문 품질 평가

`quality_review.professional_quality`는 다음을 포함한다.

```text
rubric_version
threshold
score
passed
dimensions
issue_codes
rewrite_targets
evidence_trace
reviewer_contract
```

리뷰 모델 또는 결정론 평가기는 `schemas/analyst-review.schema.json`에 맞춰 `analyst_review.json`을 생성한다.

재작성 지시는 사실 변경이 아니라 문장과 해석 보정만 허용한다.

```text
- analyst_take
- narrative_blocks
- telegram.parts
- risk_notes
- judgment_refs
```

---

# 8. 브리핑별 필수 조건

## 공통 정규 브리핑

```text
- 핵심 판단
- 근거
- 시나리오
- 다음 체크포인트
- analyst_take
- narrative_blocks
```

## 오전

```text
- 전날 장마감 후 주요 뉴스
- 미국장
- 경제지표
- 빅테크
- 국제정세
- 한국장 출발 방향
- opening_30min_check
```

## 오전장중

```text
- 첫 5줄 안에 장중 결론
- 거래대금
- 외국인/기관
- 프로그램 매매
- 주도 섹터
- 다음 확인 포인트
- analyst_take.liquidity_quality
```

## 오후

```text
- 오전 시나리오 검증
- 오전장 요약
- 실제 수급과 거래대금
- 오후장과 장마감까지의 시나리오
- 다음 체크포인트
- analyst_take.morning_flow_persistence
- analyst_take.turnover_expansion_view
- analyst_take.afternoon_strategy_points
```

## 오후장중

```text
- 오후 수급 유지 여부
- 프로그램 매매 변화
- 주도 섹터 지속성
- 장마감 전 변곡 가능성
- 다음 체크포인트
```

## 장마감

```text
- 오늘 시장 전체 정리
- 최종 수급
- 거래대금
- 섹터 구조
- 다음 거래일 체크포인트
- analyst_take.liquidity_quality
- analyst_take.sector_rotation_view
```

## 주말뉴스

```text
- 주말~휴장일 주요 뉴스
- 국제정세
- 월요일 장전 관점
- 국내장 연결 가능성
- 다음 체크포인트
```

## 시간외

```text
- 발송 트리거 존재
- 정규장 이후 공시/실적/NXT 시간외 거래
- 미국 선물
- 환율/금리/원자재
- 지정학 이슈
- 내일 전략 변화 가능성
- Quality Score >= 85
- unresolved BLOCK 없음
```

## 주간 전략 리포트

```text
- KOSPI/KOSDAQ 주간 등락률
- 거래대금 변화
- 섹터 상승/하락 순위
- 종목 TOP/BOTTOM
- 외국인·기관 동반 순매수
- ETF 유입/유출
- PDF 링크/첨부
- analyst_take.sector_rotation_view
```

## 월간 전략 리포트

```text
- 월간 지수/섹터/테마 성과
- 산업 사이클 판단
- 핵심 산업 추적
- 월간 누적 수급
- ETF 변화
- 1일/3일/5일 성과 검증
- 리스크 시나리오
- PDF 링크/첨부
- analyst_take.industry_cycle_view
```

---

# 9. 최종 원칙

Quality Gate는 위험한 표현만 차단하지 않는다.  
좋은 브리핑인지도 검사한다.

```text
정규 브리핑은 결방하지 않는다.
비정규 브리핑은 기준을 충족할 때만 발송한다.
안전하지만 지루한 브리핑은 100점이 아니다.
구조는 안정적이고, 문장은 전문가처럼 살아 있어야 한다.
```

실제 Telegram 발송 판단과 manifest 기준은 `TELEGRAM_DELIVERY_CONTRACT.md`를 따른다.
