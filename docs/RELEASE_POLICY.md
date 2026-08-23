# RELEASE_POLICY.md

이 문서는 릴리즈와 버전 관리 기준을 정의한다.

---

## 1. 버전 기준

초기 개발 중에는 `0.y.z` 버전을 사용한다.

```text
MAJOR: 공개 계약의 호환되지 않는 변경
MINOR: 하위 호환되는 기능 또는 브리핑 유형 추가
PATCH: 하위 호환되는 수정, 문서 보강, 테스트 보강
```

V1 공개 API가 확정되기 전까지 `1.0.0`을 사용하지 않는다.

---

## 2. 릴리즈 단위

좋은 릴리즈는 다음을 만족한다.

```text
- 변경 목적이 명확하다.
- schema 변경 여부가 기록되어 있다.
- Quality Gate 변경 여부가 기록되어 있다.
- 브리핑 출력 영향이 기록되어 있다.
- 마이그레이션 또는 호환성 영향이 기록되어 있다.
```

---

## 3. 변경 기록

변경 기록은 `docs/CHANGELOG.md`에 남긴다.

카테고리:

```text
Added
Changed
Deprecated
Removed
Fixed
Security
```

---

## 4. 릴리즈 전 체크리스트

```text
[ ] 모든 JSON Schema가 파싱된다.
[ ] README/AGENTS 문서 링크가 유효하다.
[ ] Markdown code fence가 균형을 이룬다.
[ ] Quality Gate 기준이 최신이다.
[ ] CHANGELOG가 갱신되었다.
[ ] DECISIONS 또는 ADR이 필요한 변경은 기록되었다.
```
