# Phase 15AU: Closing Source Completeness

## 목적

Phase 15AT는 근거 없는 투자자·프로그램 방향을 차단했지만, KRX 공식 페이지 collector는 `availability_snapshot_only`여서 실제 방향값을 제공하지 못했다.

Phase 15AU는 비공개 KRX API를 추정하지 않고 공식 조회 전용 데이터로 장마감 수급 근거를 보강한다.

```text
KRX 공개 Open API 범위 존중
-> KIS 공식 read-only 투자자/프로그램 조회
-> explicit field mapping
-> verified_facts
-> closing source-lock
```

## 공식 소스 경계

KRX 공개 Open API 서비스 목록은 지수, 주식 일별매매정보, ETF 일별매매정보 등을 제공한다. 투자자별 수급과 프로그램 매매 방향은 공개 목록에 없는 항목이므로 비공개 endpoint 역공학이나 자동 다운로드 우회를 하지 않는다.

- KRX Open API 서비스 목록: <https://openapi.krx.co.kr/contents/OPP/INFO/service/OPPINFO004.cmd>
- KIS 공식 샘플 저장소: <https://github.com/koreainvestment/open-trading-api>
- KIS 시장별 투자자매매동향(일별): `inquire-investor-daily-by-market`
- KIS 프로그램매매 종합현황(시간): `comp-program-trade-today`

KIS는 시세분석 조회 endpoint만 사용한다. 주문, 계좌, 포트폴리오, 자동매매 endpoint는 구현하지 않는다.

## 구현

### Collector

새 source ID:

```text
kis_market_liquidity
```

적용 대상은 우선 `closing_briefing` 한 종류로 제한한다.

수집 항목:

```text
KOSPI/KOSDAQ 외국인 순매수 대금
KOSPI/KOSDAQ 기관 순매수 대금
KOSPI/KOSDAQ 개인 순매수 대금
KOSPI/KOSDAQ 금융투자 순매수 대금
KOSPI/KOSDAQ 기금 순매수 대금
KOSPI/KOSDAQ 프로그램 순매수 대금
```

KIS 응답 필드의 금액 단위는 registry의 `amount_multiplier_krw=1000000`으로 명시적으로 변환한다. 각 record에는 다음 감사 필드를 보존한다.

```text
provider_field
provider_value
amount_multiplier_krw
net_buy_krw
source_id
verification_status
```

### Evidence Pack

KIS structured record는 Phase 8 dataset mapping을 거쳐 다음 경로로 승격한다.

```text
raw_data.liquidity_snapshot.foreign_flow
raw_data.liquidity_snapshot.institution_flow
raw_data.liquidity_snapshot.individual_flow
raw_data.liquidity_snapshot.financial_investment_flow
raw_data.liquidity_snapshot.fund_flow
raw_data.liquidity_snapshot.program_trade
```

출처가 있고 `verification_status=confirmed`인 값만 `verified_facts`가 된다. KOSDAQ 기관·프로그램 fact도 별도 보존한다.

ETF 순유입·순유출은 가격, 거래량, 거래대금과 구분한다. `etf_theme_flows[].net_flow_krw`가 명시되고 source와 confirmed 상태가 있을 때만 ETF 방향 근거가 된다.

### Quality Gate

closing source-lock 축:

```text
외국인
기관
개인
금융투자/증권사
기금/연기금
프로그램
ETF/테마 순유입·순유출
```

근거가 없거나 verified direction과 반대인 문장은 `unsupported_liquidity_direction` BLOCK이다. 정규 브리핑 delivery decision은 `repair_then_send`를 유지한다.

## 실제 Source-only Smoke

실행 범위:

```text
source: kis_market_liquidity only
as_of_kst: 2026-07-10 16:10
LLM API: not called
Telegram API: not called
Cloud API: not called
```

결과:

```text
status: collected
record_count: 12
mapped_record_count: 12
verified_fact_count: 8
verified data refs: 12
source tiers: A only
```

산출물:

```text
outputs/phase15au_kis_source_smoke/2026-07-10/kis_market_liquidity.json
outputs/phase15au_kis_source_smoke/2026-07-10/mapped_raw_data.json
outputs/phase15au_kis_source_smoke/2026-07-10/evidence_pack.json
```

첫 smoke는 공식 프로그램 API의 빈 선택 필드 누락으로 `OPSQ2001`을 반환했다. 공식 KIS 샘플과 동일하게 `FID_SCTN_CLS_CODE`, `FID_INPUT_ISCD`, `FID_COND_MRKT_DIV_CODE1`, `FID_INPUT_HOUR_1`을 빈 값으로 전달하도록 수정했다.

시간형 투자자 API의 KOSDAQ 값이 0으로 반환되어 closing collector는 날짜가 명시되는 일별 API로 교체했다. 일별 API 재검증에서 KOSPI와 KOSDAQ 모두 정상 값을 반환했다.

## 검증

```text
python -m unittest: 361/361 OK
python -m market_briefing validate-samples: OK
python -m market_briefing eval-report: 70/70
python -m market_briefing collector-secrets --env-file .env: 21/21 ready
new Python no-excuse rules: no violations
closing sample CLI: quality 94 / professional 100 / evidence_match true
```

## 2026-07-11 Fix Pack

코드 리뷰에서 확인된 수급 신뢰 경계를 다음과 같이 보강했다.

```text
- 외국인/기관/프로그램도 source_id + verification_status=confirmed가 있어야 verified_facts로 승격
- comp-program-trade-today는 요청일과 현재 KST 날짜가 같을 때만 호출
- retrieved_at은 실제 KST 수집 시각, 투자자 published_at은 조회 거래일로 기록
- KIS registry는 KOSPI/KOSDAQ 및 공식 필수 파라미터를 로드 시점에 검증
- 12개 예상 레코드 중 하나라도 빠지면 partial success 대신 source_error
- source-lock은 쉼표 단위 절, 주체에 가장 가까운 방향 표현, 시장/ETF별 data_ref를 함께 비교
```

기존 9종 fixture의 기본 수급값에도 출처와 confirmed 상태를 명시했다. 2026-07-10 source-only smoke는 Fix Pack 이전의 실제 수집 근거로 보존하며, 2026-07-11은 비영업일이므로 당일 전용 프로그램 API를 다시 호출하지 않았다.

Fix Pack sample QA:

```text
output: outputs/phase15au_fix_pack_sample_qa/2026-06-04/closing_briefing
evidence_match: true
quality_score: 94
professional_quality_score: 100
delivery_decision: send
Telegram API call: false
```

## 현재 결정

```text
Phase 15AU local implementation: complete
Phase 15AU Fix Pack: complete
KIS source-only live smoke: PASS
Cloud Run deployment of Phase 15AU: not performed
closing source-enriched sample/live LLM dry-run: pending
closing Telegram live canary: NO-GO
broad scheduled Telegram live: NO-GO
```

## 다음 단계

Phase 15AV:

```text
1. Phase 15AU 이미지를 Cloud Run 9개 Job에 dry_run/budget2로 배포한다.
2. closing Job 하나에서 collector_mode=live, llm_mode=sample, telegram_mode=dry_run으로 source-enriched pipeline을 검증한다.
3. evidence_pack에 12개 KIS data ref가 유지되는지 확인한다.
4. 통과한 경우에만 provider-stable closing 단일 live-LLM dry-run을 budget 10으로 별도 승인한다.
5. Telegram live와 broad live는 계속 닫아 둔다.
```
