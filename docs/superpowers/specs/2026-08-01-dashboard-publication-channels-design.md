# Dashboard Publication And Channel Expansion Design

## 1. Goal

MarketSignalNote Dashboard를 기존 운영 콘솔과 브리핑 콘텐츠 라이브러리로
확장한다. 검증된 하나의 브리핑에서 HTML, PDF, Instagram 카드, YouTube
콘텐츠 패키지를 생성하고, 이후 이메일·블로그·RSS·오디오 채널을 같은 계약
위에서 추가한다.

초기 구현 순서는 다음과 같다.

1. Dashboard 브리핑 라이브러리와 HTML/PDF 발행 기반
2. Instagram 카드·캡션 패키지
3. YouTube 장문·Shorts 콘텐츠 패키지
4. 링크 기반 주간·월간 구독자 웹페이지
5. 추가 채널 어댑터

초기 버전은 관리자 검토와 다운로드까지만 제공한다. 외부 자동 게시와 공개
링크 발행은 별도 승인·보안 설계를 통과하기 전까지 비활성화한다.

## 2. Confirmed Product Decisions

- 기존 FastAPI/Jinja/HTMX Dashboard 구조를 유지한다.
- Dashboard 정보 구조를 `운영 센터`와 `브리핑 라이브러리`로 분리한다.
- GCS durable output을 입력 근거와 발행 산출물의 저장소로 사용한다.
- 채널별로 브리핑을 다시 작성하지 않고 공통 `publication_package.v1`에서
  파생한다.
- HTML을 웹 리포트와 PDF의 공통 레이아웃 원본으로 사용한다.
- HTML/PDF는 Quality Gate를 통과한 9종 브리핑에 제공한다. 일간 브리핑은
  간결형, 주간·월간은 장문 리포트형 레이아웃을 사용한다.
- Instagram과 YouTube 초기 대상은 주간·월간 전략 리포트다. 검증 후
  closing과 다른 정규 브리핑으로 확대한다.
- Instagram 이미지의 숫자와 문장은 생성 이미지 모델이 그리지 않는다.
  검증된 텍스트와 데이터로 결정적 템플릿 렌더링을 수행한다.
- YouTube는 영상 업로드나 자동 제작이 아니라 검토 가능한 콘텐츠 패키지를
  먼저 생성한다.
- 외부 채널 발행은 생성과 분리하며, 채널별 명시 승인과 idempotency가
  준비된 뒤에만 추가한다.

## 3. Scope Decomposition

이 설계는 하나의 아키텍처를 공유하지만 구현은 다음 독립 단계로 나눈다.

### Phase A: Publication Foundation

- 공통 발행 모델과 manifest
- 브리핑 라이브러리, 리포트 상세, 안전한 다운로드
- HTML 렌더러와 PDF 렌더러
- GCS immutable artifact 저장

### Phase B: Instagram Package

- 4:5 carousel 기본 템플릿
- 1:1, 9:16 파생 레이아웃
- 캡션, 해시태그, 대체텍스트
- 이미지 overflow와 출처·면책 QA

### Phase C: YouTube Package

- 제목과 썸네일 문구 후보
- 5~8분 대본과 60초 Shorts 대본
- 설명, 챕터, 고정 댓글, B-roll·차트 제안
- 외부 영상 도구용 facts-locked prompt export

### Phase D: Subscriber Web Publishing

- 주간·월간 승인본만 링크 기반으로 공개
- share token, revoke, expiry, access audit
- 관리자 preview와 subscriber view 분리

각 단계는 별도 구현 계획과 완료 기준을 가진다. Phase B 이후 실패는 Phase A
산출물의 유효성을 훼손하지 않는다.

## 4. Information Architecture

### Existing Operations Area

- 오늘의 운영
- 조치 센터
- 운영 설정
- 감사 로그

기존 안전 조작, 2단계 확인, core-three live 제한, IAP 경계는 유지한다.

### Briefing Library `/library`

- 날짜, 브리핑 종류, 품질 상태, 발행 상태 필터
- HTML, PDF, Instagram, YouTube 산출물 가용 여부
- 최신 검증본과 이전 immutable version 구분
- 실행 상세와 발행 상세 사이의 양방향 이동

### Publication Detail

권장 경로:

```text
/publications/{date_kst}/{briefing_type}/{namespace}
```

표시 항목:

- 브리핑 제목, 기준 시각, namespace, facts-locked 상태
- 품질·전문성·analyst review 상태
- 웹 리포트 preview
- HTML/PDF 다운로드
- 채널 패키지의 생성·검수 상태
- 원본 artifact와 publication manifest 연결

관리자 전용 Phase A 작업은 `웹으로 보기`, `HTML 저장`, `PDF 저장`이다.
`링크 발행`, `Instagram 게시`, `YouTube 업로드`는 표시하더라도 비활성
상태와 후속 승인 요구를 명확히 보여준다.

### Mobile

PC와 기능은 동일하다. sidebar는 bottom navigation으로 바꾸고, 리포트 상세는
preview, 출처, 다운로드, 채널 패키지 순서의 한 열 구조로 재배치한다.

## 5. Source Of Truth And Publication Model

`final_briefing.parts`는 Telegram 발송문의 유일한 직접 입력이라는 기존 계약을
유지한다. PDF/Web/Social/Video는 Telegram 문장을 억지로 늘리지 않고 다음
검증된 artifact를 조합한다.

```text
structured_briefing.json
final_briefing.json
quality_review.json
analyst_review.json
source_refs and data_refs
scheduled_job_run_manifest.json
durable_output_manifest.json
```

공통 모델 `publication_package.v1`은 다음 역할을 가진다.

```text
identity
  date_kst, briefing_type, namespace, package_version
  source_artifact_hashes, content_hash, created_at

editorial
  title, summary, analyst_take, sections, checkpoints
  base_case, risk_case, sources, disclosure

safety
  facts_locked, quality_status, analyst_review_status
  unresolved_blocks, publish_eligible

channel_assets
  channel, format, object_key, mime_type, checksum
  dimensions or page_count, generation_status, qa_status
```

`publication_package.v1`은 투자 추천을 만들지 않는다. 목표가, 손절가,
매수·매도, 포트폴리오 비중 지시는 모든 renderer와 channel QA에서 차단한다.

## 6. Rendering Architecture

```text
validated durable artifacts
-> PublicationPackageBuilder
-> publication_package.v1
-> channel adapters
-> channel-specific QA
-> immutable GCS artifacts
-> Dashboard read/preview/download
-> future approved publisher
```

### PublicationPackageBuilder

- typed model로 입력 JSON을 검증한다.
- source namespace와 briefing identity 일치를 확인한다.
- `facts_locked=true`, unresolved BLOCK 없음, 필수 review PASS를 요구한다.
- 내부용 raw gap label과 Secret-like 값을 발행 모델에서 제거한다.
- 같은 입력은 같은 content hash를 생성한다.

### HTML Adapter

- semantic HTML, 접근성 landmark, 명확한 heading 구조를 사용한다.
- 리포트 본문, 출처, 면책 문구, 생성 metadata를 포함한다.
- 외부 JavaScript 없이 저장 가능한 standalone HTML을 만든다.
- 일간 간결형과 주간·월간 장문형은 레이아웃만 다르고 같은 발행 모델을
  사용한다.

### PDF Adapter

- 승인된 HTML을 동일한 CSS와 print stylesheet로 PDF로 렌더링한다.
- 표지, 목차, 페이지 번호, 출처, 면책 문구를 포함한다.
- PDF가 HTML과 다른 문장이나 숫자를 다시 생성하지 않는다.
- PDF 생성 실패는 HTML의 성공 상태를 취소하지 않는다.

### Instagram Adapter

기본 4:5 carousel은 최대 5장으로 시작한다.

1. 표지와 시장 성격
2. 핵심 판단
3. 수급·거래대금
4. 산업·CAPEX 또는 주요 이벤트
5. 다음 체크포인트와 면책

함께 생성하는 산출물:

```text
carousel-01.png ... carousel-05.png
caption.txt
hashtags.txt
alt-text.json
instagram_manifest.json
```

카드 숫자·차트는 data_ref가 있는 값만 사용한다. 배경 장식 이미지는 향후
선택적으로 생성할 수 있지만 검증된 텍스트·숫자 레이어와 분리한다.

### YouTube Adapter

초기 산출물은 영상 파일이 아니라 다음 콘텐츠 패키지다.

```text
youtube_package.json
long_script.md
shorts_script.md
video_prompt.md
```

패키지 내용:

- 제목 후보 3개
- 썸네일 문구 후보 2~3개
- 5~8분 장문 대본
- 60초 Shorts 대본
- 설명, 챕터, 고정 댓글
- 장면별 B-roll·차트 제안
- 출처와 투자 권유가 아니라는 고지

prompt export도 발행 모델의 사실만 사용할 수 있으며 새로운 숫자나 종목 판단을
추가하지 않는다.

## 7. Storage And Versioning

발행 산출물은 기존 scheduled output과 분리된 immutable prefix에 저장한다.

```text
publications/
  {date_kst}/
    {briefing_type}/
      {namespace}/
        {content_hash}/
          publication_package.json
          publication_manifest.json
          report.html
          report.pdf
          instagram/
          youtube/
```

- 동일 source hash와 renderer version은 중복 생성하지 않는다.
- 다른 source 또는 renderer version은 새 content hash prefix를 만든다.
- 파일을 overwrite하거나 mutable `latest` 객체에 의존하지 않는다.
- Dashboard는 manifest의 생성 시각과 source hash로 최신 검증본을 선택한다.
- 다운로드 route는 object key를 브라우저 입력으로 받지 않고 allowlisted asset
  ID를 서버에서 object key로 변환한다.

## 8. Generation And Permission Boundary

발행 생성은 Dashboard 요청 처리 안에서 임의로 수행하지 않는다. 별도
publication worker/CLI 경계에서 실행하고 Dashboard는 결과를 읽는다.

Phase A 기본 흐름:

1. Quality Gate를 통과한 durable run을 publication worker가 읽는다.
2. package, HTML, PDF를 immutable prefix에 쓴다.
3. publication manifest가 완료된 뒤 Dashboard에 노출한다.
4. Dashboard는 IAP 관리자에게 preview와 download만 제공한다.

Dashboard service account의 기존 운영 권한을 발행 파일 쓰기 때문에 넓히지
않는다. worker에는 source read와 publications create-only 권한만 부여한다.

## 9. Publication State And Audit

채널별 상태는 다음으로 제한한다.

```text
GENERATED
QA_PASS
NEEDS_REVIEW
APPROVED
PUBLISHED
FAILED
```

Phase A에서는 `PUBLISHED` 전환을 제공하지 않는다. 다운로드는 발행이 아니며
별도 상태 변경 없이 create-only audit에 actor, asset ID, checksum, 시각만
기록한다.

향후 외부 발행은 다음 조건을 모두 요구한다.

- 채널 allowlist
- 관리자 2단계 확인
- 승인본 content hash 고정
- idempotency key
- requested, confirmed, accepted/failed audit
- revoke 또는 게시 취소가 가능한 채널의 복구 절차

## 10. Channel Quality Gates

공통 QA:

- source namespace와 date/type 일치
- facts locked
- unresolved BLOCK 0
- 품질·전문성·analyst review 기준 통과
- 금지 투자 지시와 raw gap label 0
- 출처와 면책 문구 존재
- Secret-like 문자열과 내부 credential path 0
- asset checksum과 manifest 일치

형식별 QA:

- HTML: landmark, heading, link, mobile overflow, CSP
- PDF: 페이지 overflow, 글꼴, 표·출처 잘림, HTML 내용 hash 연결
- Instagram: 카드 수, 크기, 텍스트 overflow, 대비, alt text
- YouTube: 제목·대본 길이, 장면 순서, 출처, 금지 표현, 장문/Shorts 일관성

## 11. Error Handling

- 입력 계약 실패: 어떤 채널도 생성하지 않고 `FAILED` manifest 기록
- HTML 실패: PDF를 실행하지 않고 다른 독립 채널은 정책에 따라 계속 가능
- PDF 실패: HTML은 유지하고 PDF만 `FAILED`
- Instagram 일부 카드 실패: 전체 carousel을 `FAILED`로 처리하고 불완전 묶음
  다운로드 금지
- YouTube 일부 파일 실패: package manifest를 `FAILED`로 처리
- GCS write 실패: 완료 manifest를 쓰지 않아 Dashboard에 노출되지 않음
- source가 바뀐 stale 작업: content hash 불일치로 중단
- 외부 발행 실패: 자동 재게시하지 않고 idempotency 상태와 다음 조치를 표시

발행 실패는 원본 브리핑, Telegram 상태, 운영 Scheduler를 변경하지 않는다.

## 12. Testing

### Unit And Contract

- `publication_package.v1` schema와 artifact identity
- source hash, content hash, immutable path
- 금지 표현, raw label, Secret redaction
- HTML/PDF/Instagram/YouTube adapter 입력·출력 계약
- channel failure isolation과 idempotency

### Golden And Visual

- 9종 fixture의 HTML golden structure
- 일간·주간·월간 PDF page rendering
- Instagram 1:1, 4:5, 9:16 pixel·overflow 검사
- 375px, 768px, 1280px Dashboard browser QA
- light/dark, keyboard, screen-reader label, reduced motion

### Integration And Security

- fake GCS와 실제-format manifest 통합
- create-only worker write와 Dashboard read/download
- path traversal, arbitrary object key, raw JSON 노출 차단
- IAP actor와 download audit
- 외부 publish route가 Phase A에 존재하지 않음

## 13. Completion Criteria

### Phase A

- 9종 검증 브리핑을 라이브러리에서 찾고 HTML/PDF를 preview/download
- HTML과 PDF의 핵심 문장·숫자·출처가 동일
- 일간 간결형과 주간·월간 장문형 browser/PDF QA PASS
- immutable GCS artifact, manifest, checksum, download audit PASS
- Dashboard 운영 조작과 publication 권한이 분리됨
- 외부 게시 API와 공개 route가 없음

### Phase B

- 주간·월간 4:5 carousel, caption, hashtags, alt text 생성
- 1:1과 9:16 파생 레이아웃 QA PASS
- 숫자·출처·면책·금지 표현 contract PASS
- 자동 Instagram 게시 기능 없음

### Phase C

- 주간·월간 장문·Shorts 대본과 metadata package 생성
- 발행 모델과 대본의 사실 일치 contract PASS
- 영상 생성·업로드 기능 없음

## 14. Future Adapters

공통 package와 adapter interface 위에서 다음을 순차 검토한다.

- HTML email과 plain-text newsletter
- Naver Blog·Brunch 장문
- Threads/X 요약 thread
- LinkedIn 산업·CAPEX 요약
- RSS/JSON Feed
- podcast/TTS 대본
- 다국어 파생본
- 공개 리포트 검색과 archive

새 어댑터는 공통 source identity, facts lock, QA, immutable storage, audit
계약을 재사용해야 한다. 새로운 채널이 기존 renderer 또는 Dashboard 운영
권한을 확대하도록 만들지 않는다.
