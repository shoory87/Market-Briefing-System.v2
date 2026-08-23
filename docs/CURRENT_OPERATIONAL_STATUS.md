# Current Operational Status

이 문서는 MarketSignalNote V2의 권위 있는 현재 운영 상태다. 날짜가 더 오래된
Phase 문서, handoff, checklist와 충돌하면 이 문서와 아래 machine-readable
evidence를 우선한다.

## Snapshot - 2026-08-23 KST

| 영역 | 현재 상태 | 근거 |
| --- | --- | --- |
| 기존 브리핑 런타임 | 9개 Scheduler `ENABLED`; 9개 Job은 `sample / budget2 / retries0 / Telegram dry_run` 안전 기본값 | `docs/PLANS.md`의 2026-08-18 Operational Recovery |
| Phase 19 core-3 | 날짜 범위 manifest strict `3/3`, Phase 15I `5/5`, Telegram API 호출 0 | `docs/PLANS.md`의 2026-08-18 Operational Recovery |
| Subscriber Freshness pilot | 만료 pilot 리소스 제거 완료; 새 pilot은 새 승인 필요 | `docs/PLANS.md`의 2026-08-22 Current Operations Update |
| Subscriber Web | 승인된 run.app pilot과 운영 준비 PASS; custom-domain edge는 미적용 | `docs/PHASE23_SUBSCRIBER_WEB_PUBLISHING.md` |
| Dashboard channel-release queue | revision `market-briefing-dashboard-00012-xcp`, 100% traffic, IAP-only | `output/channel-release-queue/channel-release-queue-deployment-20260823.json` |
| Channel-release production acceptance | `NEEDS_REVIEW -> APPROVED -> REVIEW_RESET`, release 3건, audit 3건 | `output/channel-release-queue/channel-release-queue-production-acceptance-20260823.json` |
| Final completion audit | 현재 승인 범위 16개 gate를 `final_completion_report.v3`로 판정 | `outputs/final_completion_report/2026-08-23/final_completion_report.json` |

## Safety Boundary

```text
외부 채널 게시: 수행하지 않음
Subscriber Scheduler/Pub/Sub 변경: 수행하지 않음
Scheduler 수: acceptance 전후 9개
Secret 값 조회 또는 출력: 수행하지 않음
Dashboard actions_enabled: false
최종 channel-release 상태: REVIEW_RESET
```

Channel-release queue는 immutable publication package의 수동 검토 상태와
create-only 감사 기록만 관리한다. Instagram, YouTube, Telegram, email 또는
public subscriber surface로 게시하지 않는다. custom-domain edge, 외부 게시,
새 Scheduler/IAM/GCS 권한은 각각 별도 명시 승인이 필요하다.

## Reproducible Local And CI Verification

로컬과 CI의 canonical 검증 진입점은 동일하다.

```powershell
python -m market_briefing final-regression-closeout
```

검증 범위:

1. 전체 `unittest` discovery
2. sample fixture validation
3. evaluation report
4. `.env` 기반 collector Secret 준비 상태

결과는 `outputs/final_regression_closeout/<KST 날짜>/` 아래 JSON과 Markdown으로
기록된다. 명령이 `PASS`가 아니면 종료 코드 `2`를 반환하며 CI도 실패한다.

Canonical 검증이 PASS한 뒤 현재 범위 Completion Report V3를 생성한다.

```powershell
python -m market_briefing.final_completion_report --date-kst 2026-08-23 --project-root .
```

## Remaining Approval Gates

- Subscriber custom-domain edge와 public cutover
- 외부 채널 실제 게시 또는 자동 scheduling
- 새로운 Subscriber pilot용 Scheduler/IAM/GCS-prefix authority
- Telegram production 범위 확대

과거 실행 계획과 테스트 횟수는 추적 기록이다. 현재 소스의 승인 근거로 사용할
때는 위 canonical 검증 명령을 다시 실행해 새 report를 생성한다.
