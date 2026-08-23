# MODEL_STRATEGY.md

## 1. 모델 역할 분담

상세 라우팅과 환경 변수 기준은 `LLM_PROVIDER_ROUTING.md`와 `configs/model_routing.example.json`을 따른다.

실제 API 키는 `RUNTIME_AND_SECRETS.md` 기준으로 관리한다.

```text
GPT-4.1 = 전략가
Gemini 3.5 Flash = 실시간 시장 애널리스트
GPT-4.1 mini = 속보 편집장
Gemini Flash Lite = 대량 처리 엔진
```

---

# 2. 브리핑별 모델

| 브리핑 | 발송 정책 | 1차 | 2차/백업 |
|---|---|---|---|
| 오전 투자 | 정규 고정 | GPT-4.1 | Gemini 3.5 Flash |
| 오전장중/장중 흐름 | 정규 고정 | Gemini 3.5 Flash | GPT-4.1 mini |
| 오후 시장 | 정규 고정 | Gemini 3.5 Flash | GPT-4.1 mini |
| 오후장중/장중 흐름 | 정규 고정 | Gemini 3.5 Flash | GPT-4.1 mini |
| 장마감 | 정규 고정 | GPT-4.1 | Gemini 3.5 Flash |
| 긴급 뉴스 | 비정규 조건부 | GPT-4.1 mini | Gemini 3.5 Flash |
| 주말 뉴스 | 정규 고정 | Gemini 3.5 Flash | GPT-4.1 mini |
| 주간 리포트 | 정규 고정 | GPT-4.1 | Gemini 3.5 Flash |
| 월간 리포트 | 정규 고정 | GPT-4.1 | Gemini 3.5 Flash |
| 시간외 | 비정규 조건부 | GPT-4.1 mini | Gemini 3.5 Flash |

---

# 3. 생성과 검수 역할

2차 모델은 단순 백업만이 아니다.

```text
1차 모델:
- 초안 생성
- analyst_take 작성
- narrative_blocks 작성
- Telegram/PDF 구조 생성

2차 모델:
- 백업 생성
- 품질검수
- template-like output 감지
- 전문가 해석 부족 여부 점검
- 정규 브리핑 BLOCK 항목 보정
- 비정규 브리핑 발송 기준 충족 여부 점검
```

---

# 4. 모델별 강점

## GPT-4.1

```text
- 오전/장마감/주간/월간처럼 전략적 판단이 필요한 브리핑
- 논리 구조
- 리포트 톤
- 품질 안정성
```

## Gemini 3.5 Flash

```text
- 오전장중/오후/오후장중처럼 수급 변화와 섹터 확산 해석
- 여러 뉴스 압축
- 산업 연결
- 빠른 분석
```

## GPT-4.1 mini

```text
- 시간외 브리핑
- 짧은 Telegram 메시지
- 포맷 안정성
- 백업 모델
```

## Gemini Flash Lite

```text
- 뉴스 태깅
- 중복 제거
- source_tier 보조 분류
- 짧은 요약
```

---

# 5. 운영 원칙

```text
- 출력은 항상 JSON
- JSON에는 analyst_take가 포함되어야 함
- JSON은 고정 문장 템플릿이 아님
- 문장 톤은 전문가 해석 필드에 담음
- Renderer가 Telegram/PDF/Web에 맞게 변환
- 첫 구현부터 실제 LLM API 호출을 사용
- 브리핑 유형별 모델 라우팅을 설정 파일로 관리
- 실제 모델 ID는 `.env.example`과 실행 환경의 provider catalog를 기준으로 조정
```
