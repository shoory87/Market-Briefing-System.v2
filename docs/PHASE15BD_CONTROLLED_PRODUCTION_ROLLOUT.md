# Phase 15BD Controlled Production Rollout

## 목적

Phase 15BD는 Phase 15BC 통합 dry-run 이후 실제 Telegram 발송을 핵심 3종부터
3영업일 동안 제한적으로 관찰하는 운영 단계다. 이 문서와 planner는 발송을 승인하거나
실행하지 않는다.

대상 브리핑은 다음으로 고정한다.

```text
morning_intraday_briefing
afternoon_briefing
closing_briefing
```

## 진입 증거

planner는 다음 세 증거를 모두 독립적으로 검사한다.

1. Phase 15BB closeout `PASS`
   - closing Scheduler 복구
   - 임시 IAM 제거
   - 9개 Job 기본값 `sample / budget2 / Telegram dry_run`
2. Phase 15BC campaign `PASS`
   - 9/9 coverage
   - 필수 산출물과 schema 9/9
   - quality/safety hard gate 통과
   - Telegram API 호출 0
3. Phase 15I pre-live security gate `PASS`
   - secret finding 0
   - Phase 15BB closeout보다 오래되지 않은 증거

세 증거가 모두 통과해도 planner 결과는 `READY_FOR_OPERATOR_APPROVAL`이다. 실제
발송 승인은 사용자가 별도로 명시해야 한다.

## 계획 명령

```powershell
python -m market_briefing phase15bd-controlled-production-rollout-plan `
  --date-kst YYYY-MM-DD `
  --phase15bb-closeout-report <phase15bb_closeout_report.json> `
  --phase15bc-report <phase15bc_nine_briefing_campaign_report.json> `
  --phase15i-report <phase15i_pre_live_security_gate_report.json>
```

산출물:

```text
outputs/phase15bd_controlled_production_rollout/<date>/
  phase15bd_controlled_production_rollout_plan.json
  phase15bd_controlled_production_rollout_plan.md
```

planner는 GCP, Telegram, provider API를 호출하지 않는다.

## 현재 결과 - 2026-07-24

```text
target date: 2026-07-27
overall_status: READY_FOR_OPERATOR_APPROVAL
evidence checks: PASS 3 / NEEDS_REVIEW 0 / FAIL 0
target scope: morning_intraday_briefing, afternoon_briefing, closing_briefing
monitoring window: 3 business days
GCP execution: false
Telegram API execution: false
broad live allowed: false
```

증거:

```text
outputs/phase15bd_controlled_production_rollout/2026-07-27/phase15bd_controlled_production_rollout_plan.json
outputs/phase15bd_controlled_production_rollout/2026-07-27/phase15bd_controlled_production_rollout_plan.md
```

다음 하드게이트는 Day 1 핵심 3종 production Telegram 실행에 대한 사용자 명시
승인이다. 이 계획 자체는 발송을 승인하지 않는다.

## 운영 정책

```text
monitoring window: 3 business days
execution unit: one approved day at a time
daily target scope: core 3 only
non-target Telegram mode: dry_run
daily strict verification: required
daily restore to dry_run: required
any FAIL: stop the rollout
steady-state promotion: all 3 days PASS 이후 별도 승인
```

일별 실제 실행은 검증된 `phase15ae-limited-live-rollout-plan` 경계를 재사용한다.
Broad live, 전체 9종 일괄 live, after-hours 정책 변경은 이 단계 범위가 아니다.

## 완료 기준

```text
pre-live security gate PASS
3 approved business-day windows PASS
duplicate send 0
unsupported fact/number/direction 0
Telegram parts overflow 0
provider/source incident observable and recoverable
each window restored to dry_run
steady-state runtime and rollback documented
```

최종 완료 감사에는 일별 PASS를 사람이 합산한 설명만 사용하지 않는다. 후속 closeout
aggregator는 다음 증거를 입력으로 받아 `phase15bd_rollout_report.json` 한 파일로
정규화해야 한다.

```text
3개 서로 다른 영업일의 phase15ae_limited_live_rollout_verification_report.json
각 일자 core 3 target PASS 3/3
각 일자 live_send_confirmed 3/3
non-target live send 0
duplicate/partial/failed dispatch 0
각 일자 strict_after_rollout true
최종 9개 Job sample / budget2 / retries0 / Telegram dry_run snapshot
최종 9개 Scheduler ENABLED snapshot
temporary rollout IAM binding 0
```

위 조건을 모두 증명하기 전에는 `phase15bd_rollout_report.json`을 `PASS`로 만들지
않는다. 현재는 실제 3영업일 증거가 없으므로 closeout 리포트를 생성하지 않으며,
`final_completion_report.json`에서 Phase 15BD를 계속 pending으로 유지한다.

## Closeout 자동화

closeout planner와 verifier가 구현됐다. planner는 GCP를 호출하지 않고 최종 runtime
snapshot 스크립트와 `NOT_RUN` 리포트를 만든다.

```powershell
python -m market_briefing phase15bd-closeout-plan `
  --date-kst YYYY-MM-DD `
  --project-id marketsignalnote-v2
```

3영업일 운영 이후 snapshot 스크립트를 실행한 다음 다음 명령으로 집계한다.

```powershell
python -m market_briefing phase15bd-closeout-verify `
  --date-kst YYYY-MM-DD `
  --daily-report <day1 verification report> `
  --daily-report <day2 verification report> `
  --daily-report <day3 verification report> `
  --runtime-snapshot <phase15bd_runtime_state_snapshot.json> `
  --project-id marketsignalnote-v2
```

verifier는 GCP나 Telegram API를 호출하지 않는다. 3개 일별 리포트가 서로 다른 연속
KRX 영업일인지 확인하고, core 3 live send 9건과 non-target send 0건을 검사한다.
최종 snapshot에서는 9개 Job `sample/budget2/retries0/Telegram dry_run`, 9개
Scheduler `ENABLED`, 임시 `roles/run.developer` binding 0건을 요구한다.

현재 준비 산출물:

```text
outputs/phase15bd_controlled_production_rollout/2026-07-29/
  phase15bd_rollout_report.json              # NOT_RUN
  gcloud_15bd_runtime_snapshot.dry_run.ps1
```

2026-07-25 read-only GCP smoke 결과:

```text
runtime snapshot script execution: PASS
Jobs discovered / safe: 9 / 9
Schedulers discovered / ENABLED: 9 / 9
temporary run.developer bindings: 0
GCP mutation: false
Telegram API execution: false
```
