# OPERATING_MODEL.md

이 문서는 V2의 전체 운영 모델을 정의한다.

---

## 1. 운영 단계

```text
1. Python CLI
2. GitHub 저장/관리/리뷰
3. GCP Cloud Run + Scheduler
4. 관리자 대시보드
```

각 단계는 이전 단계의 파이프라인을 대체하지 않고 감싼다.

---

## 2. Python CLI 단계

목표:

```text
- 전체 파이프라인을 로컬에서 재현
- 실제 LLM API 호출 검증
- JSON Schema와 Quality Gate 검증
- Telegram Preview 생성
- Telegram dry_run manifest 생성
```

산출물:

```text
raw_data.json
evidence_pack.json
analysis_output.json
structured_briefing.json
quality_review.json
telegram_preview.txt
telegram_send_manifest.json
run_metadata.json
```

저장 위치:

```text
outputs/YYYY-MM-DD/briefing_type/
```

자동화 골격:

```text
python -m market_briefing automation-plan --date-kst YYYY-MM-DD
python -m market_briefing automation-plan --date-kst YYYY-MM-DD --llm-mode live --due-only
outputs/YYYY-MM-DD/automation/automation_plan.json
```

`automation_plan.json`은 market calendar 기준으로 `planned`와 `skipped_not_due`를 구분한다.  
`--llm-mode live`는 실행 계획의 LLM 모드를 live로 바꾸지만, 실제 Cloud Run Job 실행이나 Cloud Scheduler 등록은 하지 않는다.

---

## 3. GitHub 단계

목표:

```text
- 작은 PR 단위 개발
- 문서/스키마/fixture 동시 리뷰
- Quality Gate 회귀 테스트 관리
- 변경 이력과 ADR 유지
```

GitHub Flow는 절차 문서로 확정한다.  
실제 `git init`, 원격 연결, branch protection은 별도 작업에서 수행한다.

---

## 4. GCP 운영 단계

목표:

```text
- 정해진 발송 시간에 Cloud Scheduler가 Cloud Run Job 실행
- 공식 데이터 수집
- 실제 LLM API 호출
- Quality Gate 검증
- Telegram 발송 또는 preview/dry_run/archive 저장
```

저장:

```text
GCS: JSON/TXT/PDF 산출물
Firestore: run status, delivery_decision, dispatch_status, quality_score, source_health
```

---

## 5. 관리자 대시보드 단계

목표:

```text
- 브리핑 실행 이력 조회
- Quality Gate 결과 조회
- source_health 확인
- Telegram preview 확인
- 수동 재생성/보정 요청
```

대시보드는 초기 코딩 범위가 아니다.  
필요해지는 시점에 TypeScript/Web 스택을 추가할 수 있다.

---

## 6. 운영 정책

정규 브리핑:

```text
- 결방 없음
- BLOCK 발생 시 원문 발송 금지
- repair_then_send 또는 재생성
```

비정규 시간외:

```text
- 트리거 필요
- Quality Score >= 85
- unresolved BLOCK 없음
- 기준 미달 시 do_not_send
```
