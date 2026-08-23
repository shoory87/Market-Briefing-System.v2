# Subscriber Web Publishing Design

> Status: 사용자 최종 승인 완료 — 구현 계획 작성·실행 승인 상태 (배포·외부 공개는 별도 승인 게이트)
> Date: 2026-08-01 KST
> Scope: 설계만 수행. 코드 구현·배포·GCP mutation·외부 공개·결제·이메일/Telegram/채널 발송은 수행하지 않는다.

## 1. Decision Summary

Subscriber Web Publishing v1은 기존 관리자 Dashboard와 별도의 구독자 웹 전달 경계를 둔다.
구독자는 관리자가 Telegram 개인 메시지로 전달한 일회성 초대 링크를 사용해 30일 세션을
받는다. v1에서는 Telegram Bot, 이메일, Google 로그인, 결제, 자동 발송을 도입하지 않는다.

구독자 웹은 공개 미리보기와 보호된 전문을 서로 다른 host로 제공한다.

```text
public:  https://briefings.example.com
private: https://app.briefings.example.com
admin:   기존 IAP Dashboard origin
```

공개 미리보기는 승인된 제목·기준일·짧은 요약·브랜드 표지·투자 비권유 고지만
노출한다. 보호 영역은 승인된 주간·월간 브리핑의 전문 HTML과 immutable PDF를
제공한다. 구독자 아카이브는 최근 12개월이다.

기존 `publication_package.v1`, `final_briefing.parts`, 투자 비권유, IAP,
create-only audit, 최소권한, immutable storage, 외부 자동 게시 금지 경계를 보존한다.

## 2. Confirmed Decisions

| Area | v1 decision |
| --- | --- |
| Access model | 개인별 초대 링크 기반 접근 |
| Link delivery | 관리자가 링크를 복사해 Telegram 개인 메시지로 수동 전달 |
| Identity provider | v1은 Telegram ID를 저장하지 않음; Telegram은 전달 수단일 뿐 |
| Invite | 24시간 유효, 1회 사용, 소비 즉시 폐기 |
| Session | Secure/HttpOnly cookie, 30일 절대 만료, sliding renewal 없음 |
| Device policy | 기기 수 제한 없음; 개별 session revoke와 전체 revoke 지원 |
| Entitlement | 단일 이용권; 주간·월간·최근 12개월 아카이브 통합 |
| Content v1 | 주간 전략 리포트·월간 전략 리포트만 |
| Public preview | 제목·날짜·짧은 승인 요약·브랜드 표지·고지 |
| SEO | 공개 미리보기만 index; 보호 페이지 noindex/noarchive |
| Archive | 최근 12개월; 원본 immutable artifact는 별도 보존 |
| Withdrawal | 즉시 전문/PDF 차단, 철회 안내, 정정본 선택 링크 |
| HTML/PDF | 승인된 immutable HTML/PDF 모두 제공 |
| PDF watermark | 개인별 watermark 없음; 공통 재배포 금지 고지 |
| Audit | 관리자 원본 400일, 구독자 화면 read model 90일 |
| UX | 프리미엄 라이브러리 구조 + 잡지형 카드 시각 계층 |
| Accessibility | 웹 화면 WCAG 2.2 AA 목표; PDF는 동등 HTML 제공 |
| Publish | 관리자 명시 승인과 2단계 확인; 자동·예약 게시 없음 |

## 3. Goals

1. 구독자가 첫 화면에서 최신 주간·월간 브리핑과 읽을 순서를 즉시 이해한다.
2. 승인된 전문과 PDF를 원본 계약과 checksum을 보존한 상태로 제공한다.
3. 링크 탈취·session 탈취·무권한 접근·artifact 변조·감사 누락을 fail-closed로 막는다.
4. 관리자 IAP Dashboard, Telegram pipeline, Scheduler, LLM pipeline에 영향을 주지 않는다.
5. 향후 이메일 인증·Telegram 본인 연결·결제·일간 브리핑 확장을 막지 않는다.

## 4. Scope

### Included

- 관리자가 subscriber record와 1회용 invite를 생성하는 제어 흐름
- Telegram 개인 메시지 수동 전달을 전제로 한 초기 인증
- 30일 opaque session과 즉시 철회
- 공개 teaser, 구독자 library, 전문 reader, HTML/PDF download
- 주간·월간 issue와 최근 12개월 archive
- 승인·게시·정정·철회 release lifecycle
- public SEO/OG와 protected noindex 정책
- WCAG 2.2 AA 웹 접근성 기준
- 최소 수집 개인정보와 400/90일 감사 정책
- 보안 헤더·CSRF·rate limit·checksum·권한 검증
- 장애 주입·container smoke·브라우저·PDF 검증 기준

### Excluded

- 이 Goal에서의 코드 구현·배포·Cloud Run/GCP mutation
- 실제 Telegram API, Bot webhook, 이메일, SNS, 채널 발송
- 결제·환불·구독 상품·회원 등급
- 기존 9종 일간 브리핑의 subscriber web 제공
- 자동·예약 게시, 자동 SNS 공유, 자동 채널 게시
- 개인별 PDF watermark
- 댓글·커뮤니티·추천·소셜 기능
- 투자 성향 분석이나 개인화 투자 추천
- 매수·매도·목표가·손절가·포트폴리오 비중 지시

## 5. Non-negotiable Invariants

- 웹·HTML·PDF의 콘텐츠 기준은 `publication_package.v1`이다.
- Telegram 발송문의 유일한 직접 입력은 계속 `final_briefing.parts`이다.
- `final_briefing.parts`를 웹 전문으로 늘리거나 재작성하지 않는다.
- 내부 JSON·raw gap label·secret-like 값·로컬 경로를 구독자에게 노출하지 않는다.
- 기존 publication artifact는 덮어쓰지 않는다.
- QA 통과만으로 외부 게시하지 않는다.
- 게시 상태 변경은 관리자 명시 확인과 create-only audit 성공 경계를 따른다.
- 기존 관리자 Dashboard IAP 경계와 단일 관리자 정책을 약화시키지 않는다.
- Subscriber Web은 Firestore·GCS·audit 저장소 IAM을 직접 갖지 않는다.
- 보호 요청은 session·account·release·asset·audit 검증 중 하나라도 실패하면 bytes를 반환하지 않는다.
- 웹 장애·게시 실패가 Telegram·Scheduler·LLM·관리자 Dashboard를 변경하지 않는다.
- 실제 API key, cookie, token, `.env` 값은 문서·로그·artifact·커밋에 기록하지 않는다.

## 6. Current Repository Compatibility

현재 구현과의 호환성 검토 결과:

- [publication_worker.py](../../../market_briefing/publication_worker.py)는 현재
  immutable manifest를 `QA_PASS`로 생성한다.
- [PHASE20_DASHBOARD_PUBLICATION_FOUNDATION.md](../../PHASE20_DASHBOARD_PUBLICATION_FOUNDATION.md)는
  Phase A가 로컬·container 검증과 관리자 preview/download만 수행하며,
  외부 publication·GCP mutation·Telegram API call이 0임을 기록한다.
- 현재 Dashboard repository는 `QA_PASS`와 `APPROVED`를 download eligible로
  볼 수 있지만, subscriber web은 별도 채널 승인까지 요구한다.
- 따라서 immutable manifest를 사후 `APPROVED` 또는 `PUBLISHED`로 덮어쓰지 않는다.
  아래의 channel approval sidecar와 mutable release registry로 외부 게시 상태를 분리한다.

## 7. Approved Architecture

### 7.1 Logical services

```mermaid
flowchart TB
    ADMIN["기존 IAP Dashboard"] -->|관리자 검증 actor| CORE["Private Subscriber Core"]
    USER["방문자·구독자"] --> LB["External HTTPS LB · Cloud Armor"]
    LB --> WEB["Public Subscriber Web"]
    WEB -->|Google-signed service ID token| CORE
    CORE --> DB["전용 Firestore Database"]
    CORE --> GCS["Immutable Publication GCS"]
    CORE --> AUDIT["Create-only Audit GCS"]
```

### 7.2 Public Subscriber Web

담당:

- public teaser와 SEO route
- protected library와 reader UI
- session cookie 수신·전달
- Core가 허용한 HTML/PDF 응답의 header·rendering
- responsive UI, accessibility, no-store 정책

갖지 않는 권한:

- Firestore IAM
- publication GCS IAM
- audit GCS IAM
- session/invite HMAC secret
- 관리자·게시·철회 권한

### 7.3 Private Subscriber Core

유일한 데이터·권한·콘텐츠 검증 지점이다.

- subscriber·invite·session·access expiry 검증
- `publication_package.v1`·manifest·asset checksum 검증
- channel approval·release 상태 관리
- 관리자 승인·게시·철회 endpoint
- access audit 성공 후 보호 bytes 반환
- 활동 read model 생성
- 호출 서비스 계정과 endpoint 조합 검증

Core는 `allUsers` invoker를 허용하지 않는다. Dashboard와 Web만 service-to-service
OIDC ID token으로 호출한다. Dashboard에서 검증한 IAP actor는 Core에 별도 actor
필드로 전달하며 IAP assertion 자체를 공개 경계로 전달하지 않는다.

### 7.4 Network boundary

- Web은 External HTTPS Load Balancer 뒤에 둔다.
- Cloud Run ingress는 `internal-and-cloud-load-balancing`으로 제한한다.
- 기본 `run.app` URL은 비활성화한다.
- Core는 공개 Load Balancer routing에서 제외한다.
- `briefings`와 `app.briefings`는 서로 다른 host이며 cookie를 공유하지 않는다.
- HSTS preload는 모든 관련 host의 HTTPS 검증 뒤 별도 승인한다.

Cloud Run은 Load Balancer 경로만 허용하고 기본 URL을 비활성화할 수 있다.

### 7.5 Rejected alternatives

1. **정적 teaser + 동적 전문**: SEO와 속도는 좋지만 철회·정정 cache invalidation과
   렌더링 경로가 이중화된다. 향후 최적화 단계로 남긴다.
2. **GCS signed URL 중심**: 구현은 단순하지만 개인 session, 즉시 철회, 보호 PDF
   접근 감사가 약해 v1 요구사항을 충족하지 못한다.
3. **구독자별 IAP/IAM**: Google 계정·외부 OAuth·개별 IAM 관리가 필요해 초기
   수동 Telegram 초대 흐름과 맞지 않는다.

## 8. Data Contracts

### 8.1 Immutable source

```text
publication_package.json
publication_manifest.json
report.html
report.pdf
approved cover asset
```

Core는 외부 입력으로 임의 object key를 만들지 않는다. issue와 public version을
allowlist된 identity로 해석한 뒤 실제 bytes의 다음 값을 검증한다.

```text
identity
content_hash
package_checksum
asset checksum
MIME
size
generation_status
qa_status
```

### 8.2 Mutable control state

```text
subscriber
  subscriber_id
  display_label
  status = PENDING | ACTIVE | SUSPENDED | REVOKED
  access_expires_at
  consent_version

invite
  invite_id
  secret_hmac
  subscriber_id
  purpose
  expires_at
  consumed_at
  revoked_at

session
  session_id
  secret_hmac
  subscriber_id
  created_at
  expires_at
  revoked_at
  session_epoch
  coarse_device_label

publication_release
  issue_id
  public_version_id
  content_hash
  approval_id
  state = PENDING | PUBLISHED | WITHDRAWING | WITHDRAWN | SUPERSEDED | FAILED
  published_at
  withdrawn_at
  replacement_version_id
```

Firestore TTL은 정리 편의용일 뿐이며, 권한 만료는 항상 request-time `expires_at`
검사로 결정한다.

### 8.3 Channel approval sidecar

```text
subscriber_web_approval.v1
  approval_id
  channel = subscriber_web
  publication_identity
  content_hash
  manifest_checksum
  package_checksum
  html_checksum
  pdf_checksum
  approved_by
  approved_at
  decision = APPROVED
```

approval은 create-only 기록이며 기존 manifest를 바꾸지 않는다.

### 8.4 Audit

```text
subscriber_audit/{yyyy}/{mm}/{dd}/{event_id}.json
```

원본은 create-only GCS에 400일 보존하고, 구독자 활동 화면에는 90일 read model만
제공한다. read model은 권위 있는 감사 원본을 대체하지 않는다.

## 9. Content Lifecycle

```text
QA_PASS immutable artifact
→ IAP preview
→ subscriber_web_approval
→ 관리자 2단계 publish confirmation
→ release=PUBLISHED
→ public teaser + protected library
```

게시 조건:

```text
manifest.status = QA_PASS 또는 APPROVED
필수 asset = GENERATED + QA_PASS
channel approval 유효
release.state = PUBLISHED
briefing_type = weekly_strategy_report 또는 monthly_strategy_report
```

QA 통과만으로 게시하지 않으며 Scheduler·LLM·worker는 release를 자동으로 바꾸지
않는다. issue당 current PUBLISHED는 최대 1개다.

### 9.1 Correction

오탈자라도 새 package·HTML·PDF·content hash·approval·release를 만든다.
기존 artifact를 수정하지 않는다. stable public issue URL은 새 버전을 보여주지만,
이전 버전의 정확한 URL은 강제 이동 없이 `SUPERSEDED` 또는 `WITHDRAWN` 안내와
정정본 선택 링크를 보여준다.

### 9.2 Withdrawal

```text
PUBLISHED → WITHDRAWING
→ 전문·PDF 즉시 차단
→ withdrawal audit
→ WITHDRAWN
```

정정본이 있으면 `정정 브리핑 보기`를 제공한다. 정정본이 없으면 철회 안내만
보여주며 내부 오류코드·원인·원문을 노출하지 않는다. 원본 artifact와 감사는
내부 보존한다.

### 9.3 Archive

- 최근 12개월만 public sitemap·library·protected reader에 포함한다.
- 기간이 지나면 public teaser는 sitemap에서 제거하고 `noindex` 처리한다.
- 보호 버전 URL은 410 안내를 반환한다.
- GCS immutable artifact 삭제는 별도 보존 정책에 따른다.

## 10. Authentication and Authorization

### 10.1 Manual invite flow

```text
관리자: subscriber 생성
→ Core가 24시간 invite 생성
→ Dashboard에 원문 link를 한 번만 표시
→ 관리자가 Telegram 개인 메시지로 복사 전달
→ 구독자가 link 사용
→ consent 확인
→ invite 원자적 consume
→ 30일 session 발급
→ /app으로 303 이동
```

v1은 실제 Telegram API를 호출하지 않으며 Telegram user ID·username·chat history를
저장하지 않는다. 링크 전달 전 탈취는 초기 소수 구독자 운영에서 수용하는 위험이며,
사용·만료·폐기된 link는 즉시 거부한다.

### 10.2 Token and cookie

```text
invite:  invite_id.invite_secret
session: session_id.session_secret
```

- secret은 cryptographic random
- DB에는 keyed HMAC만 저장
- token은 URL fragment에서 HTTPS POST body로 교환
- 원문 token은 log·Referer·audit에 남기지 않음
- cookie: `__Host-msn_subscriber_session`
- `Secure; HttpOnly; SameSite=Strict; Path=/; Domain 없음`
- session absolute expiry 30일, sliding renewal 없음
- device limit 없음
- 계정 정지·만료·전체 revoke·epoch 변경은 다음 요청부터 즉시 적용

### 10.3 Authorization

보호 HTML/PDF는 다음을 모두 확인한다.

```text
session valid
subscriber ACTIVE
access_expires_at not passed
session epoch matches
release PUBLISHED
issue within 12 months
asset contract valid
access audit succeeded
```

하나라도 실패하면 보호 bytes를 반환하지 않는다.

## 11. URL, UX, SEO, Accessibility

### 11.1 URL

```text
public:
  /briefings/weekly/{yyyy}-w{ww}
  /briefings/monthly/{yyyy}-{mm}

protected:
  /reports/{public_version_id}
  /reports/{public_version_id}/pdf

auth:
  /auth/invite#t={one_time_token}
```

Token·email·Telegram ID·content hash는 정규 공개 URL에 넣지 않는다. 인증 전에는
resource 존재 여부가 드러나는 오류를 반환하지 않는다. 외부 `return_to`와 open
redirect는 허용하지 않는다.

### 11.2 Public teaser

공개 teaser는 `editorial.title`, `editorial.summary`, 기준일, briefing type,
disclosure, 승인된 브랜드 표지만 사용한다. 전문 section·scenario·checkpoint·PDF는
노출하지 않는다.

### 11.3 Subscriber library

- 최신 주간을 가장 큰 hero card로 배치
- 최신 월간과 수정본을 두 번째 영역에 배치
- 주간·월간·읽지 않음 탭
- 최근 12개월 filter와 bounded pagination
- 제목·승인 요약·기준일만 검색
- 내부 hash·QA·namespace·운영 상태 숨김
- reader에서 목차·핵심 판단·시장 성격·수급의 질·분석·시나리오·체크포인트·출처·고지 순서 유지
- `전문 읽기`, `HTML 저장`, `PDF 저장` action 제공

### 11.4 SEO

- 공개 `title`, approved summary, canonical, `datePublished`, `dateModified`, OG cover
- Article JSON-LD는 화면에 실제 표시한 값만 사용
- KST timezone 포함
- 최근 12개월 PUBLISHED만 sitemap 포함
- 보호 app host 전체 `noindex, nofollow, noarchive`
- 철회·만료 버전 sitemap 제거와 410/noindex
- 전문 무료 제공을 암시하는 paywall 구조화 데이터 생성 금지
- public·protected 모두 광고·third-party analytics 없음

### 11.5 Accessibility

웹 페이지는 WCAG 2.2 AA 목표로 한다.

- semantic landmark·heading·`lang=ko`
- skip link·keyboard navigation·focus visible
- focus가 sticky UI에 가려지지 않음
- 44px 이상 target
- 색상만으로 상태 구분 금지
- 4.5:1 이상 일반 텍스트 contrast
- 대체 텍스트·오류 위치·aria status
- 200% 확대와 375/768/1280 반응형
- reduced motion
- 인지 시험·비밀번호·CAPTCHA 없는 인증
- HTML을 PDF의 접근 가능한 대체 경로로 제공

## 12. Security, Privacy, Audit

### 12.1 Headers and rendering

Public teaser:

```text
Cache-Control: public, max-age=0, must-revalidate
X-Content-Type-Options: nosniff
Referrer-Policy: no-referrer
```

보호 응답:

```text
Cache-Control: private, no-store
X-Robots-Tag: noindex, nofollow, noarchive
X-Content-Type-Options: nosniff
Referrer-Policy: no-referrer
X-Frame-Options: DENY
```

CSP 기본안:

```text
default-src 'none'
script-src 'self'
style-src 'self'
img-src 'self'
font-src 'self'
connect-src 'self'
form-action 'self'
frame-ancestors 'none'
base-uri 'none'
object-src 'none'
```

Jinja autoescape, URL allowlist, 외부 iframe·unsafe HTML·inline event handler·사용자
파일 업로드는 금지한다.

### 12.2 Rate limits

초기 기본값:

| Route | Limit |
| --- | ---: |
| public | IP당 120회/분 |
| invite exchange | IP당 10회/10분 |
| protected HTML | subscriber당 120회/10분 |
| search | subscriber당 30회/분 |
| PDF | subscriber당 10회/시간 |

Cloud Armor는 edge IP 과부하 완화에만 사용하고, 이용권 집행은 Core에서 한다.

### 12.3 Audit fields

```text
event_id
occurred_at
request_id
actor_type
actor_ref_hash
action
result
reason_code
subscriber_id
session_ref_hash
publication_identity
release_id
asset_id
asset_checksum
origin_service
correlation_id
```

원문 invite/session/cookie/auth header/full IP/raw User-Agent/secret/stack trace는
audit 또는 일반 application log에 기록하지 않는다. 로그인·invite·session·전문·PDF·
게시·철회·권한·checksum 실패는 감사한다. 공개 teaser 일반 조회는 개인 감사에서
제외한다.

### 12.4 Privacy

v1은 subscriber_id, 관리 label, status, access expiry, consent version/time,
session·열람·다운로드 감사만 수집한다. Telegram ID·email·phone·투자성향·광고 ID·
chat history는 수집하지 않는다.

보존 기준:

```text
invite: 소비/만료 후 7일
session state: 만료/철회 후 30일
subscriber read model: 90일
create-only audit: 400일
```

탈퇴 시 session·invite를 즉시 폐기하고 관리 label을 삭제한다. 감사는 직접 식별정보를
제거한 pseudonym으로 보존기간 동안 유지한다.

## 13. Operations and Failure Boundaries

### 13.1 Failure matrix

| Failure | Required result |
| --- | --- |
| Web down | 웹만 중단; 기존 Telegram/Scheduler 유지 |
| Core down | 공개·보호 웹 fail-closed |
| Firestore error | invite/session/protected content 중단 |
| GCS error | 해당 publication 차단 |
| checksum mismatch | 즉시 차단·위험 audit |
| Audit write error | 보호 bytes 반환 0 |
| PDF missing | release 게시 차단 |
| release pointer conflict | 신규 게시 차단, 기존 정상본 유지 |
| withdrawal process 종료 | 재시작 후 WITHDRAWING 차단 유지 |
| HMAC key error | 신규 로그인 중단; 검증 가능한 기존 session만 유지 |
| public cover error | 데이터 없는 기본 표지 사용 |

### 13.2 Monitoring

Dashboard에서 다음을 관찰한다.

- Web/Core 5xx·latency
- Firestore·GCS·audit 오류
- checksum/identity mismatch
- invalid invite 증가
- `PENDING`·`WITHDRAWING` 정체
- PDF rate limit 반복 초과
- sitemap/current release 불일치
- lifecycle·backup 실패

초기 경보 기준:

- audit write 실패 1건: 위험
- checksum mismatch 1건: 해당 publication 차단
- 중간 상태 5분 초과: 운영 검토
- 5분 평균 5xx 2% 초과: 장애 검토

이번 Goal에서는 외부 경보 발송을 하지 않고 Dashboard 표시 계약만 정의한다.

### 13.3 Recovery actions

허용:

- 신규 invite 발급 중단
- invite 폐기·재발급
- subscriber 정지
- 특정/전체 session revoke
- publication 긴급 철회
- Web maintenance mode
- 검증된 image rollback
- HMAC emergency rotation

금지:

- audit 삭제·수정
- 기존 artifact overwrite
- 철회본 직접 복구
- 보호 다운로드 우회
- Telegram·Scheduler·LLM 실행 상태 변경

## 14. PASS and Evidence Matrix

### 14.1 Design Goal PASS

- 섹션 1~7 사용자 승인
- 본 spec 작성·자체 검토
- 이전 초안의 `QA_PASS`/approval/release 충돌 해소
- Telegram Bot/Telegram ID 설계 제거 후 수동 전달 흐름으로 통일
- 구현·배포·GCP mutation·외부 발송 0
- 사용자 문서 승인 후에만 별도 implementation plan 작성

### 14.2 Required evidence artifacts

```text
subscriber_web_requirement_matrix.md
subscriber_web_contract_report.json
subscriber_web_security_report.json
subscriber_web_failure_injection_report.json
subscriber_web_accessibility_report.json
subscriber_web_seo_report.json
subscriber_web_container_smoke.json
subscriber_web_cost_estimate.md
browser-matrix/*.png
pdf-render/*.png
```

모든 report에는 다음 counter를 포함한다.

```text
gcp_mutation_count
external_publication_count
telegram_api_call_count
email_api_call_count
payment_api_call_count
```

설계·local·container 검증 단계 기대값은 모두 `0`이다.

### 14.3 Contract tests

- weekly/monthly fixture 각각 package·manifest·HTML·PDF 검증
- approval checksum 불일치 거부
- PDF 누락 시 게시 거부
- forbidden phrase·secret-like·local path 0
- `final_briefing.parts` 경로 변경 0

### 14.4 Auth and authorization tests

- invite 24시간 경계·one-use·동시 소비
- token 변조·재사용·로그 노출 실패
- session 30일 경계·revoke·epoch 변경
- 다기기 session 허용
- 만료/중지 account 보호 bytes 차단
- public/protected route와 410/404 계약
- traversal/open redirect/CORS/CSRF 실패

### 14.5 Lifecycle and delivery tests

- QA_PASS만으로 외부 노출되지 않음
- 2단계 게시 확인 필요
- issue당 current PUBLISHED 1개
- correction은 새 content hash
- withdrawal 직후 HTML/PDF 차단
- audit 실패 전에 bytes 반환 0
- 실제 HTML/PDF checksum·MIME·filename·header 검증

### 14.6 UX, accessibility, SEO tests

- 375/768/1280 × light/dark
- 수평 overflow 0, console error 0
- keyboard·focus·skip link·aria·screen-reader smoke
- 200% zoom·reduced motion
- canonical·robots·sitemap·JSON-LD·OG 검증
- public index / protected noindex 검증
- LCP ≤ 2.5초, CLS ≤ 0.1 lab target
- field INP 75th percentile는 충분한 실제 traffic 이후에만 평가

### 14.7 Failure injection

Firestore, GCS, audit, Core timeout, checksum, missing PDF, release conflict,
concurrent invite consumption, interrupted withdrawal, HMAC error를 주입한다.
각 결과에서 Telegram·Scheduler·LLM·기존 Dashboard 상태가 변경되지 않아야 한다.

### 14.8 Implementation completion claim

향후 구현 시 다음이 모두 필요하다.

- focused subscriber suite PASS
- 기존 publication/Dashboard/Telegram suite PASS
- full unittest regression PASS
- 최종 container image smoke PASS
- 실행 source와 image digest 일치
- relevant test skip 0
- 미검토 security match 0
- critical/high issue 0
- 문서·schema·상태값 일치
- 별도 배포 승인이 있기 전 외부 mutation·public URL·Telegram send 0

## 15. Explicitly Accepted v1 Risks

- 사용 전 초대 링크 전달 가능성
- 기기 제한 없는 30일 session
- 다운로드된 PDF 회수 불가
- PDF tagged accessibility 미지원
- 관리자의 수동 링크 전달·재발급 부담
- Load Balancer·Cloud Armor 기본 운영비
- Core 장애 시 subscriber web 전체 fail-closed
- 자동 Telegram/email 재로그인 없음

다음 단계에서 구독자 수와 운영 부담이 증가하면 Telegram 본인 연결, 이메일
매직링크, 기기 제한, tagged PDF, CDN teaser를 별도 설계한다.

## 16. Self-review Checklist

- [x] `publication_package.v1`가 웹 원본으로 유지됨
- [x] `final_briefing.parts`가 Telegram 전용 직접 입력으로 유지됨
- [x] 현재 worker의 `QA_PASS` immutable manifest와 충돌하지 않음
- [x] channel approval과 mutable release를 분리함
- [x] `PUBLISHED`를 자동 전환하지 않음
- [x] Telegram Bot Adapter·Telegram ID 저장을 제거함
- [x] IAP 관리자와 public Web의 권한을 분리함
- [x] public Web이 Firestore/GCS/audit IAM을 갖지 않음
- [x] 최근 12개월·400/90일 보존 기준이 일치함
- [x] 공개 teaser와 보호 전문의 SEO 정책이 분리됨
- [x] 투자 권유·목표가·손절가·비중 지시를 생성하지 않음
- [x] 외부 API·발송·결제·배포가 범위 밖으로 고정됨
- [x] PDF 접근성 한계를 숨기지 않고 HTML 대안을 제공함
- [x] 구현 PASS와 현재 Design Goal PASS를 구분함

## 17. Approval Gate

이 문서는 2026-08-01 사용자 검토·승인을 완료했고, 승인된 별도 구현 계획
`docs/superpowers/plans/2026-08-01-subscriber-web-publishing.md`가 작성·실행되었다.
따라서 이 문서는 더 이상 `DRAFT`가 아니다. 다만 container image build/push,
Cloud Run/IAM/DNS/Secret Manager 변경, 실제 구독자·초대, 외부 발송 및 공개 배포는
여전히 이 문서 승인에 포함되지 않으며 각각 별도 사용자 승인 게이트를 요구한다.
