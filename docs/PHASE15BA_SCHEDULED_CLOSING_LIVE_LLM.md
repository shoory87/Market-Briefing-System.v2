# Phase 15BA Scheduled Closing Live-LLM Dry-run

## 목적

Phase 15AZ closing provider smoke PASS 이후, 실제 정규 Scheduler 경로에서 closing live LLM 생성 품질을 한 번만 검증한다.

## 대상

```text
date: 2026-07-20 KST
briefing: closing_briefing
scheduled send time: 16:20
LLM mode during window: live
LLM call budget during window: 6
Telegram mode: dry_run
```

`2026-07-17`은 제헌절 휴장일이므로 대상에서 제외했다. 프로젝트 시장 캘린더에는 지방선거일 `2026-06-03`과 제헌절 `2026-07-17`을 공식 휴장일로 추가했다.

근거:

- KRX 휴장 공시: https://kind.krx.co.kr/external/2026/05/20/000110/20260520000197/32154.htm
- KRX 휴장 원칙: https://global.krx.co.kr/contents/GLB/06/0602/0602010201/GLB0602010201T1.jsp

## 자동 실행 순서

```text
16:10  precheck + closing LLM_MODE=live / budget6 준비
16:20  기존 Cloud Scheduler가 closing Job 실행
16:35  closing sample / budget2 / Telegram dry_run 복구
16:40  GCS manifest fetch + strict verification
17:05  closing 안전 기본값 복구 failsafe
```

## 안전 경계

- prepare는 `2026-07-20 16:05:00~16:18:59 KST` 밖에서 실행되면 실패한다.
- prepare 작업은 `StartWhenAvailable=false`라 늦게 실행되지 않는다.
- restore와 failsafe는 늦게 실행돼도 안전 기본값 복구를 수행한다.
- Cloud Scheduler 설정과 Cloud Run args는 변경하지 않는다.
- Telegram live와 `--confirm-live-send`는 사용하지 않는다.
- 동일 이름의 Windows 작업이 있으면 덮어쓰지 않고 등록을 중단한다.

## 완료 기준

```text
scheduled status: completed
LLM mode / budget: live / 6
Telegram mode: dry_run
Telegram API call: false
quality score >= 85
professional score >= 88
analyst review score >= 88
BLOCK/WARN/issue codes: 0
final parts <= max_parts
durable output: completed
post-window closing runtime: sample / budget2 / dry_run
```

## 현재 상태

```text
[x] user approval received
[x] target date corrected to 2026-07-20
[x] plan and verification CLI implemented
[x] PowerShell parser and wrapper runtime tests
[x] Cloud Run/Scheduler read-only precheck PASS
[x] Windows one-shot tasks registered: Ready 4/4
[x] KRX holiday calendar hotfix image deployed to all 9 Jobs
[x] Phase 15BA expected image regenerated in place and precheck PASS
[x] scheduled window executed with safe defaults because prepare was missed
[x] strict manifest verification completed: FAIL
```

2026-07-20 결과:

```text
Windows host wake: 21:43 KST
prepare: missed and blocked by the late-run guard
Cloud Scheduler: executed at 16:20 KST
scheduled runtime: sample / budget2 / Telegram dry_run
quality/professional: 75/95
verification: FAIL
Telegram API calls: 0
closing post-window precheck: PASS
```

Phase 15BA는 실행 안전성은 입증했지만 live-LLM scheduled 검증 목표는 달성하지 못했다. 후속은 Windows 의존성을 제거한 `Phase 15BB`로 진행한다.

등록 후 Cloud Run/Scheduler precheck는 다시 PASS했다. 작업은 `Interactive` 사용자로 등록됐으므로 컴퓨터가 켜져 있고 등록 사용자가 로그인된 상태여야 한다. PowerShell 창은 열어둘 필요가 없다.

## Calendar Deployment Result

`phase15ba-krx-holiday-calendar-20260716-r1` hotfix image was built and applied to all 9 Cloud Run Jobs with image-only updates. The deployed image includes the `2026-06-03` and `2026-07-17` KRX closure entries.

The Phase 15BA plan and wrappers were regenerated in place with the hotfix image tag. Existing Windows tasks keep the same wrapper paths, so task replacement was unnecessary. A fresh Cloud Run/Scheduler precheck passed after regeneration.

## 2026-07-23 Safe-Baseline Rerun Candidate

After the Phase 15BB safe-baseline image deployment, a new local scheduled
closing plan was generated for the next business day.

```text
date: 2026-07-23 KST
expected image: phase15bb-closing-safe-baseline-20260722-r1
target: closing_briefing only
LLM window: live / budget 6
Telegram: dry_run
read-only Cloud Run/Scheduler precheck: PASS
plan status: READY_FOR_OPERATOR_APPROVAL
operator approval received: false
Windows task registration performed: false
Windows task status: NOT_REGISTERED 4/4, exit 0
GCP mutation by plan generation: false
Telegram API call: false
```

The planner no longer claims that approval was received merely because local
artifacts were generated. Task registration remains a separate operator action.
The read-only status script also treats absent one-shot tasks as an expected
`NOT_REGISTERED` state instead of raising an error before registration.
