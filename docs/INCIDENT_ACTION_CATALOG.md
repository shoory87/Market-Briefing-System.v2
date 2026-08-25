# Incident Action Catalog

[incident_action_catalog.example.json](../configs/incident_action_catalog.example.json)은
Dashboard 조치 센터와 [RUNBOOK.md](RUNBOOK.md)가 공유하는 machine-consumed incident
mapping이다. JSON은
[incident-action-catalog.schema.json](../schemas/incident-action-catalog.schema.json)을
통과해야 한다.

각 action은 stable `action_id`, 실제 runtime issue/error category인 `trigger_codes`, severity,
한국어 표시 정보, operator checks/recovery steps, automation policy, production approval 여부,
금지 조치와 briefing scope를 가진다. Dashboard는 `trigger_codes` exact match로 action을
고르고 임의 action이나 command를 생성하지 않는다.

## Automation policies

| value | 허용 범위 |
| --- | --- |
| `read_only` | 상태와 immutable artifact 조회만 |
| `dry_run_only` | 외부 Telegram 호출 없는 재현/검수만 |
| `operator_approval` | 승인 전 조회만; 승인 후에도 catalog가 아니라 runbook의 고정 surface만 사용 |

`operator_approval`은 자동 실행 권한이 아니다. catalog에는 executable command, raw route
invocation, secret/token/value, credential path 또는 임의 cloud mutation을 넣지 않는다.

## Telegram incident mapping

`telegram_api_error` action은 production sender가 실제 error category로 내보내는
`telegram_api_error`와 `telegram_rate_limited`만 exact-match한다. `partial_sent`는
scheduled/dispatch status이지 이 catalog consumer가 받는 sender category가 아니므로 trigger로
mapping하지 않는다. runtime이 내보내지 않는 aggregate/fallback 이름도 추가하지 않는다.

이 action의 disposition은 다음과 같다.

- `partial_sent`가 있어도 immutable feature origin/pin/catalog가 없으면 read-only STOP이다.
- eligible feature case만 IAP/CSRF Dashboard에서 actor-bound preview/confirm을 수행한다.
- 한 fresh approval은 lowest eligible part 한 개와 최대 API call 1회만 허용한다.
- 429는 `retry_at` 이후 fresh preview/approval을 요구한다.
- feature-created `UNKNOWN` 또는 matching call-start ambiguity는 later call을 차단한다.
  `RECONCILIATION_REQUIRED`에서는 shipped immutable transport-response `CANDIDATE` GET 뒤
  `ATTEST_REMOTE_SENT` preview/confirm만 사용한다. editable/arbitrary message ID, negative
  attestation과 resend는 금지다.
- preview-time target fingerprint mismatch는 approval 없이 HTTP `409 recovery_not_available`,
  durable `ACTION_REQUIRED` unchanged, Telegram 0이다. Configuration repair 뒤 refresh/fresh
  preview만 허용한다.
- issued approval 뒤 confirm-time drift는 closure append 성공 때만 durable `CLOSED`, HTTP
  `200 CLOSED`, `target_drift_closed`, Telegram 0이다. Closure persistence 실패는
  `503 UNAVAILABLE`이고 durable state를 reread한다.
- pre-feature, missing/corrupt aggregate/pin/audit/evidence, deadline/date expiry, interleaving,
  other actor, unapproved production은 모두 STOP / call 0이다.
- exact canonical `AUDIT_FAILURE_REMNANT`만 server-side `REPAIR_AUDIT_STATUS` authority binding,
  purpose `complete_exact_failed_audit_append` preview/confirm 대상으로 삼는다.
  `REPAIRED`/`ALREADY_REPAIRED`는 fresh verified projection과 canonical receipt로
  닫고, `RECEIPT_PENDING`은 fresh candidate부터 resume한다. 모든 audit repair의 Telegram
  call은 0이다.

Machine action ID와 sender trigger shape는 계속 `telegram_api_error` 및 정확히
`telegram_api_error`, `telegram_rate_limited` 두 category다. Shipped Dashboard operation/purpose는
`RECOVER_PART`, `ATTEST_REMOTE_SENT`, `REPAIR_AUDIT_STATUS`뿐이며 catalog가 새 command나
unshipped fallback action을 만들지 않는다.

상세 click/status/evidence/rollback 순서는 [RUNBOOK.md](RUNBOOK.md)의 Telegram
`partial_sent` Recovery 절차만 사용한다. catalog prose는 route, state machine 또는 approval
경계를 대체하지 않는다.
