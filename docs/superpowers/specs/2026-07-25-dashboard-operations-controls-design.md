# Dashboard 운영 조작 확장 설계

이 문서는
`docs/superpowers/specs/2026-07-20-dashboard-v1-design.md`의 read-only 및
dry-run 기반을 확장한다. 두 문서가 충돌하면 운영 조작 범위와 안전 계약은
이 문서를 우선한다.

## 1. 목표

인증된 단일 관리자가 PC와 모바일에서 9종 브리핑의 상태를 동일하게
조회하고, 승인된 운영 조작을 안전하게 실행한다. 초기 실발송 자동 운영
범위는 핵심 3종으로 제한한다.

```text
morning_intraday_briefing
afternoon_briefing
closing_briefing
```

나머지 6종은 `dry_run`을 유지한다. PDF, 웹페이지, 외부 리포트 발행은
이 설계에 포함하지 않는다.

## 2. 비목표와 금지 경계

Dashboard에서 다음 기능을 제공하지 않는다.

- IAM, Secret 값, service account, 결제 관리
- GCP 리소스 삭제
- 임의 Cloud Run env/args 입력
- 임의 provider/model 이름 입력
- 핵심 3종 외 Telegram live 전환 또는 실발송
- 자동매매, 매수·매도·목표가·손절가 기능

브라우저 입력은 서버가 정의한 operation ID와 preset ID만 선택한다.

## 3. 접근 방식

### 채택: 서버 정의 명령 카탈로그와 2단계 확인

FastAPI/Jinja 구조를 유지한다. 서버가 현재 상태를 읽고 허용된 다음 상태와
고정 override를 조립한다. 고위험 조작은 영향 요약을 먼저 생성하고,
actor·operation·target·현재 상태에 묶인 한 번 사용 가능한 확인 토큰을
발급한다.

장점:

- 브라우저가 GCP 명령이나 env를 조립하지 않는다.
- 모바일에서도 같은 HTML form 흐름을 사용한다.
- 서버 테스트에서 허용 범위를 완전히 열거할 수 있다.
- Dashboard 재시작 시 미완료 확인 토큰이 폐기되어 안전하다.

### 보류: 자유형 운영 콘솔

운영 유연성은 높지만 임의 환경 변수, 대상 혼동, 권한 확대 위험이 크므로
사용하지 않는다.

### 보류: 별도 React 운영 앱

현재 상호작용은 server-rendered form과 progressive enhancement로 충분하다.
별도 SPA는 인증·감사·상태 동기화 복잡도를 늘리므로 보류한다.

## 4. 정보 구조

### 운영 개요

- 9종 Job의 LLM mode, call budget, retry, Telegram mode
- Scheduler enabled/paused, 다음 실행 시각
- 최근 실행과 품질 상태
- 핵심 3종 live 허용 여부
- 안전 기본값 이탈 여부

### 실행

- sample dry-run
- provider dry-run
- 실패 실행의 제한 재시도
- 핵심 3종의 승인된 live 실행

### 일정

- Scheduler pause/resume
- 핵심 3종 자동 운영 profile 적용
- 전체 9종 안전 profile 복구

### 모델과 예산

- 브리핑별 승인된 primary/fallback route 표시
- `sample`, `provider-dry-run`, `core3-live` preset만 선택
- preset별 call budget과 retry 표시
- 임의 숫자와 임의 모델명 입력 금지

### 감사

- actor, 시각, operation ID, target, before/after 요약
- requested, confirmed, accepted, failed 상태
- Cloud Run operation name 또는 Scheduler resource name
- Secret 값, credential path, 원시 request/response 미기록

## 5. 위험 수준

| Level | 작업 | 확인 |
|---|---|---|
| L0 | 상태 조회 | 없음 |
| L1 | sample/provider dry-run | CSRF + IAP actor |
| L2 | retry, Scheduler pause/resume, profile 복구 | 영향 요약 + 2단계 확인 |
| L3 | live 전환, 실발송, 재발송 | 핵심 3종 allowlist + 영향 요약 + 2단계 확인 + idempotency |

L3는 `TELEGRAM_MODE=live`, due time/cutoff, 품질, source, durable store,
중복 발송 방지 조건을 모두 통과해야 한다.

## 6. 2단계 확인 계약

1. 사용자가 대상과 서버 정의 operation을 선택한다.
2. 서버가 현재 GCP 상태를 다시 읽는다.
3. 변경 전/후, 영향, Telegram API 가능성, provider call 상한을 표시한다.
4. actor, operation, target, current-state fingerprint에 묶인 확인 토큰을 만든다.
5. 토큰은 2분 후 만료되고 한 번만 사용할 수 있다.
6. 최종 확인 시 현재 상태 fingerprint가 바뀌었으면 중단한다.
7. `requested`와 `confirmed` 감사 기록이 성공한 뒤에만 GCP API를 호출한다.
8. 결과를 `accepted` 또는 `failed`로 create-only 기록한다.

Cloud Run scale-out으로 확인 상태가 분산되지 않도록 조작 기능 활성화 시
Dashboard max instances를 1로 유지한다. 인스턴스 재시작은 확인 토큰을
폐기하며 조작을 실행하지 않는다.

## 7. 실행 계약

### Execution-only

sample/provider dry-run과 제한 live 실행은 Cloud Run Jobs v2 `:run`
override만 사용한다. 기본 Job env를 변경하지 않는다.

### Persistent profile

Scheduler와 Job 기본 상태 변경은 승인된 profile 전체를 원자적 작업처럼
취급한다. 중간 실패 시 안전 profile 복구를 시도하고 결과를 감사 로그에
남긴다.

안전 profile:

```text
9종 LLM_MODE=sample
LLM_RUN_CALL_BUDGET=2
LLM_MAX_RETRIES=0
TELEGRAM_MODE=dry_run
```

핵심 3종 운영 profile은 핵심 3종에만 적용하며 비대상 6종은 안전 profile을
계속 유지한다.

## 8. 데이터와 보안

- IAP JWT 검증 결과만 actor ID로 사용한다.
- CSRF cookie는 `Secure`, `HttpOnly`, `SameSite=Strict`를 유지한다.
- 확인 토큰은 난수 digest만 메모리에 저장한다.
- GCS 감사 기록은 create-only `ifGenerationMatch=0`을 사용한다.
- Cloud Run/Scheduler 응답은 allowlist metadata만 감사 기록에 남긴다.
- 모든 GCP 클라이언트는 ADC를 사용하고 credential 값을 노출하지 않는다.
- 실제 조작 권한은 service/job/resource 범위의 최소 권한으로 분리하며,
  IAM 적용은 별도 사용자 승인 단계다.

## 9. 오류와 복구

- 감사 `requested` 기록 실패: API 호출 전 중단
- 확인 토큰 만료/재사용: 409로 중단
- 상태 fingerprint 불일치: 새 영향 요약부터 다시 시작
- Cloud Run/Scheduler API 실패: 자동 live 확대 금지, `failed` 기록
- persistent profile 부분 실패: 안전 profile 복구 후 결과 기록
- 중복 live 요청: durable Telegram idempotency가 최종 방어선

기술 오류 코드를 그대로 사용자에게 노출하지 않고 문제, 영향, 다음 조치로
표시한다. 상세 화면에는 안전한 operation ID와 execution name만 제공한다.

## 10. 반응형 UX

- PC와 모바일의 기능과 정보는 동일하고 배치만 다르다.
- desktop은 상태 표와 조작 패널을 나란히 배치한다.
- mobile은 현재 상태, 영향 요약, 최종 확인 순서의 한 열 흐름을 사용한다.
- 조작 대상은 최소 44px이며 긴 브리핑명은 줄바꿈한다.
- 위험 조작은 색상만이 아니라 `실제 발송 가능`, `일정 변경` 문구를 표시한다.
- modal을 중첩하지 않고 별도 confirmation section을 사용한다.

## 11. 테스트

- Unit: operation allowlist, preset, risk, fingerprint, token expiry/single-use
- Contract: 9종 상태 snapshot과 before/after impact summary
- Security: 핵심 3종 외 live 차단, 임의 env/model/budget 차단, CSRF/IAP
- Audit: requested/confirmed/accepted/failed create-only 순서
- Integration: fake Cloud Run/Scheduler boundary와 안전 복구
- Browser: 375px, 768px, 1280px에서 조회·확인·실패·disabled 상태
- Accessibility: keyboard, focus, label, status announcement, contrast
- Deployment: 실제 IAP 로그인 후 dry-run만 먼저 검증

## 12. 구현 단계

1. Design system과 운영 operation domain 계약
2. 9종 runtime/scheduler read-only inventory
3. L1 dry-run 화면과 감사 상태 보강
4. confirmation token과 L2 조작
5. 핵심 3종 L3 live 계약과 idempotency 연동
6. PC/mobile browser QA
7. 최소 권한 IAM 별도 승인과 단계별 배포

## 13. 완료 기준

- 9종 현재 상태와 핵심 3종 자동 운영 범위를 정확히 표시
- 임의 target/env/model/budget 입력 불가
- L2/L3 영향 요약과 2단계 확인 PASS
- 핵심 3종 외 live 요청 100% 차단
- 모든 변경 작업의 create-only 감사 로그 PASS
- 중복 발송과 stale-state 실행 차단 PASS
- 375/768/1280 PC·모바일 기능 동등성 PASS
- IAM/Secret/결제/삭제 기능 부재 확인
