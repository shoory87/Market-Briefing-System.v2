# Phase 15BC Nine-Briefing Campaign Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 9개 운영 브리핑의 live provider 생성과 Telegram dry-run을 세 배치로 실행하고, 중복 없는 단일 campaign report로 판정한다.

**Architecture:** 기존 Phase 11 live LLM runner와 Phase 13 Telegram dry-run sender를 그대로 재사용한다. Phase 11의 기본 5종 동작은 유지하면서 명시 선택만 운영 9종까지 허용하고, Phase 15BC 오케스트레이터가 배치별 산출물을 격리한 뒤 품질·안전·Telegram 결과를 하나의 보고서로 합친다.

**Tech Stack:** Python 3.11, 표준 라이브러리 `unittest`, 기존 `argparse` CLI, 기존 JSON/schema/LLM/Telegram 모듈.

## Global Constraints

- 실제 Telegram API 호출은 금지하며 모든 전송 검증은 `dry_run`이다.
- 운영 9종을 정확히 한 번씩 포함하며 `urgent_news_briefing`은 제외한다.
- 기본 provider 실행은 `LLM_MAX_RETRIES=0`, 브리핑별 call budget `6`으로 제한하고 cooldown을 유지한다.
- provider batch 실패가 있어도 다른 batch와 최종 report 생성은 계속한다.
- 기존 Phase 11 기본 대상 5종과 기존 CLI 동작은 바꾸지 않는다.
- `.env`, API key, token, credential 값을 산출물이나 로그에 기록하지 않는다.
- Phase 15BB 실행·cleanup 전에는 실제 9종 live provider campaign을 시작하지 않는다.
- Git 저장은 현재 저장소가 Git으로 초기화되지 않았으므로 이 계획에서 수행하지 않는다.

---

### Task 1: Phase 11 Explicit Nine-Type Selection

**Files:**
- Modify: `market_briefing/phase11_live_llm_dry_run.py`
- Test: `tests/test_phase11_live_llm_dry_run.py`

**Interfaces:**
- Consumes: `PHASE10_BRIEFING_TYPES`, 기존 `PHASE11_BRIEFING_TYPES`.
- Produces: 명시 전달된 운영 9종 허용, 기본값은 기존 5종 유지, 선택적 shared cooldown mapping.

- [x] **Step 1: 명시 9종 선택과 기본 5종 유지 실패 테스트 작성**
- [x] **Step 2: 대상 테스트를 실행해 현재 나머지 4종이 거부되는 실패 확인**
- [x] **Step 3: 허용 집합만 `PHASE10_BRIEFING_TYPES`로 넓히고 기본 상수는 유지**
- [x] **Step 4: 외부 cooldown mapping을 선택적으로 받아 배치 간 재사용하도록 최소 구현**
- [x] **Step 5: Phase 11 대상 테스트와 기존 기본값 회귀 테스트 통과 확인**

### Task 2: Campaign Batch Contract

**Files:**
- Create: `market_briefing/phase15bc_campaign.py`
- Create: `tests/test_phase15bc_campaign.py`

**Interfaces:**
- Produces: `PHASE15BC_BATCHES`, `generate_phase15bc_campaign_report(...)`.
- Batch 1: `morning_briefing`, `morning_intraday_briefing`, `after_hours_briefing`.
- Batch 2: `afternoon_briefing`, `closing_briefing`, `weekly_strategy_report`.
- Batch 3: `afternoon_intraday_briefing`, `weekend_news_briefing`, `monthly_strategy_report`.

- [x] **Step 1: 세 배치가 9종을 중복·누락 없이 덮는 실패 테스트 작성**
- [x] **Step 2: 지원하지 않는 batch id와 불완전 aggregate가 명시적으로 실패/진행중 처리되는 테스트 작성**
- [x] **Step 3: 배치 상수와 입력 경계 검증 최소 구현**
- [x] **Step 4: 테스트 통과 확인**

### Task 3: Provider and Telegram Dry-run Orchestration

**Files:**
- Modify: `market_briefing/phase15bc_campaign.py`
- Modify: `tests/test_phase15bc_campaign.py`

**Interfaces:**
- Consumes: `generate_phase11_live_llm_dry_run_report`, `generate_phase13_telegram_dry_run_report`.
- Produces: 배치별 provider report, Telegram dry-run report, `phase15bc_nine_briefing_campaign_report.json/md`.

- [x] **Step 1: test-local fake Phase 11/13 runner로 단일 batch 산출물 격리 실패 테스트 작성**
- [x] **Step 2: 세 batch aggregate가 9종을 정확히 한 번 포함하는 실패 테스트 작성**
- [x] **Step 3: Telegram `api_call_performed_count > 0` 또는 provider FAIL이 최종 FAIL이 되는 테스트 작성**
- [x] **Step 4: source gap/품질 미달은 NEEDS_REVIEW로 보존하는 테스트 작성**
- [x] **Step 5: 최소 orchestration과 JSON/Markdown 집계 구현**
- [x] **Step 6: 테스트 통과 확인**

### Task 4: CLI Surface

**Files:**
- Modify: `market_briefing/cli.py`
- Modify: `tests/test_phase15bc_campaign.py`

**Interfaces:**
- Produces: `python -m market_briefing phase15bc-nine-briefing-campaign`.
- Options: `--input-dir`, `--output-dir`, `--phase10-report`, `--routing`, `--env-file`, `--batch`, `--llm-max-retries`.
- `--batch`: `all`, `batch-1`, `batch-2`, `batch-3`, `aggregate` 중 하나.

- [x] **Step 1: CLI가 batch/retry override를 전달하고 FAIL에만 non-zero를 반환하는 실패 테스트 작성**
- [x] **Step 2: parser와 command handler 최소 구현**
- [x] **Step 3: CLI 테스트 통과 확인**

### Task 5: Documentation and Completion Gate

**Files:**
- Create: `docs/PHASE15BC_NINE_BRIEFING_CAMPAIGN.md`
- Modify: `README.md`
- Modify: `AGENTS.md`
- Modify: `docs/FINAL_COMPLETION_CHECKLIST.md`

**Interfaces:**
- Produces: 구현 완료 상태, 실제 실행 전제, 배치/aggregate 명령, PASS/NEEDS_REVIEW/FAIL 기준.

- [x] **Step 1: 실제 provider campaign 미실행 상태와 Phase 15BB 선행 조건 명시**
- [x] **Step 2: 3개 batch 개별 실행 및 aggregate 명령 문서화**
- [x] **Step 3: Telegram API 호출 0, 9종 coverage, 품질 3점수 기준 문서화**
- [x] **Step 4: 루트 Markdown 정책과 문서 링크 정합성 확인**

### Task 6: Full Verification and Self-Review

**Files:**
- Verify only: all changed files.

- [x] **Step 1: `python -m unittest` 실행**
- [x] **Step 2: `python -m market_briefing validate-samples` 실행**
- [x] **Step 3: `python -m market_briefing eval-report` 실행**
- [x] **Step 4: `python -m market_briefing collector-secrets --env-file .env` 실행하고 값이 아닌 readiness만 확인**
- [x] **Step 5: no-excuse checker와 Python compile 실행**
- [x] **Step 6: secret-like 값, 실제 Telegram call, 9종 중복/누락, 문서 충돌 자체 검토**
- [x] **Step 7: 실제 campaign 실행은 Phase 15BB strict verification과 cleanup 이후로 유지**

## Self-Review Result

- Spec coverage: 9종 provider, Telegram dry-run, 배치 실행, 단일 집계, quota/cooldown, 품질·안전 판정을 모두 작업에 연결했다.
- Placeholder scan: `TBD`, `TODO`, 후속 구현 placeholder가 없다.
- Type/interface consistency: Phase 11/13 기존 public generator를 재사용하고 새 public entry point는 하나로 제한한다.
- Safety: 실제 Telegram live, Scheduler 변경, GCP IAM 변경, Secret 출력은 범위에서 제외했다.
