# DECISIONS.md

## ADR-001: .md와 JSON을 분리한다

### 결정
사람이 읽는 브리핑 기준은 `.md`, 시스템이 처리하는 출력은 JSON으로 관리한다.

### 이유
- .md는 운영자와 모델 프롬프트 기준에 적합하다.
- JSON은 Quality Gate, Renderer, Firestore 저장에 적합하다.

---

## ADR-002: MVP는 장중 흐름 브리핑부터 시작한다

### 결정
V2 첫 MVP는 장중 흐름 브리핑 JSON → Telegram Preview로 한다.

### 이유
- 수급 우선 원칙을 가장 빠르게 검증할 수 있다.
- 출력 길이가 짧고 테스트가 쉽다.
- 거래대금/외국인/기관/프로그램/ETF가 모두 들어간다.

---

## ADR-003: 주간/월간은 Telegram 요약 + PDF 상세본으로 운영한다

### 결정
주간/월간 리포트는 Telegram 전문 발송을 하지 않는다.

### 이유
- Telegram은 빠른 판단용이다.
- 상세 표와 리포트는 PDF/Web이 적합하다.

---

## ADR-004: JSON은 고정 문장 템플릿이 아니라 분석 계약이다

### 결정
V2의 JSON 출력은 고정 문장을 채우는 템플릿이 아니다.  
JSON은 구조·검수·렌더링을 위한 계약이며, 전문가 해석은 `analyst_take`와 `narrative_blocks`에 담는다.

### 이유
- 브리핑이 반복적이고 지루해지는 것을 방지한다.
- 오전/장마감/주간/월간 리포트의 전문가 톤을 유지한다.
- Quality Gate와 전문성 평가를 동시에 가능하게 한다.

### 영향
- 모든 브리핑 스키마에 `analyst_take`를 추가한다.
- Quality Gate에 template-like output 검사를 추가한다.
- Renderer는 JSON을 그대로 붙이지 않고 자연스러운 브리핑 문장으로 변환한다.

---

## ADR-005: 프로젝트 기준 문서는 docs/ 아래에 둔다

### 결정
루트에는 `README.md`와 `AGENTS.md`만 유지하고, 프로젝트 기준 문서는 `docs/` 아래에 둔다.

### 이유
- README는 프로젝트 진입점이다.
- AGENTS는 AI 코딩 에이전트 작업 규칙이다.
- 나머지 기준 문서는 `docs/` 아래에 모아 코딩 전 확인 경로를 안정화한다.

### 영향
- `docs/PROJECT_GUIDELINES.md`를 통합 기준서로 사용한다.
- `README.md`와 `AGENTS.md`의 우선 읽을 문서 경로는 `docs/` 기준으로 유지한다.
- 현재 폴더가 Git 저장소가 아니어도 GitHub Flow는 절차 문서로만 확정한다.

---

## ADR-006: 정규 브리핑은 결방하지 않고 비정규 브리핑은 조건부 발송한다

### 결정
정규 브리핑은 결방하지 않는다.  
비정규 브리핑인 시간외 브리핑은 발송 트리거와 Quality Gate 기준을 충족할 때만 발송한다.

### 정규 브리핑
- 오전
- 오전장중
- 오후
- 오후장중
- 장마감
- 주말뉴스
- 주간 전략 리포트
- 월간 전략 리포트

### 비정규 브리핑
- 시간외

### 이유
- 구독자에게 예측 가능한 편성 리듬을 제공한다.
- 위험 문구는 그대로 발송하지 않고 수정·재생성·전문 문장 보정으로 처리한다.
- 시간외는 내일 전략을 바꿀 만한 변화가 있을 때만 발송해 알림 피로를 줄인다.

### 영향
- Quality Gate는 정규 브리핑에서 발송 차단 장치가 아니라 보정·리뷰 우선순위로 동작한다.
- Quality Gate는 비정규 브리핑에서 실제 발송 기준으로 동작한다.
- 정규 브리핑 공통 완료 기준은 핵심 판단, 근거, 시나리오, 다음 체크포인트다.
- “확인 필요”, “데이터 없음” 같은 라벨은 내부 상태로만 유지하고 구독자 문장에는 전문적으로 변환한다.

---

## ADR-007: 코딩 전 문서 풀세트와 JSON Schema 계약을 추가한다

### 결정
코딩 전 기획·설계 단계에서 GitHub 협업 템플릿, 설계/운영/보안 문서, JSON Schema 계약을 함께 관리한다.

### 이유
- Issue와 PR 입력 정보를 표준화해야 작은 PR 흐름을 유지할 수 있다.
- 문서 예시만으로는 LLM 출력 계약을 자동 검증하기 어렵다.
- LLM 기반 금융 브리핑은 프롬프트 인젝션, 출력 검증 실패, 투자 추천 오해 가능성을 별도 관리해야 한다.

### 영향
- GitHub 자동 인식 파일은 `.github/` 아래에 둔다.
- 검증 가능한 JSON 계약은 `schemas/` 아래에 둔다.
- 설계/운영/안전 문서는 `docs/` 아래에 둔다.
- `docs/CHANGELOG.md`는 루트 Markdown 최소 원칙을 유지하기 위해 `docs/` 아래에 둔다.

---

## ADR-008: 발송 시간과 운영 14종 검수 케이스를 코딩 전 기준으로 고정한다

### 결정
모든 정규/비정규 브리핑의 발송 시간은 `docs/DELIVERY_SCHEDULE.md`에 고정한다.  
데이터 컷오프는 모든 브리핑에서 발송 10분 전으로 통일한다.

오전장중 MVP 착수 전 검수 케이스는 운영 14종으로 확정하고, `samples/quality_cases/quality_cases.index.json`에 기대 결과를 둔다.

### 이유
- 발송 시간과 데이터 기준이 흔들리면 fixture, Quality Gate, 운영 런북이 함께 흔들린다.
- 정규 브리핑은 결방하지 않고 보정 후 발송한다는 정책을 테스트 케이스로 검증해야 한다.
- 시간외 브리핑은 비정규 조건부 발송이므로 트리거 있음/없음과 점수 경계값을 코딩 전부터 분리해야 한다.

### 영향
- `as_of_kst`는 원칙적으로 데이터 컷오프 시각을 사용한다.
- fixture 내부 데이터의 `published_at`, `collected_at`, `retrieved_at`은 컷오프 이전 데이터만 해당 회차 본문에 확정 반영한다.
- 오전장중 MVP의 고밀도 입력 샘플은 `fixtures/intraday_sample_input.json`이다.
- 전체 브리핑 유형의 최소 입력 골격은 `fixtures/skeletons/*.json`이다.

---

## ADR-009: 전체 운영 브리핑 설계 완료 기준을 데이터·기술·LLM·운영까지 확장한다

### 결정
코딩 전 완료 기준을 “전체 운영 브리핑 설계 완전 확정”으로 둔다.  
이 기준에는 데이터 제공처, 수집 방식, 기술 스택, LLM 라우팅, secret 관리, 저장 전략, 운영 단계가 포함된다.

### 세부 결정
- 데이터 전략은 무료/공식 우선이다.
- 수집 범위는 공식 API, 공식 웹페이지, RSS다.
- 공식 웹페이지/RSS는 운영 최적화 수집을 허용한다.
- 초기 기술 스택은 Python 중심이다.
- 실행 로드맵은 CLI → GitHub → GCP Cloud Run/Scheduler → 관리자 대시보드다.
- 저장 전략은 로컬 파일 우선, 이후 GCS/Firestore 확장이다.
- 첫 구현부터 실제 LLM API 호출을 사용한다.
- GPT 계열은 GitHub 무료 토큰, Gemini 계열은 무료 API 키를 사용한다.
- 모델은 브리핑 유형별 라우팅으로 관리한다.
- secret은 로컬 `.env`, 이후 GitHub Secrets/GCP Secret Manager로 확장한다.

### 영향
- 새 기준 문서는 `DATA_SOURCE_STRATEGY.md`, `TECH_STACK.md`, `LLM_PROVIDER_ROUTING.md`, `RUNTIME_AND_SECRETS.md`, `OPERATING_MODEL.md`, `PHASE0_COMPLETION_CHECKLIST.md`로 분리한다.
- `.env.example`과 `configs/model_routing.example.json`을 저장소에 둔다.
- 실제 `.env`, API 키, 운영 secret은 저장소에 커밋하지 않는다.
- 첫 코드 PR은 Python CLI 골격과 설정/fixture 로딩부터 작은 단위로 시작한다.

---

## ADR-010: Phase 1은 작은 PR 기반 수직 절단 MVP로 시작한다

### 결정
Phase 1은 `morning_intraday_briefing` 하나를 대상으로 Python CLI 수직 절단 MVP를 만든다.  
첫 PR은 Python 프로젝트 골격, 설정 로딩, fixture 로드까지만 포함한다.

### PR 순서
- CLI 골격 + 설정/fixture 로드
- JSON Schema 검증
- Evidence Pack 생성기
- Quality Gate 규칙 엔진
- Telegram Preview Renderer
- LLM 라우팅 어댑터
- Morning Intraday Full CLI
- Eval 리포트

### 이유
- GitHub Flow에서 작은 PR 리뷰가 가능해야 한다.
- Test/Eval Driven Development를 적용하려면 schema, fixture, quality case가 구현보다 먼저 검증 루프에 들어가야 한다.
- 실제 LLM 호출과 렌더링을 첫 PR에 함께 넣으면 실패 원인을 분리하기 어렵다.

### 영향
- Phase 1 Issue는 `.github/ISSUE_TEMPLATE/phase1_slice.yml`을 우선 사용한다.
- PR은 `docs/PHASE1_DEVELOPMENT_START.md`의 slice 범위를 벗어나지 않는다.
- Telegram 실제 발송, Cloud Run 배포, 관리자 대시보드는 Phase 1 범위가 아니다.

---

## ADR-011: PR-001은 표준 라이브러리 중심 CLI 골격으로 시작한다

### 결정
PR-001은 외부 런타임 의존성 없이 Python 표준 라이브러리로 시작한다.

### 세부 결정
- CLI는 `argparse`를 사용한다.
- 테스트는 `unittest`로 작성한다.
- `.env`는 자체 파서로 읽는다.
- `.env.example`은 안전한 기본값으로 읽고, 실제 `.env`와 process env가 이를 덮어쓴다.
- secret 값은 메타데이터에 쓰지 않고 `present` 또는 `missing` 상태만 기록한다.
- `outputs/.gitkeep`은 만들지 않는다.

### 이유
- 첫 PR은 패키지 골격, 설정 로딩, fixture 로딩만 검증한다.
- 외부 의존성 도입과 lock 파일 결정은 PR-002 이후 schema validation 단계에서 처리해도 충분하다.
- 실제 LLM 호출 전에는 secret 값이 없어도 dry-run 상태로 검증 가능해야 한다.

---

## ADR-012: Phase 1 sample-mode pipeline을 먼저 완성한다

### 결정
PR-002부터 PR-008까지는 `sample` mode 기준으로 전체 수직 절단 pipeline을 완성한다.  
실제 LLM API 호출 경로는 PR-006에서 어댑터로 구현하되, 기본 검증은 키가 없어도 재현 가능한 sample-mode로 수행한다.

### 이유
- schema, evidence_pack, Quality Gate, renderer, eval이 먼저 안정되어야 live LLM 결과의 문제를 분리할 수 있다.
- 로컬과 CI 환경에서 secret 없이도 계약 검증이 가능해야 한다.
- 실제 LLM 호출은 `llm-check --execute` 또는 `run --llm-mode live`로 별도 검증할 수 있다.

### 영향
- `python -m market_briefing run --llm-mode sample`이 Phase 1 기본 검증 명령이다.
- live mode 검증은 API 키가 준비된 환경에서 별도 실행한다.
- 운영 14종 Eval은 `python -m market_briefing eval-report`로 확인한다.

---

## ADR-013: Live LLM 테스트는 로컬 .env와 전용 스크립트로 분리한다

### 결정
실제 LLM 호출 검증은 sample-mode 완료 이후 로컬 `.env`와 전용 스크립트로 별도 수행한다.

```text
GitHub Models: scripts/setup_llm_env.ps1 -GitHubOnly
GitHub smoke test: scripts/test_github_models.ps1
전체 live smoke test: python -m market_briefing run --llm-mode live
```

### 이유
- secret 값을 저장소, 문서, 로그에 노출하지 않아야 한다.
- GitHub Models 토큰과 Gemini API 키 준비 시점이 다를 수 있다.
- sample-mode 계약 검증과 live provider 연결 검증을 분리해야 실패 원인을 빠르게 좁힐 수 있다.

### 영향
- `docs/LIVE_LLM_TEST.md`를 live 호출 검증 기준 문서로 둔다.
- `.env.example`에는 실제 키를 두지 않고 필요한 secret 이름과 모델 기본값만 둔다.
- GitHub/GCP secret 연결은 이후 운영 배포 단계에서 별도로 확장한다.

---

## ADR-014: 브리핑별 LLM 모델 라우팅을 확정 표 기준으로 정렬한다

### 결정
브리핑별 1차/2차 모델은 다음 기준으로 고정한다.

```text
오전 투자: GPT-4.1 -> Gemini 3.5 Flash
장중 흐름: Gemini 3.5 Flash -> GPT-4.1 mini
오후 시장: Gemini 3.5 Flash -> GPT-4.1 mini
장마감: GPT-4.1 -> Gemini 3.5 Flash
긴급 뉴스: GPT-4.1 mini -> Gemini 3.5 Flash
주말 뉴스: Gemini 3.5 Flash -> GPT-4.1 mini
주간 리포트: GPT-4.1 -> Gemini 3.5 Flash
월간 리포트: GPT-4.1 -> Gemini 3.5 Flash
```

### 세부 매핑
- `morning_intraday_briefing`과 `afternoon_intraday_briefing`은 모두 장중 흐름 계열로 본다.
- `after_hours_briefing`은 비정규 시간외 라우팅으로 유지하되 긴급 뉴스와 같은 모델 조합을 사용한다.
- `urgent_news_briefing`은 향후 긴급 뉴스 전용 브리핑을 위한 라우팅 alias로 둔다.

### 영향
- `MODEL_GEMINI_FLASH`의 기본값은 `gemini-3.5-flash`로 둔다.
- `configs/model_routing.example.json`이 위 표의 단일 기준이다.
- 테스트는 전체 브리핑 라우팅이 확정 표와 일치하는지 검증한다.

---

## ADR-015: Live LLM 출력은 구조를 강제하되 전문가 문장 생성은 보존한다

### 결정
LLM live 생성은 JSON schema와 repair/fallback flow로 안정화하되, 최종 브리핑 문장은 고정 템플릿이 아니라 `analyst_take`, `narrative_blocks`, Evidence Pack의 확인 근거를 조합해 만든다.

```text
1. Primary LLM 호출
2. JSON parse/repair
3. 실패 시 동일 route 재시도
4. 실패 시 fallback route 호출
5. Structured Briefing 생성
6. narrative/PDF/Web/Telegram까지 Quality Gate 검사
```

### 이유
- JSON은 검증 가능한 계약이어야 하지만, 문장이 슬롯 채우기처럼 굳으면 애널리스트 톤이 무너진다.
- 운영에서는 모델 응답 오류, markdown fence, 잘린 JSON, provider 일시 장애가 발생할 수 있다.
- Quality Gate가 Telegram만 검사하면 PDF/Web 또는 narrative 본문에서 금지 표현이 새어 나갈 수 있다.

### 영향
- Gemini는 structured output과 minimal thinking으로 JSON 잘림을 줄인다.
- GitHub Models GPT는 `response_format=json_schema`를 사용한다.
- `structured_briefing` 생성은 샘플 고정 문장보다 분석 결과와 근거를 우선한다.
- Quality Gate는 `analyst_take`, `narrative_blocks`, `summary_bullets`, PDF sections, Web text까지 검사한다.

---

## ADR-016: Phase 2 정규 브리핑 확장은 오후 브리핑부터 시작한다

### 결정
Phase 2 정규 브리핑 확장의 첫 대상은 `afternoon_briefing`으로 둔다.

오후 브리핑은 오전장중 MVP에서 만든 공통 흐름을 다음 산출물까지 그대로 사용한다.

```text
fixture
evidence_pack
analysis_output
structured_briefing
quality_review
analyst_review
telegram_preview
```

필수 판단 필드는 다음을 포함한다.

```text
analyst_take.morning_flow_persistence
analyst_take.turnover_expansion_view
analyst_take.afternoon_strategy_points
```

### 이유
- 오후 브리핑은 오전 시나리오 검증이라는 명확한 판단 축이 있어 Phase 2 확장 검증에 적합하다.
- 오전장중 MVP의 수급·거래대금·프로그램 매매 해석을 그대로 확장할 수 있다.
- 장마감 전 체크포인트를 요구하므로 전문 품질 엔진의 약점 탐지 범위를 넓힐 수 있다.

### 영향
- `fixtures/afternoon_sample_input.json`을 Phase 2 첫 고밀도 fixture로 둔다.
- `run_briefing_pipeline`을 신규 정규 브리핑의 공통 진입점으로 사용한다.
- Eval은 운영 14종, 전문 품질 10종, 오후 브리핑 6종을 합쳐 30종으로 관리한다.
- 다음 확장 대상은 `afternoon_intraday_briefing`이다.

---

## ADR-017: Phase 11은 split-batch live 근거로 안정화 완료 처리한다

### 결정
Phase 11의 완료 판정은 selected 5종을 한 번의 monolithic live run으로 모두 통과시키는 방식이 아니라, 개별 및 소배치 live smoke 근거로 확정한다.

대상 5종은 다음과 같다.

```text
morning_briefing
afternoon_briefing
closing_briefing
weekly_strategy_report
monthly_strategy_report
```

완료 판정 기준은 다음이다.

```text
1. 각 브리핑의 live LLM 작성 경로가 실제 호출로 검증된다.
2. 통과 산출물의 quality_score >= 85, professional_quality_score >= 88을 만족한다.
3. block_issues와 professional_quality.issue_codes가 없어야 한다.
4. Telegram parts 제한을 넘지 않는다.
5. 매수/매도 추천, 목표가/손절가, 출처 없는 숫자, 내부 라벨 노출이 없어야 한다.
6. provider quota/rate/cooldown 실패는 Phase 11 품질 실패가 아니라 외부 provider 상태로 분류한다.
7. licensed_news_feeds:licensed_required는 Phase 12에서 기본 운영 비차단 정책 상태로 확정한다. 계약 전에는 수집하지 않고, Phase 10/11 report의 source gap 또는 NEEDS_REVIEW 사유로 보지 않는다.
```

### 근거
무료 GitHub Models와 Gemini free tier는 selected 5종을 한 프로세스에서 연속 호출할 때 429, quota_exhausted, provider_cooldown이 연쇄로 발생한다.

반면 split-batch와 one-type smoke에서는 다음 품질 근거가 확보되었다.

```text
morning_briefing: 98/98 기록 확보
afternoon_briefing: 94/98 PASS
closing_briefing: 97/97
weekly_strategy_report: 97/97
monthly_strategy_report: 97/97
```

따라서 monolithic 5종 run 실패는 파이프라인 품질 실패가 아니라 무료 provider capacity의 운영 제약으로 본다.

### 영향
- Phase 11은 split-batch live evidence 기준으로 안정화 완료 처리한다.
- 이후 반복적인 5종 monolithic rerun은 기본 작업으로 두지 않는다.
- 안정적 monolithic run이 필요하면 paid/stable provider quota 또는 스케줄 분산 정책을 별도 Phase에서 다룬다.
- 다음 product 단계는 Phase 13 Telegram 발송 모듈 또는 별도 licensed feed onboarding으로 진행할 수 있다.

---

## ADR-018: licensed_news_feeds:licensed_required는 비차단 정책 상태로 둔다

### 결정
`licensed_news_feeds:licensed_required`는 Reuters/Bloomberg/FT/WSJ 같은 계약형 프리미엄 뉴스 피드가 아직 온보딩되지 않았다는 운영 상태다. 기본 무료 운영에서는 이를 source gap, `phase12_required=true`, `NEEDS_REVIEW` 사유로 보지 않는다.

### 기준
```text
1. 계약 전에는 licensed_news_feeds collector가 기사 본문이나 유료 데이터를 수집하지 않는다.
2. 누락된 기사, 숫자, 사실, 시장 결론을 추정하지 않는다.
3. Phase 10/11 report는 이 상태를 source_status_counts에는 남기되 source_gap_codes에는 넣지 않는다.
4. planned, missing_secret, source_error 등 다른 미수집 상태는 계속 source gap으로 본다.
5. 계약 체결 후에는 별도 licensed feed onboarding에서 보관 범위, 재배포 제한, collector 계약을 다시 확정한다.
```

### 영향
- Phase 12 source-policy 후속 정리는 완료로 본다.
- 기본 다음 단계는 Phase 13 Telegram 실제 발송 모듈이다.
- premium feed 계약이 생기면 별도 Phase로 온보딩한다.

---

## ADR-019: Telegram 실제 발송은 final_briefing.parts와 send manifest를 기준으로 한다

### 결정
Phase 13 Telegram 발송 모듈은 `analysis_output.json`이나 `structured_briefing.json`을 직접 발송하지 않는다. 실제 구독자 발송 후보 문장은 `final_briefing.parts`만 사용한다.

발송 모드는 다음 3개로 고정한다.

```text
preview: Telegram API 호출 없음, 사람이 읽는 미리보기 생성
dry_run: Telegram API 호출 없음, payload와 manifest 검증
live: Telegram API 호출 있음, 명시 확인과 secret 필요
```

### 기준
```text
1. 기본 모드는 dry_run이다.
2. live 발송은 --confirm-live-send 같은 명시 확인 없이는 실행하지 않는다.
3. 모든 모드는 telegram_send_manifest.json을 남긴다.
4. manifest schema는 schemas/telegram-send-manifest.schema.json을 따른다.
5. 정규 브리핑의 repair_then_send는 원문 발송이 아니라 repair_required로 남긴다.
6. 시간외 브리핑은 트리거/품질/BLOCK 기준을 충족하지 못하면 do_not_send로 남기고 API를 호출하지 않는다.
7. max_parts 초과, 금지 표현, 빈 parts, secret 누락, 중복 idempotency key는 live 발송을 차단한다.
```

### 영향
- Phase 13A는 계약 확정으로 완료한다.
- Phase 13B는 이 계약을 기준으로 `send-telegram` CLI와 sender를 구현한다.
- 테스트는 mock/dry_run을 기본으로 하며 live Telegram API 호출은 명시적으로 분리한다.
