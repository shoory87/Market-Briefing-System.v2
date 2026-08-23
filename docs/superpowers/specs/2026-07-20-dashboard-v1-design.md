# Dashboard V1 Design

## Implementation Status 2026-07-22

Stages 1 and 2 are complete. The implementation has typed Pydantic boundary
models, a Google Cloud Storage read-only adapter, and a repository that groups
durable artifacts by execution namespace. Actual GCS verification parsed all 10
current run namespaces with zero load errors. Unknown fields, raw issue messages,
and secret-like values do not cross into the Dashboard run model.

The FastAPI/Jinja service now renders the nine-briefing operations overview,
intentional empty state, and safe execution details. Browser verification passed
at 375px, 768px, and 1280px with no horizontal overflow or console warnings.
Internal runtime values are translated into beginner-friendly Korean labels.
Stage 3 contracts are also implemented: catalog-driven Korean recovery cards,
fixed sample/provider dry-run plans, execution-only Cloud Run v2 overrides, CSRF
validation, and create-only GCS audit writes. Runtime actions remain disabled by
default and require a dedicated audit bucket, least-privilege IAM, and an explicit
deployment enablement. The recent seven-day history uses bounded concurrent reads,
a 60-second cache, and stale fallback. Before a regular repair starts, the pipeline
deep-copies and preserves the initial analysis, structured briefing, analyst memo,
final briefing, quality reviews, and Telegram preview. Run detail now compares the
initial structured judgment, repaired structured judgment, and
`final_briefing.parts` in three keyboard-operable stages. Runs without repair show an
explicit no-repair state, while legacy repaired runs never fabricate a missing
original. IAP and Cloud Run Service deployment remain pending.

## 1. Goal

MarketSignalNote V2의 9개 브리핑 운영 상태를 초보 관리자도 PC와 모바일에서 동일하게 확인하고 안전하게 조작할 수 있는 관리자 대시보드를 만든다. 첫 화면은 기능 소개가 아니라 오늘의 실제 운영판이다.

## 2. Confirmed Decisions

- Python FastAPI 중심의 Cloud Run Service로 배포한다.
- 서버 렌더링 Jinja 템플릿과 HTMX를 사용해 브라우저 JavaScript를 최소화한다.
- GCS durable output을 V1의 source of truth로 사용한다.
- 본인 Google 계정 한 개만 Cloud Run IAP로 접근한다.
- PC와 모바일에서 동일한 조회·dry-run 기능을 제공한다.
- 문제 원인, 영향, 권장 복구 조치를 보여주는 조치 센터를 포함한다.
- live Telegram 재발송, Scheduler 변경, Secret 관리는 V1에서 제외한다.
- Dashboard는 CLI 엔진과 브리핑 계약을 대체하지 않는다.

## 3. Considered Approaches

### Selected: FastAPI + Jinja + HTMX + GCS

- 기존 Python 도메인 모델과 검수 로직을 재사용할 수 있다.
- hydration과 대형 프런트엔드 번들이 없어 모바일 초기 로딩이 빠르다.
- 단일 관리자 운영에 필요한 상호작용을 충분히 제공한다.

### Deferred: React SPA + API

- 복잡한 실시간 상호작용에는 유리하지만 V1에는 빌드 체계와 상태 관리 비용이 크다.
- 다중 관리자와 고급 분석 화면이 필요할 때 재검토한다.

### Deferred: Firestore-first Dashboard

- 질의와 실시간 갱신에는 유리하지만 현재 GCS가 이미 durable source of truth다.
- 실행량이 늘어 GCS listing/cache가 병목이 될 때 index store로 도입한다.

## 4. Information Architecture

### 오늘의 운영판 `/`

- KST 현재 시각과 마지막 갱신 시각
- 발송 시간순 9개 브리핑 타임라인
- 수집, LLM, 품질, Telegram 네 단계 상태
- quality, professional, analyst 점수
- 최종 발송 또는 보류 상태
- 가장 중요한 조치 센터 항목

### 브리핑 `/briefings/{briefing_type}`

- 최근 실행 이력과 최신 성공 실행
- source status와 source gap
- BLOCK, WARN, professional issue code
- LLM provider/model/call/limit 요약
- Telegram dispatch와 durable output 상태

### 실행 상세 `/runs/{date_kst}/{briefing_type}/{namespace}`

- 생성문, 보정문, final briefing 비교
- analyst memo와 판단 근거 요약
- quality/analyst review 감점 설명
- artifact 목록과 안전한 JSON 보기
- raw secret, authorization header, API key-like 값은 렌더링하지 않음

### 조치 센터 `/actions`

- 실패·주의 항목을 영향도순으로 표시
- 쉬운 원인 설명과 추천 복구 절차
- `빠른 dry-run`과 `provider dry-run`을 명확히 구분
- 두 모드 모두 `TELEGRAM_MODE=dry_run`; provider 모드는 call budget을 표시하고 추가 확인
- 원인·영향·복구 문구와 승인 수준은 `configs/incident_action_catalog.example.json`을 사용
- catalog 밖 실행 명령을 UI가 임의 생성하지 않음

### 감사 로그 `/audit`

- 누가, 언제, 어떤 브리핑에 어떤 dry-run을 요청했는지 표시
- 성공/실패와 생성된 Cloud Run execution 이름 기록
- 변경 불가능한 GCS 개별 JSON 객체로 저장

## 5. Data Architecture

```text
GCS scheduled_outputs
-> manifest reader
-> typed dashboard run model
-> status/action rule engine
-> 60-second in-memory cache
-> Jinja page or HTMX fragment
```

- 오늘 화면은 해당 KST 날짜 prefix만 조회한다.
- 이력은 날짜 범위를 제한하고 pagination한다.
- manifest를 typed boundary model로 파싱한 뒤 내부 로직에 전달한다.
- 누락 artifact는 예외를 숨기지 않고 `부분 수집`, `검수 불가` 등 운영 상태로 변환한다.
- Dashboard가 GCS 산출물을 수정하지 않는다.
- V1 성능이 부족해질 때 `dashboard_indexes/{date}.json`과 Firestore를 후속 도입한다.

## 6. Status And Action Rules

- 정상: 완료, 기준 점수 통과, BLOCK 없음, 예상 Telegram 상태 충족.
- 주의: 실행 완료지만 source gap, WARN, 낮은 전문성 점수, repair 필요.
- 실패: pipeline 예외, BLOCK, artifact 계약 위반, dry-run 중 Telegram API 시도.
- 미실행: 아직 발송 시각 전, 휴장/비대상일, 조건부 do_not_send를 구분한다.
- issue code는 한국어 설명, 영향, 권장 조치로 매핑한다.
- issue code 매핑은 `incident_action_catalog.v1` schema를 통과한 catalog에서만 읽는다.
- 정규 브리핑 복구 순서는 1차 모델, 백업 모델, 검증된 repair다.
- 품질 기준을 통과하지 못한 결과는 자동 live 발송하지 않는다.
- 시간외 브리핑은 조건 또는 복구 실패 시 do_not_send다.

## 7. Safe Operations

### 빠른 dry-run

- `LLM_MODE=sample`
- `LLM_RUN_CALL_BUDGET=2`
- `TELEGRAM_MODE=dry_run`
- 데이터·스키마·품질·렌더링 연결 확인용

### Provider dry-run

- `LLM_MODE=live`
- `LLM_RUN_CALL_BUDGET=6` 고정 상한
- `TELEGRAM_MODE=dry_run`
- quota와 비용 안내 후 두 번째 확인 필요

### Forbidden In V1

- `TELEGRAM_MODE=live`
- `--confirm-live-send`
- Scheduler pause/resume/update
- Secret 조회·수정·출력
- Job 기본 환경변수 수정
- 자동매매 또는 투자 지시 생성

## 8. Security

- Direct Cloud Run IAP를 사용하고 단일 허용 Google 계정만 접근 권한을 갖는다.
- Dashboard Cloud Run Service는 전용 service account를 사용한다.
- durable artifact bucket은 read-only 권한만 부여한다.
- 감사 로그는 별도 `marketsignalnote-v2-dashboard-audit` bucket에 create-only 권한으로 기록하고 overwrite/delete를 허용하지 않는다.
- Cloud Run Jobs는 dry-run 실행에 필요한 custom role을 job scope로만 부여한다.
- dry-run 요청은 서버가 allowlist briefing type과 고정 override를 조립한다. 브라우저가 임의 env/args를 전달할 수 없다.
- 로그와 화면에서 credential, token, Authorization header, raw request/response body를 금지한다.
- CSRF 방어, secure cookie, strict content security policy를 적용한다.

## 9. Responsive UX

- PC와 모바일은 기능과 정보가 동일하고 배치만 다르다.
- Desktop은 sidebar와 밀도 높은 타임라인을 사용한다.
- Mobile은 bottom navigation, 세로 timeline, full-width action drawer를 사용한다.
- 표는 모바일에서 카드 목록이나 definition list로 재배치하며 가로 페이지 스크롤을 만들지 않는다.
- 상태는 색상만으로 표현하지 않고 Lucide icon과 한국어 레이블을 함께 쓴다.
- 터치 대상은 최소 44px이며 모든 기능을 키보드로도 실행할 수 있다.

## 10. Error Handling

- 사용자 메시지는 기술 오류 코드를 그대로 노출하지 않고 `무슨 문제`, `영향`, `권장 조치` 순으로 설명한다.
- 상세 화면에는 원본 issue code와 execution namespace를 함께 제공한다.
- GCS 또는 Cloud Run API 장애는 캐시된 마지막 상태와 stale 시각을 표시한다.
- dry-run 요청이 실패하면 live 전환이나 자동 재시도를 하지 않는다.
- 감사 로그 기록 실패 시 dry-run 자체를 시작하지 않는다.

## 11. Testing

- Unit: manifest parser, status rule, issue explanation, safe override builder.
- Contract: 현재 GCS manifest fixture와 Dashboard typed model 호환.
- Integration: fake GCS/Cloud Run boundary로 listing, history, dry-run, audit flow 검증.
- Security: allowlist, CSRF, forbidden override, redaction, IAP identity guard.
- Browser: Chrome에서 375px, 768px, 1280px 화면과 loading/empty/error 상태 검증.
- Accessibility: keyboard, focus, landmark, label, contrast, reduced motion.
- Performance: production build를 실제 Chrome으로 mobile/desktop 각 3회 이상 측정하고 Lighthouse 4개 항목 100을 완료 기준으로 둔다.

## 12. Completion Criteria

- Cloud Run Service 배포와 본인 Google 계정 IAP 로그인이 동작한다.
- GCS 실제 산출물로 9종 상태와 이력을 표시한다.
- 조치 센터가 문제 원인, 영향, 권장 복구 절차를 한국어로 보여준다.
- 생성문, 보정문, 최종 발송문을 비교할 수 있다.
- PC와 모바일에서 같은 dry-run 작업을 수행할 수 있다.
- 위험 작업 차단, 감사 기록, 자동 새로고침이 검증된다.
- 모바일·데스크톱 브라우저 QA와 성능·접근성 완료 기준을 통과한다.

## 13. Delivery Sequence

1. Dashboard domain model과 GCS read-only reader.
2. Status/action rule engine과 감사 로그 계약.
3. FastAPI app shell, 오늘의 운영판, 실행 상세.
4. 조치 센터와 두 종류의 safe dry-run.
5. 반응형 UX, 접근성, 브라우저 QA.
6. Cloud Run Service와 IAP 배포.
7. 실제 GCS와 Cloud Run Job dry-run 통합 검증.
