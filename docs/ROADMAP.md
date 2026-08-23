# ROADMAP.md

## Current Completion Track - 2026-08-23

```text
Phase 15BB: 2026-07-24 closing cloud-native one-shot 및 strict closeout PASS
Phase 15BC: live provider + Telegram dry_run campaign 3/3 batch, 9/9 briefing PASS
Phase 19: 2026-08-10 core-3 strict 3/3, Phase 15I 5/5, Telegram API 호출 0
Phase 16: Dashboard Cloud Run/IAP 배포와 PC·모바일 QA PASS
Phase 17~18: 보안·관측·관리자 알림·Dashboard operations closeout PASS
Phase 20~22: Publication/Instagram/YouTube 검토 패키지 PASS
Phase 23: Subscriber Web run.app pilot PASS, custom-domain edge 미적용
Channel release: Dashboard revision 00012-xcp 배포와 production acceptance PASS
Final audit: final_completion_report.v3로 현재 16개 gate를 재생성
```

현재 운영 사실과 다음 승인 경계는 `CURRENT_OPERATIONAL_STATUS.md`를 우선한다.
이하 과거 Phase note는 추적 기록이며 현재 상태를 덮어쓰지 않는다.

## Current Phase Note

```text
Phase 14B: container/deployment command hardening implemented.
Result: Dockerfile, .dockerignore, scheduled-briefing-job, hardened Cloud Run/Scheduler command dry-run artifacts.
Current status: commands are generated only; no GCP command, LLM call, or Telegram API call is executed.
Next: Phase 14C limited Cloud Run Job setup/build/deploy smoke after operator review.
```

```text
Phase 14: Scheduler / Cloud Run deployment dry-run implemented.
Result: 9 Cloud Run job specs, 9 Cloud Scheduler specs, no GCP/Telegram/LLM execution.
Current status: NEEDS_REVIEW because GCP_PROJECT_ID, CLOUD_RUN_IMAGE, CLOUD_RUN_SERVICE_ACCOUNT, and CLOUD_SCHEDULER_SERVICE_ACCOUNT are not configured in .env.example.
Next: completed by Phase 14B; proceed to Phase 14C only after command review.
```

```text
Phase 13D: limited Telegram live smoke completed.
Result: morning_intraday_briefing sent, api_call_performed=True, attempt_count=1.
Manifest: schema-valid and secret_value_exposed=False.
Duplicate check: repeated live send blocked_by_policy, api_call_performed=False, error_summary=duplicate_send.
Next: Phase 14 scheduler/deployment planning.
```

```text
Phase 13C: Telegram operating dry-run completed.
Evidence: outputs/phase13_telegram_dry_run/2026-06-07/phase13_telegram_dry_run_report.json
Result: 9/9 dry-run manifests generated, PASS 9, API calls 0.
Dispatch mix: repair_required 7, ready_to_send 1, do_not_send 1.
Next: completed by Phase 13D; proceed to Phase 14 scheduler/deployment planning.
```

```text
Phase 11: split-batch live evidence 기준으로 안정화 완료 처리.
Phase 12: source-policy/licensed_news_feeds 비차단 정책 확정.
Phase 13A: Telegram 발송 계약 확정.
Phase 13B: Telegram sender 구현.
Next: Phase 13C 운영 dry-run 또는 별도 licensed feed onboarding.
```

## Phase 12: Source Gap 보완

현재 상태:

```text
Phase 12: official_news_rss / bok_ecos / data_go_kr_market_data / company_ir / sec_filings 세부 매핑 보완 진행
```

완료 기준:

```text
[x] official_news_rss 공식 RSS feed_urls 구성
[x] bok_ecos ECOS series 구성 및 최신 row 선택
[x] data_go_kr_market_data FSC stock price / KRX listed item endpoint 구성
[x] company_ir 공식 IR page registry 구성
[x] sec_filings SEC submissions metadata collector 추가
[x] source_dataset_mapping에 ECOS macro aliases 추가
[x] SEC/IR/ECOS mock tests 추가
```

이 문서는 투자 브리핑 시스템 V2의 개발 순서를 정의한다.  
로드맵은 전체 자동화를 한 번에 만들지 않고, 검증 가능한 수직 절단 흐름에서 시작한다.

---

## 1. 현재 단계

```text
Phase 0: 코딩 전 기획·설계 확정 완료
Phase 1: Python CLI 기반 장중 MVP 구현 완료
Phase 2A: 전문 애널리스트 품질 엔진 고도화 완료
Phase 2: 정규/비정규 브리핑 확장 완료
First slice: afternoon_briefing 완료
Second slice: afternoon_intraday_briefing 완료
Phase 2B: 데이터 수급 설정 골격 완료
Third slice: morning_briefing 완료
Fourth slice: closing_briefing 완료
Fifth slice: weekend_news_briefing 완료
Sixth slice: weekly_strategy_report 완료
Seventh slice: monthly_strategy_report 완료
Eighth slice: after_hours_briefing 완료
Phase 3: 데이터 수집 골격 완료
Phase 4: 운영 자동화 골격 완료
Phase 5: 마스터 컨텍스트와 최종 브리핑 작성 파이프라인 완료
Phase 6: 전체 공식 데이터 collector 확장 완료
Phase 7: 수집 후보 산출물의 정식 briefing input 승격 완료
Phase 8: source별 세부 데이터셋 매핑 고도화 완료
Phase 9A: 고신뢰 국내외 뉴스 소스 포함 live 데이터 dry-run 보강 완료
Phase 9B: 9개 브리핑 전체 live collector dry-run 완료
Phase 10: live 수집 데이터 기반 sample LLM dry-run 완료
Phase 11: 선별 5개 브리핑 live LLM 작성 경로 및 split-batch 안정화 완료
Phase 11C: afternoon_briefing 품질 보강 완료
Phase 11C-5: morning_briefing 생성 품질 보강 완료
Phase 11D: closing_briefing / weekly_strategy_report / monthly_strategy_report 품질 구조 보강 완료(Sample+Mock 기준)
Phase 11E: analyst_review provider fallback 보강 완료
Phase 11F-11L: limit guard, prompt compaction, closing/weekly/monthly live 품질 보강 및 split-batch 검증 완료
Phase 12: source gap 보완 완료, licensed_news_feeds:licensed_required 비차단 정책 확정
Phase 13A: Telegram 발송 계약 확정
Phase 13B: Telegram sender 구현 완료
Next: Phase 13C 운영 dry-run 또는 별도 licensed feed onboarding
```

Phase 2A 기준은 `docs/PHASE2A_PROFESSIONAL_QUALITY_ENGINE.md`를 따른다.  
Phase 2 기준은 `docs/PHASE2_REGULAR_BRIEFING_EXPANSION.md`를 따른다.
Phase 6 기준은 `docs/PHASE6_DATA_COLLECTOR_EXPANSION.md`를 따른다.
Phase 7 기준은 `docs/PHASE7_COLLECTION_TO_BRIEFING_INPUT.md`를 따른다.
Phase 8 기준은 `docs/PHASE8_SOURCE_DATASET_MAPPING.md`를 따른다.
Phase 9A 기준은 `docs/PHASE9A_HIGH_TRUST_NEWS_DRY_RUN.md`를 따른다.
Phase 10 기준은 `docs/PHASE10_SAMPLE_LLM_DRY_RUN.md`를 따른다.
Phase 11 기준은 `docs/PHASE11_LIVE_LLM_DRY_RUN.md`를 따른다.
Phase 13 기준은 `docs/TELEGRAM_DELIVERY_CONTRACT.md`를 따른다.
Phase 13 진행 계획은 `docs/PHASE13_TELEGRAM_DELIVERY.md`를 따른다.

완료 기준:

```text
[x] 프로젝트 기준 문서 정리
[x] GitHub 협업 템플릿 준비
[x] JSON Schema 계약 준비
[x] Quality Gate 기준 준비
[x] LLM 안전/컴플라이언스 기준 준비
[x] 전체 운영 브리핑 설계 확정
[x] 데이터 제공처/수집 방식 확정
[x] 기술 스택 확정
[x] LLM 제공자/라우팅 확정
[x] runtime/secret 관리 기준 확정
[x] MVP 착수 범위 확정
```

---

## 2. Phase 1: 장중 MVP

목표:

```text
장중 흐름 브리핑 JSON → Telegram Preview
```

작업 순서:

```text
1. Python 프로젝트 골격 생성
2. .env와 configs/model_routing.example.json 기반 설정 로드
3. fixture 입력 JSON 로드
4. JSON Schema 검증
5. evidence_pack 생성
6. 실제 LLM API 호출
7. analysis_output 생성
8. structured_briefing 생성
9. quality_review 생성
10. telegram_preview 렌더링
```

권장 PR 순서:

```text
1. CLI 골격 + 설정/fixture 로드
2. JSON Schema 검증
3. Evidence Pack 생성기
4. Quality Gate 규칙 엔진
5. Telegram Preview Renderer
6. LLM 라우팅 어댑터
7. Morning Intraday Full CLI
8. Eval 리포트
```

완료 기준:

```text
[x] JSON Schema 통과
[x] Quality Score >= 85
[x] Telegram parts <= 2
[x] 매수/매도 추천 표현 없음
[x] 입력에 없는 숫자 생성 없음
[x] “확인 필요”, “데이터 없음” 라벨 직접 노출 없음
[x] 실제 LLM API live mode 호출 검증
[x] 브리핑별 모델 라우팅 검증
```

---

## 3. Phase 2A: 전문 애널리스트 품질 엔진

목표:

```text
오전장중 MVP를 전문 애널리스트 수준의 품질 실험실로 고정한다.
```

작업 결과:

```text
- professional_quality.score 100점 기준 추가
- analyst-review JSON 계약 추가
- judgment_refs로 판단-근거 연결 추가
- 운영 14종 + 전문 품질 10종 = 총 24종 검수 케이스
- analyst_review.json 산출물 추가
```

완료 기준:

```text
[x] 정상 샘플 professional_quality.score >= 88
[x] 전문 품질 issue_codes 없음
[x] 24종 eval-report 통과
[x] 전문 품질 기준 미달 시 repair_then_send 또는 리뷰 대상으로 분류
```

---

## 4. Phase 2: 정규 브리핑 확장

확장 순서:

```text
1. 오전장중 브리핑 안정화
2. 오후 브리핑 완료
3. 오후장중 브리핑 완료
4. 오전 브리핑 완료
5. 장마감 브리핑
6. 주말뉴스 브리핑
```

원칙:

```text
- 정규 브리핑은 결방하지 않는다.
- BLOCK 항목은 보정 후 발송한다.
- 공통 완료 기준은 핵심 판단, 근거, 시나리오, 다음 체크포인트다.
```

현재 완료:

```text
[x] afternoon_briefing fixture
[x] 공통 run_briefing_pipeline
[x] 오후 Evidence Pack/Analysis/Structured Briefing
[x] 오후 Quality Gate + professional_quality 검수
[x] Telegram max_parts <= 3
[x] afternoon_intraday_briefing fixture
[x] 오후장중 Evidence Pack/Analysis/Structured Briefing
[x] 오후장중 Quality Gate + professional_quality 검수
[x] 오후장중 Telegram max_parts <= 2
[x] Eval 35/35
```

Phase 2B 현재 완료:

```text
[x] configs/source_registry.example.json
[x] 브리핑별 공식 소스 요구사항
[x] source_tier/access_method/output_keys 기준
[x] source-plan CLI
[x] source_health 템플릿
```

Phase 2-3 현재 완료:

```text
[x] morning_briefing fixture
[x] 장전 변수와 한국장 출발 방향 연결
[x] 첫 30분 수급·거래대금 체크포인트
[x] Telegram max_parts <= 4
[x] Eval 38/38
```

Phase 2-4 현재 완료:

```text
[x] closing_briefing fixture
[x] 최종 수급·거래대금·프로그램 매매 해석
[x] 다음 거래일 핵심 변수와 기본 시나리오 연결
[x] Telegram max_parts <= 4
[x] Eval 41/41
```

Phase 2-5 현재 완료:

```text
[x] weekend_news_briefing fixture
[x] 주말 뉴스와 글로벌 변수를 월요일 장전 수급 반응으로 연결
[x] 월요일 장전/첫 30분 체크포인트
[x] Telegram max_parts <= 2
[x] Eval 45/45
```

Phase 2-6 현재 완료:

```text
[x] weekly_strategy_report fixture
[x] 주간 시장 구조와 섹터 로테이션 정리
[x] 다음 주 우선순위와 체크포인트
[x] Telegram max_parts <= 2
[x] Eval 50/50
```

Phase 2-7 현재 완료:

```text
[x] monthly_strategy_report fixture
[x] 월간 시장 구조, 산업 사이클, 자금 흐름 정리
[x] 다음 달 우선순위와 체크포인트
[x] Telegram max_parts <= 2
[x] Phase 2-7 checkpoint Eval 56 cases
```

Phase 2-8 현재 완료:

```text
[x] after_hours_briefing fixture
[x] 조건부 발송 트리거를 Quality Gate delivery_decision에 연결
[x] 시간외 트리거, NXT 거래, 오버나이트 리스크, 내일 체크포인트 정리
[x] Telegram max_parts <= 2
[x] Eval 63/63
```

---

## 5. Phase 3: 실제 데이터 수집 골격

목표:

```text
source_registry 기준으로 브리핑별 공식 소스 수집 manifest와 로컬 raw snapshot 골격을 생성한다.
```

완료 기준:

```text
[x] collect-sources CLI
[x] collection_manifest.json 생성
[x] raw_data/{source_id}.json 로컬 snapshot 골격 생성
[x] source_health와 output_keys 고정
[x] 외부 네트워크 호출 없이 planned 상태로 보존
```

---

## 6. Phase 4: 운영 자동화 골격

목표:

```text
브리핑별 실행 명령과 스케줄을 로컬 dry-run 기준으로 고정하고, Cloud Run Job/Scheduler 확장 전 운영 자동화 골격을 만든다.
```

작업 순서:

```text
[x] 브리핑별 schedule -> command mapping
[x] local automation plan config
[x] dry-run automation-plan CLI
[x] run status summary
[x] Cloud Run/Scheduler handoff notes
[x] market_calendar 기반 planned/skipped_not_due 판단
[x] automation-plan --llm-mode live 실행 계획
```

---

## 7. Phase 5: 마스터 컨텍스트와 최종 브리핑 작성

목표:

```text
JSON 결과를 최종 브리핑으로 취급하지 않고, 사건 클러스터링과 애널리스트 메모를 거쳐 최종 발송문을 별도 산출물로 만든다.
```

완료 기준:

```text
[x] configs/master_context.example.json
[x] master_context.json 산출물
[x] event_clusters.json 산출물
[x] analyst_memo.json 산출물
[x] final_briefing.json 산출물
[x] telegram_preview.txt를 final_briefing.parts에서 렌더링
[x] Phase 5 eval-report 70/70
```

---

## 8. 아직 하지 않을 것

```text
- 자동 매매
- 목표가/손절가 제공
- Cloud Run 배포
- 대규모 데이터 수집기 구현
- 모든 브리핑 동시 구현
```

---

## 9. Phase 6: 공식 데이터 collector 확장

목표:

```text
source_registry 기준으로 DART, Naver 뉴스, KRX, FRED, BLS, Alpha Vantage, ECOS, KIS, data.go.kr, NXT 시간외 지연데이터, RSS 뉴스 collector를 live mode에 연결한다.
```

완료 기준:

```text
[x] collect-sources --collector-mode planned|live
[x] DART 공시 collector
[x] Naver 뉴스 검색 collector
[x] RSS parser
[x] KRX/NXT 공식 페이지 snapshot collector
[x] KIS 조회 전용 quote collector
[x] FRED/BLS/Alpha Vantage/ECOS macro collector
[x] data.go.kr generic OpenAPI collector
[x] missing_secret/source_error/planned 상태 계약
[x] provider별 mock 정규화 테스트
```

다음 단계:

```text
raw_data snapshots
→ fixture/raw_data 후보 병합 완료
→ 정식 briefing input 승격 완료
→ event_clusters
→ analyst_memo
→ final_briefing
```

---

## 10. Phase 7: Collection to Briefing Input

목표:

```text
collection run directory를 기존 run pipeline이 바로 읽을 수 있는 briefing_input.json으로 승격한다.
```

완료 기준:

```text
[x] collect-sources가 briefing_input.json 생성
[x] promote-collection CLI 추가
[x] briefing_input.json이 fixture 입력 계약 필수 필드 포함
[x] automation-plan run command가 샘플 fixture 대신 briefing_input.json 사용
[x] run CLI가 briefing_input.json을 입력으로 실행
```

---

## 11. Phase 8: Source Dataset Mapping

목표:

```text
provider별 raw records를 브리핑이 바로 해석할 수 있는 raw_data 세부 필드로 승격한다.
```

완료 기준:

```text
[x] configs/source_dataset_mapping.example.json 추가
[x] source_dataset_mapping loader/validator 추가
[x] collect-sources/promote-collection에 dataset mapping 연결
[x] KIS market_quote -> market_snapshot.stock_quotes
[x] FRED/BLS/Alpha/ECOS macro record -> macro_snapshot.metrics
[x] KRX investor/program/ETF synthetic record -> liquidity_snapshot 세부 필드
[x] official_webpage_snapshot만으로 숫자 생성 금지
[x] collector-secrets CLI로 API key/token 준비 상태 확인
[x] validate-samples에 source_dataset_mapping 설정 검증 포함
```

다음 단계:

```text
Phase 9: source별 실제 series/endpoints 확정과 전체 브리핑 live dry-run
```
---

## 12. Phase 9A: High-Trust News Live Dry-run

목표:

```text
무료로 가능한 최대 범위의 국내외 고신뢰 뉴스 소스를 live collector dry-run에 포함한다.
```

완료 기준:

```text
[x] domestic_major_news_rss source 등록
[x] global_high_trust_news_rss source 등록
[x] google_news_rss source 등록
[x] licensed_news_feeds placeholder 등록
[x] RSS collector가 feed별 publisher/country/category/source_tier/verification_policy를 보존
[x] Google News RSS collector가 API key 없이 사건 발견 record 생성
[x] Reuters/Bloomberg/FT/WSJ 계약형 피드는 계약 전 licensed_required 처리
[x] Naver/Google/RSS 뉴스는 단독 확정 근거가 아니라 needs_confirmation과 event clustering에 사용
[x] canonical_event_key 기준 중복 사건 클러스터링 보강
```

다음 단계:

```text
Phase 9B 전체 브리핑 live collector dry-run 완료
Phase 10 전체 브리핑 sample LLM dry-run 완료
Phase 11 선별 브리핑 live LLM dry-run
Telegram 실제 발송 모듈
Cloud Run Job + Scheduler 배포
```

---

## 13. Phase 10: Sample LLM Dry-run

목표:

```text
Phase 9B live 수집 briefing_input.json 9개를 sample mode 생성 파이프라인에 연결해 필수 산출물과 Telegram Preview 생성 여부를 검증한다.
```

완료 기준:

```text
[x] phase10-sample-dry-run CLI 추가
[x] 9개 briefing_input.json 발견 및 개별 실행
[x] briefing별 필수 산출물 10종 생성 여부 집계
[x] phase10_sample_dry_run_report.json 생성
[x] phase10_sample_dry_run_report.md 생성
[x] 실제 LLM API 호출 없음
[x] Telegram 실제 발송 없음
[x] pipeline 실패가 있어도 전체 리포트 생성 지속
```

현재 결과:

```text
overall_status: NEEDS_REVIEW
PASS: 1
NEEDS_REVIEW: 8
FAIL: 0
success_count: 9/9
phase11_required_count: 8
```

다음 단계:

```text
Phase 11은 split-batch live evidence 기준으로 안정화 완료 처리한다.
Phase 12, Phase 13A, Phase 13B는 완료되었고, 다음은 Phase 13C 운영 dry-run이다.
```

## 14. Phase 11: Live LLM Dry-run

목표:

```text
선별 5개 브리핑에서 analysis_output, analyst_memo, final_briefing, analyst_review가 모두 live LLM 경로를 타는지 검증한다.
```

대상:

```text
morning_briefing
afternoon_briefing
closing_briefing
weekly_strategy_report
monthly_strategy_report
```

현재 구현:

```text
[x] phase11-live-llm-dry-run CLI 추가
[x] analyst_memo live 생성 경로 추가
[x] final_briefing live 작성 경로 추가
[x] llm_trace.json 생성
[x] phase11_live_llm_dry_run_report.json 생성
[x] source gap을 phase12_required로 분류
```

현재 실행 결과:

```text
overall_status: FAIL
PASS: 0
NEEDS_REVIEW: 2
FAIL: 3
success_count: 2/5
phase12_required_count: 4
```

다음 단계:

```text
Phase 11C-3: afternoon_briefing fail-fast 보강 완료, template_like_output=true 응답은 통과하지 않음
Phase 11C-4: GPT fallback compact prompt 분리 완료, afternoon_briefing quality_score 94 / professional_quality_score 98
Phase 11C-5: morning_briefing GPT primary compact prompt와 오전 계약 보강 완료, 생성 경로 quality_score 98 / professional_quality_score 98
Phase 12: source gap 보완
```

---

## 15. Phase 15AT: Closing Consistency and Regular Repair

목표:

```text
장마감 수급 방향 모순을 제거하고 정규 live 브리핑에 사실 고정 자동 복구 1회를 추가한다.
```

현재 결과:

```text
[x] 장마감 market_character 방향 판정 수정
[x] KRX/공식 기록 메타 문구 정규화
[x] 정규 live analyst review 미달 시 review route 1회 repair
[x] repair 후 memo/final/quality/review 재생성
[x] analyst_review.initial.json 및 regular_repair_manifest.json 추가
[x] 전체 unittest 339/339
[x] eval-report 70/70
[x] 동일 2026-07-10 closing input local live smoke 97/95, issue_codes 없음
[x] Phase 15AT r8 Cloud Run dry_run 배포, 9/9 Job
[x] closing 단일 Cloud Run provider smoke와 source-lock/repair/fallback 경로 검증
[x] Telegram API 비호출 및 blocked sender 검증
[ ] provider reset 후 closing 최종 reviewer PASS 재확인
[ ] closing 제한 live canary 결정
```

운영 경계:

```text
broad scheduled Telegram live: closed
Cloud Run default: dry_run / LLM_RUN_CALL_BUDGET=2
Phase 15AT r8 digest: sha256:8dd21102d27a0a637601f4369bff324d167f0590775aa83df7c7565dd6e1075c
latest closing smoke: external provider 503/429, Telegram not called
```

다음 단계:

```text
Phase 15AU: KRX 실제 방향 데이터 승격, ETF/세부 투자자 source-lock 범위 확장, provider 안정 시간대 closing 단일 dry-run 재검증.
```

## 16. Phase 15AU: Closing Source Completeness

목표:

```text
공개 KRX API 범위를 넘지 않으면서 KIS 공식 read-only API로 장마감 투자자·프로그램 방향 근거를 보강한다.
```

완료:

```text
[x] kis_market_liquidity closing-only source 추가
[x] KIS 투자자 일별 및 프로그램 read-only collector 구현
[x] KOSPI/KOSDAQ 12개 수급 record 매핑
[x] 개인/금융투자/기금/ETF source-lock 확장
[x] source-only live smoke 12/12 records, 12 data refs, tier A
[x] Phase 15AU Fix Pack: confirmed evidence, same-day program guard, source-lock, complete-record contract
[x] unittest 361/361, eval 70/70, secrets 21/21
[x] Phase 15AU Fix Pack Cloud Run dry_run 배포 9/9
[x] Phase 15AV 비영업일 calendar-gate startup smoke
[ ] source-enriched closing sample pipeline Cloud Run 검증
[x] Phase 15AV post-window KIS 12/12/12 trust-boundary 확인
[x] Phase 15AV source-aware sample/KST/cutoff provenance 로컬 Fix Pack
[ ] Phase 15AV Fix Pack dry-run 재배포 및 closing 단일 재실행
[ ] provider-stable closing live-LLM dry-run
```

운영 경계:

```text
closing Telegram live: NO-GO
broad scheduled Telegram live: NO-GO
all current Cloud Run defaults remain dry_run/budget2
```

2026-07-14 local replay update:

```text
[x] downloaded 2026-07-13 closing briefing_input strict JSON parse
[x] source-aware sample replay quality/professional 95/95
[x] evidence match and source-direction consistency
[x] no quality BLOCK/WARN and no professional issue code
[ ] deploy Fix Pack image while preserving dry_run/budget2
[ ] verify the next scheduled closing run and GCS manifests
```

다음 단계:

```text
Phase 15AV: 배포와 비영업일 기동 smoke는 PASS. 2026-07-13 16:10 KST 이후 closing source-enriched sample pipeline을 검증한다.
```

## Phase 15AX: Closing Live LLM Dry-run

```text
[x] 2026-07-16 source-enriched closing input 연결
[x] live analyst_memo prompt token-limit 해소
[x] verified closing flow source grounding
[x] closing LLM call count 4회로 축소
[x] live quality/professional/reviewer 98/98/92
[x] Telegram dry-run ready, API false
```

다음 단계:

```text
Phase 15AY: final event-causality 및 needs_confirmation headline numeric replay guard
Phase 15AZ: dry_run/budget2 Fix Pack 배포와 Cloud Run closing provider smoke
Telegram live 및 broad scheduled live는 별도 승인 전까지 NO-GO
```

## Phase 15AY: Final Source Guard

```text
[x] judgment_refs 없는 공시·IR·뉴스 인과 단정 차단
[x] needs_confirmation 헤드라인 숫자 재노출 차단
[x] primary 위반 시 provider fallback
[x] closing live quality/professional/reviewer 98/98/92
[x] final 2/4 parts, Telegram API false
[x] full regression 376/376
```

다음 단계:

```text
Phase 15AZ: dry_run/budget2 Fix Pack 배포 계획 및 Cloud Run closing provider smoke
Telegram live 및 broad scheduled live는 계속 NO-GO

## Phase 15AZ: Fix Pack Deployment

```text
[x] local image-only deployment plan generator
[x] nine-job runtime preservation contract
[x] read-only precheck and verification scripts
[x] closing provider smoke and restore scripts
[x] read-only Cloud Run precheck: 9/9 PASS
[x] operator-approved image build: SUCCESS
[x] operator-approved nine-job image-only update: PASS 9/9
[x] closing provider smoke and safe-default restore: PASS
```

배포와 provider smoke는 각각 별도 승인 전까지 실행하지 않는다.

다음 운영 결정은 closing 정규 Scheduler의 제한 live-LLM dry-run window다. Telegram live는 계속 NO-GO다.

## Phase 15BA: Scheduled Closing Live-LLM Dry-run

```text
[x] target date corrected to Monday 2026-07-20
[x] closing-only live LLM window plan
[x] automatic restore and failsafe
[x] strict manifest verifier
[x] register Windows one-shot tasks: Ready 4/4
[x] deploy KRX holiday calendar hotfix image to all 9 Jobs
[x] regenerate expected-image wrappers and pass post-hotfix precheck
[ ] verify scheduled execution and durable artifacts
```

## Phase 15BB: Cloud-native Closing Retry

```text
[x] Phase 15BA sleep/missed-window root cause confirmed
[x] Windows-free one-shot Cloud Tasks plan implemented
[x] Cloud Run execution-only live/budget6 override contract
[x] closing Scheduler isolation contract prevents duplicate sample/live runs
[x] nine-job sample/budget2/dry_run safe-default contract
[x] local plan and scripts generated for 2026-07-21
[x] normalize all nine Jobs to sample/budget2/dry_run
[x] post-normalization runtime precheck PASS 9/9
[x] Cloud Tasks API, maxAttempts=1 queue, and closing-only IAM setup
[x] operator-approved closing Scheduler isolation and task creation
[ ] closing strict verification PASS
[ ] closing Scheduler resume and temporary override IAM cleanup
```

Phase 15BB는 Telegram live를 열지 않는다. 목적은 정규 Scheduler와 별개인 한 번의 closing live-LLM dry-run을 PC 없이 검증하는 것이다.

## Current Completion Path - 2026-07-22

```text
Phase 15BB: 2026-07-24 one-shot verification and cleanup PASS
Phase 15BC: 9/9 live input preflight PASS, provider batches pending
Phase 15BD: controlled production Telegram rollout, explicit approval required
Phase 16: Dashboard V1 local implementation/browser QA complete, Cloud Run/IAP deployment approval pending
Phase 17: security/source audit complete; observability and retention pending
```

Phase 17 read-only audit found no public GCP principals, no user-managed runtime
service-account keys, no secret value exposure, and no source-license policy drift.
The detailed evidence and remaining operational gaps are in
`docs/PHASE17_READINESS_AUDIT.md`.

Phase 17 local implementation now includes a safe structured scheduled-run event,
source/provider-limit/quality/delivery observability fields, five log-metric plans,
and a recommended lifecycle file. The read-only GCP precheck passed with zero existing
custom metrics and alert policies. Cloud image deployment and all billable or deleting
resource changes remain pending approval.

## Current Gate - 2026-07-25

```text
[x] Phase 15BB strict closing closeout
[x] Phase 15BC nine-briefing provider campaign
[x] Phase 16 Dashboard Cloud Build and exact-image smoke
[x] Phase 16 immutable-digest deploy and strict IAM/IAP verifier hardening
[x] Phase 16 read-only Cloud Run Service + IAP deployment and browser QA
[ ] Phase 15BD controlled production rollout evidence
[x] Phase 17 metric/alert/lifecycle resources and strict deployment verification
[x] Phase 17A private alert smoke and closeout PASS
```

Phase 17 local tooling now generates five alert-policy templates without
persisting a notification-channel value, keeps metric/alert/lifecycle changes
behind separate approval switches, and verifies the result from a read-only
snapshot. Current GCP evidence is `PASS`: metrics 5/5, recommended lifecycle,
private relay, notification channel 1/1, and active channel-bound policies 5/5
match their contracts. The next Phase 17A approval candidate is one private
administrator alert smoke; subscriber production Telegram scope is unchanged.

## Phase 16 Service Deployment Update - 2026-07-25

```text
[x] Dashboard read-only Cloud Run Service deployed
[x] immutable digest and Ready revision verified
[x] Direct IAP and private Cloud Run IAM verified
[x] GCS objectViewer-only runtime identity verified
[x] actions disabled; secret/Telegram env absent
[x] Cloud Resource Manager API and one administrator IAP grant
[x] External-audience custom OAuth for the approved external administrator
[x] authenticated desktop/mobile Dashboard QA
[x] final dashboard_deployment_report.json PASS
```

Phase 16 is closed at revision `market-briefing-dashboard-00006-5zc` with
immutable image `dashboard-v1-20260725-r5`. The next implementation stage is
Phase 17 observability, retention, and administrator alert closeout. Phase 15BD
production Telegram keeps its controlled rollout boundary.

The single-admin IAP operator bundle is `READY_FOR_OPERATOR_APPROVAL`. It keeps
the administrator identity runtime-only and allows only Cloud Resource Manager
API enablement plus one IAP accessor binding. Authenticated desktop/mobile QA
follows after that explicit approval. A separate approval-gated rollback removes
only that administrator and leaves Direct IAP enabled.
## Active Roadmap Update - 2026-07-25

```text
Phase 16: COMPLETE
Phase 17 metrics/lifecycle: COMPLETE
Phase 17A private admin Telegram relay: COMPLETE
Phase 18 Dashboard operations controls: CLOSEOUT PASS
Phase 19 core-3 three-business-day rollout: retry Day 1 FAIL_SAFE_RESTORED
Final regression/Phase 18 closeout tooling: COMPLETE
Final completion closeout: PENDING EXTERNAL OPERATING EVIDENCE
```

Phase 18 has a fixed server-side operation catalog, 9-briefing runtime
inventory, single-use two-step confirmation, create-only audit boundary,
safe-recovery executor, and core-3 live eligibility gate. Local browser QA
passes at 375/768/1280 with no normal-page overflow or console errors.
Minimal operation IAM and `DASHBOARD_OPERATIONS_ENABLED=true` are active.
Strict runtime verification is `PASS`. The approved `morning_briefing` sample
completed the full pipeline with 100/100/100 quality scores, 33 durable files,
create-only audit evidence, and zero provider or Telegram API calls.
Authenticated enabled mobile QA and the L2 confirmation/reuse/safety smoke
are complete and bound to the Phase 18 closeout report.

Phase 19 Day 1 on `2026-07-27 KST` ended `FAIL_SAFE_RESTORED`, not completed.
The core three all reached the Telegram safety boundary but their generated
Cloud Run args lacked `--confirm-live-send`, so all live sends were correctly
blocked with zero Telegram API calls. The safe defaults were restored for all
nine Jobs and Schedulers. The local generator fix is tested; deploy it and
restart from a fresh Day 1 exact-date plan before considering Day 2.

The retry Day 1 on `2026-07-28 KST` also ended `FAIL_SAFE_RESTORED`: afternoon
and closing were sent, but morning intraday remained `repair_required` and the
strict verifier correctly failed 2/3. The safe all-nine restore completed.
The root cause is fixed locally: a `no_market_character` repair must now change
the targeted market-character field rather than only narrative text. Deploy
this image-only repair and create a fresh Day 1 plan; Day 2 remains closed.

The repair image was built and deployed image-only to all nine Jobs on
`2026-07-28`; the remote safe-runtime guard passed 9/9. A fresh core-three
Day 1 is armed for `2026-07-29 KST`. Only its three exact-date windows are live;
Day 2 remains closed pending strict 3/3 verification and safe restore.

## Phase 19 Qualified Day 1 - 2026-07-29

The fresh Day 1 passed strict core-three verification 3/3 with exactly three
confirmed target sends and zero non-target live sends. The closeout restored
all nine Jobs to safe defaults and the core Schedulers to normal weekday
expressions. The `2026-07-30` Day 2 is now armed for only the core-three
exact-date windows; automatic closeout will restore all nine Jobs afterward.

## Phase 19 Qualified Day 2 - 2026-07-30

Day 2 passed strict verification 3/3 with exactly three confirmed target sends
and zero non-target live sends. All nine Jobs were restored to safe defaults.
The final Day 3 plan for `2026-07-31` is ready but intentionally not armed.

## Phase 19 Day 3 Reschedule - 2026-07-31

The `2026-07-31` arm deadline passed without a live runtime or Scheduler
change. The safe baseline read-only precheck passed. A replacement Day 3 plan
for `2026-08-03` is generated only: Phase 15BD is
`READY_FOR_OPERATOR_APPROVAL`, Phase 19 is `READY_TO_ARM`, PowerShell parse is
6/6, and the new read-only precheck is PASS. A fresh explicit approval before
10:30 KST remains mandatory. The target-day one-shot Codex closeout heartbeat
`phase19-day3-strict-closeout` is active for 16:40 KST and the Windows fallback
`Phase19-20260803-1705-StrictCloseout` is `Ready` for 17:05 KST.
The fallback uses a read-only-precheck safe-no-op guard before confirmed
strict closeout. Post-registration GCP read-only precheck remains PASS; Day 3
was not armed at that checkpoint.

Following explicit user approval on 2026-07-31, the `2026-08-03` Day 3 is now
`ARMED_WAITING_FOR_WINDOWS`. Target live runtime verification passed 3/3,
non-target safe runtime passed 6/6, all nine briefing Schedulers are enabled,
and target exact-date schedules passed 3/3. Arming started no Cloud Run
execution and made no Telegram API call.

## Phase 19 Retry Day 1 - 2026-07-28

The corrected image is deployed to all nine Jobs and the retry Day 1 is
`ARMED_WAITING_FOR_WINDOWS`. Only the core three have the exact-date live
profile and `--confirm-live-send`; the remaining six remain at their safe
defaults. Strict verification after 16:35 KST determines whether a first
qualifying operating day is earned. Day 2 remains closed until then.

## Phase 20 Publication And Channel Expansion - 2026-08-01

```text
[x] Phase A publication_package.v1 and immutable storage
[x] Phase A standalone HTML and Chromium PDF
[x] Phase A Dashboard library, IAP preview/download and create-only audit
[x] Phase A focused 112/112 and full 850/850 regression
[x] Phase A 375/768/1280 light/dark browser and 3-page PDF smoke
[x] Phase B Instagram package
[x] Phase C YouTube package
[ ] Phase D subscriber web publishing
```

Phase A, Phase B and Phase C are local `PASS`; none made a GCP, IAM, external
publication, channel API or Telegram change. Phase C produced deterministic
weekly/monthly long-form and Shorts review packages and passed focused 237/237,
full 974/974, final-image package smoke, cross-runtime exact bytes and Dashboard browser 6/6. Video
generation, upload, publication and scheduling remain excluded. Phase D is a
separate approval gate for subscriber web publishing.
