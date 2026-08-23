# CONTRIBUTING.md

이 저장소는 코딩보다 문서 계약과 품질 기준을 먼저 확정하는 방식으로 개발한다.

## 기본 원칙

- 관련 문서를 먼저 읽고 작업한다.
- 변경은 작은 PR 단위로 나눈다.
- 브리핑은 매수·매도 추천이 아니다.
- 목표가, 손절가, 자동 매매, 포트폴리오 비중 지시는 금지한다.
- 입력 또는 `evidence_pack`에 없는 숫자는 생성하지 않는다.
- 공식 확인 없는 뉴스는 내부 확인 상태로 남기고, 구독자 문장에는 전문적으로 풀어 쓴다.

## 작업 흐름

```text
1. Issue 작성 또는 PLANS.md 확인
2. 관련 문서 확인
3. 변경 범위와 제외 범위 확정
4. 작은 branch/PR 단위로 작업
5. 테스트와 문서 검수
6. 리뷰 반영
7. 결정사항은 ADR 또는 DECISIONS.md에 기록
```

현재 폴더가 Git 저장소가 아니어도 GitHub Flow 절차는 문서 기준으로 유지한다.  
실제 `git init`, 원격 연결, branch protection 설정은 별도 작업에서 수행한다.
Phase 1 개발 착수 순서는 `docs/PHASE1_DEVELOPMENT_START.md`를 따른다.

## Issue 작성 기준

좋은 Issue는 다음을 포함한다.

```text
- 목표
- 배경
- 포함 범위
- 제외 범위
- 관련 문서
- 완료 기준
- 테스트/검수 방법
```

## Pull Request 기준

좋은 PR은 다음을 만족한다.

```text
- 목적이 하나다.
- 관련 문서와 schema가 함께 갱신된다.
- 테스트 또는 검수 방법이 명확하다.
- 금지 표현과 안전 기준을 확인했다.
- 큰 리팩터링과 기능 추가를 섞지 않는다.
```

## 리뷰 기준

리뷰어는 다음을 우선 확인한다.

```text
- 문서 계약과 구현/샘플의 불일치
- JSON Schema와 출력 예시의 불일치
- Quality Gate 누락
- 매수/매도 추천 오해 가능성
- 확인 필요/데이터 부족 라벨의 직접 노출
- Telegram max_parts 초과 가능성
```

## 우선 읽을 문서

```text
docs/PROJECT_GUIDELINES.md
docs/PRD.md
docs/DATA_CONTRACT.md
docs/ANALYST_NARRATIVE_CONTRACT.md
docs/BRIEFING_OUTPUT_CONTRACT.md
docs/QUALITY_GATE.md
docs/PHASE1_DEVELOPMENT_START.md
docs/DEVELOPMENT_WORKFLOW.md
docs/TEST_PLAN.md
```
