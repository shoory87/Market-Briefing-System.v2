# CHANGELOG.md

이 프로젝트의 중요한 변경 사항을 기록한다.

형식은 Keep a Changelog 스타일을 따른다.  
프로젝트가 안정화되기 전까지 버전은 `0.y.z`로 관리한다.

---

## [Unreleased]

### Added

- Telegram `partial_sent` recovery의 immutable origin/pin, event-only CAS, actor-bound
  Dashboard preview/confirm, one-call authority, responsive UI와 fake-backed end-to-end regression gate.
- Successful one-shot response 뒤 outcome mutation 전에 exact case/attempt/part로 create-only
  저장하는 redacted transport-response evidence, IAP candidate GET과 reference-only
  `ATTEST_REMOTE_SENT` preview/confirm UI.
- Exact canonical source/failure remnant만 처리하는 `REPAIR_AUDIT_STATUS` Dashboard
  candidate/preview/confirm, deterministic create-only REPAIR, canonical receipt와
  `RECEIPT_PENDING -> ALREADY_REPAIRED` zero-send resume.
- Review-only generated recovery IAM, secret-reference, deployment inspect/enable/verify와
  receipt-scoped crash-consistent rollback artifacts. Exact transport evidence role과 audit-repair
  intent/claim/receipt role을 포함하며 production mutation과 Telegram 실행은 별도 승인 경계다.
- `telegram_partial_recovery.v1` schema/sample을 canonical `validate-samples` index에 등록.
- PR-001 Python CLI 골격, 설정 로더, model routing 로더, fixture 로더, run_metadata 생성.
- PR-002 JSON Schema 경량 검증 유틸과 `validate-samples` CLI.
- PR-003 Evidence Pack 생성기와 expected 비교.
- PR-004 Quality Gate 규칙 엔진.
- PR-005 Telegram Preview Renderer.
- PR-006 GitHub Models/Gemini LLM 라우팅 어댑터.
- PR-007 morning_intraday sample-mode full pipeline.
- PR-008 운영 14종 Eval 리포트 생성.
- `docs/LIVE_LLM_TEST.md` live LLM smoke test 기준 문서.
- `scripts/setup_llm_env.ps1` 로컬 `.env` secret 입력 스크립트.
- `scripts/test_github_models.ps1` GitHub Models smoke test 스크립트.
- `urgent_news_briefing` 라우팅 alias.
- PR-009 LLM retry/fallback와 JSON repair flow.
- PR-010 Evidence Pack과 `analyst_take` 기반 동적 structured briefing 생성.
- PR-011 GitHub Models GPT JSON schema response format.
- PR-012 narrative/PDF/Web 문장까지 확장한 Quality Gate 검사 범위.
- PR-013 정규 브리핑 공통 파이프라인 진입점과 `afternoon_briefing` sample pipeline.
- Phase 2 오후 브리핑 고밀도 fixture `fixtures/afternoon_sample_input.json`.
- `docs/PHASE2_REGULAR_BRIEFING_EXPANSION.md` Phase 2 정규 브리핑 확장 기준.
- 코딩 전 기획·설계 문서 풀세트 기준.
- GitHub 협업 템플릿 기준.
- JSON Schema 계약 기준.
- `docs/DELIVERY_SCHEDULE.md` 발송 시간표와 10분 데이터 컷오프 기준.
- 오전장중 MVP 고밀도 fixture와 전체 브리핑 유형 skeleton fixture.
- 운영 14종 Quality Gate 검수 케이스 기준.
- 데이터 제공처/수집 방식, 기술 스택, LLM 라우팅, runtime/secret, 운영 모델 문서.
- `docs/PHASE1_DEVELOPMENT_START.md` Phase 1 개발 착수 가이드.
- `.github/ISSUE_TEMPLATE/phase1_slice.yml` 작은 개발 slice용 Issue 템플릿.
- `.env.example`, `.gitignore`, `configs/model_routing.example.json`.

### Changed

- Telegram delivery/operator 문서를 Tasks 1-17B behavior에 맞춰 동기화: 전체 suffix
  append-at-end, original message-ID 보존, 30분 AND same-KST-date, exact bot/chat/optional-thread
  target, fresh lowest-part approval, 429 fresh round와 UNKNOWN later-call block을 유지하고,
  immutable evidence reconciliation 및 canonical audit-repair eligibility/routes/status/receipt
  resume/rollback classification을 추가. Target drift는 preview-time `409`/unchanged
  `ACTION_REQUIRED`/no approval과, issued approval 뒤 closure append 성공 시에만
  `200 CLOSED target_drift_closed`가 되는 confirm-time behavior를 분리한다. Closure persistence
  실패는 `503 UNAVAILABLE`과 durable reread다. 이전 B2/B3 missing-surface blocker는 production
  enablement와 case-action approval gate로 대체.
- Incident action catalog의 Telegram machine mapping은 production sender가 실제로 내보내는
  `telegram_api_error`와 `telegram_rate_limited`만 사용하며 status/fallback 이름은 trigger로
  사용하지 않는다. Shipped Dashboard 목적은 `RECOVER_PART`, `ATTEST_REMOTE_SENT`,
  `REPAIR_AUDIT_STATUS`로 제한.
- `PHASE1_DEVELOPMENT_START.md`에 PR-001의 argparse/unittest/stdlib 결정사항을 반영.
- Phase 1 완료 기준을 sample-mode 검증 완료 상태로 갱신.
- Evidence Pack에 기관 KOSPI 920억원 순매수 근거 fact를 추가해 structured sample 숫자와 계약을 일치시킴.
- 정규 브리핑은 결방 없이 보정 후 발송하는 정책으로 정리.
- 시간외 브리핑은 비정규 조건부 발송으로 정리.
- README, AGENTS, PRD, PROJECT_GUIDELINES, RUNBOOK, TEST_PLAN에 발송 시간과 샘플 기준을 연결.
- DATA_CONTRACT와 오전장중 fixture 구조를 `raw_data/analysis_input/expected_evidence_pack` 기준으로 통일.
- ROADMAP, PLANS, RISK_REGISTER, DESIGN_REVIEW_CHECKLIST를 Phase 0 완료 기준으로 갱신.
- DEVELOPMENT_WORKFLOW, ROADMAP, PLANS, README, AGENTS를 Phase 1 착수 기준으로 연결.
- 브리핑별 LLM 라우팅을 GPT-4.1, GPT-4.1 mini, Gemini 3.5 Flash 기준으로 일괄 정렬.
- Telegram Preview가 고정 문장 템플릿이 아니라 LLM `analyst_take`, `narrative_blocks`, Evidence Pack 근거를 반영하도록 변경.
- Eval 리포트를 운영 14종 + 전문 품질 10종 + 오후 브리핑 6종, 총 30종 기준으로 확장.
- 오후 브리핑에서 `morning_flow_persistence`, `turnover_expansion_view`, `afternoon_strategy_points`를 필수 품질 축으로 정리.
- 오후 브리핑 체크포인트 검수에서 `afternoon_strategy_points`를 인정하도록 수정.
- `run --require-evidence-match` 옵션과 source_health 기반 Evidence Pack source tier 반영을 추가.
- Phase 2-2 `afternoon_intraday_briefing` fixture, 공통 파이프라인 지원, 전문 품질 issue code, Eval 5종을 추가.
- Phase 2B `configs/source_registry.example.json`, source registry loader, `source-plan` CLI를 추가.
- Phase 2-3 `morning_briefing` fixture, 공통 파이프라인 지원, 전문 품질 issue code, Eval 3종을 추가.
- Phase 2-4 `closing_briefing` fixture, 공통 파이프라인 지원, 전문 품질 issue code, Eval 3종을 추가.
- Phase 2-5 `weekend_news_briefing` fixture, 공통 파이프라인 지원, 전문 품질 issue code, Eval 4종을 추가.
- Phase 2-6 `weekly_strategy_report` fixture, 공통 파이프라인 지원, 전문 품질 issue code, Eval 5종을 추가.
- Phase 2-7 `monthly_strategy_report` fixture, 공통 파이프라인 지원, 전문 품질 issue code, Eval 6종을 추가.
- Phase 2-8 `after_hours_briefing` fixture, 조건부 발송 트리거, NXT 시간외 거래·오버나이트 리스크 해석, Eval 7종을 추가.
- Phase 3 `collect-sources` CLI, `collection_manifest.json`, `raw_data/{source_id}.json` 로컬 수집 골격을 추가.
- Phase 4 `configs/automation_schedule.example.json`, `automation-plan` CLI, `automation_plan.json` 로컬 dry-run 운영 자동화 골격을 추가.
- Phase 4 보강으로 KST timezone fallback, config 검증 확장, market calendar 기반 due 판단, `automation-plan --llm-mode live/--due-only` 옵션을 추가.

### Security

- Telegram recovery production은 default-disabled이고 complete cloud config, IAP+CSRF,
  request-time target recheck, separate production approval을 요구한다. secret value는 plan,
  receipt, log, 문서 evidence에 포함하지 않는다.
- LLM 안전성과 민감 정보 처리 기준을 별도 문서로 분리.
- 실제 secret은 `.env`, GitHub Secrets, GCP Secret Manager로만 관리하고 저장소 커밋 금지.
