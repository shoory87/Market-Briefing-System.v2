# Investment Briefing System V2

국내 투자자와 구독자를 위한 전문 투자 브리핑 생성/발송 시스템이다.

뉴스와 공시를 단순 요약하지 않고, 수급, 거래대금, ETF/테마 흐름, 프로그램 매매, 매크로 데이터를 함께 해석해 브리핑을 생성한다.

## 현재 상태

```text
[x] Phase 0 기획/운영 기준 정리
[x] Phase 1 Python CLI MVP
[x] Phase 2~12 정규 브리핑/데이터/source gap 보강
[x] Phase 13 Telegram sender, dry_run, 제한 live smoke
[x] Phase 14 Cloud Run Job + Cloud Scheduler dry-run 배포
[x] Phase 14C Scheduler-to-Cloud-Run smoke
[x] Phase 15C durable idempotency/output GCS storage smoke
[x] Phase 15D 제한 scheduled Telegram live smoke 및 duplicate blocking 검증
[x] Phase 15E Scheduler resume plan 및 status guard 검증
[x] Phase 15F Scheduler dry-run resume 실행
[x] Phase 15G 첫 scheduled dry-run window 모니터링 플랜 생성
[x] Phase 15H 첫 scheduled dry-run manifest 자동 검증기 추가
[x] Phase 15AT 장마감 일관성 및 정규 브리핑 자동 복구
[x] Phase 15AU KIS read-only 장마감 수급 source completeness
[x] Phase 15AX 장마감 live LLM dry-run PASS 및 Telegram dry-run 검증
[x] Phase 15AY 최종 인과·미확인 헤드라인 source guard
[x] Phase 15AZ dry_run/budget2 이미지 배포와 closing provider smoke
[x] Phase 15BB Cloud-native closing one-shot strict closeout
[x] Phase 15BC 9종 통합 provider/Telegram dry-run campaign 도구 구현
[x] Phase 15BC 실제 3개 batch 실행 및 9종 aggregate 판정
[x] Phase 15BD 승인 분리형 core 3 production rollout planner 구현
[x] Phase 16 Dashboard Cloud Run/IAP 배포와 인증 PC·모바일 QA
[x] Phase 17 log metrics 5/5와 GCS lifecycle
[x] Phase 17A 관리자 Telegram relay 배포·private smoke·closeout
[x] Phase 18 운영 조작 IAM·인증 QA·L2 confirmation closeout
[x] Phase 19 core 3 운영 증거: 2026-08-10 strict 3/3, Telegram API 호출 0
[x] Phase 20~22 Publication/Instagram/YouTube 검토 패키지
[x] Phase 23 Subscriber Web run.app pilot 및 운영 준비 검증
[x] Dashboard channel-release queue Cloud Run 배포 및 IAP production acceptance
```

## Phase 15I Pre-live Gate

```text
[x] Phase 15I pre-live security gate added.
current_status: PASS
secret_finding_count: 0
broad_live_ready: true
live_transition_rule: Phase 15H strict PASS + Phase 15I PASS + operator approval
```

9개 Cloud Run Job 기본값은 `sample / budget2 / retries0 / TELEGRAM_MODE=dry_run`이다. 2026-07-31 read-only precheck에서 9개 Scheduler가 모두 `ENABLED`이고 모든 Job에 `--confirm-live-send`가 없는 안전 상태를 확인했다. Broad scheduled Telegram live 발송은 아직 열지 않았다.

## 빠른 검증

로컬과 CI는 같은 단일 진입점을 사용한다.

```powershell
python -m market_briefing final-regression-closeout
```

이 명령은 전체 unittest, 샘플 검증, 평가 리포트, collector Secret 준비 상태를
순서대로 실행하고 `outputs/final_regression_closeout/<KST 날짜>/`에
비밀정보를 포함하지 않는 JSON/Markdown 결과를 기록한다.

현재 운영 범위를 포함한 Completion Report V3는 canonical 검증 PASS 뒤에 생성한다.

```powershell
python -m market_briefing.final_completion_report --date-kst 2026-08-23 --project-root .
```

## 주요 문서

```text
AGENTS.md
docs/PROJECT_GUIDELINES.md
docs/PROJECT_HANDOFF.md
docs/FINAL_COMPLETION_CHECKLIST.md
docs/RUNBOOK.md
docs/INCIDENT_ACTION_CATALOG.md
docs/DELIVERY_SCHEDULE.md
docs/TELEGRAM_DELIVERY_CONTRACT.md
docs/PHASE14B_CONTAINER_DEPLOYMENT_HARDENING.md
docs/PHASE15_DURABLE_DELIVERY_STORAGE.md
docs/PHASE15E_SCHEDULER_RESUME_PLAN.md
docs/PHASE15F_SCHEDULER_DRY_RUN_RESUME.md
docs/PHASE15G_FIRST_WINDOW_MONITORING.md
docs/PHASE15H_FIRST_WINDOW_VERIFICATION.md
docs/PHASE15I_PRE_LIVE_SECURITY_GATE.md
docs/PHASE15AE_LIMITED_LIVE_ROLLOUT.md
docs/PHASE15AF_PROVIDER_RESILIENCE.md
docs/PHASE15AT_CLOSING_REGULAR_REPAIR.md
docs/PHASE15AU_SOURCE_COMPLETENESS.md
docs/PHASE15AV_DRY_RUN_DEPLOYMENT.md
docs/PHASE15AX_CLOSING_LIVE_LLM_DRY_RUN.md
docs/PHASE15AY_FINAL_SOURCE_GUARD.md
docs/PHASE15AZ_FIX_PACK_DEPLOYMENT.md
docs/PHASE15BA_SCHEDULED_CLOSING_LIVE_LLM.md
docs/PHASE15BB_CLOUD_NATIVE_CLOSING_RETRY.md
docs/PHASE15BC_NINE_BRIEFING_CAMPAIGN.md
docs/PHASE15BD_CONTROLLED_PRODUCTION_ROLLOUT.md
docs/PHASE16_DASHBOARD_DEPLOYMENT.md
docs/PHASE17_READINESS_AUDIT.md
docs/PHASE17_IMAGE_DEPLOYMENT.md
docs/PHASE17A_ADMIN_TELEGRAM_ALERT_RELAY.md
docs/PHASE18_DASHBOARD_OPERATIONS.md
docs/superpowers/specs/2026-07-20-dashboard-v1-design.md
docs/DESIGN.md
docs/RUNTIME_AND_SECRETS.md
docs/PLANS.md
docs/TEST_PLAN.md
```

## 운영 원칙

```text
- 매수/매도 추천, 목표가, 손절가, 자동매매는 범위 밖이다.
- 입력 또는 evidence_pack에 없는 숫자를 만들지 않는다.
- 공식 확인 없는 뉴스는 내부 상태로만 표시하고 최종 문장에는 라벨을 노출하지 않는다.
- JSON 산출물은 내부 구조이며 최종 발송문은 final_briefing.parts를 사용한다.
- scheduled Telegram live 발송은 durable idempotency가 구현되고 검증된 뒤에만 연다.
```

## 배포 상태

GCP 프로젝트:

```text
marketsignalnote-v2
```

현재 배포:

```text
Cloud Run Jobs: 9개 배포 완료
Cloud Scheduler Jobs: 9개 생성 완료
Cloud Run Job 안전 기본값: sample / budget2 / retries0 / Telegram dry_run
Dashboard: Direct IAP, 승인 관리자 1명, read-only 배포 완료
Dashboard revision: market-briefing-dashboard-00012-xcp, traffic 100%
Channel-release queue: IAP 인증 production acceptance 완료
Durable output store: GCS
Telegram idempotency store: GCS
Legacy briefing Schedulers: 9개 ENABLED
Legacy Job 안전 기본값: sample / budget2 / retries0 / Telegram dry_run
```

현재 안전 경계:

```text
1. 채널 queue는 검토 상태만 기록하며 외부 채널에 게시하지 않는다.
2. production acceptance 뒤 최종 상태는 REVIEW_RESET이다.
3. Scheduler 수는 전후 9개로 동일하며 관련 Pub/Sub topic은 없다.
4. Subscriber custom-domain edge와 외부 배포는 별도 승인 전까지 닫혀 있다.
```

권위 있는 최신 운영 상태와 근거 경로는
`docs/CURRENT_OPERATIONAL_STATUS.md`를 따른다. 과거 Phase 문서는 추적용 기록이며
현재 상태를 덮어쓰지 않는다.

## 현재 진행 기준 - 2026-08-23

Phase 15BB~19 운영 증거는 closeout됐고 9개 기존 Scheduler와 Job 안전
기본값이 복구됐다. 만료된 Subscriber Freshness pilot 리소스는 2026-08-22
제거됐다. 2026-08-23 Dashboard channel-release queue는 immutable image로
배포됐고 IAP 인증 수동 검토 acceptance가 완료됐다. 이 queue는 외부 게시,
Scheduler 변경, Secret 조회를 수행하지 않는다.
무장 중 즉시 Cloud Run 실행이나 Telegram API 호출은 없었다. 16:40 KST
one-shot Codex closeout heartbeat
`phase19-day3-strict-closeout`와 17:05 KST Windows fallback
`Phase19-20260803-1705-StrictCloseout`은 read-only precheck 뒤 필요한 경우에만
closeout을 실행하도록 등록·검증됐다.

## Phase 20 Dashboard Publication Foundation - 2026-08-01

Phase A 로컬 구현과 검증은 `PASS`다. 검증된 durable artifact를
`publication_package.v1`으로 정규화해 immutable HTML/PDF를 만들고, Dashboard
브리핑 라이브러리에서 IAP 관리자에게만 preview/download와 create-only 접근
감사를 제공한다. cloud 모드는 감사 버킷과 서버 측 IAP audience가 없으면
fail-closed한다.

집중 테스트 112/112, 전체 회귀 850/850, publisher container의 실제 Chromium
PDF 3페이지와 375/768/1280 light/dark browser matrix 6/6이 PASS했다. GCP 변경,
외부 게시, Telegram API 호출은 모두 0이다. 상세 근거는
`docs/PHASE20_DASHBOARD_PUBLICATION_FOUNDATION.md`에 있다.

## Phase 21 Instagram Review Package - 2026-08-01

Phase B 로컬 구현과 검증도 `PASS`다. 승인된 주간·월간
`publication_package.v1`만 사용해 4:5, 1:1, 9:16 결정적 카드, caption,
hashtags, alt text와 ZIP을 immutable renderer/package-hash prefix에 저장한다.
Dashboard는 IAP와 create-only audit 뒤에만 검토·다운로드를 제공하며 이전
유효 renderer version도 다시 발견·검증한다.

집중 테스트 166/166, 전체 회귀 908/908, 최종 publisher image의 주간 12장·
월간 15장과 375/768/1280 light/dark browser matrix 6/6이 PASS했다. 실제
renderer/browser 외부 요청, GCP 변경, Instagram API/post, Telegram API 호출은
모두 0이다. 상세 근거는 `docs/PHASE21_INSTAGRAM_PACKAGE.md`에 있다. 다음 구현
단계는 외부 업로드 없이 주간·월간 YouTube 장문·Shorts 검토 패키지를 만드는
Phase C다.

## Phase 22 YouTube Review Package - 2026-08-01

Phase C 로컬 구현과 검증도 `PASS`다. 승인된 주간·월간
`publication_package.v1`만 사용해 결정적인 장문·Shorts 원고, 영상 프롬프트,
제목·썸네일 문구 후보와 ZIP을 immutable adapter/package-hash prefix에 저장한다.
Dashboard는 IAP와 create-only audit 뒤에만 검토·다운로드를 제공하며 bounded
text/ZIP 검증과 이전 유효 adapter fallback을 적용한다.

집중 테스트 237/237, 전체 회귀 974/974, 최종 publisher image의 주간·월간
장문 300초·Shorts 41초와 375/768/1280 light/dark browser matrix 6/6이
PASS했다. 실제 외부 요청, GCP 변경, YouTube/Instagram/Telegram API 호출은
모두 0이다. 상세 근거는 `docs/PHASE22_YOUTUBE_REVIEW_PACKAGE.md`에 있다.
영상 생성·업로드·게시·예약은 포함하지 않으며, 다음 확장은 별도 승인 Goal의
subscriber web publishing이다.

YouTube ZIP은 Windows와 Linux에서 동일 byte를 만드는 `ZIP_STORED`를 사용한다.
현재 previous adapter allowlist는 비어 있으며, 검증된 STORED release만 향후
명시적으로 승격할 수 있다.
