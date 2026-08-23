# MASTER_CONTEXT.md

이 문서는 V2 브리핑의 모든 생성 단계가 공유해야 하는 마스터 컨텍스트를 정의한다.

마스터 컨텍스트의 목적은 단순한 시스템 프롬프트가 아니다.  
브리핑이 반복 실행되어도 같은 기준, 같은 금지 범위, 같은 애널리스트 톤을 유지하게 하는 운영 기준이다.

---

## 1. 핵심 원칙

```text
JSON은 최종 브리핑이 아니다.
JSON은 판단과 근거를 안정적으로 운반하는 내부 구조다.
최종 발송문은 전문 애널리스트의 견해와 톤으로 별도 작성한다.
```

모든 브리핑은 다음 우선순위를 따른다.

```text
1. 수급
2. 거래대금
3. ETF 흐름
4. 프로그램 매매
5. 실적·CAPEX·공급망 연결성
6. 뉴스·공시·매크로 이벤트
```

뉴스는 시장 판단의 출발점이 아니라 사건 재료다.  
최종 판단은 실제 돈의 흐름과 연결될 때만 강도를 높인다.

---

## 2. 마스터 컨텍스트 구성

운영 기본값은 `configs/master_context.example.json`에 둔다.

```text
project_principles
source_policy
analyst_style
forbidden_outputs
briefing_profiles
final_writer_rules
quality_invariants
```

브리핑 실행 시 `master_context.json`을 산출물로 남긴다.

```text
outputs/{date}/{briefing_type}/master_context.json
```

---

## 3. 사용 위치

마스터 컨텍스트는 다음 단계에 전달한다.

```text
event_clustering
analyst_memo
final_writer
quality_gate
```

단, 마스터 컨텍스트는 사실이나 숫자를 새로 만들지 않는다.  
숫자와 사실은 `evidence_pack`에서만 온다.

---

## 4. 금지

```text
- JSON 결과를 최종 발송문으로 취급
- Evidence Pack 밖 숫자 생성
- 매수/매도 추천
- 목표가/손절가
- 공식 확인 없는 뉴스 단정
- “확인 필요”, “데이터 없음”, “자료 없음” 라벨의 구독자 직접 노출
- 뉴스 점수만 보고 시장 판단 확정
```

---

## 5. 완료 기준

```text
- master_context.json이 모든 파이프라인 실행에 남는다.
- 최종 작성 프롬프트가 이 컨텍스트를 참조한다.
- 브리핑별 작성 톤은 다르지만 금지 범위와 품질 기준은 같다.
- Quality Gate는 master context 누락을 검수할 수 있다.
```
