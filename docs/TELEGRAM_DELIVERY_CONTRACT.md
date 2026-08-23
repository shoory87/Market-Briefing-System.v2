# TELEGRAM_DELIVERY_CONTRACT.md

이 문서는 Phase 13 Telegram 실제 발송 모듈의 발송 계약을 고정한다.  
Phase 13A의 범위는 계약 확정이며, 실제 Telegram API 호출 구현은 Phase 13B에서 한다.

---

## 1. 목적

Telegram 발송 모듈은 최종 브리핑을 임의로 다시 쓰지 않는다.

```text
입력: final_briefing.parts
검수: quality_review.json, analyst_review.json
출력: telegram_send_manifest.json
선택 산출물: telegram_preview.txt
```

`analysis_output.json`, `structured_briefing.json`, `analyst_memo.json`은 발송 판단의 참고 산출물이지만 직접 발송문이 아니다. 실제 구독자 발송 후보 문장은 항상 `final_briefing.parts`다.

---

## 2. 발송 모드

| mode | Telegram API 호출 | 목적 |
|---|---|---|
| `preview` | 없음 | 사람이 읽는 미리보기 생성 |
| `dry_run` | 없음 | 실제 발송 직전 payload와 manifest 검증 |
| `live` | 있음 | Telegram 채널 또는 채팅으로 실제 발송 |

기본 모드는 `dry_run`으로 둔다.  
`live` 모드는 명시적 확인 인자와 Telegram secret이 모두 있을 때만 허용한다.

권장 CLI 형태:

```powershell
python -m market_briefing send-telegram --run-dir <run_dir> --mode dry_run
python -m market_briefing send-telegram --run-dir <run_dir> --mode live --confirm-live-send
```

---

## 3. 발송 가능 조건

공통 조건:

```text
[ ] final_briefing.json 존재
[ ] quality_review.json 존재
[ ] analyst_review.json 존재
[ ] final_briefing.parts가 1개 이상
[ ] final_briefing.parts <= final_briefing.max_parts
[ ] final_briefing.parts <= structured_briefing.telegram.max_parts
[ ] final_briefing.facts_locked == true
[ ] 최종 문장에 금지 라벨 또는 금지 표현 없음
[ ] Telegram secret이 live mode에서만 필요
```

금지 라벨:

```text
확인 필요
데이터 없음
자료 없음
확인 불가
```

금지 표현:

```text
매수/매도 추천
목표가
손절가
입력에 없는 숫자 또는 새 사실
```

---

## 4. 정규 브리핑 발송 정책

정규 브리핑은 결방하지 않는 것을 제품 원칙으로 둔다.

```text
morning_briefing
morning_intraday_briefing
afternoon_briefing
afternoon_intraday_briefing
closing_briefing
weekend_news_briefing
weekly_strategy_report
monthly_strategy_report
```

다만 Telegram sender는 위험 문구가 남은 원문을 그대로 발송하지 않는다.

| Quality Gate 상태 | sender 판단 |
|---|---|
| `delivery_decision=send` | `ready_to_send` |
| `delivery_decision=repair_then_send` | `repair_required` |
| unresolved BLOCK 있음 | `blocked_by_safety` |
| max_parts 초과 | `repair_required` |

정규 브리핑에서 `repair_required`가 나오면 발송 포기가 아니라 보정 루프 대상으로 남긴다.  
실제 live 발송은 보정 후 `delivery_decision=send` 상태가 된 산출물만 대상으로 한다.

---

## 5. 시간외 브리핑 발송 정책

시간외 브리핑은 비정규 조건부 발송이다.

발송 조건:

```text
[ ] after_hours_trigger 존재
[ ] quality_score >= 85
[ ] professional_quality.score >= 88
[ ] professional_quality.issue_codes == []
[ ] unresolved BLOCK 없음
[ ] Telegram parts <= 2
```

미발송 조건:

```text
트리거 없음
Quality Score < 85
professional_quality.score < 88
professional_quality.issue_codes 존재
unresolved BLOCK 존재
Telegram max_parts 초과
```

시간외에서 미발송되면 `dispatch_decision=do_not_send`으로 남기고 Telegram API를 호출하지 않는다. 컷오프 이후 이벤트는 다음 오전 브리핑 입력 후보로 넘긴다.

---

## 6. Parts와 payload 규칙

`final_briefing.parts`의 각 원소는 Telegram 메시지 1개가 된다.

```text
part_index는 1부터 시작한다.
parts 순서를 바꾸지 않는다.
빈 문자열은 발송하지 않는다.
sender는 문장을 재작성하지 않는다.
sender는 숫자, 출처, 의견을 추가하지 않는다.
```

링크 preview는 기본적으로 끈다.

```text
disable_web_page_preview = true
parse_mode = none
```

Markdown/HTML parse mode는 Phase 13B 구현에서 별도 옵션으로 둘 수 있지만, 기본 계약은 plain text다.

---

## 7. 중복 발송 방지

모든 발송 시도는 `idempotency_key`를 만든다.

권장 구성:

```text
briefing_type + as_of_kst + final_briefing_hash + chat_id_hash
```

같은 `idempotency_key`로 이미 `sent` 또는 `partial_sent` 상태가 있으면 기본 동작은 재발송 차단이다. 재발송은 별도 operator override가 있을 때만 허용한다.

---

## 8. 오류 분류

Telegram sender는 실패를 다음 범주로 분류한다.

| category | 의미 | 기본 처리 |
|---|---|---|
| `missing_secret` | bot token 또는 chat id 없음 | live 차단 |
| `invalid_payload` | parts 없음, max_parts 초과, 빈 문자열 | live 차단 |
| `quality_not_ready` | repair 필요 또는 BLOCK 존재 | live 차단 |
| `telegram_rate_limited` | Telegram 429 | retry_after 반영 |
| `telegram_api_error` | Telegram API 4xx/5xx | retry 가능 여부 기록 |
| `network_error` | 네트워크/timeout | 제한적 retry |
| `duplicate_send` | idempotency 충돌 | 기본 차단 |
| `operator_cancelled` | live 확인 없음 | API 호출 없음 |

---

## 9. Retry 기준

Retry는 part 단위로 기록한다.

```text
telegram_rate_limited: retry_after_seconds가 있으면 그 이후 1회 재시도 가능
network_error: 짧은 backoff 후 1회 재시도 가능
telegram_api_error 5xx: 1회 재시도 가능
telegram_api_error 4xx: 기본 재시도 없음
invalid_payload/quality_not_ready/missing_secret/duplicate_send: 재시도 없음
```

재시도해도 실패하면 `dispatch_status=failed` 또는 일부 part만 성공한 경우 `partial_sent`로 남긴다.

---

## 10. Manifest 계약

발송 모듈은 항상 `telegram_send_manifest.json`을 남긴다.

검증 schema:

```text
schemas/telegram-send-manifest.schema.json
```

필수 기록:

```text
schema_version
created_at_kst
briefing_type
as_of_kst
run_dir
send_mode
dispatch_decision
dispatch_status
idempotency_key
api_call_performed
live_send_confirmed
delivery_policy
input_artifacts
payload
attempts
error_summary
notes
```

`live` 모드에서도 API key 값, bot token 값, chat id 원문은 manifest에 기록하지 않는다. 필요한 경우 env var 이름과 마스킹된 식별자만 기록한다.

---

## 11. Phase 13A 완료 기준

```text
[x] 실제 발송/preview/dry_run/live 모드 구분
[x] 정규 브리핑 repair_required와 시간외 do_not_send 기준 구분
[x] max_parts 초과 시 live 발송 차단 기준 확정
[x] retry/error/idempotency 정책 확정
[x] telegram_send_manifest.json schema와 sample 확정
```

Phase 13B는 이 계약을 기준으로 sender 구현을 시작한다.
