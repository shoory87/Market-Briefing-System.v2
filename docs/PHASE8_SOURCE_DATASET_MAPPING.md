# PHASE8_SOURCE_DATASET_MAPPING.md

이 문서는 Phase 8 source별 세부 데이터셋 매핑 고도화 기준을 정의한다.

## 1. 목표

Phase 8의 목표는 collector가 만든 provider별 `records`를 브리핑 파이프라인이 바로 해석할 수 있는 `raw_data` 세부 필드로 승격하는 것이다.

```text
raw source records
→ source dataset mapping
→ market_snapshot / liquidity_snapshot / macro_snapshot / after_hours_snapshot
→ evidence_pack
→ event_clusters
→ analyst_memo
→ final_briefing
```

이 단계에서도 새 사실이나 숫자를 만들지 않는다.  
오직 provider 응답 record 안에 명시적으로 들어온 필드만 승격한다.

## 2. 설정

기본 설정 파일:

```text
configs/source_dataset_mapping.example.json
```

스키마 버전:

```text
source_dataset_mapping.v1
```

매핑 정책:

```text
explicit_fields_only
```

## 3. 대상 소스

| source_id | 주요 승격 대상 |
|---|---|
| `dart_disclosures` | `raw_data.events` |
| `naver_news_search` | `raw_data.events`, `needs_confirmation` 유지 |
| `official_news_rss` | `raw_data.events` |
| `domestic_major_news_rss` | `raw_data.events`, `needs_confirmation` 유지 |
| `global_high_trust_news_rss` | `raw_data.events`, `needs_confirmation` 유지 |
| `google_news_rss` | `raw_data.events`, 사건 발견 및 클러스터링 전용 |
| `licensed_news_feeds` | 계약 전에는 `licensed_required`, record 승격 없음 |
| `krx_market_snapshot` | `raw_data.market_snapshot.kospi/kosdaq`, `turnover_top` |
| `krx_investor_flow` | `raw_data.liquidity_snapshot.foreign_flow/institution_flow` |
| `krx_program_trade` | `raw_data.liquidity_snapshot.program_trade` |
| `krx_etf_theme_flow` | `raw_data.liquidity_snapshot.etf_theme_flows` |
| `nxt_after_hours_delayed` | `raw_data.after_hours_snapshot.quotes/triggers` |
| `kis_market_quote` | `raw_data.market_snapshot.stock_quotes` |
| `fred_macro` | `raw_data.macro_snapshot.metrics/rates/fx/commodities` |
| `bls_macro` | `raw_data.macro_snapshot.metrics/economic_indicators` |
| `alpha_vantage_global` | `raw_data.macro_snapshot.global_quotes/fx` |
| `bok_ecos` | `raw_data.macro_snapshot.metrics` |
| `data_go_kr_market_data` | endpoint별 explicit field 매핑 후보 |

## 4. CLI

`collect-sources`는 기본 매핑 설정을 자동 적용한다.

```powershell
python -m market_briefing collect-sources --briefing-type morning_intraday_briefing
```

명시적으로 다른 매핑 파일을 사용할 수 있다.

```powershell
python -m market_briefing collect-sources --briefing-type morning_intraday_briefing --dataset-mapping configs/source_dataset_mapping.example.json
python -m market_briefing promote-collection --collection-dir outputs/2026-06-03/morning_intraday_briefing --dataset-mapping configs/source_dataset_mapping.example.json
```

collector secret 준비 상태는 값 노출 없이 확인한다.

```powershell
python -m market_briefing collector-secrets --briefing-type morning_intraday_briefing --env-file .env
python -m market_briefing collector-secrets --briefing-type morning_briefing --env-file .env
```

## 5. 산출물

매핑 적용 결과는 `raw_data.mapping_metadata`와 `collection_summary.dataset_mapping_stage`에 남긴다.

```json
{
  "mapping_metadata": {
    "schema_version": "source_dataset_mapping.v1",
    "mapping_stage": "phase8_source_dataset_mapping",
    "mapped_record_count": 0,
    "unmapped_record_count": 0,
    "applied_sources": []
  }
}
```

공식 웹페이지 availability snapshot은 수집 성공 기록으로는 남기지만, 숫자 필드로 승격하지 않는다.

## 6. secret 원칙

- 실제 API 키와 토큰은 `.env`, GitHub Secrets, GCP Secret Manager에만 둔다.
- CLI는 secret 값 자체를 출력하지 않는다.
- `collector-secrets`는 required key 이름과 `ready/missing_secret` 상태만 출력한다.
- `.env`, `.env.*`, `outputs/`는 커밋하지 않는다.

## 7. 검수 기준

```powershell
python -m unittest
python -m market_briefing validate-samples
python -m market_briefing eval-report
```

추가 검수:

```text
- KIS market_quote가 market_snapshot.stock_quotes로 승격된다.
- FRED/Alpha/BLS/ECOS macro record가 macro_snapshot.metrics로 승격된다.
- KRX investor/program synthetic record가 liquidity_snapshot으로 승격된다.
- official_webpage_snapshot만으로 숫자를 만들지 않는다.
- source_dataset_mapping.example.json이 validate-samples 대상에 포함된다.
```
