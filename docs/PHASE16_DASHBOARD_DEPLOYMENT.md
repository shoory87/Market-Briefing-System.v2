# Phase 16 Dashboard Deployment

## 목적

운영자가 PC와 모바일에서 동일하게 브리핑 상태를 확인할 수 있는 read-only
관리자 Dashboard를 Cloud Run에 배포한다. Dashboard에서 Telegram 발송,
Scheduler 변경, Secret 관리, Cloud Run Job 변경은 허용하지 않는다.

## 현재 상태

```text
Dashboard 애플리케이션: 완료
모바일/태블릿/데스크톱 browser QA: PASS
실제 GCS read-only container smoke: PASS
Cloud Build: SUCCESS
Cloud Run Service: PASS
Direct IAP + custom OAuth: PASS
전용 runtime service account: read-only PASS
Telegram API 호출: 없음
```

Cloud Build 증거:

```text
build id: 900516de-1fff-40e7-83b5-fa565488cda8
tag: dashboard-v1-20260724-r1
digest: sha256:e52cf8062f2588e787ea3311edfcbcd0e5178719e451218cfec6005b1214f30d
```

## 배포 이미지 계약

Cloud Build는 사람이 알아보기 쉬운 tag로 이미지를 만든다. Cloud Run 배포와
검증은 변경 가능한 tag가 아니라 위에서 확정한 digest URI만 사용한다.

```text
build:
asia-northeast3-docker.pkg.dev/marketsignalnote-v2/market-briefing/
market-briefing-system-v2:dashboard-v1-20260724-r1

deploy:
asia-northeast3-docker.pkg.dev/marketsignalnote-v2/market-briefing/
market-briefing-system-v2@sha256:e52cf8062f2588e787ea3311edfcbcd0e5178719e451218cfec6005b1214f30d
```

따라서 승인 후 실행까지 tag가 바뀌어도 다른 이미지가 배포되지 않는다.

## 보안 계약

배포 후 verifier는 다음 조건을 모두 확인해야 한다.

```text
Cloud Run Service Ready
Direct IAP enabled
allUsers / allAuthenticatedUsers 없음
승인된 관리자 IAP 접근자 정확히 1명
Dashboard actions disabled
Secret-backed 환경변수 없음
secret/token/API-key/Telegram 계열 환경변수 없음
GCS scheduled_outputs read-only
runtime service account의 project role 0
runtime service account user-managed key 0
승인된 image digest 일치
```

관리자 이메일은 파일이나 보고서에 저장하지 않는다.
`DASHBOARD_ADMIN_EMAIL`은 IAP access와 verifier 실행 세션에서만 읽는다.

## 현재 GCP Precheck

2026-07-25 read-only 확인 결과:

```text
Dashboard Service exists: false
IAP API enabled: false
Dashboard runtime service account exists: false
runtime project role count: 0
approved image digest exists: true
project parent: organization
```

create-only 배포 조건은 충족한다. Service가 이미 존재하면 배포 스크립트는
업데이트하지 않고 중단한다.

## Operator Sequence

1. read-only precheck
2. Cloud Build 완료 증거 확인
3. read-only Cloud Run Service 배포 승인 및 실행
4. Service/IAP/public IAM/runtime identity 안전 상태 확인
5. 별도 승인 후 관리자 IAP access 1명 부여
6. `DASHBOARD_ADMIN_EMAIL`을 세션에 설정하고 read-only verifier 실행
7. 인증된 PC·모바일 browser QA

현재 1~2단계가 완료됐다. 다음 단계는 3번이며 외부 GCP 리소스를 만들기 때문에
사용자의 명시 승인이 필요하다.

## IAP 사용자 주의사항

프로젝트에는 organization parent가 있지만 현재 운영자 계정은 조직 외부 계정일
가능성이 있다. Google 관리형 OAuth는 기본적으로 조직 내부 사용자를 대상으로
한다. 외부 Gmail 계정으로 접근할 경우 Service 배포 후 Google Cloud Console에서
OAuth 동의 화면 또는 custom OAuth client를 한 번 설정해야 할 수 있다.

이 설정은 Service 배포와 분리한다. Service는 사용자 접근 권한이 없어도 private,
IAP enabled, actions disabled 상태로 안전하게 존재할 수 있다.

공식 기준:

- [Cloud Run Direct IAP](https://docs.cloud.google.com/run/docs/securing/identity-aware-proxy-cloud-run)
- [gcloud IAP policy 조회](https://docs.cloud.google.com/sdk/gcloud/reference/iap/web/get-iam-policy)
- [Cloud Run image 배포](https://docs.cloud.google.com/run/docs/deploying)

## 산출물

```text
outputs/dashboard_v1_deployment/2026-07-24/
  dashboard_build_report.json/md
  dashboard_deploy_readiness_report.json/md
  dashboard_deployment_plan.json/md
  dashboard_deployment_report.json
  gcloud_16_dashboard_precheck.dry_run.ps1
  gcloud_16_dashboard_build.operator_run.ps1
  gcloud_16_dashboard_deploy_read_only.operator_run.ps1
  gcloud_16_dashboard_iap_access.operator_run.ps1
  gcloud_16_dashboard_iap_revoke.operator_run.ps1
  gcloud_16_dashboard_verify.dry_run.ps1
  gcloud_16_dashboard_safety_restore.operator_run.ps1
```

## 검증

```text
python -m unittest: 641/641 OK
validate-samples: PASS
eval-report: 70/70
collector-secrets: 21/21 ready
compileall: PASS
PowerShell parse: 6/6
approved digest lookup: PASS
```

## 승인 경계

다음 승인 문구가 있어야 Service 배포를 실행한다.

```text
Phase 16 Dashboard read-only Cloud Run Service 배포 승인
```

이 승인은 Service 배포까지만 허용한다. 다음 항목은 포함하지 않는다.

```text
관리자 IAP access 부여
Dashboard action 활성화
Telegram 실제 발송
Scheduler 변경
Cloud Run Job 변경
Secret 변경
Phase 15BD production rollout
```

## Final Closeout - 2026-07-25

```text
status: PASS
revision: market-briefing-dashboard-00006-5zc
traffic: 100%
image tag: dashboard-v1-20260725-r5
image digest: sha256:2a3bc3ec4feca560103c24febb02622546f3bac8033ddfa2cb58fd38bc31d519
Direct IAP: enabled
approved IAP administrator: exactly 1
public principals: 0
Dashboard actions: disabled
runtime GCS access: objectViewer only
Telegram API execution: false
```

Authenticated production QA used populated `2026-07-24` artifacts. Overview,
history, and run detail were checked at 375, 768, and 1280 pixel widths.
There was no horizontal overflow. Every run exposes generation, quality,
Telegram delivery, and durable storage as four separate stages. Mobile and PC
provide the same information and navigation.

The final visual fix pack also:

```text
- aligns responsive breakpoints with the 640/1024 design contract
- keeps status badges content-sized on mobile
- spells out 품질/전문성/검수 instead of Q/P/A
- applies Korean-aware line breaking
- removes repeated one-line judgment prefixes in the comparison view
- versions static asset URLs from their content hash
```

Both independent visual QA passes are `PASS`. Current regression evidence:

```text
python -m unittest: 646/646 OK
validate-samples: PASS
eval-report: 70/70
collector-secrets: 21/21 ready
dashboard tests: 74/74 OK
strict deployment verifier: PASS
```

Authoritative evidence is under:

```text
outputs/dashboard_v1_deployment/2026-07-25/
```

## Read-only Service Deployment Result - 2026-07-25

```text
[x] Cloud Run Service created
[x] revision market-briefing-dashboard-00002-bdp Ready
[x] approved immutable digest, 100% traffic
[x] Direct IAP enabled
[x] public invoker principals absent
[x] IAP service agent is the only Cloud Run invoker
[x] Dashboard runtime project roles: 0
[x] Dashboard runtime user-managed keys: 0
[x] artifact bucket access: objectViewer only
[x] DASHBOARD_ACTIONS_ENABLED=false
[x] secret and Telegram environment variables: 0
[x] Cloud Resource Manager API for IAP policy administration
[x] exactly one approved administrator IAP grant
[ ] custom OAuth configured for the external administrator
[ ] authenticated desktop/mobile browser QA
```

Service-stage evidence:

```text
outputs/dashboard_v1_deployment/2026-07-24/
  dashboard_service_deployment_report.json
  dashboard_service_deployment_report.md
```

The first revision exposed a PowerShell/gcloud list-value quoting defect. The
deployment generator now quotes both `--args` and `--set-env-vars`, and revision
`00002-bdp` starts without error. The service-stage result is `PASS`; the full
Dashboard deployment stays `NEEDS_REVIEW` until administrator IAP access and
authenticated browser QA are complete.

## Single-admin IAP Readiness - 2026-07-25

The approval-gated IAP script now enables the required Cloud Resource Manager
API, tolerates short API propagation delay, rejects unexpected existing access
members, and verifies that exactly one approved administrator remains.

The administrator identity is never written to a file. At execution time, the
operator may supply the currently active `gcloud` account through
`DASHBOARD_ADMIN_EMAIL`. Preparation evidence:

```text
outputs/dashboard_v1_deployment/2026-07-24/
  dashboard_iap_access_readiness_report.json
  dashboard_iap_access_readiness_report.md
  gcloud_16_dashboard_iap_access.operator_run.ps1
  gcloud_16_dashboard_iap_revoke.operator_run.ps1
```

The revoke script removes only the same runtime-supplied administrator, rejects
unexpected members, and verifies zero remaining accessors without disabling
IAP.

## External Administrator OAuth Gate - 2026-07-25

Cloud Resource Manager API enablement and the single administrator IAP grant
were completed. The IAP resource policy contains exactly one unconditional
accessor and matches the active gcloud account.

Authenticated browser access still returned `You don't have access`. Runtime
inspection confirmed that the project belongs to a Google organization while
the approved administrator is an external consumer account. Google-managed IAP
OAuth clients support organization-internal users only, so this configuration
requires an External-audience custom OAuth client.

The generated verifier now fails closed when an external administrator is used
without a project-level or service-level custom OAuth client. It does not read,
write, print, or persist an OAuth client secret. Current strict result:

```text
External IAP administrator requires custom OAuth
```

Phase 16 remains `NEEDS_REVIEW` until the operator configures custom OAuth in
Google Cloud Console and authenticated desktop/mobile QA passes.
