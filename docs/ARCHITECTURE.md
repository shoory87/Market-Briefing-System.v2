# ARCHITECTURE.md

이 문서는 투자 브리핑 시스템 V2의 논리 아키텍처를 정의한다.  
기술 스택은 Python CLI 우선으로 확정하고, 데이터와 책임 경계는 코딩 전에 고정한다.

---

## 1. 전체 흐름

```text
Raw Data
→ Collection Manifest
→ Evidence Pack
→ Master Context
→ Event Clusters
→ Analysis Input
→ Analysis Output
→ Structured Briefing
→ Analyst Memo
→ Final Briefing
→ Quality Review
→ Analyst Review
→ Renderer
→ Telegram Delivery
→ Telegram/PDF/Web
```

---

## 2. 계층별 책임

## Raw Data

원천 데이터를 그대로 보관한다.

```text
- 시장 지수
- 거래대금
- 외국인/기관 수급
- 프로그램 매매
- ETF 흐름
- 뉴스/공시/실적/매크로 이벤트
```

## Collection Manifest

공식 소스 레지스트리에서 브리핑별 수집 대상과 로컬 raw snapshot 경로를 고정한다.

```text
- collection_manifest.json
- raw_data/{source_id}.json
- source_health
- output_keys
```

## Evidence Pack

LLM이 사용할 수 있는 검증된 근거 묶음이다.

```text
- verified_facts
- confirmed_events
- needs_confirmation
- unsupported_items
```

LLM은 `evidence_pack` 밖의 숫자를 생성하면 안 된다.

## Master Context

모든 브리핑 생성 단계가 공유하는 운영 기준이다.

```text
- JSON은 최종 브리핑이 아니다.
- 최종 발송문은 전문 애널리스트 톤으로 별도 작성한다.
- 뉴스보다 수급·거래대금·ETF·프로그램 매매를 우선한다.
- 금지 표현과 출처 정책을 모든 단계에 전달한다.
```

## Event Clusters

뉴스·공시·지표를 개별 항목이 아니라 사건 단위로 묶는다.

```text
- 중복 제거
- 같은 사건의 후속 뉴스 병합
- 클러스터별 투자 영향도 평가
- 점수 근거 보존
```

## Analysis Input

전문가 해석에 필요한 구조화된 컨텍스트다.

```text
- market_context
- liquidity_context
- industry_context
- risk_context
```

## Analysis Output

시장 해석과 전문가 판단이다.

```text
- analyst_take
- narrative_blocks
- confidence
- scenario
- checkpoints
```

## Structured Briefing

Telegram/PDF/Web 렌더링을 위한 출력 계약이다.

```text
- briefing_type
- delivery_policy
- source_refs
- judgment_refs
- quality_flags
- telegram
- pdf
```

## Analyst Memo

최종 작성 전 애널리스트 사고 메모다.

```text
- market_read
- liquidity_read
- event_cluster_read
- scenario_notes
- risk_notes
- final_writer_instructions
```

구독자에게 직접 발송하지 않으며, final writer가 전문 문장으로 재작성할 기준을 제공한다.

## Final Briefing

실제 발송 후보 문장이다.

```text
- prompt_profile
- facts_locked
- max_parts
- parts
- derived_from
```

`telegram_preview.txt`는 `final_briefing.parts`에서 렌더링한다.

## Quality Review

발송 전 안전성과 전문성을 검수한다.

```text
- block_issues
- warn_issues
- quality_score
- professional_quality
- repair_actions
- delivery_decision
```

## Analyst Review

전문 애널리스트 품질을 2차로 점검한다.

```text
- professional_quality_score
- dimension_scores
- issue_codes
- rewrite_instructions
- facts_locked
```

## Telegram Delivery

실제 Telegram 발송 판단과 로그 산출물이다.

```text
- preview / dry_run / live mode
- dispatch_decision
- dispatch_status
- idempotency_key
- telegram_send_manifest.json
```

Telegram sender는 `final_briefing.parts`를 재작성하지 않는다.  
발송 계약은 `TELEGRAM_DELIVERY_CONTRACT.md`를 따른다.

리뷰는 사실·숫자·출처를 바꾸지 않고, 문장과 판단의 질만 보정 대상으로 삼는다.

## Renderer

JSON을 구독자용 문장으로 변환한다.

```text
- Telegram은 압축한다.
- PDF는 상세화한다.
- “확인 필요”, “데이터 없음” 라벨을 직접 노출하지 않는다.
- 확인 상태와 근거 한계를 전문 문장으로 풀어 쓴다.
```

---

## 3. 주요 계약 파일

```text
docs/DATA_CONTRACT.md
docs/DATA_SOURCE_STRATEGY.md
docs/PHASE6_DATA_COLLECTOR_EXPANSION.md
docs/PHASE7_COLLECTION_TO_BRIEFING_INPUT.md
docs/TECH_STACK.md
docs/LLM_PROVIDER_ROUTING.md
docs/RUNTIME_AND_SECRETS.md
docs/OPERATING_MODEL.md
schemas/evidence-pack.schema.json
schemas/analysis-output.schema.json
schemas/structured-briefing.schema.json
schemas/quality-review.schema.json
schemas/analyst-review.schema.json
schemas/event-clusters.schema.json
schemas/analyst-memo.schema.json
schemas/final-briefing.schema.json
configs/model_routing.example.json
configs/master_context.example.json
```

문서가 의도와 원칙을 설명하고, schema가 검증 가능한 구조를 정의한다.

---

## 3-1. 실행 로드맵

```text
Python CLI
→ GitHub 저장/관리/리뷰
→ GCP Cloud Run + Scheduler
→ 관리자 대시보드
```

초기 구현은 Python CLI로 시작한다.  
운영 확장 단계에서는 GCS가 산출물 아카이브를, Firestore가 실행 상태와 메타데이터를 맡는다.

---

## 4. 발송 정책

```text
정규 브리핑:
- 결방 없음
- BLOCK 항목은 보정 후 발송

비정규 브리핑:
- 시간외만 해당
- 트리거와 Quality Gate 기준을 충족할 때만 발송
```

---

## 5. 확장 원칙

```text
- 브리핑 유형을 추가할 때는 목적, 입력, analyst_take, max_parts, Quality Gate를 함께 정의한다.
- JSON 필드를 추가할 때는 schema와 문서를 함께 갱신한다.
- 렌더러가 문장 톤을 고정 템플릿처럼 만들면 Quality Gate 경고 대상이다.
- 공식 데이터 수집은 `DATA_SOURCE_STRATEGY.md`의 공식 API/웹페이지/RSS 기준을 따른다.
- 실제 LLM API 호출은 `LLM_PROVIDER_ROUTING.md`의 브리핑별 라우팅을 따른다.
- secret은 `RUNTIME_AND_SECRETS.md` 기준으로 관리한다.
```
