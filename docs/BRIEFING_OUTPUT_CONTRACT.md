# BRIEFING_OUTPUT_CONTRACT.md

## 1. 목적

LLM 출력은 자유 텍스트가 아니라 JSON 계약을 따른다.  
하지만 이 JSON은 고정 문장 템플릿이 아니다.

핵심 원칙:

```text
JSON은 형식을 고정한다.
전문가 해석과 문장 톤은 고정하지 않는다.
```

V2의 출력 계약은 다음을 위해 존재한다.

```text
- 필수 섹션 검증
- 출처 검증
- Telegram 분할 제한
- 정규/비정규 발송 정책
- Quality Gate
- PDF/Web 렌더링
- 대시보드 미리보기
```

검증 가능한 schema:

```text
schemas/analysis-output.schema.json
schemas/structured-briefing.schema.json
schemas/event-clusters.schema.json
schemas/analyst-memo.schema.json
schemas/final-briefing.schema.json
schemas/source-ref.schema.json
```

---

# 2. 출력 계층

V2 브리핑 출력은 5개 계층으로 나뉜다.

```text
1. Evidence Layer
   입력 데이터와 출처

2. Event Cluster Layer
   중복 제거와 사건 단위 영향도 평가

3. Analysis Layer
   전문가 해석, 시장 성격, 수급의 질, 리스크 시나리오

4. Structured Layer
   Telegram/PDF/Web 렌더링용 구조

5. Final Delivery Layer
   실제 발송 후보 문장
```

`analysis_output.json`과 `structured_briefing.json`은 내부 JSON이며 최종 발송문이 아니다.  
`telegram_preview.txt`는 `final_briefing.parts`에서 렌더링한다.
실제 Telegram 발송은 `TELEGRAM_DELIVERY_CONTRACT.md`를 따른다.

---

# 3. 공통 출력 구조

```json
{
  "briefing_type": "intraday_flow_briefing",
  "title": "📊 장중 흐름 브리핑 2026-06-03",
  "datetime_kst": "2026-06-03 10:40",
  "purpose": "현재 시장을 움직이는 돈의 흐름을 판단한다.",
  "reader_question": "지금 돈이 어디로 들어가고 있나?",
  "one_line": "현재 시장은 AI 반도체 중심의 수급 확인 장세입니다.",
  "market_character": "수급 확인형 반도체 주도 장세",
  "delivery_policy": {
    "schedule_type": "regular",
    "delivery_required": true,
    "conditional_trigger": null,
    "quality_gate_mode": "repair_then_send"
  },

  "analyst_take": {
    "market_character": "",
    "core_judgment": "",
    "why_now": "",
    "what_changed": "",
    "what_to_watch": [],
    "base_case": "",
    "risk_case": "",
    "confidence": "medium"
  },

  "narrative_blocks": [
    {
      "block_id": "opening_view",
      "role": "opening",
      "title": "시장 성격",
      "text": ""
    }
  ],

  "summary_bullets": [],
  "sections": [],
  "source_refs": [],
  "risk_notes": [],

  "quality_flags": {
    "has_html_tags": false,
    "has_buy_sell_recommendation": false,
    "has_unsupported_numbers": false,
    "has_unverified_assertion": false,
    "template_like_output": false,
    "needs_human_review": false,
    "has_raw_data_gap_label": false,
    "has_raw_needs_confirmation_label": false
  },

  "style_directives": {
    "tone": "professional_market_commentary",
    "avoid_template_like_phrases": true,
    "telegram_density": "high_signal_low_noise",
    "allow_analyst_metaphor": true
  },

  "telegram": {
    "max_parts": 2,
    "target_parts": 1,
    "parts": []
  },

  "pdf": {
    "enabled": false,
    "sections": []
  }
}
```

---

# 4. analyst_take

`analyst_take`는 브리핑의 핵심이다.  
이 필드가 없으면 JSON은 단순 템플릿이 된다.

## 필수 역할

```text
- 시장 성격 규정
- 오늘/이번 주/이번 달의 핵심 판단
- 수급의 질 평가
- 산업 구조 또는 CAPEX 연결
- 확인해야 할 변수
- base/risk case
- 핵심 판단
- 근거
- 시나리오
- 다음 체크포인트
```

## 예시

```json
{
  "analyst_take": {
    "market_character": "AI 반도체 중심 수급 확인 장세",
    "core_judgment": "뉴스보다 반도체 대형주의 외국인 수급과 거래대금 지속성이 더 중요합니다.",
    "why_now": "HBM과 AI CAPEX 재료는 실적 추정치 변화로 연결될 수 있기 때문입니다.",
    "what_changed": "전일 대비 HBM 장비와 전력 인프라로 거래대금 확산 조짐이 생겼습니다.",
    "what_to_watch": [
      "SK하이닉스·삼성전자 외국인 순매수",
      "HBM 장비·PCB 후속 확산",
      "프로그램 매매 장 후반 유지"
    ],
    "base_case": "반도체 중심 선별 장세 지속",
    "risk_case": "장 후반 프로그램 매도 전환 시 차익실현 확대",
    "confidence": "medium"
  }
}
```

---

# 5. narrative_blocks

`narrative_blocks`는 전문가 톤을 살리는 자유 문장 블록이다.

```json
{
  "narrative_blocks": [
    {
      "block_id": "liquidity_quality",
      "role": "analysis",
      "title": "수급의 질",
      "text": "지수 상승 자체보다 중요한 것은 수급의 폭입니다. 대형 반도체로 거래대금이 몰렸지만, 후속주 확산이 제한된다면 장중 탄력은 짧아질 수 있습니다."
    }
  ]
}
```

## narrative_blocks 작성 원칙

```text
- 고정 문장을 반복하지 않는다.
- 그날의 시장 성격에 맞게 다르게 쓴다.
- 수급·거래대금·산업 연결을 반드시 포함한다.
- 추상적인 말보다 확인 가능한 체크포인트를 넣는다.
```

---

# 6. section

```json
{
  "section_id": "liquidity_check",
  "title": "수급 현황",
  "importance": 90,
  "lines": [
    "외국인 현물 수급이 반도체 대형주에 붙는지 확인해야 합니다.",
    "기관이 전력기기·장비주에 동반 유입되는지 확인합니다."
  ],
  "analyst_comment": "외국인과 기관이 같은 섹터를 사는 경우 시장 신뢰도가 크게 올라갑니다.",
  "data_refs": []
}
```

`analyst_comment`는 고정형 bullet을 보완하는 해석 필드다.

---

# 7. source_ref

```json
{
  "source": "DART",
  "source_tier": "S",
  "verification_status": "confirmed",
  "title": "HBM 투자 확대",
  "url": "https://..."
}
```

---

# 8. Telegram 제한

| 브리핑 | 발송 정책 | 기본 출력 | max_parts |
|---|---|---|---:|
| 오전 | 정규 고정 | Telegram 2~4분할 | 4 |
| 오전장중 | 정규 고정 | Telegram 1~2분할 | 2 |
| 오후 | 정규 고정 | Telegram 1~3분할 | 3 |
| 오후장중 | 정규 고정 | Telegram 1~2분할 | 2 |
| 장마감 | 정규 고정 | Telegram 2~4분할 | 4 |
| 주말뉴스 | 정규 고정 | Telegram 1~2분할 | 2 |
| 주간 전략 리포트 | 정규 고정 | Telegram 요약 + PDF 상세 | 2 |
| 월간 전략 리포트 | 정규 고정 | Telegram 요약 + PDF 상세 | 2 |
| 시간외 | 비정규 조건부 | Telegram 1~2분할 | 2 |

정규 브리핑은 결방하지 않는다.  
Quality Gate에서 BLOCK 항목이 발견되면 원문 그대로 렌더링하지 않고, 자동 수정·재생성·전문 문장 보정 후 발송한다.

비정규 브리핑은 발송 트리거가 있고 `Quality Score >= 85`이며 unresolved BLOCK이 없을 때만 발송한다.

---

# 8-1. Final Briefing

최종 발송 후보 문장은 `final_briefing.json`에 둔다.

```json
{
  "schema_version": "final_briefing.v1",
  "briefing_type": "morning_intraday_briefing",
  "prompt_profile": "final_writer.morning_intraday.flow_check.v1",
  "facts_locked": true,
  "max_parts": 2,
  "parts": []
}
```

불변 조건:

```text
final_briefing.parts <= structured_briefing.telegram.max_parts
final_briefing.parts는 Telegram Preview의 직접 입력이다.
Telegram live sender의 직접 입력도 final_briefing.parts뿐이다.
최종 작성 단계에서 새 숫자나 새 사실을 추가하지 않는다.
최종 문장은 JSON 라벨 복붙처럼 보이면 안 된다.
```

실제 발송 단계에서는 `telegram_send_manifest.json`을 남긴다.  
검증 schema는 `schemas/telegram-send-manifest.schema.json`이다.

---

# 9. 확인 필요와 데이터 부족 렌더링

내부 JSON은 확인 상태를 명확히 보존한다.

```json
{
  "verification_status": "needs_confirmation",
  "data_availability": "limited"
}
```

그러나 Telegram/PDF/Web에는 다음 표현을 직접 노출하지 않는다.

```text
- 확인 필요
- 데이터 없음
- 자료 없음
- 확인 불가
```

Renderer는 내부 상태를 전문 문장으로 변환한다.

```text
- 공식 확인 전이라 단정하기는 이르지만, 장중 수급 반응은 관찰 대상입니다.
- 현재 확인 가능한 근거는 제한적이므로, 후속 공시와 거래대금 반응을 함께 봐야 합니다.
- 재료 자체보다 실제 수급이 붙는지가 핵심입니다.
```

---

# 10. JSON이 강제해야 하는 것과 강제하면 안 되는 것

## 강제해야 하는 것

```text
- briefing_type
- title
- purpose
- source_refs
- risk_notes
- quality_flags
- delivery_policy
- telegram.max_parts
- 필수 섹션
- analyst_take 존재 여부
- 정규 브리핑 공통 완료 기준
```

## 강제하면 안 되는 것

```text
- 한줄 결론의 문장 표현
- 시장 해석의 리듬
- 전문가 코멘트의 문체
- 섹터 로테이션 설명의 문장 구조
- 확인 필요 상태를 설명하는 자연스러운 문장
```

---

# 11. 최종 원칙

브리핑은 JSON으로 생성하되, 출력은 고정 문구처럼 보이면 안 된다.

좋은 V2 브리핑은 다음을 만족한다.

```text
구조는 안정적
문장은 살아 있음
출처는 명확함
수급 해석은 깊음
Telegram은 간결함
PDF는 전문 리포트 같음
```

---

# 12. Publication Package V1

Dashboard HTML/PDF 발행물은 Telegram 발송문을 다른 형식으로 복사한 것이
아니다. `final_briefing.parts`는 계속 Telegram 최종 발송문의 유일한 입력이며,
장문 HTML/PDF는 아래 여섯 durable artifact를 함께 검증해 만든
`publication_package.v1`을 입력으로 사용한다.

```text
scheduled_job_run_manifest.json
durable_output_manifest.json
structured_briefing.json
final_briefing.json
quality_review.json
analyst_review.json
```

발행 패키지는 다음 조건을 모두 만족할 때만 생성한다.

```text
scheduled status = completed
durable status = completed
date / briefing_type / namespace 일치
final facts_locked = true
analyst facts_locked = true
quality block issue = 0
quality delivery_decision = send
professional review = pass
analyst review = pass
투자 지시, raw gap label, Secret-like 문자열, 로컬 절대경로 = 0
```

HTML/PDF와 manifest는 다음 content-addressed prefix에 create-only로 저장한다.

```text
publications/{date_kst}/{briefing_type}/{namespace}/{content_hash}/
  publication_package.json
  report.html
  report.pdf
  publication_manifest.json
```

`publication_manifest.json`은 요청된 모든 산출물이 생성되고 checksum이 계산된
후 마지막에 기록한다. Dashboard는 manifest가 없는 prefix를 표시하지 않으며,
manifest/package identity, canonical content hash, package checksum, asset checksum,
MIME type, immutable prefix를 다시 검증한다.

동일 source run 재시도는 source manifest의 시작 시각을 deterministic
`created_at`으로 사용한다. create-only 충돌이 발생하면 기존 객체와 새 객체의
바이트가 정확히 같을 때만 이미 완료된 단계로 인정하며, 다르면
`artifact_content_mismatch`로 중단한다. PDF 생성 실패 뒤에도 HTML은 검토
근거로 남지만 완료 manifest는 쓰지 않는다.

Dashboard 다운로드 입력은 `html` 또는 `pdf` allowlist뿐이다. 브라우저 입력을
GCS object key, URL, MIME type, filename 또는 disposition으로 사용하지 않는다.
`QA_PASS`와 `APPROVED`만 미리보기/다운로드할 수 있고, `NEEDS_REVIEW`는 상태를
표시하되 다운로드를 차단한다.

cloud Dashboard의 report/download 경계는 서버 설정의 IAP audience로 서명된
identity를 검증한다. 성공한 접근은 actor, asset ID, checksum, action, 시각을
create-only 감사 객체로 남긴다. 감사 저장 실패 시 asset body를 반환하지
않는다. 감사 버킷이나 IAP audience가 없는 cloud 설정은 시작 단계에서
fail-closed한다.

Phase A에는 외부 publish/post/upload route가 없고 공개 발행도 없다. Instagram
카드 패키지는 Phase B, YouTube 콘텐츠 패키지는 Phase C의 별도 계약과 PASS
게이트에서 추가한다. 두 단계 모두 외부 자동 게시를 포함하지 않는다.

---

# 13. Instagram Package V1

Phase B Instagram 산출물은 `publication_package.v1`의 주간·월간 승인 사실만
사용하는 검토용 sidecar다. `final_briefing.parts`와 Telegram 발송 경로를
변경하지 않는다.

```text
instagram_package.v1
instagram_manifest.v1
layouts = [4x5, 1x1, 9x16]
card count = 3..5
status = QA_PASS | NEEDS_REVIEW | FAILED
```

모든 레이아웃은 동일한 card 순서와 사실을 가져야 하며 dimensions는 각각
1080x1350, 1080x1080, 1080x1920으로 고정한다. visible text, caption, hashtags,
alt text에는 새 숫자·판단을 추가하지 않는다. 각 alt text는 visible title,
body, bullets, source labels, FACTS LOCKED와 투자 비권유 면책을 포함한다.

```text
publications/{date_kst}/{briefing_type}/{namespace}/{content_hash}/instagram/
  {renderer_version}/{instagram_package_hash}/
```

`renderer_version`은 template/CSS뿐 아니라 Playwright, Chromium과 폰트 환경을
구분한다. 모든 asset을 생성하고 checksum·MIME·PNG dimensions·bounded decode를
검증한 뒤 `instagram_manifest.json`을 마지막에 create-only로 쓴다. manifest가
QA_PASS이면 모든 asset은 GENERATED/QA_PASS여야 하며 object key는 해당
immutable prefix 밖으로 나갈 수 없다.

Dashboard는 현재 또는 이전 유효 renderer manifest를 발견하더라도 base
identity, package canonical hash, renderer version, manifest/package checksum,
asset allowlist와 실제 PNG를 다시 검증한다. IAP identity와 create-only access
audit가 실패하면 asset body를 반환하지 않는다.

영문 buy/sell 계열, 투자 지시, 목표가·손절가·배분, raw gap label, secret-like
token과 내부 경로는 fail-closed한다. Instagram/Meta post·publish API, credential,
공개 링크, 자동 게시 route는 계약에 포함되지 않는다.

---

# 14. YouTube Review Package V1

Phase C YouTube 산출물은 `publication_package.v1`의 승인된 주간·월간 사실만
사용하는 검토용 sidecar다. `final_briefing.parts`와 Telegram 발송 경로, Phase A
HTML/PDF 및 Phase B Instagram asset을 변경하지 않는다.

```text
youtube_package.v1
youtube_manifest.v1
briefing_type = weekly_strategy_report | monthly_strategy_report
approved non-space fact text >= 1200 characters
long estimate = 300..480 seconds
Shorts estimate <= 60 seconds
asset count = 5
status = QA_PASS | NEEDS_REVIEW | FAILED
```

source fact는 ID와 원본 경로를 유지하고 승인된 숫자·판단만 사용한다. 사실량이
부족하면 `insufficient_youtube_facts`로 중단하며 반복·padding·새 수치를 만들지
않는다. 제목 3개, 썸네일 문구 2~3개, 장문·Shorts 원고, chapter·scene,
description과 pinned comment는 모두 검토 대상이다.

```text
publications/{date_kst}/{briefing_type}/{namespace}/{content_hash}/youtube/
  {adapter_version}/{youtube_package_hash}/
```

review asset은 `long_script.md`, `shorts_script.md`, `video_prompt.md`,
`youtube-package.zip`, `youtube_package.json`의 정확히
다섯 개다. 모든 checksum·MIME·UTF-8·size·canonical hash를 검증한 뒤
`youtube_manifest.json`을 마지막에 create-only로 쓴다. ZIP은 네 review entry만
허용하며 traversal, symlink, encryption, CRC와 entry 크기를 bounded 검증한다.
ZIP entry는 runtime별 deflate 구현 차이를 제거하기 위해 모두 `ZIP_STORED`여야
하며 Windows와 publisher Linux image의 bytes가 정확히 같아야 한다.
GCS 구현은 manifest 후보 목록에 provider `max_results`를 적용하고 text/JSON은
2 MiB, ZIP은 8 MiB의 range read로 제한한 뒤 초과 byte를 받으면 fail-closed한다.

Dashboard는 현재 adapter를 우선하고 최대 64개의 이전 후보에서 유효 manifest만
fallback한다. base/package identity, adapter version, exact asset allowlist와
실제 bytes를 재검증한다. 서명된 IAP identity와 create-only access audit가
실패하면 asset body를 반환하지 않는다.

이전 adapter는 explicit digest allowlist, base에서 재생성한 compatibility package
exact equality, canonical Markdown/ZIP bytes를 모두 통과해야 한다. allowlist가
비어 있으면 모든 previous adapter를 fail-closed한다. bundle load와 asset read,
감사 checksum은 하나의 검증 snapshot을 사용해 TOCTOU를 허용하지 않는다.

투자 지시, 목표가·손절가·배분, raw gap label, secret-like token, 내부 절대경로는
fail-closed한다. 영상·음성·이미지 생성, YouTube/Google API, OAuth credential,
upload·post·publish·schedule route, 공개 링크와 자동 게시 기능은 계약에
포함되지 않는다.
