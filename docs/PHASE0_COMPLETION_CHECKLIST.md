# PHASE0_COMPLETION_CHECKLIST.md

이 문서는 코딩 전 기획·설계 완료 기준을 정의한다.

완료 기준은 “오전장중 MVP 착수 가능”이 아니라 “전체 운영 브리핑 설계 완전 확정”이다.

---

## 1. 완료 범위

Phase 0은 다음을 포함한다.

```text
- 전체 브리핑 목적과 발송 시간
- 정규/비정규 발송 정책
- 데이터 제공처와 수집 방식
- 기술 스택
- LLM 제공자와 모델 라우팅
- secret/runtime 관리
- 저장 전략
- fixture/sample 기준
- Quality Gate 운영 14종
- 첫 코딩 PR 범위
```

Phase 0은 다음을 포함하지 않는다.

```text
- 실제 코드 구현
- Telegram 실제 발송
- Cloud Run 배포
- 관리자 대시보드 구현
- git init 또는 원격 저장소 연결
```

---

## 2. 완료 체크리스트

```text
[x] PROJECT_GUIDELINES 확정
[x] DELIVERY_SCHEDULE 확정
[x] DATA_CONTRACT 기준 확정
[x] ANALYST_NARRATIVE_CONTRACT 확정
[x] BRIEFING_OUTPUT_CONTRACT 확정
[x] QUALITY_GATE 확정
[x] SOURCE_POLICY 확정
[x] MODEL_STRATEGY 확정
[x] DATA_SOURCE_STRATEGY 확정
[x] TECH_STACK 확정
[x] LLM_PROVIDER_ROUTING 확정
[x] RUNTIME_AND_SECRETS 확정
[x] OPERATING_MODEL 확정
[x] fixture/sample 기준 확정
[x] 운영 14종 Quality Gate 케이스 확정
[x] DATA_CONTRACT와 MVP fixture 구조 통일
[x] .env.example 추가
[x] configs/model_routing.example.json 추가
[x] .gitignore로 .env와 outputs 제외
[x] README/AGENTS 진입 경로 갱신
[x] 루트 불필요 초안 파일 삭제
```

---

## 3. 코딩 착수 조건

첫 코딩 작업은 다음 조건을 만족해야 한다.

```text
[ ] Python 프로젝트 골격 생성
[ ] .env 로컬 로딩 방식 구현
[ ] configs/model_routing.example.json 기반 설정 로딩
[ ] fixtures/intraday_sample_input.json 로드
[ ] raw_data와 analysis_input 기반 evidence_pack 생성
[ ] 생성된 evidence_pack을 expected_evidence_pack과 비교
[ ] 실제 LLM API 호출
[ ] analysis_output 생성
[ ] structured_briefing 생성
[ ] quality_review 생성
[ ] telegram_preview.txt 생성
```

---

## 4. 첫 PR 추천 범위

첫 PR은 다음 중 하나로 제한한다.

```text
1. Python 프로젝트 골격 + 설정 로딩 + fixture 로드
2. schema validation 유틸 + expected sample 검증
3. raw_data와 analysis_input 기반 Evidence Pack 생성기
```

Phase 1은 실제 LLM API 호출을 포함한다.  
다만 첫 PR은 secret과 설정 로딩을 먼저 끝내는 작은 단위로 분리할 수 있다.
