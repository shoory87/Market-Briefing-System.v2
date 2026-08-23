# DEVELOPMENT_WORKFLOW.md

이 문서는 투자 브리핑 시스템 V2의 개발 절차를 정의한다.  
Phase 0 문서 계약과 검수 기준은 확정되었고, Phase 1은 작은 PR 단위의 Python CLI 수직 절단 MVP로 시작한다.

---

## 1. 기본 원칙

- 코딩 전에 관련 문서를 먼저 읽는다.
- 한 번의 변경은 작은 PR 단위로 나눈다.
- 기능보다 계약, 테스트, Quality Gate를 먼저 확정한다.
- 브리핑은 투자 추천이 아니며 자동 매매 기능을 만들지 않는다.
- 공식 확인 없는 뉴스는 내부 JSON에 확인 필요 상태로 남기고, 최종 문장에는 전문적으로 풀어 쓴다.
- 입력에 없는 숫자는 생성하지 않는다.

---

## 2. 작업 순서

```text
1. Issue 확인
2. 관련 문서 확인
3. 변경 범위 확정
4. 작은 단위로 구현 또는 문서 수정
5. 테스트/검수
6. PR 생성
7. 리뷰 반영
8. 결정사항은 DECISIONS.md에 기록
```

Issue 시스템이 아직 없으면 `PLANS.md`의 현재 계획을 대체 Issue 기준으로 사용한다.

코딩 전 운영 설계 기준은 다음 문서까지 포함한다.

```text
docs/DATA_SOURCE_STRATEGY.md
docs/TECH_STACK.md
docs/LLM_PROVIDER_ROUTING.md
docs/RUNTIME_AND_SECRETS.md
docs/OPERATING_MODEL.md
docs/PHASE0_COMPLETION_CHECKLIST.md
docs/PHASE1_DEVELOPMENT_START.md
```

---

## 3. GitHub Flow 기준

현재 폴더가 Git 저장소가 아니어도 절차 기준은 다음으로 고정한다.

```text
main
  ↑
small feature branch
  ↑
Issue 단위 작업
  ↑
PR 리뷰
```

권장 브랜치 이름:

```text
docs/project-guidelines
feat/intraday-mvp-schema
test/quality-gate-fixtures
fix/telegram-rendering-limit
```

이번 단계에서는 `git init`, 원격 저장소 연결, 실제 PR 생성은 하지 않는다.

실제 secret은 저장소에 커밋하지 않는다.  
로컬 실행은 `.env`, 예시는 `.env.example`, 모델 라우팅 예시는 `configs/model_routing.example.json`을 사용한다.

---

## 4. PR 크기 기준

좋은 PR:

```text
- 목적이 하나다.
- 관련 문서가 함께 갱신된다.
- 테스트 또는 검수 방법이 명확하다.
- 금지 범위를 건드리지 않는다.
```

피해야 할 PR:

```text
- 여러 브리핑 유형을 한 번에 구현
- 수집기, 렌더러, Quality Gate를 동시에 대규모 변경
- 문서 계약 없이 코드만 추가
- 테스트 없이 LLM 출력 형식 변경
```

---

## 5. 구현 착수 기준

구현 전 다음 문서를 확인한다.

```text
docs/PROJECT_GUIDELINES.md
docs/DELIVERY_SCHEDULE.md
docs/DATA_CONTRACT.md
docs/DATA_SOURCE_STRATEGY.md
docs/ANALYST_NARRATIVE_CONTRACT.md
docs/BRIEFING_OUTPUT_CONTRACT.md
docs/QUALITY_GATE.md
docs/TECH_STACK.md
docs/LLM_PROVIDER_ROUTING.md
docs/RUNTIME_AND_SECRETS.md
docs/OPERATING_MODEL.md
docs/LLM_SAFETY_POLICY.md
docs/PROMPT_CONTRACT.md
docs/COMPLIANCE_AND_DISCLOSURE_POLICY.md
docs/MVP_VERTICAL_SLICE.md
docs/TEST_PLAN.md
docs/PHASE0_COMPLETION_CHECKLIST.md
schemas/*.schema.json
```

첫 구현은 Python CLI 기반 장중 흐름 브리핑을 대상으로 한다.  
세부 PR 순서와 추천 폴더 구조는 `docs/PHASE1_DEVELOPMENT_START.md`를 따른다.

---

## 6. 완료 기준

문서 작업 완료 기준:

```text
[x] 루트에는 README.md, AGENTS.md만 남는다.
[x] 프로젝트 기준 문서는 docs/ 아래에 있다.
[x] README.md와 AGENTS.md의 경로가 실제 파일과 일치한다.
[x] PROJECT_GUIDELINES.md가 금지 범위와 MVP 기준을 포함한다.
[x] DECISIONS.md에 주요 구조 결정이 기록된다.
[x] 전체 운영 브리핑 설계가 Phase 0 기준으로 완료되었다.
[x] .env.example에는 실제 secret이 없다.
[x] configs/model_routing.example.json이 JSON으로 파싱된다.
[x] outputs/와 .env가 커밋 대상에서 제외된다.
```

코드 작업 완료 기준:

```text
[ ] JSON Schema 검증 가능
[ ] Quality Gate 검증 가능
[ ] Telegram max_parts 초과 차단
[ ] 매수/매도 추천 표현 차단
[ ] 공식 확인 없는 뉴스는 내부 확인 필요 상태로 보존
[ ] 구독자 문장에는 “확인 필요”, “데이터 없음” 라벨 직접 노출 금지
[ ] 입력에 없는 숫자 생성 차단
[ ] 정규 브리핑은 보정 후 결방 없이 발송
[ ] 시간외 브리핑은 조건 충족 시에만 발송
[ ] 테스트 샘플로 재현 가능
```
