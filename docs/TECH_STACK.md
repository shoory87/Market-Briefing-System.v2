# TECH_STACK.md

이 문서는 투자 브리핑 시스템 V2의 기술 스택과 실행 로드맵을 정의한다.

---

## 1. 기술 스택 결정

초기 구현은 Python 중심으로 한다.

```text
Python CLI
→ GitHub 저장/관리/리뷰
→ GCP Cloud Run + Scheduler 운영
→ 관리자 대시보드
```

관리자 대시보드가 필요한 단계에서는 TypeScript/Web을 추가할 수 있다.  
초기 MVP에서는 웹/API 서버를 먼저 만들지 않는다.

---

## 2. 초기 Python 역할

Python은 다음 책임을 맡는다.

```text
- source_registry 기반 공식 소스 요구사항 확인
- 공식 API/RSS/웹페이지 수집
- raw_data 저장
- raw_data와 analysis_input 기반 evidence_pack 생성
- LLM API 호출
- analysis_output 생성
- structured_briefing 생성
- quality_review 생성
- Telegram preview 렌더링
- Telegram send manifest 생성
- 로컬 파일 저장
```

---

## 3. 실행 형태

초기 실행 형태는 CLI다.

예상 명령 구조:

```text
python -m market_briefing run --briefing-type morning_intraday_briefing --as-of 2026-06-03T10:30:00+09:00
python -m market_briefing validate --input fixtures/intraday_sample_input.json
python -m market_briefing render --structured samples/expected/structured_briefing.sample.json
python -m market_briefing source-plan --briefing-type afternoon_intraday_briefing
python -m market_briefing collect-sources --briefing-type after_hours_briefing --as-of-kst "2026-06-03 20:20"
python -m market_briefing automation-plan --date-kst 2026-06-03
python -m market_briefing automation-plan --date-kst 2026-06-03 --llm-mode live --due-only
python -m market_briefing send-telegram --run-dir outputs/YYYY-MM-DD/briefing_type --mode dry_run
```

실제 명령 이름과 패키지 구조는 첫 코드 PR에서 확정한다.  
단, CLI 우선 원칙은 유지한다.

---

## 4. 저장 전략

초기 CLI는 로컬 파일 우선이다.

```text
outputs/
  YYYY-MM-DD/
    briefing_type/
      collection_manifest.json
      raw_data/
        {source_id}.json
      evidence_pack.json
      analysis_output.json
      structured_briefing.json
      quality_review.json
      telegram_preview.txt
      telegram_send_manifest.json
      run_metadata.json
    automation/
      automation_plan.json
```

운영 단계 확장:

```text
GCS: raw_data, evidence_pack, generated outputs, PDF, Telegram preview/send manifest archive
Firestore: run status, quality_score, delivery_decision, dispatch_status, source_health, error state
```

---

## 5. 검증 도구

JSON Schema 검증은 Python 표준 구현에서 `jsonschema` 계열 라이브러리를 사용한다.

코딩 전 기준:

```text
- 모든 schema JSON 파싱
- 정상 expected sample의 schema validation 통과
- 의도된 실패 케이스의 Quality Gate 결과 확인
```

라이브러리 선택은 첫 코드 PR에서 lock 파일과 함께 확정한다.

---

## 6. 향후 Web 확장

관리자 대시보드 단계에서 다음을 추가할 수 있다.

```text
- TypeScript
- React 또는 Next.js
- API 서버 또는 Cloud Run service
- Firestore 기반 run history
- GCS output viewer
```

대시보드는 초기 CLI 엔진을 대체하지 않는다.  
대시보드는 실행 결과를 검토하고 운영 상태를 관리하는 계층으로 둔다.
