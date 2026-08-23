# Phase 20 Dashboard Publication Foundation

## 상태

```text
단계: Phase A
판정: PASS
검증일: 2026-08-01 KST
배포: 미수행
GCP mutation: 0
외부 publication: 0
Telegram API call: 0
```

Phase A는 검증된 durable run을 `publication_package.v1`으로 정규화하고,
standalone HTML과 동일 HTML 기반 PDF를 immutable prefix에 생성하며, Direct
IAP 관리자용 Dashboard에서 라이브러리·미리보기·다운로드를 제공하는 로컬
구현 단계다. `final_briefing.parts`는 계속 Telegram 발송문의 유일한 직접
입력이다.

## 구현된 경계

- 여섯 durable artifact의 date, briefing type, namespace, 완료 상태, facts
  lock, quality/analyst review를 함께 검증한다.
- production durable namespace와 legacy 단일 namespace를 안전하게 수용하되
  저장 identity에는 검증된 execution namespace만 남긴다.
- 투자 지시, 포트폴리오 비중, 목표가·손절가, raw gap label, 로컬 경로,
  Secret-like 문자열과 안전하지 않은 source URL을 차단한다.
- HTML, package, PDF, manifest를 content-addressed prefix에 create-only로 쓰고
  manifest를 마지막에 기록한다.
- PDF 실패 시 HTML은 남고 완료 manifest는 생성되지 않는다. 같은 소스의
  재시도는 기존 객체와 바이트가 정확히 같을 때만 계속하며, 다르면
  `artifact_content_mismatch`로 중단한다.
- Dashboard는 manifest/package/content hash/checksum/MIME/asset QA와
  publish eligibility를 다시 검증하고 `html`, `pdf` allowlist만 제공한다.
- cloud 모드는 감사 버킷과 서버 측 IAP audience가 모두 없으면 시작을
  거부한다. report/download 성공은 actor, asset, checksum, action, 시각을
  `dashboard_audit/{date}/{request_id}/publication-access.json`에 create-only로
  기록한다.

## Immutable 검증 fixture

```text
date_kst: 2026-08-03
briefing_type: weekly_strategy_report
content_hash: d339f1ecfd39c986579516b5eaef39e3457478c44ec55d84c2f9f946b6925ccd
publisher image: sha256:3e0ca192f6d259c11546b6e829e1dfe896d9d5c2c7a3d8a2591d5460b391e993
output: output/pdf/phase20-dashboard-publication-foundation/
```

생성 파일은 `weekly-strategy-report.html`, `weekly-strategy-report.pdf`,
`container-smoke-report.json`과 light/dark·폭별 Dashboard 캡처다. PDF SHA-256은
`7EB3149B671477F2B7DF9B9C0F8073C2867C29B3DE0D854556353724E15A98FD`다.

## 검증 결과

```text
focused Phase A unittest: 112/112 PASS
full unittest regression: 850/850 PASS
publisher image build: PASS
real Chromium PDF: PASS, A4, 3 pages, 206179 bytes, JavaScript no
browser matrix: 375/768/1280 x light/dark = 6/6 PASS
horizontal overflow: 0
console errors: 0
report script elements: 0
source section / disclosure: visible
action minimum height: 44px
keyboard focus outline: 3px
future channel interactive controls: 0
```

PDF 세 페이지를 이미지로 렌더링해 표지, 본문, 출처·면책 페이지의 잘림,
겹침, 빈 페이지, 한글 glyph 문제를 확인했다. 컨테이너 smoke report도
`gcp_mutation_count=0`, `external_publication_count=0`,
`telegram_api_call_count=0`을 기록한다.

보안 경계 scan은 지정 패턴 279개를 검토했다. Phase A 관련 27개는
`publish_eligible`/`PUBLISHED` 계약 이름, publisher container 명칭, 외부 route가
없음을 확인하는 negative test뿐이다. Phase A 코드에는 Telegram send,
Instagram post, YouTube upload, Secret access 또는 IAM binding 호출이 없다.

## 남은 제한과 다음 단계

- 이 PASS는 로컬 구현·컨테이너·read-only 검증 결과다. Cloud Run 배포, IAM
  변경, 공개 URL, 외부 게시 기능은 수행하지 않았다.
- production IAP 브라우저 재검증과 실제 GCS create-only 감사 증거는 향후
  별도 배포 승인이 있을 때 수행한다.
- 현재 real PDF fixture는 주간 전략 리포트다. 일간/월간 분기와 9개 briefing
  type 계약은 단위·통합 테스트로 검증했으며 production fixture 일괄 생성은
  배포 범위에 포함하지 않았다.
- PDF는 현재 tagged PDF가 아니다. HTML 접근성 구조와 키보드 검증은 PASS지만
  PDF 태깅은 후속 접근성 개선 후보다.
- Phase B는 주간·월간 Instagram 카드·캡션 패키지를 결정적 렌더링으로
  추가한다. 외부 Instagram 게시 기능은 계속 범위 밖이다.

