# PHASE13_TELEGRAM_DELIVERY.md

## Phase 13D Implementation Update - 2026-06-12 KST

Status:

```text
[x] phase13-live-smoke CLI added.
[x] The live smoke selects exactly one ready_to_send briefing from the Phase 13C report.
[x] The selected run is copied to outputs/phase13d_live_smoke before live mode is attempted.
[x] live mode still requires --confirm-live-send.
[x] TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID are required before any Telegram API call.
[x] Missing Telegram secrets are reported as BLOCKED, not silently downgraded to dry_run.
[x] Real Telegram live smoke succeeded for one ready_to_send briefing.
[x] Generated manifest passed schema validation and did not expose secret values.
[x] Duplicate-send/idempotency check blocked a repeated live send before API call.
```

Current command:

```powershell
python -m market_briefing phase13-live-smoke --phase13-report outputs\phase13_telegram_dry_run\2026-06-07\phase13_telegram_dry_run_report.json --output-dir outputs\phase13d_live_smoke --env-file .env --confirm-live-send
```

Current result:

```text
overall_status: PASS
briefing_type: morning_intraday_briefing
dispatch_decision: ready_to_send
dispatch_status: sent
api_call_performed: True
attempt_count: 1
manifest_schema_valid: True
secret_value_exposed: False
```

Output:

```text
outputs/phase13d_live_smoke/2026-06-07/phase13_live_smoke_report.json
outputs/phase13d_live_smoke/2026-06-07/phase13_live_smoke_report.md
```

Next requirement:

```text
Prepare Phase 14 scheduler/deployment planning before opening broader scheduled live delivery.
```

Duplicate-send/idempotency check:

```text
source: outputs/phase13d_live_smoke/2026-06-07/morning_intraday_briefing
duplicate_copy: outputs/phase13d_duplicate_check/2026-06-07/morning_intraday_briefing_20260612_235816
dispatch_decision: blocked_by_policy
dispatch_status: blocked
api_call_performed: False
attempt_count: 0
error_summary: duplicate_send
```

## Phase 13C Completion Update - 2026-06-12 KST

Status:

```text
[x] phase13-telegram-dry-run CLI added.
[x] 9/9 Phase 10 sample output run directories produced telegram_send_manifest.json in dry_run mode.
[x] No Telegram API call was performed.
[x] Manifest schema validation passed for all generated manifests.
[x] No Telegram secret value was written to generated manifests or the Phase 13C report.
```

Command:

```powershell
python -m market_briefing phase13-telegram-dry-run --input-dir outputs\phase10_sample_dry_run\2026-06-07 --output-dir outputs\phase13_telegram_dry_run --env-file .env.example
```

Output:

```text
outputs/phase13_telegram_dry_run/2026-06-07/phase13_telegram_dry_run_report.json
outputs/phase13_telegram_dry_run/2026-06-07/phase13_telegram_dry_run_report.md
outputs/phase13_telegram_dry_run/2026-06-07/*/telegram_send_manifest.json
```

Result:

```text
overall_status: PASS
status_counts: {'PASS': 9, 'NEEDS_REVIEW': 0, 'FAIL': 0}
dispatch_decision_counts: {'repair_required': 7, 'ready_to_send': 1, 'do_not_send': 1}
api_call_performed_count: 0
operator_review_required_count: 8
```

Interpretation:

```text
Phase 13C validates the Telegram delivery layer, not final content quality.
repair_required outputs are expected from Phase 10 sample artifacts and must not be sent live.
after_hours_briefing without trigger correctly becomes do_not_send.
Phase 13D proceeded with one ready_to_send briefing, explicit --confirm-live-send, and duplicate-send blocking.
```

Phase 13은 Telegram Preview에서 실제 운영 발송으로 넘어가는 단계다.

---

## Summary

Phase 12까지는 다음 흐름을 검증했다.

```text
live/source input
→ LLM generation
→ quality review
→ analyst review
→ final_briefing.parts
→ telegram_preview.txt
```

Phase 13은 이 흐름의 마지막에 Telegram delivery layer를 추가한다.

```text
final_briefing.parts
→ Telegram payload
→ telegram_send_manifest.json
→ Telegram API live send
```

---

## Phase 13A: 발송 계약 확정

완료 기준:

```text
[x] TELEGRAM_DELIVERY_CONTRACT.md 추가
[x] preview / dry_run / live mode 확정
[x] 정규 repair_required와 시간외 do_not_send 기준 확정
[x] max_parts 초과 시 live 발송 차단 기준 확정
[x] retry, error category, idempotency 정책 확정
[x] telegram-send-manifest.schema.json 추가
[x] telegram_send_manifest.sample.json 추가
```

Phase 13A는 실제 Telegram API를 호출하지 않는다.

---

## Phase 13B: Sender 구현

목표:

```text
[x] python -m market_briefing send-telegram --run-dir <run_dir> --mode dry_run
[x] python -m market_briefing send-telegram --run-dir <run_dir> --mode live --confirm-live-send
```

구현 범위:

```text
[x] run_dir에서 final_briefing, structured_briefing, quality_review, analyst_review 로드
[x] final_briefing.parts 기반 payload 생성
[x] dispatch_decision 산출
[x] telegram_send_manifest.json 저장
[x] preview/dry_run에서는 API 호출 없음
[x] live에서만 Telegram API 호출
[x] part별 성공/실패 attempt 기록
[x] rate/network 오류 1회 retry
[x] idempotency_key 기반 중복 발송 차단
```

제외:

```text
- Cloud Run 배포
- Scheduler 등록
- 관리자 대시보드
- PDF 첨부 발송
```

구현 파일:

```text
market_briefing/telegram_sender.py
tests/test_telegram_sender.py
```

---

## Phase 13C: 운영 dry-run

목표:

```text
9개 브리핑 산출물 중 send 가능한 run_dir을 대상으로 dry_run manifest 생성
정규/비정규 dispatch_decision 검증
live API 호출 없이 payload와 중복 방지 기준 확인
```

검수:

```text
[ ] send 가능한 정규 브리핑은 ready_to_send
[ ] repair_then_send 정규 브리핑은 repair_required
[ ] 조건 미달 시간외 브리핑은 do_not_send
[ ] manifest schema 통과
[ ] secret 값이 manifest에 기록되지 않음
```

---

## Phase 13D: 제한된 live smoke

목표:

```text
운영자가 지정한 테스트 chat 또는 비공개 채널에 1개 브리핑 live 발송
```

조건:

```text
[ ] TELEGRAM_BOT_TOKEN 준비
[ ] TELEGRAM_CHAT_ID 준비
[ ] --confirm-live-send 명시
[ ] 발송 대상 run_dir이 ready_to_send
[ ] 재발송 방지 idempotency 확인
```

---

## Acceptance

Phase 13 전체 완료 기준:

```text
[ ] dry_run manifest가 9개 브리핑 케이스에서 생성된다.
[ ] live smoke 1건이 테스트 채널에서 성공한다.
[ ] API 실패, rate limit, network error가 manifest에 분류된다.
[ ] 중복 발송이 기본 차단된다.
[ ] 실제 발송문은 final_briefing.parts와 일치한다.
[ ] 금지 표현, max_parts 초과, repair_required 상태는 live 발송되지 않는다.
```
