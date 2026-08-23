# SHAPE_UP_PITCH.md

## Pitch 제목

투자 브리핑 시스템 V2: JSON 계약 기반 전문 브리핑 엔진 재설계

## Problem

V1은 기능은 많지만, 브리핑 출력 품질을 안정적으로 보장하기 어렵다.

주요 문제:

- 브리핑별 목적이 코드 수준에서 강제되지 않는다.
- LLM이 자유 텍스트를 출력하면 검수와 렌더링이 어렵다.
- Telegram 분할 제한, 출처 상태, 확인 필요 상태의 전문 문장 변환을 자동 검증하기 어렵다.
- 주간/월간 리포트가 Telegram 요약본과 PDF 상세본으로 완전히 분리되어 있지 않다.
- 개발 범위가 커질수록 작은 단위 검증이 어려워진다.

## Appetite

초기 V2 설계와 MVP까지의 appetite:

```text
설계 문서 작성: 1~2일
샘플·평가 기준 작성: 1일
Vertical Slice MVP 설계: 1일
코딩 착수 전 최종 리뷰: 0.5일
```

코딩은 이번 cycle에 포함하지 않는다.
다음 Phase 1 MVP 구현에는 실제 LLM API 호출을 포함한다.

## Solution

다음 구조를 만든다.

```text
.md 운영 문서
→ JSON 출력 계약
→ Quality Gate
→ Telegram/PDF/Web Renderer
```

## Scope

이번 범위에 포함:

- 프로젝트 기준 문서
- AGENTS.md
- PLANS.md
- PRD
- DATA_CONTRACT
- BRIEFING_OUTPUT_CONTRACT
- QUALITY_GATE
- EVALUATION_RUBRIC
- MVP_VERTICAL_SLICE
- MODEL_STRATEGY
- DEVELOPMENT_WORKFLOW
- RISK_REGISTER
- DATA_SOURCE_STRATEGY
- TECH_STACK
- LLM_PROVIDER_ROUTING
- RUNTIME_AND_SECRETS
- OPERATING_MODEL
- PHASE0_COMPLETION_CHECKLIST

이번 범위에 제외:

- FastAPI 구현
- Cloud Run 배포
- Firestore 구현
- Phase 0 문서 단계에서의 실제 LLM API 호출
- Telegram 실제 발송

## Risks

| 위험 | 설명 | 대응 |
|---|---|---|
| 범위 과대 | V2 전체를 한 번에 만들려는 위험 | Vertical Slice MVP로 제한 |
| LLM 출력 불안정 | JSON 형식 깨짐 | Schema validation + retry |
| 품질 기준 모호 | “좋은 브리핑” 정의 부족 | 100점형 샘플과 평가표 작성 |
| 수급 데이터 부족 | KIS/ETF 데이터 미완성 | MVP는 fixture 데이터로 시작 |
| 개발 방식 붕괴 | 큰 PR로 진행 | GitHub Flow + PR 체크리스트 |

## Rabbit Holes

- 전체 수집기 재작성
- 모든 브리핑 한 번에 구현
- PDF 디자인 과몰입
- 완전 자동 운영부터 시작
- 모델 성능 비교만 계속하기

## No-gos

- 매수/매도 추천 기능
- 자동 매매
- 목표가 제시
- 공식 확인 없는 뉴스 단정
- “확인 필요”, “데이터 없음” 라벨의 구독자 문장 직접 노출
