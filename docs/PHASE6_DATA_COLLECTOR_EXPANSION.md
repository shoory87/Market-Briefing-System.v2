# PHASE6_DATA_COLLECTOR_EXPANSION.md

## Phase 12 보강

Phase 6 collector 골격 중 세부 설정이 비어 있던 source를 Phase 12에서 보강했다.

```text
official_news_rss: BOK/FSC official RSS configured
bok_ecos: configured ECOS StatisticSearch series
data_go_kr_market_data: configured FSC stock price and KRX listed item endpoints
company_ir: multiple official IR webpage snapshots
sec_filings: SEC submissions API metadata collector
```

SEC collector는 filing body를 scrape하지 않고 submissions metadata만 `raw_data.events`로 정규화한다.

이 문서는 Phase 6 공식 데이터 collector 확장 기준을 정의한다.

## 1. 목표

Phase 6의 목표는 기존 `collect-sources` 골격을 실제 공식 제공처 수집 흐름으로 확장하는 것이다.

```text
공식 API / 공식 웹페이지 / RSS
→ raw source snapshot
→ raw_data 공통 그룹
→ evidence_pack 후보
→ event_clusters 후보
→ analyst_memo / final_briefing
```

이번 단계는 실제 Telegram 발송이나 Cloud Run 배포가 아니라, 로컬 CLI에서 공식 소스 수집 결과를 안전하게 기록하는 단계다.

## 2. 대상 제공처

Phase 6 source registry는 다음 제공처를 포함한다.

| 영역 | source_id | 상태 |
|---|---|---|
| 국내 공시 | `dart_disclosures` | live-ready |
| 국내 뉴스 | `naver_news_search` | live-ready |
| 공식 RSS | `official_news_rss` | parser-ready, feed URL 설정 필요 |
| 국내 시장 | `krx_market_snapshot` | 공식 페이지 snapshot-ready |
| 국내 수급 | `krx_investor_flow` | 공식 페이지 snapshot-ready |
| 프로그램 매매 | `krx_program_trade` | 공식 페이지 snapshot-ready |
| ETF/테마 | `krx_etf_theme_flow` | 공식 페이지 snapshot-ready |
| NXT 시간외 | `nxt_after_hours_delayed` | 공식 페이지 snapshot-ready |
| KIS 시세 | `kis_market_quote` | 조회 전용 live-ready |
| FRED | `fred_macro` | live-ready |
| BLS | `bls_macro` | live-ready, API key optional |
| Alpha Vantage | `alpha_vantage_global` | live-ready |
| ECOS | `bok_ecos` | collector-ready, series 설정 필요 |
| data.go.kr | `data_go_kr_market_data` | collector-ready, endpoint 설정 필요 |

KIS는 조회 전용 시세 API만 사용한다. 주문, 계좌, 자동매매 endpoint는 구현하지 않는다.

## 3. CLI

기본값은 안전한 planned 모드다.

```powershell
python -m market_briefing collect-sources --briefing-type morning_intraday_briefing
```

live mode는 공식 collector를 호출한다.

```powershell
python -m market_briefing collect-sources --briefing-type after_hours_briefing --collector-mode live
python -m market_briefing collect-sources --briefing-type morning_briefing --collector-mode live
python -m market_briefing collect-sources --briefing-type closing_briefing --collector-mode live
```

환경 파일을 명시할 수 있다.

```powershell
python -m market_briefing collect-sources --briefing-type morning_intraday_briefing --collector-mode live --env-file .env
```

## 4. 상태 계약

collector는 실패해도 없는 사실이나 숫자를 만들지 않는다.

| status | 의미 |
|---|---|
| `planned` | collector 또는 provider 세부 설정이 아직 실행 준비 전이다. |
| `collected` | 공식 소스 호출과 정규화가 완료됐다. |
| `missing_secret` | 필요한 key/token이 없다. |
| `source_error` | provider 장애, 제한, 네트워크 오류, 정규화 오류가 발생했다. |

`missing_secret`과 `source_error`는 브리핑 숫자 생성으로 이어지면 안 된다.

## 5. raw_data 정규화

provider별 결과는 다음 공통 그룹 중 하나에 들어간다.

```text
events
market_snapshot
liquidity_snapshot
after_hours_snapshot
macro_snapshot
```

모든 record는 가능한 경우 다음 필드를 보존한다.

```text
source_id
source_tier
retrieved_at
published_at
url
verification_status
```

Naver 뉴스는 공식 API로 수집하더라도 개별 보도 내용은 `needs_confirmation`으로 둔다.  
DART, FRED, BLS, ECOS 등 공식 데이터는 응답 원문에 있는 값만 `confirmed`로 둔다.

수집 run directory에는 다음 후보 산출물을 함께 생성한다.

```text
raw_data_candidate.json
collected_fixture_candidate.json
evidence_pack.json
event_clusters.json
```

이 산출물은 수집 결과가 Phase 5의 사건 클러스터링 계약까지 이어지는지 확인하기 위한 후보 산출물이다.  
최종 브리핑 작성과 Telegram 실제 발송은 별도 단계로 둔다.

Phase 7부터는 같은 run directory에 `briefing_input.json`을 추가 생성한다.  
`briefing_input.json`은 후보 산출물을 기존 `run` 파이프라인 입력 계약에 맞춰 승격한 정식 입력이다.

## 6. secret

`.env.example`, GitHub Secrets, GCP Secret Manager에서 사용하는 이름은 다음과 같다.

```text
DART_API_KEY
NAVER_CLIENT_ID
NAVER_CLIENT_SECRET
KRX_API_KEY
FRED_API_KEY
BLS_API_KEY
ALPHA_VANTAGE_API_KEY
ECOS_API_KEY
KIS_APP_KEY
KIS_APP_SECRET
KIS_ACCESS_TOKEN
DATA_GO_KR_SERVICE_KEY
COLLECTOR_TIMEOUT_SECONDS
```

`BLS_API_KEY`와 `KIS_ACCESS_TOKEN`은 선택값이다. `KIS_ACCESS_TOKEN`이 없으면 app key/secret으로 토큰 발급을 시도한다.

## 7. 검수 기준

```powershell
python -m unittest
python -m market_briefing validate-samples
python -m market_briefing eval-report
```

추가 검수:

```text
- key 누락은 CLI 실패가 아니라 missing_secret snapshot으로 남는다.
- provider별 mock 응답은 공통 raw_data 그룹으로 정규화된다.
- KIS collector는 quotations/inquire-price 계열 조회 전용 endpoint만 쓴다.
- RSS feed URL이 없으면 planned로 남는다.
- ECOS series와 data.go.kr endpoints가 없으면 planned로 남는다.
- collector 장애는 source_error로 남고, 새 숫자나 사실을 만들지 않는다.
- live/planned 수집 run directory에 `event_clusters.json` 후보 산출물이 생성된다.
```
---

## Phase 9A 뉴스 소스 보강

Phase 9A에서 Phase 6 collector 범위에 다음 뉴스 소스가 추가된다.

| 영역 | source_id | 상태 |
|---|---|---|
| 국내 주요 언론 RSS | `domestic_major_news_rss` | live-ready, 공식 RSS 확인분 우선 |
| 해외 고신뢰 공개 RSS | `global_high_trust_news_rss` | live-ready, CNBC/Nikkei Asia 등 공개 RSS |
| Google News RSS | `google_news_rss` | live-ready, 사건 발견 전용 |
| 계약형 프리미엄 뉴스 | `licensed_news_feeds` | `licensed_required` placeholder |

Naver News API, Google News RSS, 언론 RSS는 제목·요약·링크·발행시각만 저장한다. 기사 전문 저장, paywall 우회, 로그인 세션 재사용, 비공개 API 역공학은 금지한다.

`licensed_news_feeds`는 Reuters Connect, Bloomberg Event-Driven Feeds, FT/WSJ 계약형 피드를 위한 자리다. 계약 전에는 live mode에서도 수집하지 않고 `licensed_required` 상태만 기록한다.
