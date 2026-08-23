# DESIGN_REVIEW_CHECKLIST.md

이 문서는 구현 착수 전 설계 리뷰 체크리스트다.  
체크리스트를 통과하지 못하면 코딩을 시작하지 않는다.

---

## 1. 문제와 범위

```text
[x] 해결할 사용자 문제가 한 문장으로 설명된다.
[x] 포함 범위가 명확하다.
[x] 제외 범위가 명확하다.
[x] 작은 PR 단위로 나눌 수 있다.
[x] 자동 매매, 목표가, 손절가, 매수/매도 추천을 포함하지 않는다.
```

---

## 2. 데이터 계약

```text
[x] 입력 데이터 출처가 정의되어 있다.
[x] evidence_pack에 들어갈 사실과 needs_confirmation이 구분되어 있다.
[x] 입력에 없는 숫자를 생성하지 않는 검증 방식이 있다.
[x] source_refs가 Structured Briefing까지 전달된다.
```

---

## 3. 출력 계약

```text
[x] analyst_take 필수 필드가 정의되어 있다.
[x] narrative_blocks가 고정 문구가 아니라 자연 문장을 담는다.
[x] Telegram max_parts가 정의되어 있다.
[x] PDF/Web 확장 가능성을 해치지 않는다.
```

---

## 4. Quality Gate

```text
[x] BLOCK/WARN 조건이 정의되어 있다.
[x] 정규/비정규 발송 정책이 반영되어 있다.
[x] “확인 필요”, “데이터 없음” 라벨 직접 노출이 차단된다.
[x] template_like_output 감지가 가능하다.
[x] Quality Score 기준이 있다.
```

---

## 5. LLM 안전성

```text
[x] 외부 뉴스/공시/웹 텍스트가 시스템 지시를 덮어쓰지 못하게 설계되어 있다.
[x] LLM 출력은 schema와 Quality Gate를 통과해야 한다.
[x] 모델 실패와 fallback 기준이 있다.
[x] LLM에 쓰기/발송 권한을 직접 주지 않는다.
```

---

## 6. 테스트와 샘플

```text
[x] 정상 fixture가 있다.
[x] BLOCK 케이스 fixture가 있다.
[x] WARN 케이스 fixture가 있다.
[x] Telegram preview 검수 기준이 있다.
[x] 스키마 검증 방법이 있다.
```

---

## 7. Phase 0 리뷰 결과

```text
결론: 통과
기준: 전체 운영 브리핑 설계 완전 확정
다음 단계: Python CLI 기반 Phase 1 구현
```
