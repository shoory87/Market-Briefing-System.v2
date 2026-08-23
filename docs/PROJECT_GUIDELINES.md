# PROJECT_GUIDELINES.md

이 문서는 투자 브리핑 시스템 V2의 최상위 프로젝트 가이드라인이다.

구현 중 문서와 코드가 충돌하면 아래 우선순위를 따른다.

```text
1. DATA_CONTRACT.md
2. ANALYST_NARRATIVE_CONTRACT.md
3. BRIEFING_OUTPUT_CONTRACT.md
4. QUALITY_GATE.md
5. TELEGRAM_DELIVERY_CONTRACT.md
6. schemas/*.schema.json
```

## 프로젝트 목적

국내 투자자와 구독자에게 전문 애널리스트 수준의 투자 브리핑을 제공한다.

브리핑은 뉴스 요약이 아니다. 시장을 움직이는 자금 흐름, 거래대금, ETF/테마 수급, 프로그램 매매, 공시와 매크로 이벤트를 연결해 "현재 시장이 무엇을 가격에 반영하고 있는지"를 설명해야 한다.

## 핵심 원칙

```text
구조는 JSON으로 안정화한다.
문장은 전문 애널리스트 리포트처럼 작성한다.
JSON 결과를 최종 발송문으로 취급하지 않는다.
최종 발송문은 final_briefing.parts에서 별도 작성한다.
```

필수 흐름:

```text
뉴스/공시/지표 수집
-> 중복 제거와 팩트 정리
-> 사건 단위 클러스터링
-> 클러스터별 투자 영향도 평가
-> analyst_memo 생성
-> briefing type별 final_briefing 작성
-> Quality Gate와 analyst_review 검수
-> Telegram preview/dry_run/live 발송
```

## 금지 범위

아래 내용은 만들지 않는다.

```text
- 자동매매
- 매수/매도 추천
- 목표가/손절가
- 포트폴리오 비중 지시
- 입력 또는 evidence_pack에 없는 숫자 생성
- 공식 확인 없는 뉴스를 확정 사실처럼 단정
- 기사 전문 크롤링, paywall 우회, 로그인 세션 재사용, 비공개 API 역공학
```

구독자 문장에는 다음 라벨을 직접 노출하지 않는다.

```text
확인 필요
데이터 없음
자료 없음
확인 불가
```

내부 JSON에서는 `needs_confirmation`, `source_gap`, `planned`, `missing_secret` 같은 상태를 기록할 수 있다. 다만 최종 발송문은 전문적인 관찰 문장으로 바꿔 쓴다.

## 데이터 해석 우선순위

뉴스보다 다음 데이터를 우선 해석한다.

```text
1. 수급의 질
2. 거래대금과 회전율
3. ETF/테마 자금 흐름
4. 프로그램 매매
5. 공시와 실적
6. 환율, 금리, 원자재, 미국장, 매크로 지표
7. 뉴스와 지정학 이벤트
```

뉴스는 먼저 사건 단위로 묶고, 그 사건이 수급과 가격 구조를 실제로 바꾸는지 판단한다.

## 브리핑 운영 범위

정규 브리핑은 고정 발송 대상으로 설계한다.

```text
morning_briefing
morning_intraday_briefing
afternoon_briefing
afternoon_intraday_briefing
closing_briefing
weekend_news_briefing
weekly_strategy_report
monthly_strategy_report
```

비정규 브리핑은 조건부 발송이다.

```text
after_hours_briefing
```

정규 브리핑은 품질 경고가 있어도 결방하지 않는다. 단, BLOCK 또는 `repair_then_send` 상태면 그대로 발송하지 않고 보정 루프를 거친 뒤 발송 후보로 올린다.

시간외 브리핑은 트리거가 없거나 품질 기준을 충족하지 못하면 `do_not_send`로 처리한다.

## 발송 시간

모든 시간은 `Asia/Seoul` KST 기준이며, 데이터 컷오프는 발송 10분 전이다. 상세 기준은 `docs/DELIVERY_SCHEDULE.md`를 따른다.

## 품질 기준

최소 품질 기준:

```text
quality_score >= 85
professional_quality.score >= 88
professional_quality.issue_codes == []
Telegram parts <= briefing별 max_parts
```

전문 품질 검수는 다음을 본다.

```text
- 첫 부분에서 시장 성격이 보이는가
- 수급의 질과 거래대금 해석이 있는가
- ETF/테마/프로그램 매매 해석이 있는가
- 왜 지금 중요한지 설명하는가
- 오후/마감/다음 거래일 체크포인트가 구체적인가
- 리스크 균형이 있는가
- 템플릿 반복 문장처럼 보이지 않는가
```

## Phase 15I pre-live security gate

Broad scheduled Telegram live can be considered only after all conditions below
are true:

```text
1. Phase 15H strict-after-window verification is PASS.
2. Phase 15I pre-live security gate is PASS.
3. secret_finding_count is 0.
4. The operator explicitly approves the broad scheduled live transition.
5. Cloud Run Jobs are deliberately redeployed with TELEGRAM_MODE=live.
```

Until then, scheduled jobs remain in `TELEGRAM_MODE=dry_run`. Limited smoke
tests do not imply broad scheduled live approval.

## Telegram 운영 원칙

Telegram sender는 문장을 새로 쓰지 않는다. `final_briefing.parts`를 그대로 payload로 만든다.

```text
preview: API 호출 없음
dry_run: API 호출 없음, manifest 생성
live: 명시적 확인과 secret 필요
```

Cloud Run scheduled live 발송은 GCS durable output/idempotency 검증 후에도,
제한된 live smoke와 duplicate blocking 확인 전까지는 열지 않는다.

현재 운영 전환 순서:

```text
1. Cloud Run Job dry-run 배포
2. Cloud Scheduler dry-run 등록
3. GCS 기반 durable output + idempotency 구현
4. 제한된 Telegram live scheduled smoke
5. GCS idempotency duplicate blocking 확인
6. Scheduler resume 및 실제 운영 전환
```

Phase 15H 기준으로 Scheduler dry-run resume, 첫-window 모니터링 플랜, downloaded
manifest 검증기가 준비되었다. 현재 Scheduler는 ENABLED지만 Cloud Run Jobs는
`TELEGRAM_MODE=dry_run`을 유지한다. 2026-06-14 scheduled dry-run window 이후
Phase 15H verifier가 PASS해야 하며, 별도 승인 전까지 broad scheduled Telegram
live 전환은 열지 않는다.
