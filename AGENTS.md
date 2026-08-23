# AGENTS.md

이 문서는 AI 코딩 에이전트와 협업자가 이 저장소에서 작업할 때 따라야 하는 규칙이다.

## 프로젝트 목적

투자 브리핑 시스템 V2는 뉴스, 공시, 시장 수급, 거래대금, ETF/테마 흐름, 프로그램 매매, 매크로 데이터를 바탕으로 전문 투자 브리핑을 생성한다.

## 반드시 지킬 것

- 코딩 전에 관련 문서를 먼저 읽는다.
- 브리핑은 매수/매도 추천이 아니다.
- 자동매매, 목표가, 손절가, 포트폴리오 비중 지시는 만들지 않는다.
- 공식 확인 없는 뉴스는 내부 JSON에 확인 필요 상태로 남기고, 구독자 문장에는 전문적으로 풀어 쓴다.
- 뉴스보다 수급, 거래대금, ETF/테마 흐름, 프로그램 매매를 우선한다.
- LLM 출력은 JSON 계약을 따라야 한다.
- JSON 결과를 최종 브리핑으로 취급하지 않는다.
- 최종 발송문은 `final_briefing.parts`를 기준으로 한다.
- Telegram 최대 분할 수를 초과하지 않는다.
- 실제 API 키와 `.env` 값은 커밋하거나 문서에 쓰지 않는다.
- 작은 PR 단위로 작업한다.

## 우선 읽을 문서

```text
docs/PROJECT_GUIDELINES.md
docs/PROJECT_HANDOFF.md
docs/FINAL_COMPLETION_CHECKLIST.md
docs/RUNBOOK.md
docs/INCIDENT_ACTION_CATALOG.md
docs/DESIGN.md
docs/ARCHITECTURE.md
docs/DELIVERY_SCHEDULE.md
docs/PROJECT_BRIEF.md
docs/PRD.md
docs/DATA_CONTRACT.md
docs/DATA_SOURCE_STRATEGY.md
docs/ANALYST_NARRATIVE_CONTRACT.md
docs/BRIEFING_OUTPUT_CONTRACT.md
docs/QUALITY_GATE.md
docs/TELEGRAM_DELIVERY_CONTRACT.md
docs/EVALUATION_RUBRIC.md
docs/PHASE2A_PROFESSIONAL_QUALITY_ENGINE.md
docs/PHASE6_DATA_COLLECTOR_EXPANSION.md
docs/PHASE7_COLLECTION_TO_BRIEFING_INPUT.md
docs/PHASE8_SOURCE_DATASET_MAPPING.md
docs/PHASE9A_HIGH_TRUST_NEWS_DRY_RUN.md
docs/PHASE10_SAMPLE_LLM_DRY_RUN.md
docs/PHASE11_LIVE_LLM_DRY_RUN.md
docs/PHASE12_SOURCE_GAP.md
docs/PHASE13_TELEGRAM_DELIVERY.md
docs/PHASE14_SCHEDULER_CLOUD_RUN_DRY_RUN.md
docs/PHASE14B_CONTAINER_DEPLOYMENT_HARDENING.md
docs/PHASE15_DURABLE_DELIVERY_STORAGE.md
docs/PHASE15E_SCHEDULER_RESUME_PLAN.md
docs/PHASE15F_SCHEDULER_DRY_RUN_RESUME.md
docs/PHASE15G_FIRST_WINDOW_MONITORING.md
docs/PHASE15H_FIRST_WINDOW_VERIFICATION.md
docs/PHASE15I_PRE_LIVE_SECURITY_GATE.md
docs/PHASE15AE_LIMITED_LIVE_ROLLOUT.md
docs/PHASE15AF_PROVIDER_RESILIENCE.md
docs/PHASE15AT_CLOSING_REGULAR_REPAIR.md
docs/PHASE15AU_SOURCE_COMPLETENESS.md
docs/PHASE15AV_DRY_RUN_DEPLOYMENT.md
docs/PHASE15AX_CLOSING_LIVE_LLM_DRY_RUN.md
docs/PHASE15AY_FINAL_SOURCE_GUARD.md
docs/PHASE15AZ_FIX_PACK_DEPLOYMENT.md
docs/PHASE15BA_SCHEDULED_CLOSING_LIVE_LLM.md
docs/PHASE15BB_CLOUD_NATIVE_CLOSING_RETRY.md
docs/PHASE15BC_NINE_BRIEFING_CAMPAIGN.md
docs/PHASE15BD_CONTROLLED_PRODUCTION_ROLLOUT.md
docs/PHASE16_DASHBOARD_DEPLOYMENT.md
docs/PHASE17_READINESS_AUDIT.md
docs/PHASE17_IMAGE_DEPLOYMENT.md
docs/PHASE17A_ADMIN_TELEGRAM_ALERT_RELAY.md
docs/PHASE18_DASHBOARD_OPERATIONS.md
docs/PHASE19_CORE3_ROLLOUT.md
docs/MASTER_CONTEXT.md
docs/EVENT_CLUSTERING_CONTRACT.md
docs/ANALYST_MEMO_CONTRACT.md
docs/FINAL_WRITING_PROMPT_STRATEGY.md
docs/PHASE2_REGULAR_BRIEFING_EXPANSION.md
docs/ROADMAP.md
docs/PLANS.md
docs/TECH_STACK.md
docs/LLM_PROVIDER_ROUTING.md
docs/LIVE_LLM_TEST.md
docs/RUNTIME_AND_SECRETS.md
docs/OPERATING_MODEL.md
docs/LLM_SAFETY_POLICY.md
docs/PROMPT_CONTRACT.md
docs/COMPLIANCE_AND_DISCLOSURE_POLICY.md
docs/PHASE1_DEVELOPMENT_START.md
docs/MVP_VERTICAL_SLICE.md
docs/DEVELOPMENT_WORKFLOW.md
docs/TEST_PLAN.md
docs/PHASE0_COMPLETION_CHECKLIST.md
```

## 작업 방식

1. 현재 계획과 관련 문서를 확인한다.
2. 작은 변경 단위로 작업한다.
3. 테스트와 검수를 실행한다.
4. 결과와 남은 리스크를 기록한다.
5. Git 저장이나 PR은 사용자가 요청할 때만 진행한다.

Issue 시스템이 아직 없으면 `docs/PLANS.md`의 현재 계획을 기준으로 작업한다.

현재 폴더가 Git 저장소가 아니어도 GitHub Flow 절차는 문서 기준으로 유지하며, 실제 `git init` 또는 원격 연결은 별도 작업으로 둔다.

## 금지

- 범위 밖 기능 구현
- 자동매매 기능
- 목표가/매수/매도 추천
- 출처 없는 숫자 생성
- JSON Schema와 문서 계약 불일치
- 실제 API 키 또는 `.env` 커밋
- 큰 PR

## Narrative JSON 원칙

```text
JSON은 고정 문장 템플릿이 아니다.
JSON은 전문가 해석을 담는 구조화된 그릇이다.
```

반드시 할 것:

```text
- analyst_take를 작성한다.
- 시장 성격을 명확히 규정한다.
- 수급의 질을 평가한다.
- 왜 지금 중요한지 설명한다.
- 다음 확인 포인트를 구체적으로 제시한다.
- narrative_blocks에 자연스러운 전문가 문장을 담는다.
```

하지 말 것:

```text
- 매일 같은 한줄 결론 반복
- 섹션별 동일 문장 구조 반복
- "확인 필요"만 반복
- "데이터 없음" 같은 비전문가적 라벨 노출
- 고정 문구 슬롯 채우기
- 뉴스 요약만 하고 시장 판단 생략
```

출력 원칙:

```text
구조는 JSON으로 안정화한다.
문장은 전문가 리포트처럼 살아 있게 한다.
```
