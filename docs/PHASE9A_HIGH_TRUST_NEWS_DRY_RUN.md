# PHASE9A_HIGH_TRUST_NEWS_DRY_RUN.md

이 문서는 Phase 9A 고신뢰 국내외 뉴스 소스 포함 live 데이터 dry-run 기준을 정의한다.

## 1. 목표

Phase 9A의 목표는 무료로 가능한 최대 범위의 고신뢰 뉴스 소스를 source registry와 live collector 흐름에 연결하는 것이다.

뉴스는 최종 판단의 단독 근거가 아니라 사건 발견, 중복 제거, 클러스터링, 공식 확인 대기 상태 관리에 사용한다.

## 2. 추가 source_id

```text
domestic_major_news_rss
global_high_trust_news_rss
google_news_rss
licensed_news_feeds
```

`domestic_major_news_rss`는 국내 주요 언론의 공식 RSS 중 확인된 공개 feed를 사용한다.  
`global_high_trust_news_rss`는 CNBC, Nikkei Asia 등 공개 RSS가 확인되는 해외 고신뢰 매체를 사용한다.  
`google_news_rss`는 Reuters, Bloomberg, CNBC, WSJ, FT, Nikkei Asia 및 국내 주요 언론을 사건 발견용으로 추적한다.  
`licensed_news_feeds`는 Reuters Connect, Bloomberg Event-Driven Feeds, FT/WSJ 계약형 피드의 placeholder이며 계약 없이는 수집하지 않는다.

## 3. 수집 정책

- RSS/Google News/Naver는 제목, 요약, 링크, 발행시각만 저장한다.
- 기사 전문 크롤링, 유료벽 우회, 로그인 세션 재사용, 비공개 API 역공학은 금지한다.
- Google News RSS와 Naver News API record는 기본 `needs_confirmation`이다.
- media RSS record도 공식 공시·기관 데이터와 교차 확인되기 전까지 단독 확정 근거로 쓰지 않는다.
- collector 장애나 feed 실패가 있더라도 없는 숫자나 사실을 추정하지 않는다.
- 일부 RSS feed가 실패해도 다른 feed 수집은 계속 진행한다.

## 4. 사건 클러스터링 기준

뉴스는 개별 점수화보다 먼저 사건 단위로 묶는다.

collector는 가능한 경우 `canonical_event_key`를 남기고, event clustering은 이 값을 우선 사용한다.  
Naver, Google News RSS, RSS에서 같은 사건이 들어오면 하나의 cluster로 묶은 뒤 클러스터 단위로 투자 영향도를 평가한다.

## 5. 상태 계약

```text
collected
planned
missing_secret
source_error
licensed_required
```

`licensed_required`는 계약형 뉴스 피드가 registry에는 포함되어 있으나 현재 무료 수집 대상이 아님을 뜻한다. 이 상태는 오류가 아니며, 수집하지 않은 기사나 숫자를 만들지 않는다.

## 6. 검증 명령

```powershell
python -m unittest
python -m market_briefing validate-samples
python -m market_briefing eval-report
python -m market_briefing collector-secrets --env-file .env
python -m market_briefing collect-sources --briefing-type morning_briefing --collector-mode live --env-file .env
python -m market_briefing collect-sources --briefing-type after_hours_briefing --collector-mode live --env-file .env
```

## 7. 참고 출처

- Nikkei Asia RSS: https://info.asia.nikkei.com/rss
- Reuters Connect: https://reutersagency.com/reuters-connect/preview-reuters-connect/
- Bloomberg Event-Driven Feeds: https://www.bloomberg.com/professional/products/data/enterprise-catalog/event-driven-feeds/
- 한국경제 RSS: https://www.hankyung.com/feed
- 매일경제 RSS: https://www.mk.co.kr/rss/

## 8. Fix Pack 및 Phase 9B dry-run 결과

Phase 9A Fix Pack에서 다음 운영 결함을 보강했다.

```text
[x] collect-sources 기본 as_of_kst를 현재 시각이 아니라 브리핑별 cutoff_time_kst로 설정
[x] Naver/Google News/RSS 뉴스 record에 브리핑별 recency window 적용
[x] RSS/뉴스 headline과 summary의 HTML entity 정리
[x] Alpha Vantage 요청 간격, per-run 요청 예산, 로컬 cache 적용
[x] KIS 조회용 access token 로컬 cache 적용
[x] KIS quote published_at을 provider 영업일/체결시각 우선으로 정규화
```

Phase 9B에서는 9개 브리핑 전체를 `collector-mode live`로 dry-run했다.

```text
output_dir: outputs/phase9b_live_fixpack
date_kst: 2026-06-07
result: 9개 briefing_input.json, evidence_pack.json, event_clusters.json 생성 완료
html_entity_scan: OK
artifact_secret_scan: OK
unit tests: 125 OK
eval-report: 70/70 passed
```

남은 planned/placeholder 항목은 의도된 미구현 또는 계약 필요 상태다.

```text
official_news_rss: feed 상세 URL 미확정
licensed_news_feeds: Reuters/Bloomberg/FT/WSJ 계약 전 licensed_required
bok_ecos: series 상세 매핑 필요
data_go_kr_market_data: endpoint 상세 매핑 필요
company_ir/sec_filings: 공식 URL registry 확정 필요
```
