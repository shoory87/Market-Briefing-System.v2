# Phase 22 YouTube Review Package

## Status

```text
date: 2026-08-01 KST
phase: Phase C
status: PASS
video generation: excluded
external upload/publication/scheduling: excluded
GCP mutation: 0
YouTube API call: 0
Instagram API call: 0
Telegram API call: 0
```

Phase C는 승인된 `publication_package.v1`의 주간·월간 사실만 사용해
YouTube 장문·Shorts 검토 패키지를 결정적으로 생성한다. 영상·음성·이미지
생성, YouTube 업로드·게시·예약, OAuth/credential, 공개 링크와 Telegram 변경은
구현하지 않았다.

## Contract And Eligibility

지원 briefing type은 `weekly_strategy_report`와
`monthly_strategy_report`뿐이다. 승인된 비공백 사실 텍스트가 1,200자보다
적으면 `insufficient_youtube_facts`로 fail-closed하며 문장을 임의로 늘리지
않는다. source fact는 ID와 원본 경로를 보존하고, 숫자·판단은 승인된 base
package 밖에서 추가하지 않는다.

```text
youtube_package.v1
youtube_manifest.v1
long estimate = 300..480 seconds
Shorts estimate <= 60 seconds
assets = 5
status = QA_PASS | NEEDS_REVIEW | FAILED
```

최종 review asset은 다음 다섯 개다.

```text
long_script.md
shorts_script.md
video_prompt.md
youtube-package.zip
youtube_package.json
```

ZIP에는 세 Markdown asset과 `youtube_package.json`만 들어가며, manifest는
모든 asset의 checksum·MIME·크기·canonical hash를 검증한 후 마지막에
create-only로 기록한다.

```text
publications/{date_kst}/{briefing_type}/{namespace}/{content_hash}/youtube/
  {adapter_version}/{youtube_package_hash}/
    long_script.md
    shorts_script.md
    video_prompt.md
    youtube-package.zip
    youtube_package.json
    youtube_manifest.json
```

Dashboard는 현재 adapter manifest를 우선하고, 없거나 무효하면 최대 64개의
이전 후보 중 검증을 통과한 manifest만 사용한다. base identity, canonical
package hash, adapter version, exact 5-asset allowlist, checksum, MIME, UTF-8,
텍스트 2 MiB 제한, ZIP 8 MiB/entry 제한과 traversal·symlink·암호화·CRC 경계를
서버에서 다시 검증한다.

## Review And Security Boundary

- 제목 후보 3개, 썸네일 문구 후보 2~3개, 장문·Shorts 원고, chapter·scene,
  description과 pinned comment를 검토용으로 제공한다.
- Dashboard preview/download는 서명된 IAP identity와 create-only access audit가
  모두 성공해야 한다. audit 실패 시 asset body를 반환하지 않는다.
- package route는 audit 서비스가 없으면 등록되지 않으며 cloud 설정은 필요한
  IAP audience와 감사 저장소가 없으면 fail-closed한다.
- 영문 buy/sell/buying/selling, 투자 지시, 목표가·손절가·배분, raw gap label,
  secret-like token과 내부 절대경로를 fail-closed한다.
- YouTube/Google video API client, OAuth, upload, publish, post, schedule route나
  외부 네트워크 호출은 없다.
- 기존 `final_briefing.parts`, Telegram, Phase A HTML/PDF와 Phase B Instagram
  asset은 수정하지 않는다.

## Verification Evidence

```text
focused Phase A/B/C publication + Dashboard + safety/schema suite: 237/237 PASS
full unittest regression: 974/974 PASS
independent code review: Ready = YES (Critical 0, Important 0, Minor 1)
prescribed security scan: 170 matches in 62 files, all reviewed
Phase C term matches: 8 in 3 test/smoke files
Phase C forbidden production runtime matches: 0
```

최종 publisher image:

```text
tag: market-briefing-publisher:phase-c-local
image ID: sha256:9608a6255e3f77fbfef29c042539fa66f6c8288fdc98c96d94d03027b2adc437
image size: 567864221 bytes
adapter: youtube-adapter.v1-2557edbd69b84c50
```

최종 이미지 내장 코드로 실행한 Phase C container smoke:

```text
status: PASS
weekly base content hash:
  3df127a9effbf2d08cb5868bdf953ab18177d403b143d4cba1d6aaaabbc3d2e9
weekly YouTube package hash:
  ac092c8a5964ab8eaa31ba82a3bff55cf9a2e5caeaa503e2d7880ca296d0759d
monthly base content hash:
  adb597da79a7a1880bb278a1aa668e41d40724af7363815932b99fb5b7adf9b8
monthly YouTube package hash:
  679700de29334484a0199094876e8d90b8747e5a1f20f2e24f34b1d67c9479e0
weekly/monthly assets: 5/5
weekly/monthly ZIP entries: 4/4
weekly/monthly source facts: 38/38
weekly/monthly long estimate: 300/300 seconds
weekly/monthly Shorts estimate: 41/41 seconds
weekly/monthly chapters/scenes: 10/10, 10/10
base artifacts unchanged: true/true
Dashboard: 375/768/1280 x light/dark = 6/6 PASS
overflow / console errors / missing labels: 0 / 0 / 0
forbidden upload/publish controls: 0
minimum action height: 44px
focus outline: 3px and visible
IAP verification / audit events: 6 / 6
Windows/Linux exact asset bytes: 5/5, 5/5 PASS
ZIP method: STORED
weekly ZIP sha256: 9d50b5dff24819f15019aad413c83d0f6cbbae1656044c6388517be711953a89
monthly ZIP sha256: 0d86bdf18f283bf550bac0b1267fbe8c2a63c91f8c7e6fc047bfd4ea2955048a
Python/browser external attempts: 0 / 0
GCP mutations: 0
YouTube API calls: 0
Instagram API calls: 0
Telegram API calls: 0
```

같은 최종 이미지로 Phase A와 Phase B container smoke도 다시 실행해 각각
PASS를 확인했다. Phase A는 Dashboard 6/6과 3-page PDF, Phase B는 주간 12장·
월간 15장과 세 레이아웃 exact dimensions, Dashboard 6/6을 유지했다. 세
스모크 모두 외부 요청·GCP 변경·채널 API 호출이 0이었다.

첫 독립 리뷰는 Critical 0, Important 8, Minor 1, Ready NO였다. 후속 공격 리뷰는
canonical asset, previous semantics, manifest filtering, Local store, atomic audit,
cross-runtime ZIP 문제를 추가로 찾아냈다. exact 5-asset 계약, provider-side
bounded list/range read, Shorts 고지 중복, renderer/worker fingerprint,
protocol-relative URL, `data_refs` 안전·비노출 오류, current asset exact bytes,
single-bundle audit/read와 ZIP_STORED를 TDD로 보완했다. production previous
adapter allowlist는 비워 두어 계약 위반이 있던 과거 digest를 모두 fail-closed한다.
향후 STORED release를 previous로 승격할 때는 digest allowlist, compatibility
package rebuild와 exact asset 검증을 함께 추가해야 한다. 최종 게이트는 집중
237/237, 전체 974/974, 새 이미지 Phase A/B/C smoke와 Windows/Linux byte 비교를
모두 통과했다.

근거 파일:

```text
output/youtube/phase22-youtube-review-package/youtube-phase-c-container-smoke.json
output/youtube/phase22-youtube-review-package/weekly_strategy_report/
output/youtube/phase22-youtube-review-package/monthly_strategy_report/
output/instagram/phase21-instagram-package/instagram-phase-b-container-smoke.json
output/pdf/phase20-dashboard-publication-foundation/publication-phase-a-container-smoke.json
```

375px dark Dashboard를 포함한 여섯 화면을 최종 산출물에서 직접 확인했다.
줄바꿈·한글 glyph·저장 링크·후보 목록·원고 panel·출처가 정상이고 clipping,
외부 이미지, 업로드·게시 control은 없었다.

## Known Limitations

- 현재 결과는 로컬 검토 패키지이며 GCP 배포, 공개 링크, YouTube 업로드·게시를
  수행하지 않는다.
- 장문 300~480초는 한국어 비공백 문자당 4자/초의 결정적 QA 추정치이며 실제
  화자의 속도·쉼·편집에 따른 재생 시간은 별도 제작 단계에서 달라질 수 있다.
- 사실 텍스트 1,200자 미만의 입력은 내용을 보강하지 않고 실패한다.
- 영상·음성·AI 이미지·썸네일 이미지는 생성하지 않고 검토용 원고와 프롬프트만
  만든다.
- 영문 `buy/sell/buying/selling`은 문맥과 관계없이 보수적으로 차단한다.
- production IAP/GCS 운영과 외부 채널 연동은 별도 승인·보안 게이트가 필요하다.
- 현재 production previous adapter allowlist는 비어 있다. 안전한 STORED adapter가
  실제로 retire된 뒤 별도 검증을 거쳐야 fallback 대상으로 등록할 수 있다.
- `mailto:` Markdown URI는 자동 network fetch가 아니므로 허용되며 독립 리뷰
  Minor로 기록했다. 외부 영상 도구에 전달하기 전 운영자 검토가 필요하다.

## Next Gate

Phase A·B·C Goal의 모든 PASS 게이트가 완료됐다. 다음 확장은 별도 Goal에서
subscriber web publishing을 검토하되, 공개 URL·
인증·보존기간·철회·감사·SEO·접근성 정책을 먼저 승인한 뒤 구현한다.
