# LLM_PROVIDER_ROUTING.md

이 문서는 V2의 LLM 제공자, 모델 라우팅, fallback, 교차 검수 기준을 정의한다.

---

## 1. 기본 결정

현재 로컬 라우팅 복구 기준은 Gemini 단일 제공자다.

```text
1차 생성: Gemini 2.5 Flash
fallback/검수: Gemini 2.5 Flash-Lite
라우팅: 모든 briefing_type의 active step은 Gemini만 사용
```

실제 키는 저장소에 커밋하지 않는다.  
환경 변수와 secret 관리 기준은 `RUNTIME_AND_SECRETS.md`를 따른다.

`github_models_gpt` provider schema와 GPT alias는 기존 클라이언트 및 이력
호환을 위해 남겨 두지만 active route graph에서는 사용하지 않는다.

이 변경은 로컬 설정 복구이며 live 실행 승인이 아니다. 외부 LLM API 호출은
유효한 `GEMINI_API_KEY`, 로컬 검증 통과, 운영자의 명시적 승인, 그리고 명시적인
`--llm-mode live` 선택이 모두 확인된 경우에만 허용한다. 그 전에는 `sample` 또는
API를 호출하지 않는 검증만 사용한다.

---

## 2. 브리핑별 라우팅

| 브리핑 | 내부 briefing_type | 1차 | 2차/백업 | 검수 |
|---|---|---|---|---|
| 오전 투자 | `morning_briefing` | Gemini 2.5 Flash | Gemini 2.5 Flash-Lite | Gemini 2.5 Flash-Lite |
| 장중 흐름 | `morning_intraday_briefing` | Gemini 2.5 Flash | Gemini 2.5 Flash-Lite | Gemini 2.5 Flash-Lite |
| 오후 시장 | `afternoon_briefing` | Gemini 2.5 Flash | Gemini 2.5 Flash-Lite | Gemini 2.5 Flash-Lite |
| 장중 흐름 | `afternoon_intraday_briefing` | Gemini 2.5 Flash | Gemini 2.5 Flash-Lite | Gemini 2.5 Flash-Lite |
| 장마감 | `closing_briefing` | Gemini 2.5 Flash | Gemini 2.5 Flash-Lite | Gemini 2.5 Flash-Lite |
| 긴급 뉴스 | `urgent_news_briefing` | Gemini 2.5 Flash | Gemini 2.5 Flash-Lite | Gemini 2.5 Flash-Lite |
| 시간외 | `after_hours_briefing` | Gemini 2.5 Flash | Gemini 2.5 Flash-Lite | Gemini 2.5 Flash-Lite |
| 주말 뉴스 | `weekend_news_briefing` | Gemini 2.5 Flash | Gemini 2.5 Flash-Lite | Gemini 2.5 Flash-Lite |
| 주간 리포트 | `weekly_strategy_report` | Gemini 2.5 Flash | Gemini 2.5 Flash-Lite | Gemini 2.5 Flash-Lite |
| 월간 리포트 | `monthly_strategy_report` | Gemini 2.5 Flash | Gemini 2.5 Flash-Lite | Gemini 2.5 Flash-Lite |

---

## 3. 교차 검수 원칙

1차 생성과 fallback/검수는 서로 다른 Gemini model alias를 사용한다.

```text
1차 모델:
- analyst_take 생성
- narrative_blocks 생성
- structured_briefing 초안 생성

2차/검수 모델:
- template_like_output 감지
- 금지 표현 점검
- source_refs와 숫자 사용 점검
- 정규 브리핑 보정 제안
- 비정규 브리핑 발송 기준 점검
```

Quality Gate의 최종 판단은 LLM 말만 믿지 않는다.  
코드 기반 규칙 검사와 LLM 기반 전문성 검사를 함께 사용한다.

현재 구성은 provider 단위 장애 격리를 제공하지 않는다. Gemini 인증, quota,
가용성 문제가 발생하면 primary, fallback, review가 함께 실패할 수 있다. 따라서
fallback은 모델 단위 완화일 뿐 교차 제공자 복구 수단으로 해석하지 않는다.

---

## 4. 설정 파일

라우팅 예시는 다음 파일을 따른다.

```text
configs/model_routing.example.json
```

운영에서는 실제 모델 ID를 환경 변수로 주입할 수 있다.

```text
MODEL_GEMINI_FLASH
MODEL_GEMINI_LITE
```

안정 모델 ID는 다음 값으로 고정한다.

```text
MODEL_GEMINI_FLASH=gemini-3.5-flash
MODEL_GEMINI_LITE=gemini-3.1-flash-lite
```

`MODEL_GPT_STRATEGIST`, `MODEL_GPT_MINI`와 GitHub Models provider schema는
과거 클라이언트 호환을 위해 유지하지만 active route에서는 참조하지 않는다.

---

## 5. 실패와 fallback

LLM 호출 실패 시 처리 순서:

```text
1. JSON 파싱 실패 여부 기록
2. 동일 모델 1회 재시도
3. 백업 모델 호출
4. 백업 결과도 실패하면 quality_review에 실패 사유 기록
5. 정규 브리핑은 보정 또는 재생성 대상으로 남김
6. 비정규 브리핑은 기준 미달이면 do_not_send
```

비용 폭주를 막기 위해 CLI 단계부터 다음 값을 설정으로 둔다.

```text
LLM_DAILY_BUDGET_LIMIT
LLM_RUN_CALL_BUDGET
LLM_MAX_RETRIES
LLM_TIMEOUT_SECONDS
```

`LLM_RUN_CALL_BUDGET` is a per-briefing pipeline call cap. `0` means no
per-run cap for local development. Cloud Run scheduled dry-runs are generated
with `CLOUD_RUN_LLM_RUN_CALL_BUDGET=2`, which becomes runtime
`LLM_RUN_CALL_BUDGET=2` in each job. This lets one briefing exercise
primary/fallback behavior without consuming downstream memo, final-writing, and
review calls when providers are already constrained. When the cap is reached,
the router records `llm_budget_exceeded` in `llm_trace.json` and does not make
another provider API call.

Budget values must be non-negative integers. The runtime records
`missing_credential` and `provider_cooldown` before applying the run-call
budget, so `llm_budget_exceeded` does not mask credential or cooldown diagnosis.

---

## 6. 출력 계약

LLM 출력은 항상 JSON 계약을 따른다.

```text
Evidence Pack
→ Analysis Output
→ Structured Briefing
→ Quality Review
```

구독자용 최종 문장에는 다음 라벨을 직접 노출하지 않는다.

```text
- 확인 필요
- 데이터 없음
- 자료 없음
```
