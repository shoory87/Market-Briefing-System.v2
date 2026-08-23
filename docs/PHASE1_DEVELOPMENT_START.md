# PHASE1_DEVELOPMENT_START.md

이 문서는 Phase 0 설계 확정 이후 실제 개발을 시작하는 순서와 작업 단위를 정의한다.

Phase 1의 목표는 전체 자동화가 아니다.  
목표는 `오전장중 브리핑` 하나를 끝까지 통과시키는 수직 절단 MVP다.

```text
fixture 입력
-> 설정 로드
-> schema 검증
-> evidence_pack 생성
-> LLM 호출
-> analysis_output 생성
-> structured_briefing 생성
-> quality_review 생성
-> telegram_preview.txt 생성
```

---

## 1. 개발 시작 원칙

```text
작게 자른다.
테스트와 평가 기준을 먼저 둔다.
문서 계약과 schema를 구현보다 우선한다.
첫 MVP는 하나의 브리핑 유형만 끝까지 관통한다.
```

반드시 지킬 것:

```text
- 첫 구현 대상은 morning_intraday_briefing이다.
- 초기 실행 형태는 Python CLI다.
- 첫 PR에서 실제 LLM 호출까지 넣지 않는다.
- secret, .env, API key는 커밋하지 않는다.
- Telegram 실제 발송은 하지 않고 preview 파일만 생성한다.
- GitHub Flow는 작은 Issue와 작은 PR 기준으로 운영한다.
```

---

## 2. Shape Up 방식

각 개발 사이클은 다음 형식으로 시작한다.

```text
Problem:
  이번 slice가 해결하는 문제

Appetite:
  이 작업에 쓸 수 있는 최대 범위

Scope:
  이번 PR에 포함할 것

Out of Scope:
  이번 PR에서 하지 않을 것

Risks:
  문서 계약, schema, Quality Gate와 충돌할 가능성

Done:
  테스트와 평가로 증명 가능한 완료 기준
```

Phase 1의 기본 appetite:

```text
1 PR = 하나의 책임
1 PR = 리뷰 가능한 크기
1 PR = 독립 검증 가능
```

---

## 3. GitHub Flow

작업 흐름:

```text
1. Issue 작성
2. 관련 문서 확인
3. branch 생성
4. 테스트 또는 검수 기준 먼저 작성
5. 작은 구현
6. 로컬 검증
7. PR 생성
8. 리뷰 반영
9. 결정사항은 DECISIONS.md에 기록
```

브랜치 예시:

```text
feat/phase1-cli-scaffold
test/schema-validation
feat/evidence-pack-builder
feat/quality-gate-rules
feat/telegram-preview-renderer
feat/llm-routing-adapter
```

Issue 템플릿:

```text
.github/ISSUE_TEMPLATE/phase1_slice.yml
```

PR 템플릿:

```text
.github/PULL_REQUEST_TEMPLATE.md
```

---

## 4. 추천 PR 순서

### PR-001: Python CLI 골격 + 설정/fixture 로드

목표:

```text
python -m market_briefing validate --input fixtures/intraday_sample_input.json
```

포함:

```text
- Python 패키지 골격
- CLI entrypoint
- .env 로딩
- configs/model_routing.example.json 로딩
- fixtures/intraday_sample_input.json 로딩
- run_metadata 기본 구조
```

제외:

```text
- 실제 LLM 호출
- Telegram 렌더링
- Cloud Run
- 데이터 수집기
```

완료 기준:

```text
[ ] fixture JSON 로드 성공
[ ] model routing JSON 로드 성공
[ ] secret 값이 없으면 친절한 오류 또는 dry-run 상태로 종료
[ ] outputs/에 샘플 run_metadata.json 생성 가능
```

### PR-002: JSON Schema 검증 유틸

목표:

```text
schema와 expected sample이 실제 검증 루프에 들어간다.
```

포함:

```text
- schemas/*.schema.json 로딩
- samples/expected/*.json validation
- fixture와 config 일반 JSON 파싱 검증
- 실패 메시지 표준화
```

완료 기준:

```text
[ ] expected samples가 schema validation을 통과한다.
[ ] 잘못된 샘플은 어느 필드가 틀렸는지 알려준다.
```

### PR-003: Evidence Pack 생성기

목표:

```text
raw_data와 analysis_input에서 evidence_pack.json을 생성한다.
```

포함:

```text
- verified_facts 생성
- confirmed_events 생성
- needs_confirmation 보존
- unsupported_items 분리
- expected_evidence_pack과 비교하는 테스트
```

완료 기준:

```text
[ ] 입력에 없는 숫자를 만들지 않는다.
[ ] expected_evidence_pack 비교 결과가 설명 가능하다.
[ ] source_refs 후보가 누락되지 않는다.
```

### PR-004: Quality Gate 규칙 엔진 1차

목표:

```text
운영 14종 검수 케이스의 핵심 BLOCK/WARN을 코드로 판정한다.
```

포함:

```text
- missing_source_refs
- missing_analyst_take
- unsupported_numbers
- buy_sell_recommendation
- price_target_or_stop_loss
- telegram_max_parts_exceeded
- raw_needs_confirmation_label
- raw_data_gap_label
```

완료 기준:

```text
[ ] samples/quality_cases/quality_cases.index.json의 기대 결과와 일치한다.
[ ] 정규 브리핑 BLOCK은 repair_then_send가 된다.
[ ] 시간외 unresolved BLOCK은 do_not_send가 된다.
```

### PR-005: Telegram Preview Renderer

목표:

```text
structured_briefing.sample.json에서 telegram_preview.txt를 생성한다.
```

포함:

```text
- Telegram parts 렌더링
- max_parts 검증
- 비전문가적 내부 라벨 직접 노출 차단
- outputs/YYYY-MM-DD/briefing_type/ 저장
```

완료 기준:

```text
[ ] 오전장중 parts <= 2
[ ] “확인 필요”, “데이터 없음”, “자료 없음” 직접 노출 없음
[ ] 매수/매도 추천처럼 읽히는 문장 없음
```

### PR-006: LLM 라우팅 어댑터

목표:

```text
configs/model_routing.example.json 기준으로 GPT/Gemini 호출 경로를 분리한다.
```

포함:

```text
- provider interface
- GitHub Models GPT adapter
- Gemini adapter
- timeout/retry 설정
- JSON 응답 파싱과 실패 처리
```

제외:

```text
- 대량 호출
- 운영 스케줄러
- 관리자 대시보드
```

완료 기준:

```text
[ ] .env에 키가 있을 때 실제 LLM 호출이 가능하다.
[ ] 키가 없을 때는 secret을 출력하지 않고 실패 사유만 남긴다.
[ ] JSON 파싱 실패 시 재시도와 fallback 기준을 따른다.
```

### PR-007: Morning Intraday Full CLI

목표:

```text
fixture 하나로 evidence_pack -> LLM -> structured_briefing -> quality_review -> telegram_preview까지 실행한다.
```

완료 기준:

```text
[ ] JSON Schema 통과
[ ] analyst_take 존재
[ ] narrative_blocks 존재
[ ] Quality Score >= 85
[ ] Telegram parts <= 2
[ ] outputs/에 5개 산출물이 생성된다.
```

### PR-008: Eval 리포트

목표:

```text
테스트 결과와 운영 14종 케이스 결과를 사람이 읽을 수 있는 리포트로 남긴다.
```

완료 기준:

```text
[ ] 운영 14종 케이스 기대 결과와 실제 결과 비교
[ ] 실패 케이스의 원인 출력
[ ] 다음 개선 Issue 후보 출력
```

---

## 5. Test/Eval Driven Development

구현 순서:

```text
1. 문서 계약 확인
2. schema 또는 quality case로 기대 결과 작성
3. 실패하는 테스트 또는 검수 스크립트 작성
4. 최소 구현
5. schema validation 통과
6. Quality Gate 통과
7. Telegram preview 수동 검수
8. PR에 결과 기록
```

테스트 계층:

```text
Unit:
  설정 로더, JSON 로더, schema validator, renderer 함수

Contract:
  schemas/*.schema.json, samples/expected/*.json

Fixture:
  fixtures/intraday_sample_input.json

Quality/Eval:
  samples/quality_cases/quality_cases.index.json

Manual Review:
  docs/TEST_PLAN.md의 수동 평가 질문
```

---

## 6. 추천 폴더 구조

첫 코드 PR에서 다음 구조를 기본값으로 둔다.

```text
market_briefing/
  __init__.py
  __main__.py
  cli.py
  config.py
  paths.py
  jsonio.py
  schema_validation.py
  evidence_pack.py
  quality_gate.py
  renderer/
    __init__.py
    telegram.py
  llm/
    __init__.py
    base.py
    github_models.py
    gemini.py
  models/
    __init__.py

tests/
  test_config.py
  test_fixture_loading.py
  test_schema_validation.py
  test_evidence_pack.py
  test_quality_gate.py
  test_telegram_renderer.py

outputs/
  .gitkeep
```

주의:

```text
- outputs/는 .gitignore 대상이다.
- outputs/.gitkeep은 필요할 때만 예외로 둘 수 있다.
- 실제 API 키와 .env는 절대 커밋하지 않는다.
```

---

## 7. Phase 1 완료 기준

Phase 1은 다음이 모두 증명되면 완료다.

```text
[x] morning_intraday_briefing fixture로 전체 CLI가 실행된다.
[x] evidence_pack.json이 생성된다.
[x] analysis_output.json이 생성된다.
[x] structured_briefing.json이 생성된다.
[x] quality_review.json이 생성된다.
[x] telegram_preview.txt가 생성된다.
[x] JSON Schema 검증이 통과한다.
[x] 운영 14종 Quality Gate 케이스가 기대 결과와 일치한다.
[x] Telegram max_parts <= 2다.
[x] 최종 문장에 “확인 필요”, “데이터 없음”, “자료 없음”이 직접 노출되지 않는다.
[x] 매수/매도 추천, 목표가, 손절가 표현이 없다.
[x] 입력 또는 evidence_pack 밖 숫자를 생성하지 않는다.
```

검증 명령:

```powershell
python -m unittest
python -m market_briefing validate-samples
python -m market_briefing run --input fixtures/intraday_sample_input.json --llm-mode sample
python -m market_briefing eval-report
```

Live LLM smoke test는 API 키가 준비된 로컬 환경에서 별도로 수행한다.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/setup_llm_env.ps1 -GitHubOnly
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/test_github_models.ps1
python -m market_briefing run --input fixtures/intraday_sample_input.json --llm-mode live
```

세부 절차는 `docs/LIVE_LLM_TEST.md`를 따른다.

---

## 8. 아직 열어 둘 질문

PR-001에서 결정한 기본값:

```text
- CLI 라이브러리: argparse
- 테스트 방식: unittest 기반 표준 라이브러리 테스트
- PR-001 외부 런타임 의존성: 없음
- outputs/.gitkeep: 만들지 않음. CLI가 필요한 출력 폴더를 생성한다.
```

다음은 후속 PR에서 결정한다.

```text
- Python 패키지 관리 도구: uv, pip-tools, poetry 중 선택
- 테스트 러너: pytest 기본 여부
- JSON Schema 라이브러리: jsonschema 또는 fastjsonschema
```

후속 PR 추천 기본값:

```text
uv + pytest + jsonschema
```
