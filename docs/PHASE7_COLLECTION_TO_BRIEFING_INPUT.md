# PHASE7_COLLECTION_TO_BRIEFING_INPUT.md

이 문서는 Phase 6 수집 산출물을 정식 브리핑 입력으로 승격하는 기준을 정의한다.

## 1. 목표

수집 run directory의 후보 산출물을 기존 브리핑 파이프라인이 바로 실행할 수 있는 `briefing_input.json`으로 승격한다.

```text
collection_manifest.json
raw_data/{source_id}.json
raw_data_candidate.json
→ briefing_input.json
→ python -m market_briefing run --input briefing_input.json
```

## 2. 산출물

정식 승격 산출물:

```text
briefing_input.json
```

`briefing_input.json`은 기존 fixture 입력 계약과 같은 필수 필드를 가진다.

```text
fixture_id
input_stage
as_of_kst
briefing_type
timezone
delivery_schedule
raw_data
analysis_input
expected_evidence_pack
source_health
collection_manifest_path
collection_summary
```

`input_stage`는 다음으로 고정한다.

```text
phase7_collection_promoted_input
```

## 3. CLI

`collect-sources`는 raw snapshot을 만들 때 `briefing_input.json`도 함께 생성한다.

```powershell
python -m market_briefing collect-sources --briefing-type morning_intraday_briefing --as-of-kst "2026-06-03 10:30"
python -m market_briefing run --input "outputs/2026-06-03/morning_intraday_briefing/briefing_input.json" --llm-mode sample
```

이미 존재하는 collection run은 별도 명령으로 다시 승격할 수 있다.

```powershell
python -m market_briefing promote-collection --collection-dir "outputs/2026-06-03/morning_intraday_briefing"
```

## 4. 승격 규칙

- 새 사실이나 숫자를 만들지 않는다.
- `raw_data_candidate.json`이 있으면 이를 우선 사용한다.
- 없으면 `collection_manifest.json`의 `raw_snapshot_path`를 읽어 병합한다.
- `delivery_schedule`은 `configs/automation_schedule.example.json`의 브리핑별 발송 기준으로 채운다.
- 정규 브리핑은 `schedule_type=regular`, `quality_gate_mode=repair_then_send`로 둔다.
- 시간외 브리핑은 `schedule_type=non_regular`, `quality_gate_mode=gate_then_send`로 둔다.
- 시간외 `conditional_trigger`는 실제 이벤트 record 또는 시간외 세부 record가 있을 때만 채운다.
- `expected_evidence_pack`은 동적 수집 입력에서는 빈 객체로 둔다. 따라서 자동화 run에서는 `--require-evidence-match`를 쓰지 않는다.

## 5. 자동화 연결

`automation-plan`의 run 명령은 샘플 fixture가 아니라 승격된 입력을 사용한다.

```text
python -m market_briefing collect-sources ...
python -m market_briefing run --input ".../briefing_input.json" ...
```

collector 실행 모드는 LLM 실행 모드와 별도로 지정한다.

```powershell
python -m market_briefing automation-plan --date-kst 2026-06-03 --collector-mode live --llm-mode live
```

자동화 plan의 첫 명령은 `--collector-mode planned|live`를 포함하고, 두 번째 명령은 `briefing_input.json`을 입력으로 사용한다.

## 6. 검수 기준

```powershell
python -m unittest
python -m market_briefing validate-samples
python -m market_briefing eval-report
```

추가 검수:

```text
- collect-sources가 briefing_input.json을 생성한다.
- promote-collection이 기존 collection run을 다시 승격한다.
- run CLI가 briefing_input.json을 입력으로 받아 파이프라인을 실행한다.
- evidence-pack schema는 collector source_health 객체를 허용한다.
- 자동화 plan의 run command는 briefing_input.json을 사용한다.
- 자동화 plan은 collector_mode와 llm_mode를 별도로 기록한다.
```
