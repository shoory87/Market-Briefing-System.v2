# PHASE10_SAMPLE_LLM_DRY_RUN.md

이 문서는 Phase 10 live 수집 데이터 기반 sample LLM dry-run 기준과 결과를 기록한다.

## 1. 목표

Phase 10의 목표는 Phase 9B에서 생성한 9개 `briefing_input.json`을 기존 생성 파이프라인에 연결해, sample mode 기준으로 다음 산출물이 모두 생성되는지 확인하는 것이다.

```text
master_context.json
evidence_pack.json
event_clusters.json
analysis_output.json
structured_briefing.json
analyst_memo.json
final_briefing.json
quality_review.json
analyst_review.json
telegram_preview.txt
```

Phase 10은 live LLM 품질 최종 확정 단계가 아니다.  
sample mode는 실제 GPT/Gemini 호출 없이 deterministic sample analysis를 사용한다.

## 2. 실행 명령

전체 Phase 10 dry-run:

```powershell
python -m market_briefing phase10-sample-dry-run --input-dir outputs\phase9b_live_fixpack\2026-06-07 --output-dir outputs\phase10_sample_dry_run --env-file .env
```

개별 브리핑 확인:

```powershell
python -m market_briefing run --input outputs\phase9b_live_fixpack\2026-06-07\morning_intraday_briefing\briefing_input.json --llm-mode sample --output-dir outputs\phase10_sample_dry_run
```

## 3. 리포트 산출물

```text
outputs/phase10_sample_dry_run/2026-06-07/phase10_sample_dry_run_report.json
outputs/phase10_sample_dry_run/2026-06-07/phase10_sample_dry_run_report.md
```

리포트는 각 브리핑별로 다음을 기록한다.

```text
status
quality_score
professional_quality_score
quality_status
delivery_decision
telegram_parts
source_status_counts
record_counts
block_issue_codes
warn_issue_codes
professional_issue_codes
phase11_required
```

## 4. 판정 기준

```text
PASS
NEEDS_REVIEW
FAIL
```

`PASS`는 sample pipeline이 정상 실행되고 필수 산출물이 모두 존재하며, Quality/Professional 기준과 source gap이 Phase 11 보완 대상으로 남지 않는 상태다.

`NEEDS_REVIEW`는 실행은 성공했지만 quality score, professional quality, source gap, `repair_then_send`, issue code 중 하나 이상이 Phase 11 검수 대상으로 남는 상태다. 단, Phase 12 정책상 `licensed_news_feeds:licensed_required`는 계약 전 정상 상태이므로 단독으로 `NEEDS_REVIEW`를 만들지 않는다.

`FAIL`은 pipeline 예외, 필수 산출물 누락, schema 실패, Telegram parts 초과, 금지 표현 또는 금지 라벨 노출처럼 다음 단계로 넘기면 안 되는 상태다.

## 5. 현재 결과

2026-06-07 기준 Phase 10 실행 결과:

```text
overall_status: NEEDS_REVIEW
PASS: 1
NEEDS_REVIEW: 8
FAIL: 0
success_count: 9/9
phase11_required_count: 8
```

현재 `PASS`:

```text
morning_intraday_briefing
```

Phase 11 후보:

```text
morning_briefing
afternoon_briefing
afternoon_intraday_briefing
closing_briefing
weekend_news_briefing
weekly_strategy_report
monthly_strategy_report
after_hours_briefing
```

이 결과는 현재 sample mode의 한계를 반영한다. 전문 애널리스트 문장 품질과 브리핑별 세부 판단은 Phase 11 live LLM dry-run에서 본격 검수한다.

## 6. 검증 결과

2026-06-07 기준 검증:

```text
python -m unittest                                      -> 129 tests OK
python -m market_briefing validate-samples              -> OK
python -m market_briefing eval-report --output-dir outputs\phase10_eval -> 70/70 passed
python -m market_briefing collector-secrets --env-file .env -> 20/20 ready
```
