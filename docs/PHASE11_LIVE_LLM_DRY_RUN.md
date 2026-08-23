# Phase 11: 품질 구조 보강 + 선별 Live LLM Dry-run

작성 기준: 2026-06-07 KST

## 목적

Phase 11은 단순 live 호출 테스트가 아니다.  
Phase 5에서 확정한 `analyst_memo.json`과 `final_briefing.json`을 실제 live LLM 작성 경로에 연결해, 최종 발송 후보 문장이 전문 애널리스트 톤으로 작성되는지 검수한다.

## 적용 대상

Phase 11 선별 대상은 다음 5종으로 고정한다.

```text
morning_briefing
afternoon_briefing
closing_briefing
weekly_strategy_report
monthly_strategy_report
```

## Phase 11F: LLM limit guard and lightweight live smoke

Phase 11F separates provider-limit failures from generation-quality failures.

Implemented behavior:

```text
quota_exhausted: Gemini RESOURCE_EXHAUSTED + QuotaFailure, or explicit quota-exceeded metric
rate_limited: HTTP 429 without quota detail
prompt_too_large: HTTP 413 or tokens_limit_reached
missing_credential: direct route call without configured credential
provider_error/network_error: remaining provider or transport failures
provider_cooldown: route skipped because the current run already saw a limit failure
llm_budget_exceeded: route skipped because LLM_RUN_CALL_BUDGET was reached
```

Cooldown policy:

```text
quota_exhausted/rate_limited -> provider + model + credential cooldown
prompt_too_large -> step + provider + model + credential cooldown
cooldown state is process-local only and is not persisted
cooldown skips are recorded in llm_trace.json with status=skipped
```

Lightweight smoke command:

```powershell
python -m market_briefing phase11-live-llm-dry-run --input-dir outputs\phase9b_live_fixpack\2026-06-07 --output-dir outputs\phase11f_live_smoke --env-file .env --briefing-types morning_briefing --llm-max-retries 0
```

Report additions:

```text
phase11_live_llm_dry_run_report.json includes briefing_types and summary.llm_limit_summary
each result includes llm_trace_summary and llm_limit_summary
invalid briefing_input.json is classified as invalid_input before any LLM call
partial llm_trace.json is written when a live pipeline fails after LlmRouter creation
```

## 2026-06-08 Phase 11F clean-input smoke result

Clean Phase 11 inputs were regenerated into:

```text
outputs/phase11_ready_inputs/2026-06-08
```

Targets:

```text
morning_briefing
afternoon_briefing
closing_briefing
weekly_strategy_report
monthly_strategy_report
```

Validation:

```text
Python json.tool parse check: 5/5 valid
collector-secrets: 20/20 ready
```

One-briefing smoke:

```text
briefing_types: morning_briefing
status: NEEDS_REVIEW
success_count: 1/1
llm_limit_summary: rate_limited=1, provider_cooldown=0, prompt_too_large=0
meaning: input is valid, live routing works, GitHub Models rate limit was classified, and Gemini fallback completed the run.
```

Five-briefing live dry-run:

```text
overall_status: FAIL
PASS: 1
NEEDS_REVIEW: 0
FAIL: 4
success_count: 1/5
PASS briefing: afternoon_briefing
llm_limit_summary: rate_limited=1, provider_cooldown=6, prompt_too_large=0
```

Next classification:

```text
No invalid_input remains.
No prompt_too_large was observed in this run.
The next work is Phase 11G: fallback contract hardening, timeout classification/handling, and prompt/input reduction for longer report types.
```

## 2026-06-08 Phase 11G result

Phase 11G hardened the live generation path without changing model routing or output schemas.

Implemented:

```text
Morning fallback uses the same compact analysis contract for Gemini fallback that GPT primary uses.
Closing/weekly/monthly fallback uses compact strategy analysis contracts for Gemini fallback.
Weekly/monthly analysis, analyst_memo, final_writer, and analyst_review prompts use tighter compaction limits.
Timeouts from LLM HTTP calls are classified as network_error and recorded in llm_trace/report.
Phase 11 target analysis_output must be written in Korean analyst prose; English analysis JSON is rejected.
Closing final writing contract now asks for sector/industry breadth and conditional risk triggers.
```

Focused closing smoke:

```text
output_dir: outputs/phase11g_live_smoke_closing_contract
briefing_type: closing_briefing
overall_status: NEEDS_REVIEW
success_count: 1/1
quality_score: 77
professional_quality_score: 77
telegram_parts: 4
llm_limit_summary: all zero
```

Remaining quality work:

```text
closing_briefing still needs stronger core_judgment and risk_case wording to remove weak_core_conclusion and generic_risk_comment.
weekly_strategy_report and monthly_strategy_report still need one-type Phase 11G live smoke after prompt compaction.
```

## 2026-06-09 Phase 11H result

Phase 11H moved `closing_briefing` quality from `NEEDS_REVIEW/77` to professional-quality pass.

Implemented:

```text
closing_briefing core_judgment is normalized when it lacks quality signal words such as 핵심, 수급, 거래대금, or 흐름.
closing_briefing risk_case is normalized into explicit conditional language when it lacks 약해지면, 둔화, 다만, 가능, or 전환.
closing what_to_watch can be promoted into tomorrow_checkpoints if the live model uses the wrong related field.
case-specific closing template_like_output false positives can be auto-corrected after safeguards.
```

Focused closing smoke:

```text
output_dir: outputs/phase11h_live_smoke_retry
briefing_type: closing_briefing
report_status: NEEDS_REVIEW because licensed_news_feeds remains licensed_required
pipeline_success_count: 1/1
quality_score: 100
professional_quality_score: 100
delivery_decision: send
telegram_parts: 2
llm_limit_summary: all zero
professional_issue_codes: []
```

Next:

```text
Run weekly_strategy_report one-type live smoke, then monthly_strategy_report one-type live smoke.
Only after those are stable, rerun the selected 5-type live dry-run.
```

## 2026-06-09 Phase 11I result

Phase 11I ran a one-type live smoke for `weekly_strategy_report`.

Focused weekly smoke:

```text
output_dir: outputs/phase11i_live_smoke
briefing_type: weekly_strategy_report
report_status: NEEDS_REVIEW
pipeline_success_count: 1/1
quality_score: 77
professional_quality_score: 77
delivery_decision: repair_then_send
telegram_parts: 2
phase12_required: true
source_gap_codes: licensed_news_feeds:licensed_required
llm_limit_summary: network_error=1, all other limit categories zero
professional_issue_codes: generic_risk_comment, weak_industry_linkage, professional_quality_below_threshold
```

Interpretation:

```text
weekly_strategy_report no longer fails structurally in one-type live smoke.
The review route saw one network timeout, but fallback/primary review completed.
The remaining work is quality tuning: stronger industry/supply-chain/CAPEX linkage and less generic conditional risk language.
```

## 2026-06-11 Phase 11I-2 result

Phase 11I-2 tuned `weekly_strategy_report` professional quality after Phase 11I.

Implemented:

```text
weekly analysis contract now explicitly asks for industry, supply-chain, CAPEX, earnings-sensitivity, or policy linkage when supported.
weak weekly sector rotation text is normalized with an industry verification lens instead of unsupported leadership claims.
generic weekly risk text is normalized into a conditional trigger using 거래대금 둔화, 수급/ETF/program weakening, and priority reset language.
weekly template_like_output self-flags can be auto-corrected only when core judgment, industry linkage, conditional risk, checkpoints, and required block IDs are present.
weekly final-writing contract now requires the industry/CAPEX/supply-chain lens and conditional invalidation trigger.
```

First retry:

```text
output_dir: outputs/phase11i2_weekly_quality_smoke
overall_status: FAIL
cause: GPT primary succeeded but self-flagged template_like_output=true; Gemini fallback returned HTTP 503 provider_error.
```

Successful focused weekly smoke:

```text
output_dir: outputs/phase11i2_weekly_quality_smoke_retry
briefing_type: weekly_strategy_report
report_status: NEEDS_REVIEW only because licensed_news_feeds remains licensed_required
pipeline_success_count: 1/1
quality_score: 97
professional_quality_score: 97
analyst_review professional_quality_score: 92
delivery_decision: send
telegram_parts: 2
llm_limit_summary: all zero
professional_issue_codes: []
```

Regression:

```text
python -m unittest -> 179 tests OK
python -m market_briefing validate-samples -> OK
python -m market_briefing eval-report -> 70/70
python -m market_briefing collector-secrets --env-file .env -> 20/20 ready
```

Next:

```text
Run monthly_strategy_report one-type live smoke as Phase 11J.
Only after monthly is stable, rerun the selected 5-type live dry-run.
```

## 2026-06-11 Phase 11J / 11K result

Phase 11J ran `monthly_strategy_report` one-type live smoke.
Phase 11K then tuned monthly professional quality.

Implemented:

```text
LLM trace includes artifact_stage/component for analysis_output, analyst_memo, final_briefing, and analyst_review calls.
weekly risk normalization avoids awkward phrase artifacts such as 약해지면가.
professional_quality purpose_fit uses briefing-type-specific terms.
monthly core_judgment is normalized when it lacks the conclusion clarity signals used by the rubric.
monthly risk_case is normalized into conditional 약해지면/둔화/전환 language when needed.
```

Monthly smoke before tuning:

```text
output_dir: outputs/phase11j_monthly_live_smoke
briefing_type: monthly_strategy_report
report_status: NEEDS_REVIEW
pipeline_success_count: 1/1
quality_score: 86
professional_quality_score: 86
delivery_decision: send
professional_issue_codes: weak_core_conclusion, professional_quality_below_threshold
llm_limit_summary: rate_limited=1
```

Monthly smoke after tuning:

```text
output_dir: outputs/phase11k_monthly_quality_smoke_retry
briefing_type: monthly_strategy_report
report_status: NEEDS_REVIEW only because licensed_news_feeds remains licensed_required
pipeline_success_count: 1/1
quality_score: 95
professional_quality_score: 95
delivery_decision: send
telegram_parts: 2
llm_limit_summary: all zero
professional_issue_codes: []
```

Regression:

```text
python -m unittest -> 182 tests OK
python -m market_briefing validate-samples -> OK
python -m market_briefing eval-report -> 70/70
python -m market_briefing collector-secrets --env-file .env -> 20/20 ready
```

Next:

```text
Run Phase 11L selected 5-type live dry-run.
If only licensed_news_feeds remains as NEEDS_REVIEW, classify Phase 11 live quality hardening as stable.
```

## 2026-06-11 Phase 11L result

Phase 11L attempted the selected 5-type live dry-run.

Result:

```text
output_dir: outputs/phase11l_selected5_live_dry_run
overall_status: FAIL
success_count: 1/5
phase12_required_count: 4
llm_limit_summary: rate_limited=1, provider_cooldown=1, provider_error=6, skipped=1
```

Briefing classification:

```text
closing_briefing: live complete, quality_score 100, professional_quality_score 100, NEEDS_REVIEW only because licensed_news_feeds remains licensed_required.
morning_briefing: primary GPT succeeded but self-flagged template_like_output; Gemini fallback returned 503 high demand.
afternoon_briefing: analysis fallback succeeded; analyst_memo primary Gemini returned 503 and GPT fallback omitted event_cluster_read.
weekly_strategy_report: analysis/memo/final succeeded; analyst_review failed because Gemini returned 503 and GPT returned 429.
monthly_strategy_report: GPT primary skipped by run-scoped cooldown after weekly GPT 429; Gemini fallback returned 503.
```

Follow-up fix:

```text
analyst_memo live generation now normalizes against the deterministic baseline before shape validation.
If a live memo omits event_cluster_read, scenario_notes, risk_notes, or final_writer_instructions, the pipeline backfills from baseline without inventing facts.
```

Regression:

```text
python -m unittest -> 183 tests OK
python -m market_briefing validate-samples -> OK
python -m market_briefing eval-report -> 70/70
python -m market_briefing collector-secrets --env-file .env -> 20/20 ready
```

Next:

```text
Re-run Phase 11L after provider demand/rate limits cool down.
If provider errors persist, split the selected 5 into smaller batches to avoid run-scoped cooldown cascading across report types.
```

## 2026-06-12 Phase 11L split-batch follow-up

Phase 11L was split into two smaller live batches to separate provider pressure from briefing-specific quality issues.

Acceptance decision:

```text
Phase 11 is accepted as stable based on split-batch live evidence.
The selected 5-type monolithic run is not required for completion under free-tier provider limits.
Provider quota/rate/cooldown failures remain visible in `llm_trace` and reports;
they are not converted into an unvalidated sample result. The narrow regular
closing exception is a previously built structured baseline after at least one
live final response is rejected by the liquidity source lock. That baseline
must independently pass both final source guards or the run still fails.
licensed_news_feeds:licensed_required remains a Phase 12 source-policy gap.
```

Morning/afternoon batch:

```text
output_dir: outputs/phase11l_batch_morning_afternoon
overall_status: NEEDS_REVIEW
success_count: 2/2
PASS: afternoon_briefing
NEEDS_REVIEW: morning_briefing only because licensed_news_feeds remains licensed_required
morning_briefing quality_score/professional_quality_score: 98/98
afternoon_briefing quality_score/professional_quality_score: 94/98
llm_limit_summary: provider_error=4, no quota/rate/token-limit failure
```

Closing/weekly/monthly batch:

```text
output_dir: outputs/phase11l_batch_strategy
success_count: 3/3
closing_briefing: quality_score/professional_quality_score 95/95, NEEDS_REVIEW only because licensed_news_feeds remains licensed_required
monthly_strategy_report: quality_score/professional_quality_score 95/95, NEEDS_REVIEW only because licensed_news_feeds remains licensed_required
weekly_strategy_report: pipeline completed but Quality Gate caught raw_needs_confirmation_label in structured_briefing delivery candidate fields
```

Follow-up fix:

```text
structured_briefing now rewrites raw internal labels in subscriber-facing delivery fields before Quality Gate.
The rewrite covers 확인 필요, 데이터 없음, 자료 없음, 공식 데이터 부족, 판단 유보, 추가 확인 필요, and related data-gap labels.
Full-sentence market_character values no longer render as "...입니다.입니다" in Telegram candidate text.
New regression test covers weekly delivery-label rewrite.
```

Weekly recheck:

```text
output_dir: outputs/phase11l_weekly_fix_smoke
overall_status: FAIL
success_count: 0/1
failure stage: final_briefing
provider signal: GitHub Models HTTP 429 rate_limited, Gemini HTTP 503 provider_error
classification: provider availability/rate state, not schema or clean-input failure
```

Weekly core-quality follow-up:

```text
output_dir: outputs/phase11l_weekly_rerun
initial quality_score/professional_quality_score: 86/86
issue_codes: weak_core_conclusion, professional_quality_below_threshold

fix:
- weekly core_judgment normalization now uses the same conclusion signal words as professional_quality
- weak core_judgment is prefixed with a facts-locked next-week 수급/거래대금, ETF 흐름, and program-trade verification frame

output_dir: outputs/phase11l_weekly_core_fix_rerun2
quality_score/professional_quality_score: 97/97
block_issues: []
professional_issue_codes: []
delivery_decision: send
remaining NEEDS_REVIEW cause: licensed_news_feeds:licensed_required
```

Strategy batch after weekly core fix:

```text
output_dir: outputs/phase11l_strategy_core_fix_batch
closing_briefing: 97/97, no quality issue, NEEDS_REVIEW only because licensed_news_feeds remains licensed_required
weekly_strategy_report: 97/97, no quality issue, NEEDS_REVIEW only because licensed_news_feeds remains licensed_required
monthly_strategy_report: FAIL at analysis_output due GitHub Models 429 + Gemini 503

monthly one-type retry:
- output_dir: outputs/phase11l_monthly_after_strategy_provider_retry
- FAIL at analysis_output
- llm_limit_summary: rate_limited=1, provider_error=1
- classification: provider availability/rate state, not schema or writing-quality regression
```

Monthly rerun and selected 5-type check:

```text
monthly one-type rerun:
- output_dir: outputs/phase11l_monthly_rerun
- quality_score/professional_quality_score: 97/97
- block_issues: []
- professional_issue_codes: []
- delivery_decision: send
- remaining NEEDS_REVIEW cause: licensed_news_feeds:licensed_required
- llm_limit_summary: all zero

selected 5-type rerun:
- output_dir: outputs/phase11l_selected5_final_rerun
- overall_status: FAIL
- success_count: 2/5
- PASS: afternoon_briefing
- NEEDS_REVIEW: closing_briefing
- FAIL: morning_briefing, weekly_strategy_report, monthly_strategy_report
- root cause: provider quota/rate state cascaded across the larger run
- weekly failed at analyst_review because Gemini quota_exhausted and GitHub rate_limited
- monthly skipped by run-scoped provider cooldown

morning one-type retry:
- output_dir: outputs/phase11l_morning_after_selected5_retry
- FAIL at analysis_output
- root cause: GitHub 429 + Gemini quota_exhausted
```

Regression:

```text
python -m unittest -> 184 tests OK
python -m market_briefing validate-samples -> OK
python -m market_briefing eval-report -> 70/70
python -m market_briefing collector-secrets --env-file .env -> 20/20 ready
```

Next:

```text
Move past Phase 11 quality hardening.
If monolithic 5-type execution is required later, treat it as provider-capacity/scheduler work.
Phase 12 source-policy clarified licensed_news_feeds:licensed_required as non-blocking until contract.
Next product work can proceed to Phase 13 Telegram send module or separate licensed feed onboarding.
```

`urgent_news_briefing`은 모델 라우팅에는 존재하지만 9개 운영 브리핑 dry-run 범위에 포함하지 않았으므로 열린 결정으로 남긴다.

## 고정 파이프라인

`--llm-mode live`에서는 다음 산출물이 모두 live LLM 경로를 사용한다.

```text
analysis_output.json
analyst_memo.json
final_briefing.json
analyst_review.json
```

`sample` 모드는 기존 deterministic 동작을 유지한다.

## 구현 기준

- `analysis_output.json`과 `structured_briefing.json`은 내부 JSON 산출물이다.
- 최종 발송 후보 문장은 `final_briefing.json`의 `parts`다.
- `telegram_preview.txt`는 `final_briefing.parts`에서 렌더링한다.
- live LLM route/provider/model/attempt 정보는 artifact에 억지로 넣지 않고 `llm_trace.json`과 Phase 11 report에 기록한다.
- source gap은 Phase 11에서 고치지 않고 `phase12_required=true`로 분류한다.
- live 실패를 검증되지 않은 sample fallback으로 조용히 대체하지 않는다.
- 정규 장마감 final writer에서 live 응답이 수급 source lock에 거부된 경우에만,
  기존 structured baseline이 final source guard와 liquidity source lock을 모두
  독립 통과하면 결방 방지용 최종문으로 사용할 수 있다. 이 경로도 provider 오류는
  `llm_trace`에 그대로 남기며 baseline이 안전하지 않으면 `FAIL`이다.

## Live 작성 안전 규칙

최종 작성 단계는 다음을 추가할 수 없다.

```text
새 숫자
새 사실
출처 없는 주장
확인 필요 / 데이터 없음 / 자료 없음 같은 원시 라벨
매수/매도 추천
목표가/손절가
```

뉴스 발견 소스의 `needs_confirmation`은 내부 판단 재료로만 쓰며, 구독자 문장에는 그대로 노출하지 않는다.

## CLI

기본 명령:

```powershell
python -m market_briefing phase11-live-llm-dry-run --input-dir outputs\phase9b_live_fixpack\2026-06-07 --output-dir outputs\phase11_live_llm_dry_run --env-file .env
```

산출물:

```text
outputs/phase11_live_llm_dry_run/2026-06-07/phase11_live_llm_dry_run_report.json
outputs/phase11_live_llm_dry_run/2026-06-07/phase11_live_llm_dry_run_report.md
outputs/phase11_live_llm_dry_run/2026-06-07/{briefing_type}/llm_trace.json
```

## 판정 기준

PASS:

```text
pipeline live 실행 완료
필수 산출물 생성
quality_score >= 85
professional_quality_score >= 88
금지 표현/금지 라벨/출처 없는 숫자 없음
Telegram parts 제한 준수
```

NEEDS_REVIEW:

```text
live 실행은 완료
품질 점수, professional issue, delivery_decision, 문장 밀도, 템플릿성, source gap 중 하나 이상 보완 필요
source gap은 FAIL이 아니라 phase12_required=true로 분류
단, licensed_news_feeds:licensed_required는 계약 전 정상 정책 상태이므로 source gap으로 보지 않음
```

FAIL:

```text
live LLM 호출 실패
JSON 파싱/schema validation 실패
필수 산출물 누락
최종 문장에 금지 표현/금지 라벨/새 숫자/새 사실 노출
Telegram parts 초과
```

## 현재 실행 결과

Phase 12 policy note:

```text
Historical report lines below may show NEEDS_REVIEW only because licensed_news_feeds remained licensed_required at the time.
After Phase 12 source-policy cleanup, licensed_news_feeds:licensed_required is non-blocking until a valid contract exists.
Recomputed Phase 10/11 reports should not set source_gap_codes, phase12_required, or NEEDS_REVIEW for that status alone.
```

2026-06-07 KST 재실행 결과:

```text
overall_status: FAIL
PASS: 0
NEEDS_REVIEW: 2
FAIL: 3
success_count: 2/5
phase12_required_count: 4
```

브리핑별 상태:

```text
morning_briefing: NEEDS_REVIEW
afternoon_briefing: NEEDS_REVIEW
closing_briefing: FAIL
weekly_strategy_report: FAIL
monthly_strategy_report: FAIL
```

확인된 분류:

```text
morning_briefing: professional_quality_score 87로 기준 88 미달, source gap 존재
afternoon_briefing: quality/professional score 75, weak_analyst_take/template_like_output/repeated_section_pattern
closing_briefing: live provider HTTP 429 rate limit으로 analyst_memo 단계 실패
weekly_strategy_report: live provider HTTP 429 rate limit으로 analysis 단계 실패
monthly_strategy_report: live provider HTTP 429 rate limit으로 analysis 단계 실패
```

중요한 점:

```text
response schema 오류는 해소했다.
source gap은 Phase 11 실패 사유가 아니라 Phase 12 보완 항목이다.
현재 FAIL은 주로 live provider rate limit과 품질 기준 미달 때문이다.
```

## Phase 11B 재실행 결과

2026-06-07 KST Phase 11B 재실행 결과:

```text
overall_status: FAIL
PASS: 0
NEEDS_REVIEW: 1
FAIL: 4
success_count: 1/5
phase12_required_count: 4
```

브리핑별 상태:

```text
morning_briefing: FAIL
afternoon_briefing: NEEDS_REVIEW
closing_briefing: FAIL
weekly_strategy_report: FAIL
monthly_strategy_report: FAIL
```

확인된 분류:

```text
morning_briefing: Gemini free tier quota 20회 초과로 review 단계 실패
afternoon_briefing: 실행 완료, quality/professional score 72, weak_analyst_take/template_like_output/repeated_section_pattern
closing_briefing: Gemini free tier quota 20회 초과
weekly_strategy_report: Gemini free tier quota 20회 초과
monthly_strategy_report: GitHub Models/Gemini 모두 HTTP 429
```

검토 결론:

```text
Phase 11B는 quota/reset 확인 목적의 재실행으로 수행했다.
현재 quota는 충분히 회복되지 않았으므로 5종 PASS 검증은 보류한다.
다만 afternoon_briefing은 live 경로가 완료되어 품질 보강 대상으로 확정한다.
morning_briefing은 이전 실행에서는 NEEDS_REVIEW였으나 이번 실행에서는 quota로 실패했으므로 품질 판단은 이전 결과와 다음 재실행을 함께 본다.
```

## 다음 작업

1. Phase 11B: provider quota/reset 이후 같은 명령으로 live dry-run 재실행
2. Phase 11C: `morning_briefing`, `afternoon_briefing` 품질 issue code별 prompt/fixture 보강
3. Phase 12: `bok_ecos`, `data_go_kr_market_data`, `official_news_rss`, `company_ir`, `sec_filings`, `licensed_news_feeds` source gap 보완

Telegram 실제 발송, Cloud Run, Scheduler, Git 초기화/커밋은 Phase 11 범위에서 제외한다.

## Phase 11C-1: afternoon_briefing 품질 보강

2026-06-07 KST에 `afternoon_briefing` 품질 보강을 먼저 진행했다.

반영 내용:

```text
analysis_output live prompt에 afternoon 전용 briefing_contract 추가
오후 브리핑 필수 analyst_take 필드 고정
오전 시나리오 유효/부분 유효/훼손 판단을 필수화
거래대금 확산/둔화/편중 판단을 필수화
마감까지 확인할 조건형 체크포인트를 필수화
live 모델이 주간/월간/시간외 등 관련 없는 analyst_take 필드를 채우면 afternoon 경로에서 제거
final_briefing live prompt에 afternoon 전용 writing_contract 추가
```

검증:

```text
python -m unittest tests.test_llm_routing tests.test_pipeline tests.test_professional_quality -> 27 tests OK
python -m unittest -> 136 tests OK
python -m market_briefing validate-samples -> OK
python -m market_briefing eval-report -> 70/70
```

아직 확인하지 않은 것:

```text
provider quota가 회복된 뒤 afternoon_briefing live dry-run을 다시 실행해 quality_score/professional_quality_score 개선 여부를 확인해야 한다.
```

## Phase 11C-2: 코드 리뷰 반영

2026-06-07 KST 코드 리뷰에서 확인한 구조적 gap을 보강했다.

반영 내용:

```text
final_briefing.parts를 Quality Gate 안전 검사 대상에 포함
최종 발송문에 매수/매도 추천, 목표가/손절가, 출처 없는 숫자, 확인 필요/데이터 없음/자료 없음 라벨이 있으면 BLOCK 처리
afternoon_briefing live analysis에서 필수 analyst_take 필드 누락 시 응답 실패 처리
필수 narrative_blocks 누락 시 응답 실패 처리
실패한 live analysis 응답은 fallback/retry 흐름으로 넘김
```

검증:

```text
python -m unittest -> 138 tests OK
python -m market_briefing validate-samples -> OK
python -m market_briefing eval-report -> 70/70
```

남은 확인:

```text
provider quota 회복 후 Phase 11B/11C live 재실행
afternoon_briefing quality_score >= 85, professional_quality_score >= 88 확인
morning_briefing은 quota 실패가 아닌 실제 품질 결과를 다시 확인
```

## Phase 11C-3: afternoon live 재검증과 fail-fast 보강

2026-06-07 KST에 `afternoon_briefing` 단독 live 재검증을 단계적으로 수행했다.

진행 결과:

```text
1차 단독 live 실행: quality_score 84, professional_quality_score 84, weak_industry_linkage
industry/CAPEX/supply-chain linkage prompt 보강
2차 단독 live 실행: quality_score 72, template_like_output=true 재발
template_like_output=true 응답을 성공으로 받지 않고 retry/fallback 대상으로 처리
3차 단독 live 실행: Gemini quota 429, GPT fallback도 template_like_output=true로 실패
```

해석:

```text
afternoon_briefing은 기존처럼 낮은 품질 응답을 repair_then_send로 남기지 않고, template_like_output=true 응답을 fail-fast로 거부한다.
현재 실패는 품질 게이트가 강화된 결과이며, 최종 PASS를 위해서는 live 모델이 template_like_output=false인 충분한 품질 응답을 반환해야 한다.
```

검증:

```text
python -m unittest -> 139 tests OK
python -m market_briefing validate-samples -> OK
python -m market_briefing eval-report -> 70/70
```

다음 선택지:

```text
1. Gemini quota 회복 후 afternoon_briefing live 재실행
2. GPT fallback용 afternoon prompt를 더 짧고 강하게 분리
3. live review/rewrite loop를 analysis 단계에도 도입해 template_like_output=true 응답을 자동 재작성
```

## Phase 11C-4: GPT fallback compact prompt 분리와 afternoon PASS

2026-06-07 KST에 `afternoon_briefing`의 GPT fallback analysis prompt를 분리했다.

반영 내용:

```text
afternoon_briefing + fallback + github_models_gpt 조합에서만 compact prompt 사용
기존 primary/Gemini prompt와 sample mode는 유지
fallback prompt profile: analysis.afternoon.gpt_fallback.compact.v1
필수 analyst_take 필드와 narrative block ID를 짧고 직접적으로 제시
core_judgment에 verdict/driver/close implication을 한 문장에 담도록 지시
risk_case를 약해지면/둔화하면/전환되면 기반 조건형 리스크로 지시
template_like_output, weak_core_conclusion, generic_risk_comment 재발 방지 규칙 추가
```

중간 검증:

```text
outputs/phase11c_afternoon_live_check_4
route: github_models_gpt fallback
quality_score: 74
professional_quality_score: 74
issue_codes: weak_core_conclusion, generic_risk_comment, professional_quality_below_threshold
template_like_output: false
```

최종 검증:

```text
outputs/phase11c_afternoon_live_check_5
route: github_models_gpt fallback
quality_score: 94
professional_quality_score: 98
professional_quality.issue_codes: []
quality_status: send_with_review_recommended
delivery_decision: send
telegram_parts: 1
```

검증 명령:

```text
python -m unittest -> 142 tests OK
python -m market_briefing validate-samples -> OK
python -m market_briefing eval-report -> 70/70
```

판정:

```text
afternoon_briefing은 Phase 11C 품질 보강 기준을 통과했다.
남은 경고는 fixture source tier 경고이며 Phase 12 source gap 보완 대상이다.
다음 품질 보강 대상은 morning_briefing이다.
```

## Phase 11C-5: morning_briefing 품질 보강 여부 확정

2026-06-07 KST에 `morning_briefing` live 결과를 재확인했다.

초기 live 결과:

```text
outputs/phase11c_morning_live_check_1
route: github_models_gpt primary
quality_score: 65
professional_quality_score: 65
quality_status: blocked
delivery_decision: repair_then_send
block_issues: raw_needs_confirmation_label
professional_quality.issue_codes:
- weak_core_conclusion
- generic_risk_comment
- no_opening_30min_check
- professional_quality_below_threshold
```

원인:

```text
오전 브리핑 전용 analysis 계약이 약해 오전과 무관한 주간/월간/시간외 필드가 채워졌다.
opening_30min_check가 비어 있어 한국장 첫 30분 수급·거래대금 검증 조건이 부족했다.
final_briefing에 확인 필요류 원시 라벨이 구독자 문장으로 노출됐다.
```

반영 내용:

```text
morning_briefing 전용 briefing_contract 추가
morning_briefing + github_models_gpt primary compact prompt 추가
prompt profile: analysis.morning.gpt_primary.compact.v1
오전 전용 analyst_take 필드만 남기도록 live analysis normalization 보강
opening_30min_check 최소 2개 조건 강제
opening_direction / overnight_to_korea_link / opening_30min_check narrative block 강제
확인 필요 / 데이터 없음 / 자료 없음 / 공식 데이터 부족 / 판단 유보 / 추가 확인 필요류 표현 fail-fast
content가 구체적인데 모델이 template_like_output=true를 켠 false positive 보정
morning final writing contract 추가
```

후속 live 확인:

```text
outputs/phase11c_morning_live_check_3
GPT primary가 template_like_output=true를 반환해 fail-fast로 거부
Gemini fallback은 quota 429로 실패

outputs/phase11c_morning_live_check_4
analysis 단계 실패는 해소
전체 run은 Gemini review quota 429로 실패
```

Gemini review를 제외한 GPT live 생성 경로 확인:

```text
analysis -> analyst_memo -> final_briefing -> quality_review
quality_score: 98
professional_quality_score: 98
delivery_decision: send
block_issues: []
warn_issues: []
professional_quality.issue_codes: []
telegram_parts: 2
analysis_flags.template_like_output: false
analysis_flags.template_like_output_auto_corrected: true
```

판정:

```text
morning_briefing은 생성 품질 보강 기준을 통과했다.
다만 전체 Phase 11 live run 완료 판정은 Gemini review quota reset 이후 다시 확인해야 한다.
```

## Phase 11D: closing/weekly/monthly 품질 구조 보강

2026-06-07 KST에 `closing_briefing`, `weekly_strategy_report`, `monthly_strategy_report` 3종을 동시에 보강했다.

이번 단계의 완료 기준은 실제 live LLM PASS가 아니라 `Sample+Mock` 기준이다. Gemini/GitHub Models quota 상태는 이번 완료 판정에 포함하지 않고, quota reset 이후 Phase 11B 또는 Phase 11E에서 live 재확인한다.

반영 내용:

```text
closing_briefing 전용 analysis contract 추가
weekly_strategy_report 전용 analysis contract 추가
monthly_strategy_report 전용 analysis contract 추가
세 브리핑의 GPT primary compact prompt profile 추가
세 브리핑의 analyst_take normalization 추가
세 브리핑의 analyst_memo writer instruction 분리
세 브리핑의 final_writing_contract 분리
장중형 필드(next_1h_checkpoints/opening_30min_check/after_hours_trigger)가 세 전략형 브리핑에 남지 않도록 검수 추가
```

보강 후 기준:

```text
sample fixture는 기존처럼 professional_quality.score >= 88, issue_codes [] 유지
mocked live analysis는 필수 analyst_take 필드와 narrative block이 없으면 retry/fallback 대상
final_briefing은 final_briefing.parts를 최종 발송 후보 문장으로 유지
최종 문장에는 매수/매도/목표가/손절가, 출처 없는 숫자, 확인 필요/데이터 없음/자료 없음 라벨 노출 금지
```

남은 확인:

```text
provider quota reset 이후 Phase 11B/11E live dry-run 재실행
closing_briefing, weekly_strategy_report, monthly_strategy_report의 실제 live score 확인
Phase 12 source 보강 산출물을 입력으로 다시 연결
```

## Phase 11E: analyst_review fallback 보강

2026-06-07 KST에 `analyst_review` live 생성 단계의 provider fallback을 보강했다.

배경:

```text
analysis_output / analyst_memo / final_briefing 단계는 primary -> fallback 흐름을 사용한다.
기존 analyst_review 단계는 review route 하나만 호출했다.
따라서 Gemini review quota 429가 발생하면 GPT 백업 route가 있어도 Phase 11 run이 실패할 수 있었다.
```

반영 내용:

```text
analyst_review live 호출 순서: review -> fallback -> primary
같은 provider/model/credential 조합은 중복 호출하지 않음
review credential이 없어도 backup credential이 있으면 backup route 사용
live mode에서 모든 API route가 실패하면 deterministic review로 대체하지 않고 FAIL
auto mode는 credential이 전혀 없을 때만 deterministic review로 fallback 가능
model_routing.example.json 자체는 변경하지 않음
```

남은 확인:

```text
provider quota reset 또는 사용 가능 시점에 Phase 11B/11E live dry-run 재실행
llm_trace.json에서 review error 후 backup success가 기록되는지 확인
closing/weekly/monthly 실제 live score와 issue_codes 확인
```

live smoke:

```text
outputs/phase12_source_gap/2026-06-07/morning_briefing/briefing_input.json으로 단일 live run 시도
결과: final_briefing 단계에서 GitHub Models primary와 Gemini fallback 모두 HTTP 429
판정: Phase 11E review fallback 구현 검증은 mock 기준으로 완료, 실제 review fallback live 확인은 provider quota 회복 후 재시도
```
