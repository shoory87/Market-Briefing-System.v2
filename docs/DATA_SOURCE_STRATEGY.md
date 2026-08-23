# DATA_SOURCE_STRATEGY.md

## Phase 12 Source Gap Update

Phase 12는 무료/공식 source 범위 안에서 세부 수집 매핑을 보완한다.

```text
official_news_rss -> BOK/FSC official RSS
bok_ecos -> ECOS configured StatisticSearch series
data_go_kr_market_data -> FSC stock price / KRX listed item OpenAPI
company_ir -> official IR webpage availability snapshots
sec_filings -> SEC submissions metadata from data.sec.gov
```

기사 전문, paywall, 로그인 세션, 비공개 API는 사용하지 않는다. 공식 페이지 snapshot만으로 숫자나 사실을 만들지 않는다.

이 문서는 투자 브리핑 시스템 V2의 데이터 제공처와 수집 방식을 정의한다.

코딩 전 완료 기준은 다음이다.

```text
무료/공식 우선
공식 API + 공식 웹페이지 + RSS 허용
운영 최적화 수집
비공식 우회, 로그인 우회, 유료벽 우회 금지
```

---

## 1. 데이터 전략

V2는 무료/공식 소스를 우선 사용한다.

```text
1. 공식 API
2. 공식 다운로드 파일
3. 공식 웹페이지
4. 공식 RSS 또는 공시 feed
5. 공식 확인 가능한 언론/거래소/기관 보도자료
```

유료 데이터 API는 초기 코딩 범위에 포함하지 않는다.  
단, 무료/공식 소스로 운영 품질이 부족하다는 반복 근거가 쌓이면 별도 ADR로 유료 보완 여부를 결정한다.

---

## 2. 수집 허용 범위

허용:

```text
- 공식 API 호출
- 공식 CSV/Excel/JSON 다운로드
- 공식 웹페이지 수집
- 공식 RSS 수집
- 공개 보도자료 페이지 수집
- 발송 시간에 필요한 범위의 캐시 기반 재수집
```

금지:

```text
- 로그인 우회
- 유료벽 우회
- 비공개 API 역공학
- 과도한 호출
- robots 또는 이용약관을 명백히 위반하는 수집
- 출처를 잃는 복사/재배포
```

운영 최적화 수집은 “무제한 수집”이 아니다.  
발송 시간과 데이터 컷오프에 필요한 범위 안에서 최신성과 안정성을 맞추는 방식이다.

---

## 3. 소스 우선순위

상세 소스 등급은 `SOURCE_POLICY.md`를 따른다.

최우선:

```text
DART
한국거래소
정부기관
중앙은행
기업 IR
실적발표 자료
컨퍼런스콜 자료
SEC
```

보조:

```text
공식 RSS
공식 보도자료
거래소/기관 공개 웹페이지
Reuters/Bloomberg 등 신뢰도 높은 뉴스
```

낮은 비중:

```text
SNS
커뮤니티
루머
조회수 중심 기사
공식 확인 없는 단독성 보도
```

---

## 4. 브리핑별 주요 입력

| 브리핑 | 핵심 데이터 |
|---|---|
| 오전 | 전일 장마감 후 뉴스, 미국장, 경제지표, 빅테크, 국제정세, 환율/금리/원자재 |
| 오전장중 | 지수, 거래대금, 외국인/기관, 프로그램 매매, ETF/테마 흐름, 장 초반 뉴스 |
| 오후 | 오전장 요약, 오전 시나리오 검증, 수급/거래대금 변화, 오후 체크포인트 |
| 오후장중 | 오후 수급 지속성, 프로그램 매매 변화, 장마감 전 섹터 주도력 |
| 장마감 | 최종 지수, 최종 수급, 거래대금, 섹터 구조, 다음 거래일 체크포인트 |
| 주말뉴스 | 휴장 중 국내외 주요 뉴스, 국제정세, 다음 영업일 연결 변수 |
| 주간 전략 리포트 | 주간 지수/섹터/거래대금/수급/ETF 흐름 |
| 월간 전략 리포트 | 월간 시장 구조, 산업 사이클, 누적 수급, 이벤트 성과 |
| 시간외 | 정규장 이후 공시, 실적, NXT 시간외, 미국 선물, 환율/금리/원자재, 지정학 |

---

## 5. 수집 방식

초기 Python CLI 단계:

```text
1. 설정 파일에서 수집 대상과 컷오프 시각 확인
2. 공식 API/RSS/웹페이지를 필요한 범위만 수집
3. raw_data로 저장
4. source_health 기록
5. evidence_pack 후보 생성
6. 컷오프 이후 데이터는 다음 회차 후보로 넘김
```

Phase 2B 데이터 수급 설정 골격:

```text
configs/source_registry.example.json
```

이 파일은 다음을 고정한다.

```text
- 공식 소스 ID
- source_tier
- access_method
- 브리핑별 요구 소스
- raw_data output_keys
- source_health 템플릿
```

확인 명령:

```powershell
python -m market_briefing source-plan --briefing-type afternoon_intraday_briefing
```

Phase 3 로컬 수집 골격:

```powershell
python -m market_briefing collect-sources --briefing-type after_hours_briefing --as-of-kst "2026-06-03 20:20"
```

생성 기준:

```text
collection_manifest.json
raw_data/{source_id}.json
```

`collection_manifest.json`은 브리핑 유형, 컷오프 시각, 공식 소스 목록, access_method, output_keys, source_health를 고정한다.  
`raw_data/{source_id}.json`은 실제 공식 API/RSS/웹페이지 커넥터를 붙이기 전의 로컬 snapshot 자리이며, `records`는 빈 배열로 둔다.  
이 snapshot은 숫자나 사실을 생성하지 않는다.

Phase 2B에서는 실제 네트워크 호출을 하지 않는다.  
실제 공식 API/RSS/웹페이지 collector 구현은 이 레지스트리를 기준으로 별도 단계에서 붙인다.

Phase 6 공식 collector 확장:

```powershell
python -m market_briefing collect-sources --briefing-type after_hours_briefing --collector-mode live
python -m market_briefing collect-sources --briefing-type morning_briefing --collector-mode live
python -m market_briefing collect-sources --briefing-type closing_briefing --collector-mode live
```

`--collector-mode` 기본값은 `planned`다.  
`live`에서는 가능한 공식 API/RSS/웹페이지를 호출하고, 실패나 키 누락은 다음 상태로 남긴다.

```text
planned
collected
missing_secret
source_error
```

Phase 6 대상 제공처:

```text
DART
Naver 뉴스 검색 API
공식 RSS
KRX 공식 페이지 / Open API 진입점
NXT 시간외 지연 데이터 공식 페이지
KIS 조회 전용 시세 API
FRED
BLS
Alpha Vantage
ECOS
data.go.kr
```

정규화 그룹:

```text
뉴스/공시: raw_data.events
시장/지수: raw_data.market_snapshot
수급/프로그램/ETF: raw_data.liquidity_snapshot
시간외: raw_data.after_hours_snapshot
매크로/글로벌: raw_data.macro_snapshot
```

수집 run directory는 다음 후보 산출물까지 생성한다.

```text
raw_data_candidate.json
collected_fixture_candidate.json
evidence_pack.json
event_clusters.json
briefing_input.json
```

`briefing_input.json`은 정식 run 파이프라인 입력이며, 세부 기준은 `PHASE7_COLLECTION_TO_BRIEFING_INPUT.md`를 따른다.

세부 기준은 `PHASE6_DATA_COLLECTOR_EXPANSION.md`를 따른다.

Phase 8 source별 데이터셋 매핑:

```text
configs/source_dataset_mapping.example.json
```

이 파일은 provider별 record type을 브리핑 입력의 세부 필드로 승격하는 기준을 정의한다.

```text
KIS market_quote -> market_snapshot.stock_quotes
FRED/BLS/Alpha/ECOS macro_observation -> macro_snapshot.metrics
KRX investor_flow/program_trade/etf_theme_flow -> liquidity_snapshot
NXT after_hours_quote/summary -> after_hours_snapshot
```

매핑은 `explicit_fields_only` 원칙을 따른다. 공식 웹페이지를 fetch했다는 기록만으로 지수, 수급, 거래대금 숫자를 만들지 않는다.

secret 준비 상태는 값 노출 없이 확인한다.

```powershell
python -m market_briefing collector-secrets --briefing-type morning_intraday_briefing --env-file .env
```

운영 단계:

```text
Cloud Scheduler
→ Cloud Run Job
→ 공식 소스 수집
→ GCS raw/archive 저장
→ Firestore 메타데이터/상태 저장
```

---

## 6. 데이터 품질 원칙

- `as_of_kst`는 데이터 컷오프 시각을 사용한다.
- `published_at`, `collected_at`, `retrieved_at`은 가능한 한 모두 남긴다.
- `source_refs`는 Structured Briefing까지 전달한다.
- 공식 확인 없는 항목은 내부에서 `needs_confirmation`으로 보존한다.

---

## Phase 9A 고신뢰 뉴스 소스 확장

Phase 9A는 무료로 가능한 최대 범위의 국내외 고신뢰 뉴스 소스를 live collector dry-run에 포함한다.

```text
domestic_major_news_rss
global_high_trust_news_rss
google_news_rss
licensed_news_feeds
```

국내 주요 언론과 해외 고신뢰 언론은 무료 공개 RSS, Naver News API, Google News RSS로 가능한 범위까지 수집한다. Reuters, Bloomberg, FT, WSJ처럼 계약형 피드 성격이 강한 소스는 registry에 포함하되, 계약 전에는 `licensed_required`로 기록한다. 이 상태는 기본 무료 운영의 실패가 아니며 Phase 10/11 report를 `NEEDS_REVIEW`로 낮추지 않는다. 계약형 피드는 계약 체결 전까지 수집하지 않고, 누락된 기사나 사실을 추정하지 않는다.

뉴스 수집은 제목, 요약, 링크, 발행시각만 저장한다. 기사 전문 수집, paywall 우회, 로그인 세션 재사용, 비공개 API 역공학은 금지한다.

Google News RSS와 Naver News API는 사건 발견용이며 기본 `needs_confirmation`으로 둔다. 최종 판단은 공시, 거래소, 기관, 기업 IR, 수급 데이터와 교차 확인한 뒤 클러스터 단위로 반영한다.
- 구독자 문장에는 “확인 필요”, “데이터 없음” 같은 라벨을 직접 노출하지 않는다.
- 입력 또는 `evidence_pack`에 없는 숫자는 만들지 않는다.

무계약 기사형 외신과 일반 뉴스의 노출 경계는 다음과 같이 고정한다.

```text
- headline_summary_link_only 입력은 사건 탐지와 클러스터링에만 사용한다.
- 같은 canonical event에 공시·당국·기업 IR 등 confirmed 입력이 있으면, 그 입력만 대표 제목과 구독자 출처로 사용한다.
- 허용된 대체 근거가 없으면 외신 제목·본문·링크·출처를 구독자용 source_refs에 넣지 않는다.
- 이 경우 브리핑은 원문을 재현하지 않고, 수급·거래대금·환율 등으로 확인할 시장 관찰 축만 제시한다.
```
