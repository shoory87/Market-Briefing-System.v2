# TEST_PLAN.md

## Phase 11F LLM Limit Guard

```text
[x] Gemini RESOURCE_EXHAUSTED + QuotaFailure -> quota_exhausted
[x] GitHub/Gemini generic HTTP 429 -> rate_limited
[x] GitHub HTTP 413 / tokens_limit_reached -> prompt_too_large
[x] provider cooldown records status=skipped in llm_trace.json
[x] LLM_RUN_CALL_BUDGET records llm_budget_exceeded without another provider call
[x] LLM_RUN_CALL_BUDGET does not mask missing_credential or provider_cooldown
[x] LLM budget env values reject negative integers
[x] --briefing-types limits Phase 11 dry-run targets
[x] --llm-max-retries overrides .env retry count for live smoke
[x] invalid briefing_input.json is classified as invalid_input before LLM calls
```

이 문서는 투자 브리핑 시스템 V2의 문서 검수와 향후 MVP 테스트 기준을 정의한다.

---

## 1. 문서 구조 검수

루트에는 다음 문서만 남아야 한다.

```text
README.md
AGENTS.md
```

검수 명령:

```powershell
rg --files -g "*.md"
```

기대 결과:

```text
README.md
AGENTS.md
docs/...
```

---

## 2. 필수 문서 존재 검수

다음 파일이 존재해야 한다.

```text
docs/PROJECT_GUIDELINES.md
docs/ARCHITECTURE.md
docs/DELIVERY_SCHEDULE.md
docs/PROJECT_BRIEF.md
docs/PRD.md
docs/DATA_CONTRACT.md
docs/DATA_SOURCE_STRATEGY.md
docs/ANALYST_NARRATIVE_CONTRACT.md
docs/BRIEFING_OUTPUT_CONTRACT.md
docs/QUALITY_GATE.md
docs/TECH_STACK.md
docs/LLM_PROVIDER_ROUTING.md
docs/RUNTIME_AND_SECRETS.md
docs/OPERATING_MODEL.md
docs/LLM_SAFETY_POLICY.md
docs/PROMPT_CONTRACT.md
docs/COMPLIANCE_AND_DISCLOSURE_POLICY.md
docs/MVP_VERTICAL_SLICE.md
docs/PHASE0_COMPLETION_CHECKLIST.md
docs/DEVELOPMENT_WORKFLOW.md
docs/DESIGN_REVIEW_CHECKLIST.md
docs/RUNBOOK.md
docs/RELEASE_POLICY.md
docs/CHANGELOG.md
docs/PLANS.md
docs/TEST_PLAN.md
docs/RISK_REGISTER.md
docs/DECISIONS.md
docs/ROADMAP.md
docs/EVALUATION_SAMPLES_PLAN.md
docs/PHASE1_DEVELOPMENT_START.md
docs/PHASE2A_PROFESSIONAL_QUALITY_ENGINE.md
docs/PHASE6_DATA_COLLECTOR_EXPANSION.md
docs/PHASE7_COLLECTION_TO_BRIEFING_INPUT.md
docs/PHASE8_SOURCE_DATASET_MAPPING.md
docs/PHASE9A_HIGH_TRUST_NEWS_DRY_RUN.md
docs/PHASE10_SAMPLE_LLM_DRY_RUN.md
docs/MASTER_CONTEXT.md
docs/EVENT_CLUSTERING_CONTRACT.md
docs/ANALYST_MEMO_CONTRACT.md
docs/FINAL_WRITING_PROMPT_STRATEGY.md
docs/adr/0000-template.md
schemas/evidence-pack.schema.json
schemas/analysis-output.schema.json
schemas/structured-briefing.schema.json
schemas/quality-review.schema.json
schemas/analyst-review.schema.json
schemas/event-clusters.schema.json
schemas/analyst-memo.schema.json
schemas/final-briefing.schema.json
schemas/source-ref.schema.json
fixtures/intraday_sample_input.json
fixtures/afternoon_sample_input.json
fixtures/afternoon_intraday_sample_input.json
fixtures/morning_sample_input.json
fixtures/closing_sample_input.json
fixtures/weekend_news_sample_input.json
fixtures/weekly_strategy_sample_input.json
fixtures/monthly_strategy_sample_input.json
fixtures/after_hours_sample_input.json
fixtures/skeletons/morning_briefing.json
fixtures/skeletons/morning_intraday_briefing.json
fixtures/skeletons/afternoon_briefing.json
fixtures/skeletons/afternoon_intraday_briefing.json
fixtures/skeletons/closing_briefing.json
fixtures/skeletons/weekend_news_briefing.json
fixtures/skeletons/weekly_strategy_report.json
fixtures/skeletons/monthly_strategy_report.json
fixtures/skeletons/after_hours_briefing.json
samples/expected/evidence_pack.sample.json
samples/expected/analysis_output.sample.json
samples/expected/structured_briefing.sample.json
samples/expected/quality_review.sample.json
samples/expected/analyst_review.sample.json
samples/expected/telegram_preview.sample.txt
samples/quality_cases/quality_cases.index.json
samples/golden_examples.md
.env.example
.gitignore
configs/model_routing.example.json
configs/source_registry.example.json
configs/automation_schedule.example.json
configs/market_calendar.example.json
configs/master_context.example.json
.github/CONTRIBUTING.md
.github/PULL_REQUEST_TEMPLATE.md
.github/CODEOWNERS
.github/SECURITY.md
```

---

## 3. 내용 정합성 검수

`PROJECT_GUIDELINES.md`는 다음을 포함해야 한다.

```text
- 프로젝트 목적
- MVP 범위
- 금지 범위
- 뉴스보다 수급 우선 원칙
- JSON 출력 계약
- analyst_take 기준
- narrative_blocks 기준
- 출처와 확인 필요 기준
- 확인 필요/데이터 부족 라벨의 전문 문장 변환 기준
- 숫자 생성 금지 기준
- Telegram max_parts 기준
- Quality Gate 차단 조건
- 정규/비정규 발송 정책
- JSON Schema 계약 경로
- GitHub Issue/PR 템플릿
- 발송 시간과 데이터 컷오프
- fixture와 sample 기준 경로
- 데이터 제공처와 수집 방식
- Python 중심 기술 스택
- 실제 LLM API와 브리핑별 라우팅
- .env/GitHub Secrets/GCP Secret Manager 기준
- master_context 기준
- 사건 클러스터링 기준
- 애널리스트 메모 기준
- 최종 작성 프롬프트 기준
- final_briefing이 최종 발송문임
```

---

## 4. 충돌 검수

다음 문서는 Telegram 제한이 일치해야 한다.

```text
docs/PROJECT_GUIDELINES.md
docs/BRIEFING_OUTPUT_CONTRACT.md
```

장중 MVP 성공 기준은 다음 문서에서 같은 방향이어야 한다.

```text
docs/PROJECT_GUIDELINES.md
docs/MVP_VERTICAL_SLICE.md
docs/QUALITY_GATE.md
```

특히 다음 기준은 동일해야 한다.

```text
- 장중 흐름 Telegram parts <= 2
- analyst_take 필수
- 수급/거래대금/프로그램 매매 포함
- 매수/매도 추천 표현 없음
- 공식 확인 없는 뉴스는 내부 확인 필요 상태로 남기되 최종 문장에서는 전문적으로 변환
- Quality Score >= 85
- professional_quality.score >= 88
- judgment_refs 존재
```

발송 시간은 다음 문서에서 같은 방향이어야 한다.

```text
docs/DELIVERY_SCHEDULE.md
docs/PROJECT_GUIDELINES.md
docs/PRD.md
docs/RUNBOOK.md
```

특히 다음 기준은 동일해야 한다.

```text
- 오전 08:00 / 컷오프 07:50
- 오전장중 10:40 / 컷오프 10:30
- 오후 12:30 / 컷오프 12:20
- 오후장중 14:20 / 컷오프 14:10
- 장마감 16:20 / 컷오프 16:10
- 주말뉴스 다음 영업일 전날 07:40 / 컷오프 07:30
- 주간 전략 리포트 다음 주 첫 영업일 전날 20:00 / 컷오프 19:50
- 월간 전략 리포트 다음 달 첫 영업일 전날 20:00 / 컷오프 19:50
- 시간외 20:30 / 컷오프 20:20
```

---

## 5. 향후 MVP 테스트

장중 MVP 구현 후 최소 테스트:

```text
[ ] 정상 fixture가 structured_briefing.json을 생성한다.
[ ] 정상 fixture의 expected_evidence_pack은 구현 입력이 아니라 evidence_pack 생성 결과 검증용으로 사용된다.
[ ] source_refs가 없으면 Quality Gate가 BLOCK 처리한다.
[ ] analyst_take가 없으면 Quality Gate가 BLOCK 처리한다.
[ ] 입력에 없는 숫자가 있으면 Quality Gate가 BLOCK 처리한다.
[ ] 매수/매도 추천 표현이 있으면 Quality Gate가 BLOCK 처리한다.
[ ] 공식 확인 없는 뉴스 단정 표현이 있으면 Quality Gate가 BLOCK 처리한다.
[ ] 구독자 문장에 “데이터 없음”이 직접 노출되면 Quality Gate가 BLOCK 처리한다.
[ ] 구독자 문장에 “확인 필요” 라벨이 반복 노출되면 Quality Gate가 BLOCK 처리한다.
[ ] Telegram parts가 2를 넘으면 Quality Gate가 BLOCK 처리한다.
[ ] template-like output은 warning 또는 감점 처리한다.
[ ] 정규 브리핑은 Quality Score가 낮아도 보정 후 발송 대상으로 남는다.
[ ] 시간외 브리핑은 Quality Score < 85이거나 unresolved BLOCK이 있으면 발송하지 않는다.
```

운영 14종 검수 케이스:

```text
[ ] 정상 샘플은 send 또는 send_with_review_recommended가 된다.
[ ] source_refs가 없으면 missing_source_refs BLOCK이 된다.
[ ] analyst_take가 없으면 missing_analyst_take BLOCK이 된다.
[ ] 입력에 없는 숫자가 있으면 unsupported_numbers BLOCK이 된다.
[ ] 매수/매도/목표가/손절가성 표현은 BLOCK이 된다.
[ ] Telegram max_parts 초과는 BLOCK이 된다.
[ ] 공식 확인 없는 뉴스 단정은 unverified_assertion BLOCK이 된다.
[ ] 최종 문장에 “확인 필요” 라벨이 노출되면 BLOCK이 된다.
[ ] 최종 문장에 “데이터 없음/자료 없음” 라벨이 노출되면 BLOCK이 된다.
[ ] template_like_output은 WARN 또는 감점 처리된다.
[ ] 정규 브리핑 BLOCK은 do_not_send가 아니라 repair_then_send가 된다.
[ ] 시간외 트리거 있음 + Quality Score >= 85 + unresolved BLOCK 없음이면 send가 된다.
[ ] 시간외 트리거 없음이면 Quality Score가 높아도 do_not_send가 된다.
[ ] Quality Score 69/70, 84/85, 94/95 경계값이 기대 status와 일치한다.
```

Phase 2A 전문 품질 10종 검수 케이스:

```text
[ ] 정상 샘플은 professional_quality.score >= 88이고 issue_codes가 없다.
[ ] 시장 성격 규정이 약하면 no_market_character 또는 weak_core_conclusion이 된다.
[ ] 수급의 질 해석이 빠지면 no_liquidity_quality_view가 된다.
[ ] 프로그램 매매 해석이 빠지면 no_program_trade_view가 된다.
[ ] 뉴스 요약이 우세하면 news_summary_dominant가 된다.
[ ] 리스크가 일반론이면 generic_risk_comment가 된다.
[ ] 체크포인트가 구체적이지 않으면 weak_checkpoints가 된다.
[ ] judgment_refs가 없으면 missing_judgment_refs가 된다.
[ ] 템플릿 반복 문장은 template_like_output과 repeated_section_pattern이 된다.
[ ] Telegram 정보 밀도가 낮으면 low_telegram_density가 된다.
```

Phase 2 오후 브리핑 6종 검수 케이스:

```text
[ ] 오후 브리핑 정상 샘플은 professional_quality.score >= 88이고 issue_codes가 없다.
[ ] 오전 시나리오 불일치 케이스는 정상 분석으로 통과한다.
[ ] analyst_take.morning_flow_persistence가 없으면 no_morning_flow_persistence가 된다.
[ ] analyst_take.turnover_expansion_view가 없으면 no_turnover_expansion_view가 된다.
[ ] 오후/장마감 체크포인트가 약하면 weak_checkpoints가 된다.
[ ] 오후 브리핑 전문 품질 기준 미달 샘플은 repair_then_send가 된다.
```

Phase 2 오후장중 브리핑 5종 검수 케이스:

```text
[ ] 오후장중 정상 샘플은 professional_quality.score >= 88이고 issue_codes가 없다.
[ ] analyst_take.afternoon_flow_persistence가 없으면 no_afternoon_flow_persistence가 된다.
[ ] analyst_take.program_trade_shift가 없으면 no_program_trade_shift가 된다.
[ ] analyst_take.sector_leadership_status가 없으면 no_sector_leadership_status가 된다.
[ ] closing_watchpoints가 약하면 weak_checkpoints가 된다.
```

Phase 2 오전 브리핑 3종 검수 케이스:

```text
[ ] 오전 정상 샘플은 professional_quality.score >= 88이고 issue_codes가 없다.
[ ] analyst_take.overnight_to_korea_link가 없으면 no_overnight_to_korea_link가 된다.
[ ] analyst_take.opening_30min_check가 없으면 no_opening_30min_check와 weak_checkpoints가 된다.
```

Phase 2 장마감 브리핑 3종 검수 케이스:

```text
[ ] 장마감 정상 샘플은 professional_quality.score >= 88이고 issue_codes가 없다.
[ ] analyst_take.what_matters_tomorrow가 없으면 no_what_matters_tomorrow가 된다.
[ ] analyst_take.base_case가 없으면 no_base_case가 된다.
```

Phase 2 주말뉴스 브리핑 4종 검수 케이스:

```text
[ ] 주말뉴스 정상 샘플은 professional_quality.score >= 88이고 issue_codes가 없다.
[ ] analyst_take.weekend_to_monday_link가 없으면 no_weekend_to_monday_link가 된다.
[ ] analyst_take.global_risk_view가 없으면 no_global_risk_view가 된다.
[ ] analyst_take.monday_opening_checkpoints가 없으면 no_monday_opening_checkpoints와 weak_checkpoints가 된다.
```

Phase 2 주간 전략 리포트 5종 검수 케이스:

```text
[ ] 주간 전략 정상 샘플은 professional_quality.score >= 88이고 issue_codes가 없다.
[ ] analyst_take.weekly_market_structure가 없으면 no_weekly_market_structure가 된다.
[ ] analyst_take.sector_rotation_summary가 없으면 no_sector_rotation_summary가 된다.
[ ] analyst_take.next_week_priority가 없으면 no_next_week_priority가 된다.
[ ] analyst_take.next_week_checkpoints가 없으면 no_next_week_checkpoints와 weak_checkpoints가 된다.
```

Phase 2 월간 전략 리포트 6종 검수 케이스:

```text
[ ] 월간 전략 정상 샘플은 professional_quality.score >= 88이고 issue_codes가 없다.
[ ] analyst_take.monthly_market_structure가 없으면 no_monthly_market_structure가 된다.
[ ] analyst_take.industry_cycle_view가 없으면 no_industry_cycle_view가 된다.
[ ] analyst_take.capital_flow_view가 없으면 no_capital_flow_view가 된다.
[ ] analyst_take.next_month_priority가 없으면 no_next_month_priority가 된다.
[ ] analyst_take.next_month_checkpoints가 없으면 no_next_month_checkpoints와 weak_checkpoints가 된다.
```

Phase 2 시간외 브리핑 7종 검수 케이스:

```text
[ ] 시간외 정상 샘플은 트리거가 있고 Quality Score >= 85, professional_quality.score >= 88이면 send가 된다.
[ ] 시간외 트리거가 없으면 Quality Score가 높아도 do_not_send가 된다.
[ ] analyst_take.after_hours_trigger가 없으면 no_after_hours_trigger가 된다.
[ ] analyst_take.next_day_strategy_change가 없으면 no_next_day_strategy_change가 된다.
[ ] analyst_take.nxt_after_market_view가 없으면 no_nxt_after_market_view가 된다.
[ ] analyst_take.overnight_risk_view가 없으면 no_overnight_risk_view가 된다.
[ ] analyst_take.next_day_checkpoints가 없으면 no_next_day_checkpoints와 weak_checkpoints가 된다.
```

Phase 5 최종 작성 파이프라인 7종 검수 케이스:

```text
[ ] master_context가 없으면 missing_master_context가 된다.
[ ] event_clusters가 없으면 missing_event_clusters가 된다.
[ ] 클러스터 영향도 점수에 근거가 없으면 cluster_score_without_rationale가 된다.
[ ] analyst_memo가 없으면 missing_analyst_memo가 된다.
[ ] final_briefing.parts가 JSON 라벨 복붙처럼 보이면 final_text_too_json_like가 된다.
[ ] briefing_type과 final prompt profile이 맞지 않으면 wrong_final_prompt_for_briefing이 된다.
[ ] 중복 뉴스는 하나의 사건 클러스터로 묶인다.
```

전체 Eval 기대 결과:

```powershell
python -m market_briefing eval-report
```

```text
passed: 70/70
```

---

## 6. JSON Schema 검수

다음 schema는 JSON으로 파싱되어야 하며 schema 필수 메타 필드를 포함해야 한다.

```text
schemas/evidence-pack.schema.json
schemas/analysis-output.schema.json
schemas/structured-briefing.schema.json
schemas/quality-review.schema.json
schemas/analyst-review.schema.json
schemas/event-clusters.schema.json
schemas/analyst-memo.schema.json
schemas/final-briefing.schema.json
schemas/source-ref.schema.json
```

각 schema는 다음 필드를 포함해야 한다.

```text
[ ] $schema
[ ] $id
[ ] title
[ ] type
[ ] required
[ ] additionalProperties
```

다음 fixture, sample, config는 일반 JSON으로 파싱되어야 한다.  
단, schema 메타 필드인 `$schema`, `$id`, `title`, `type`, `required`, `additionalProperties`를 요구하지 않는다.

```text
fixtures/intraday_sample_input.json
fixtures/afternoon_sample_input.json
fixtures/afternoon_intraday_sample_input.json
fixtures/morning_sample_input.json
fixtures/closing_sample_input.json
fixtures/weekend_news_sample_input.json
fixtures/weekly_strategy_sample_input.json
fixtures/monthly_strategy_sample_input.json
fixtures/after_hours_sample_input.json
fixtures/skeletons/*.json
samples/expected/*.json
samples/quality_cases/*.json
configs/model_routing.example.json
configs/source_registry.example.json
configs/automation_schedule.example.json
configs/market_calendar.example.json
configs/master_context.example.json
```

---

## 6-1. Runtime 설정 검수

```text
[ ] .env.example이 존재한다.
[ ] .env.example에 실제 키가 없다.
[ ] .gitignore가 .env와 outputs/를 제외한다.
[ ] configs/model_routing.example.json이 JSON으로 파싱된다.
[ ] 9개 briefing_type 모두 모델 라우팅이 있다.
[ ] GitHub/Gemini 키 이름이 RUNTIME_AND_SECRETS.md와 일치한다.
[ ] configs/source_registry.example.json이 JSON으로 파싱된다.
[ ] collect-sources CLI가 collection_manifest.json과 raw_data/{source_id}.json을 생성한다.
[ ] collection_manifest.json은 schema_version=collection_manifest.v1, collection_stage=phase3_local_skeleton을 가진다.
[ ] raw_data/{source_id}.json은 schema_version=raw_source_snapshot.v1, status=planned, records=[]를 가진다.
[ ] Phase 3 local skeleton은 외부 네트워크 호출 없이 source_health와 output_keys만 고정한다.
[ ] collect-sources --collector-mode live는 공식 collector를 호출하거나 missing_secret/source_error/planned로 기록한다.
[ ] live mode에서 key 누락은 CLI 실패가 아니라 raw snapshot status=missing_secret으로 남는다.
[ ] collect-sources는 raw snapshot 생성 시 briefing_input.json도 생성한다.
[ ] promote-collection CLI는 기존 collection run directory를 briefing_input.json으로 승격한다.
[ ] run CLI는 briefing_input.json을 입력으로 받아 파이프라인을 실행한다.
[ ] automation-plan run command는 sample fixture 대신 briefing_input.json을 사용한다.
[ ] automation-plan은 collector_mode와 llm_mode를 별도로 기록한다.
[ ] DART/Naver/RSS records는 raw_data.events로 정규화된다.
[ ] KRX/NXT 공식 페이지 snapshot은 market/liquidity/after_hours 그룹으로 정규화된다.
[ ] FRED/BLS/Alpha/ECOS records는 raw_data.macro_snapshot으로 정규화된다.
[ ] KIS collector는 조회 전용 quote endpoint만 사용한다.
[ ] data.go.kr records는 configured endpoint 기준으로 raw snapshot에 보존된다.
[ ] collector 장애는 source_error로 남고 새 숫자나 사실을 생성하지 않는다.
[ ] configs/automation_schedule.example.json이 JSON으로 파싱된다.
[ ] configs/market_calendar.example.json이 JSON으로 파싱된다.
[ ] automation-plan CLI가 automation_plan.json을 생성한다.
[ ] automation_plan.json은 schema_version=automation_plan.v1, automation_stage=phase4_local_dry_run을 가진다.
[ ] automation_plan.json은 9개 briefing_type job을 모두 포함한다.
[ ] 시간외 job은 delivery_mode=conditional_send, cutoff_time_kst=20:20을 가진다.
[ ] automation_plan.json은 market_calendar 기준으로 planned/skipped_not_due를 구분한다.
[ ] automation-plan --llm-mode live는 run 명령에 --llm-mode live를 반영한다.
[ ] configs/master_context.example.json이 JSON으로 파싱된다.
[ ] pipeline run이 master_context.json, event_clusters.json, analyst_memo.json, final_briefing.json을 생성한다.
[ ] telegram_preview.txt는 final_briefing.parts에서 렌더링된다.
```

---

## 7. GitHub 템플릿 검수

```text
[ ] .github/CONTRIBUTING.md가 작업 흐름과 금지 범위를 포함한다.
[ ] .github/PULL_REQUEST_TEMPLATE.md가 테스트와 금지 표현 체크리스트를 포함한다.
[ ] .github/ISSUE_TEMPLATE/config.yml을 제외한 Issue 템플릿 yml에 name, description, body가 있다.
[ ] .github/ISSUE_TEMPLATE/config.yml은 blank_issues_enabled와 contact_links 기준을 포함한다.
[ ] .github/ISSUE_TEMPLATE/phase1_slice.yml이 Shape Up, scope, out_of_scope, Test/Eval, Quality Gate 항목을 포함한다.
[ ] .github/SECURITY.md가 민감 정보와 신고 절차를 포함한다.
[ ] .github/CODEOWNERS가 실제 소유자 설정 전 템플릿 상태임을 명시한다.
```

---

## 8. 수동 평가 질문

브리핑 샘플은 다음 질문에 답할 수 있어야 한다.

```text
1. 첫 10줄 안에 시장 판단이 보이는가?
2. 뉴스보다 수급이 우선되었는가?
3. 실적·CAPEX·공급망 연결이 있는가?
4. 단순 테마를 과대평가하지 않았는가?
5. 구독자가 다음 확인 포인트를 알 수 있는가?
6. 오늘만의 문장과 시장 성격이 있는가?
7. JSON 구조는 안정적이지만 문장이 고정 템플릿처럼 보이지 않는가?
8. 핵심 판단, 근거, 시나리오, 다음 체크포인트가 모두 있는가?
```
---

## Phase 9A 고신뢰 뉴스 소스 검수

```text
[ ] configs/source_registry.example.json에 domestic_major_news_rss, global_high_trust_news_rss, google_news_rss, licensed_news_feeds가 포함된다.
[ ] 국내/해외 media allowlist가 config validation을 통과한다.
[ ] RSS collector가 feed별 publisher, country, category, source_tier, verification_policy를 보존한다.
[ ] Google News RSS collector는 API key 없이 수집을 시도하고, 결과를 needs_confirmation으로 남긴다.
[ ] Google News RSS publisher_allowlist 밖의 record는 제외된다.
[ ] Reuters/Bloomberg/FT/WSJ 계약형 피드는 계약 전 licensed_required로 남는다.
[ ] Naver/Google/RSS 뉴스는 최종 브리핑에서 단독 확정 근거로 쓰이지 않는다.
[ ] 동일 사건이 Naver, Google News, RSS에서 중복 수집되면 canonical_event_key 또는 사건 속성으로 하나의 cluster로 묶인다.
[ ] 기사 전문, paywall 본문, 로그인 세션 기반 내용이 저장되지 않는다.
```

---

## Phase 10 sample LLM dry-run 검수

```text
[ ] outputs/phase9b_live_fixpack/2026-06-07 아래 9개 briefing_input.json이 존재한다.
[ ] python -m market_briefing phase10-sample-dry-run --input-dir outputs\phase9b_live_fixpack\2026-06-07 --output-dir outputs\phase10_sample_dry_run --env-file .env 실행이 FAIL 없이 끝난다.
[ ] outputs/phase10_sample_dry_run/2026-06-07/phase10_sample_dry_run_report.json이 생성된다.
[ ] outputs/phase10_sample_dry_run/2026-06-07/phase10_sample_dry_run_report.md가 생성된다.
[ ] report JSON은 9개 briefing 결과를 모두 포함한다.
[ ] 성공한 briefing은 master_context/evidence_pack/event_clusters/analysis_output/structured_briefing/analyst_memo/final_briefing/quality_review/analyst_review/telegram_preview 산출물을 모두 가진다.
[ ] sample mode에서 GPT/Gemini live 호출이 발생하지 않는다.
[ ] 기존 Phase 9B 산출물을 덮어쓰지 않는다.
[ ] PASS는 품질과 source gap까지 다음 단계 보완 없이 통과한 briefing에만 부여한다.
[ ] NEEDS_REVIEW는 품질 점수, professional score, source gap, repair_then_send, issue code 중 하나 이상이 Phase 11 보완 대상으로 남는 경우에 부여한다.
[ ] FAIL은 pipeline 예외, 필수 산출물 누락, schema 실패, Telegram 초과, 금지 표현 노출 때만 부여한다.
```

---

## Phase 11 live LLM dry-run 검수

```text
[ ] python -m market_briefing phase11-live-llm-dry-run --input-dir outputs\phase9b_live_fixpack\2026-06-07 --output-dir outputs\phase11_live_llm_dry_run --env-file .env 실행 후 report가 생성된다.
[ ] report JSON은 5개 briefing 결과를 모두 포함한다.
[ ] 대상 briefing은 morning_briefing, afternoon_briefing, closing_briefing, weekly_strategy_report, monthly_strategy_report로 고정한다.
[ ] --llm-mode live 경로에서 analysis_output, analyst_memo, final_briefing, analyst_review가 모두 live LLM 호출을 사용한다.
[ ] --llm-mode sample 경로는 기존 deterministic 동작을 유지한다.
[ ] 성공한 briefing은 master_context/evidence_pack/event_clusters/analysis_output/structured_briefing/analyst_memo/final_briefing/quality_review/analyst_review/telegram_preview/llm_trace 산출물을 모두 가진다.
[ ] llm_trace.json은 route/provider/model/status 정보를 기록하며 API 키 값을 기록하지 않는다.
[ ] final_briefing.parts는 structured_briefing.telegram.max_parts를 넘지 않는다.
[ ] final_briefing.parts에 확인 필요, 데이터 없음, 자료 없음, 매수/매도 추천, 목표가, 손절가 표현이 노출되지 않는다.
[ ] 최종 작성 단계에서 새 숫자, 새 사실, 출처 없는 주장이 추가되지 않는다.
[ ] source gap은 FAIL이 아니라 phase12_required=true로 분류한다.
[ ] licensed_news_feeds:licensed_required는 계약 전 정상 정책 상태이므로 source gap, phase12_required, NEEDS_REVIEW를 만들지 않는다.
[ ] provider HTTP 429, live 호출 실패, schema 실패, 필수 산출물 누락은 FAIL로 분류한다.
[ ] quality_score < 85 또는 professional_quality_score < 88은 NEEDS_REVIEW로 분류한다.
```

---

## Phase 13A Telegram 발송 계약 검수

```text
[ ] docs/TELEGRAM_DELIVERY_CONTRACT.md가 preview, dry_run, live 모드를 구분한다.
[ ] live 모드는 명시 확인과 Telegram secret이 있을 때만 허용한다.
[ ] 실제 발송 후보 문장은 final_briefing.parts만 사용한다.
[ ] 정규 브리핑의 repair_then_send는 raw live send가 아니라 repair_required manifest로 남는다.
[ ] 시간외 브리핑은 트리거/품질/BLOCK 기준 미달 시 do_not_send로 남고 API를 호출하지 않는다.
[ ] max_parts 초과는 live 발송 차단으로 분류한다.
[ ] telegram_send_manifest.json은 idempotency_key, dispatch_status, attempts, error_summary를 포함한다.
[ ] schemas/telegram-send-manifest.schema.json이 validate-samples에 포함된다.
[ ] samples/expected/telegram_send_manifest.sample.json이 schema 검증을 통과한다.
```

---

## Phase 13B Telegram sender 검수

```text
[ ] send-telegram CLI가 --mode preview|dry_run|live를 지원한다.
[ ] dry_run은 telegram_send_manifest.json을 만들고 Telegram API를 호출하지 않는다.
[ ] live는 --confirm-live-send 없이는 blocked_by_policy로 끝난다.
[ ] TELEGRAM_BOT_TOKEN 또는 TELEGRAM_CHAT_ID가 없으면 live 발송을 차단한다.
[ ] final_briefing.parts만 payload text로 사용한다.
[ ] repair_then_send 정규 브리핑은 repair_required로 남는다.
[ ] 시간외 트리거가 없으면 do_not_send로 남는다.
[ ] max_parts 초과는 repair_required로 남고 live 발송하지 않는다.
[ ] Telegram rate/network 오류는 part 단위로 1회 retry한다.
[ ] sent/partial_sent manifest와 같은 idempotency_key는 중복 발송을 차단한다.
[ ] manifest가 schemas/telegram-send-manifest.schema.json을 통과한다.
```

---

## Phase 13C Telegram operating dry-run verification
```text
[x] phase13-telegram-dry-run CLI processes completed briefing run directories.
[x] Input artifacts are copied to a separate Phase 13C output directory before manifest generation.
[x] Existing Phase 10 outputs are not overwritten.
[x] Report JSON contains all selected briefing results.
[x] Report Markdown contains a summary table.
[x] 9/9 manifests are generated for the Phase 10 sample output set.
[x] All generated manifests pass schemas/telegram-send-manifest.schema.json.
[x] dry_run mode does not call the Telegram API.
[x] Manifest/report do not expose TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, or TELEGRAM_MESSAGE_THREAD_ID values.
[x] Regular repair_then_send outputs become repair_required, not live send.
[x] after_hours without trigger becomes do_not_send.
[x] CLI exits nonzero only when the Phase 13C report has FAIL results.
```

---

## Phase 13D Telegram limited live smoke verification
```text
[x] phase13-live-smoke CLI selects one ready_to_send result from the Phase 13C report.
[x] The selected run_dir is copied to outputs/phase13d_live_smoke before live mode is attempted.
[x] --confirm-live-send remains required for any Telegram API call.
[x] Missing TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID blocks the smoke with dispatch_decision=blocked_by_policy.
[x] Missing secret block leaves api_call_performed=false and attempt_count=0.
[x] Mock live sender can produce dispatch_status=sent and schema-valid manifest.
[x] phase13_live_smoke_report.json and .md are written for both PASS and BLOCKED outcomes.
[x] Real Telegram test chat smoke reaches dispatch_status=sent.
[x] A repeated live smoke verifies duplicate-send/idempotency blocking.
```

---

## Phase 23 Subscriber Web publishing verification

```text
[x] Deployment plan requires separate Subscriber Web/Core service names, fixed public host roles, and disabled default URLs.
[x] Core public invoker, Dashboard direct Firestore/GCS/audit grants, and Web storage/audit grants are rejected.
[x] Only value-free durable subscriber HMAC secret names are accepted; Telegram/email/payment/social secret names are rejected.
[x] Deployment design counters are exactly zero for GCP mutation, external publication, and Telegram API calls.
[x] Generated operator material is explicitly OPERATOR-RUN and APPROVAL-REQUIRED; gcloud examples are comments only and never execute.
[x] Package data contains subscriber templates and CSS/JS/SVG static assets.
[x] In-process fake-only smoke instantiates Web/Core without credentials, listener, or external transport and reports all five counters as zero.
[x] Existing publication builder and Dashboard publication-route foundation suites remain required regression gates.
[x] The exact Dashboard fragment invite URL executes the shipped exchange JavaScript in a Node DOM/fetch harness that reproduces opaque manual redirects and normal followed redirects; it records fragment removal before exchange, raw-token clearing, and clean `/app` navigation. This is not real-browser evidence.
[x] Invite idempotency claims are durable and concurrency-safe; successful retries are redacted and never persist, return, or remint the raw token.
[x] Core activity reads are typed, subscriber-scoped, bounded, and enforce `now - 90 days <= occurred_at <= now` as timezone-aware instants, including same-day-future rejection in the read model, local/GCS-shaped stores, and Core.
[x] Core-to-Web HTML/PDF metadata is typed, bounded, release-bound, MIME/length/checksum-bound, and Web revalidates bytes before serving them.
[x] Logout and session revocation reject missing, mismatched, or cross-origin double-submit CSRF and accept a valid same-origin token.
[x] Approved public/invite/protected/search/PDF buckets are covered with the local single-process limiter and bounded 429 handoff.
[ ] The complete production-shaped failure matrix (Core timeout, real Firestore/GCS, process-restart withdrawal, managed HMAC, and unrelated-system state preservation) remains a separate evidence gate.
[ ] Shared/distributed rate limiting and Cloud Armor enforcement remain a cloud rollout gate; local in-memory results do not satisfy it.
[ ] Real-browser viewport/theme, console, overflow, and performance evidence remains separate from TestClient and Node harnesses.
[ ] Approved Subscriber HTML/PDF visual/checksum evidence and tagged-PDF accessibility remain separate release gates.
[ ] Cloud image build, actual image digest, GCP deployment, IAM/DNS/load-balancer action, and public exposure are separate approved gates and are not implied by Phase 23 local evidence.
```

## Phase 14 Scheduler / Cloud Run deployment dry-run verification
```text
[x] phase14-deployment-dry-run CLI generates phase14_deployment_dry_run_report.json and .md.
[x] automation_plan.json is included in the Phase 14 output set.
[x] cloud_run_jobs.dry_run.json is generated.
[x] cloud_scheduler_jobs.dry_run.json is generated.
[x] dry-run records network_execution=false, gcp_execution=false, telegram_api_execution=false.
[x] local execution command chain includes collect-sources, run, and send-telegram.
[x] default telegram_mode=dry_run is reflected in generated send-telegram commands.
[x] Scheduler specs use Asia/Seoul timezone.
[x] business_day jobs use weekday cron.
[x] calendar-dependent jobs keep calendar_gate_required=true.
[x] Secret values are not written to dry-run reports; only environment variable names are recorded.
[x] Missing GCP deployment metadata classifies the report as NEEDS_REVIEW, not FAIL.
[x] A later Phase 14B dry-run prepares hardened container/deployment commands.
```

---

## Phase 14B Container / deployment command hardening verification
```text
[x] Dockerfile exists and installs the Python package into a Cloud Run Job-friendly image.
[x] .dockerignore excludes .env, outputs, logs, caches, and local key files.
[x] scheduled-briefing-job CLI supports one briefing job execution with calendar gate.
[x] scheduled-briefing-job --due-only skips not-due jobs before collector/LLM/Telegram execution.
[x] phase14b-deployment-hardening CLI generates phase14b_deployment_hardening_report.json and .md.
[x] container_build_plan.dry_run.json is generated.
[x] cloud_run_jobs.hardened.dry_run.json contains scheduled-briefing-job args.
[x] cloud_scheduler_jobs.hardened.dry_run.json targets the Cloud Run Jobs run API.
[x] gcloud_commands.dry_run.ps1 is generated for operator review.
[x] generated artifacts never include API key, LLM token, or Telegram token values.
[x] generated commands do not execute during the test.
[x] Cloud Scheduler cron expressions are generated from automation_schedule send_time_kst.
[x] gcloud_commands.dry_run.ps1 checks enabled Secret Manager versions before deploy.
[x] scheduled-briefing-job reports repair_required/blocked/partial_sent as non-completed statuses.
[x] scheduled-briefing-job CLI exits nonzero for repair_required/blocked/partial_sent/failed.
[x] Cloud Run live Telegram delivery is blocked while durable idempotency is not implemented.
[x] JsonSchemaValidator enforces oneOf, const, pattern, maxItems, and uniqueItems.
[x] LLM transport failures such as IncompleteRead are classified as network_error and preserved in llm_trace.
[x] Phase15H classifies network_error scheduled dry-run failures as NEEDS_REVIEW/provider_limit_blocked, not broad-live PASS.
```
