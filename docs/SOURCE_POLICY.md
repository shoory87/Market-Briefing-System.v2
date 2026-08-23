# SOURCE_POLICY.md

이 문서는 투자 브리핑 시스템 V2의 출처 신뢰도, 확인 필요 처리, 뉴스 수집 제한을 정의한다.

## 1. 출처 우선순위

### S급: 확정 근거

- DART, SEC, 한국거래소, 정부기관, 중앙은행, 공공기관 공식 API/웹페이지
- 기업 IR, 실적 발표 자료, 컨퍼런스콜, Investor Presentation
- KIS 등 공식 조회 API에서 받은 시세/시장 데이터
- FRED, BLS, ECOS 등 공식 매크로 데이터

S급 출처의 응답 안에 명시된 값만 `confirmed`로 쓴다. 공식 페이지를 열었다는 사실만으로 숫자나 결론을 만들지 않는다.

### A급: 고신뢰 보조 출처

- Reuters Connect, Bloomberg Event-Driven Feeds, FT/WSJ 계약형 피드
- 공식 RSS 또는 공식 공개 feed가 제공되는 고신뢰 경제·금융 언론
- 공식 보도자료 페이지

계약형 피드는 계약·권한이 없으면 `licensed_required`로 남기고 수집하지 않는다.

#### 계약형 피드의 비차단 정책

`licensed_news_feeds:licensed_required`는 기본 무료 운영에서 정상적인 정책 상태다.

- 계약 전에는 수집하지 않고, 기사·숫자·사실을 추정하지 않는다.
- 기본 Phase 10/11 report를 `NEEDS_REVIEW`로 낮추는 source gap으로 보지 않는다.
- `phase12_required`를 만들지 않는다.
- 계약이 체결되면 별도 onboarding 작업에서 `licensed_api` collector, 보관 범위, 재배포 제한을 다시 확정한다.

이 예외는 `licensed_news_feeds`의 `licensed_required` 상태에만 적용한다. `missing_secret`, `source_error`, `planned` 등 다른 수집 공백은 기존처럼 source gap으로 분류한다.

### B급: 사건 발견 출처

- Naver Search News API
- Google News RSS
- 국내 주요 언론 RSS
- CNBC, Nikkei Asia 등 공개 RSS가 확인되는 해외 고신뢰 매체

B급 뉴스는 사건 발견과 클러스터링에 쓴다. 단독으로 공식 확정 근거가 되지 않으며 기본 `verification_status`는 `needs_confirmation`이다.

### 낮은 비중 또는 제외

- SNS, 커뮤니티, 루머, 조회수 중심 기사
- 출처가 불명확한 단독 보도
- 유료벽 우회, 로그인 세션 재사용, 비공개 API 역공학이 필요한 자료
- 기사 전문 무단 저장 또는 재배포가 필요한 수집 방식

## 2. 국내 주요 언론 범위

국내 주요 언론은 다음을 기본 allowlist로 둔다.

- 연합뉴스, 뉴스1, 뉴시스
- 한국경제, 매일경제, 서울경제, 이데일리, 머니투데이, 아시아경제, 조선비즈
- 조선일보, 중앙일보, 동아일보, 한겨레, 경향신문, 한국일보
- KBS, MBC, SBS, YTN, JTBC

투자 브리핑에는 경제, 증권, 정책, 국제, 산업 기사만 우선 반영한다.

## 3. 해외 고신뢰 언론 범위

해외 고신뢰 언론은 다음을 기본 allowlist로 둔다.

- Reuters, Bloomberg, CNBC, The Wall Street Journal, Financial Times, Nikkei Asia
- AP, BBC, The Economist

Reuters/Bloomberg/FT/WSJ는 무료 공개 RSS/API가 불안정하거나 계약형 성격이 강하므로 Google News RSS 또는 계약형 placeholder로 우선 관리한다.

## 4. 확인 필요 처리

공식 확인 없는 뉴스는 내부 JSON에서 `needs_confirmation`으로 남긴다.

구독자에게는 다음 표현을 직접 노출하지 않는다.

```text
확인 필요
데이터 없음
자료 없음
```

최종 브리핑에서는 전문 애널리스트 톤으로 풀어 쓴다.

```text
아직 공식 공시로 확정된 사안은 아니지만, 관련 보도와 수급 반응이 같은 방향을 가리키는지 확인할 필요가 있습니다.
현재 확인 가능한 근거는 제한적이므로, 후속 공시와 거래대금 반응을 함께 봐야 합니다.
```

## 5. 수집 제한

- RSS, Google News RSS, Naver News API는 제목, 요약, 링크, 발행시각만 저장한다.
- 기사 전문을 크롤링하거나 paywall을 우회하지 않는다.
- 없는 숫자, 없는 사실, 출처 없는 결론을 생성하지 않는다.
- 뉴스는 개별 점수화보다 먼저 사건 단위로 클러스터링한다.
- 공식 공시, 기관 데이터, 거래소 데이터, 기업 IR과 교차 확인되면 클러스터 단위 신뢰도를 올린다.
