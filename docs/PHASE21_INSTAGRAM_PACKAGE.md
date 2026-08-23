# Phase 21 Instagram Review Package

## Status

```text
date: 2026-08-01 KST
phase: Phase B
status: PASS
external posting: excluded
GCP mutation: 0
Instagram API call: 0
Telegram API call: 0
```

Phase B는 승인된 `publication_package.v1`의 주간·월간 사실만 사용해 검토용
Instagram 패키지를 결정적으로 생성한다. 외부 게시, 공개 링크, Meta API,
Instagram credential, Telegram 변경은 구현하지 않았다.

## Contract And Immutable Storage

지원 briefing type은 `weekly_strategy_report`와
`monthly_strategy_report`뿐이다. 각 패키지는 승인된 내용의 가용 범위에 따라
3~5장의 동일한 순서로 아래 세 레이아웃을 만든다.

```text
4x5  = 1080 x 1350
1x1  = 1080 x 1080
9x16 = 1080 x 1920
```

저장 경계는 renderer 환경과 Instagram package hash까지 포함한다.

```text
publications/{date_kst}/{briefing_type}/{namespace}/{content_hash}/instagram/
  {renderer_version}/{instagram_package_hash}/
    4x5/carousel-01.png ... carousel-05.png
    1x1/carousel-01.png ... carousel-05.png
    9x16/carousel-01.png ... carousel-05.png
    caption.txt
    hashtags.txt
    alt-text.json
    instagram-package.zip
    instagram_package.json
    instagram_manifest.json
```

모든 PNG와 텍스트를 먼저 렌더링·검증하고
`instagram_manifest.json`을 마지막에 create-only로 기록한다. 동일 바이트
재시도만 완료로 인정하며 충돌하는 바이트는 실패한다. Dashboard는 현재
renderer뿐 아니라 같은 base identity의 이전 QA_PASS renderer manifest도
발견한 뒤 저장된 renderer version으로 다시 검증할 수 있다.

## Safety And Review Boundary

- 카드, caption, hashtag, alt text는 base package의 승인된 사실과 결정적
  라벨만 사용한다.
- liquidity는 영문 token 경계와 한국어 의미를 함께 사용하고 `workflow_state`
  같은 substring 오탐을 차단한다. context는 CAPEX·industry·event 의미를
  우선한다.
- 한국어 투자 지시, 목표가·손절가, 포트폴리오 비중 지시와 영문
  buy/sell/buying/selling, target price, stop loss, allocation 표현을
  fail-closed한다.
- AWS, Google, GitHub, GitLab, Slack, Stripe, Telegram, JWT, private-key block
  등 고신뢰 secret 형식을 본문과 caption 경계에서 차단한다.
- PNG는 signature·chunk 순서·CRC·IHDR·IDAT·IEND뿐 아니라 bounded zlib
  decode, 정확한 scanline 길이와 filter byte까지 검증한다.
- renderer version은 template, CSS, Playwright pin, 실제 Chromium revision,
  플랫폼과 해석된 폰트 파일 바이트를 포함한다.
- card renderer Chromium과 Dashboard QA Chromium은 요청을 가로채며 외부
  resource가 하나라도 발생하면 smoke 전체가 실패한다.
- Dashboard preview/download는 IAP identity와 create-only access audit가
  성공해야 한다. 허용된 asset ID, MIME, filename, checksum, PNG dimensions를
  서버에서 다시 확인한다.
- post/publish route와 외부 자동 게시 제어는 없다.

## Verification Evidence

```text
focused publication/Instagram/Dashboard suite: 166/166 PASS
full unittest regression: 908/908 PASS
independent code review: Ready = YES
security scan prescribed matches: 165 in 62 files, reviewed
new Phase B scan matches: 3 (negative tests/measurement only)
Phase B forbidden runtime matches: 0
```

최종 publisher image:

```text
tag: market-briefing-publisher:phase-b-local
image ID: sha256:bb0979227d25cc8625971cd226804ad99d9ceb8b0b82a020042de3980e9749b5
image size: 567536664 bytes
renderer: instagram-renderer.v1-1c1a815965359638
```

최종 이미지 내장 코드를 사용한 Phase B container smoke:

```text
status: PASS
weekly base content hash:
  7a6db99d22a3e6da2b2185d3de6c7688de3ddcd70800732f0b645d4cc7df8c66
weekly Instagram package hash:
  8edbd8b7bcee1b8ab8c738e696d0c3a77ed17dc736360b810d1cf13fa7a0b031
weekly cards/assets: 12/17
monthly base content hash:
  71e22d4eb7ceb7febf0cb864b1f7d0b41bb95500af735358e86862c9bd342729
monthly Instagram package hash:
  ab450d36e04196871d227da87215e85708d30f2ee50298fd87b8884199a0104c
monthly cards/assets: 15/20
dimensions: 4x5, 1x1, 9x16 all exact
Dashboard: 375/768/1280 x light/dark = 6/6 PASS
overflow: 0
console errors: 0
missing alt text: 0
post controls: 0
minimum save-link height: 44px
focus outline: 3px
Python external attempts: 0
renderer external attempts: 0
browser external attempts: 0
GCP mutations: 0
Instagram API calls/posts: 0
Telegram API calls: 0
```

최신 이미지로 Phase A container smoke도 다시 실행했다. HTML/PDF와 Dashboard
375/768/1280 light/dark 6/6, 3-page PDF, script 0, overflow 0, GCP/외부
게시/Telegram 0으로 PASS했다.

근거 파일:

```text
output/instagram/phase21-instagram-package/instagram-phase-b-container-smoke.json
output/instagram/phase21-instagram-package/weekly_strategy_report/
output/instagram/phase21-instagram-package/monthly_strategy_report/
output/pdf/phase20-dashboard-publication-foundation/publication-phase-a-container-smoke.json
```

대표 4:5, 9:16 원본과 375px 다크 Dashboard를 최종 산출물에서 직접 확인했다.
한글 glyph, 줄바꿈, clipping, 대비, 출처, FACTS LOCKED, 면책과 저장 링크가
정상이다.

## Known Limitations

- 현재는 로컬 검토·다운로드 패키지이며 GCP 배포나 Instagram 게시를 하지
  않았다.
- 생성형 장식 이미지나 사진을 만들지 않고 결정적 HTML/CSS 카드만 만든다.
- 영문 `buy/sell/buying/selling`은 수급 서술 문맥도 보수적으로 차단한다.
  현재 한국어 브리핑 범위에서는 의도한 fail-closed 제한이다.
- production IAP/GCS 운영 증거와 외부 채널 게시 워크플로는 별도 승인 단계다.

## Next Gate

Goal은 계속 active다. 다음 단계는 별도 Phase C 계획에 따라 주간·월간
YouTube 장문·Shorts 검토 패키지를 구현하고, 사실 잠금·안전·감사·회귀
게이트를 동일하게 통과하는 것이다. 영상 생성과 YouTube 업로드는 범위 밖이다.
