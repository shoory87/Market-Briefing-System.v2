from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .automation import AutomationSchedule
from .errors import MarketBriefingError
from .jsonio import load_json_file, write_json_file
from .paths import output_date_from_as_of
from .source_dataset_mapping import SourceDatasetMapping, apply_dataset_mapping
from .source_collection import merge_raw_snapshots


PROMOTED_INPUT_STAGE = "phase7_collection_promoted_input"
PROMOTED_INPUT_FILENAME = "briefing_input.json"


class CollectionPromotionError(MarketBriefingError):
    """Raised when a collection run cannot be promoted to briefing input."""


@dataclass(frozen=True)
class CollectionPromotionResult:
    input_path: Path
    briefing_input: dict[str, Any]


def promote_collection_run(
    *,
    run_dir: Path,
    schedule: AutomationSchedule,
    output_path: Path | None = None,
    dataset_mapping: SourceDatasetMapping | None = None,
) -> CollectionPromotionResult:
    manifest_path = run_dir / "collection_manifest.json"
    if not manifest_path.exists():
        raise CollectionPromotionError(f"Missing collection manifest: {manifest_path}")
    manifest = load_json_file(manifest_path)
    raw_data = _load_or_merge_raw_data(run_dir, manifest, dataset_mapping=dataset_mapping)
    briefing_input = build_briefing_input_from_collection(
        manifest=manifest,
        raw_data=raw_data,
        schedule=schedule,
        collection_manifest_path=manifest_path,
    )
    input_path = output_path or run_dir / PROMOTED_INPUT_FILENAME
    write_json_file(input_path, briefing_input)
    return CollectionPromotionResult(input_path=input_path, briefing_input=briefing_input)


def build_briefing_input_from_collection(
    *,
    manifest: dict[str, Any],
    raw_data: dict[str, Any],
    schedule: AutomationSchedule,
    collection_manifest_path: Path,
) -> dict[str, Any]:
    briefing_type = str(manifest.get("briefing_type", ""))
    if not briefing_type:
        raise CollectionPromotionError("collection_manifest.briefing_type is required")
    job = schedule.jobs_for_briefing(briefing_type)[0]
    as_of_kst = str(manifest.get("as_of_kst", ""))
    if not as_of_kst:
        raise CollectionPromotionError("collection_manifest.as_of_kst is required")

    normalized_raw_data = normalize_raw_data_for_briefing(raw_data)
    source_health = manifest.get("source_health", {})
    if not isinstance(source_health, dict):
        source_health = {}

    return {
        "fixture_id": f"collection_promoted_{briefing_type}_{_compact_timestamp(as_of_kst)}",
        "input_stage": PROMOTED_INPUT_STAGE,
        "as_of_kst": as_of_kst,
        "briefing_type": briefing_type,
        "timezone": str(manifest.get("timezone", schedule.timezone)),
        "delivery_schedule": _delivery_schedule(
            job=job,
            as_of_kst=as_of_kst,
            raw_data=normalized_raw_data,
        ),
        "raw_data": normalized_raw_data,
        "analysis_input": build_analysis_input_from_collection(
            briefing_type=briefing_type,
            raw_data=normalized_raw_data,
            source_health=source_health,
        ),
        "expected_evidence_pack": {},
        "source_health": source_health,
        "collection_manifest_path": _projectish_path(collection_manifest_path),
    "collection_summary": {
            "collector_mode": str(manifest.get("collector_mode", "planned")),
            "network_execution": str(manifest.get("network_execution", "not_executed")),
            "source_count": int(manifest.get("source_count", 0)),
            "status_counts": _status_counts(source_health),
            "promoted_input_policy": "No facts or numbers are inferred while promoting collection artifacts.",
            "dataset_mapping_stage": _mapping_stage(normalized_raw_data),
        },
    }


def normalize_raw_data_for_briefing(raw_data: dict[str, Any]) -> dict[str, Any]:
    market_snapshot = _dict(raw_data.get("market_snapshot"))
    liquidity_snapshot = _dict(raw_data.get("liquidity_snapshot"))
    normalized = {
        "market_snapshot": {
            "kospi": _dict(market_snapshot.get("kospi")),
            "kosdaq": _dict(market_snapshot.get("kosdaq")),
            "total_trading_value_krw": market_snapshot.get("total_trading_value_krw"),
            "market_character_candidate": str(
                market_snapshot.get("market_character_candidate", "")
            ),
            "stock_quotes": _list(market_snapshot.get("stock_quotes")),
            "listed_companies": _list(market_snapshot.get("listed_companies")),
            "records": _list(market_snapshot.get("records")),
        },
        "turnover_top": _list(raw_data.get("turnover_top")),
        "liquidity_snapshot": {
            "foreign_flow": _dict(liquidity_snapshot.get("foreign_flow")),
            "institution_flow": _dict(liquidity_snapshot.get("institution_flow")),
            "individual_flow": _dict(liquidity_snapshot.get("individual_flow")),
            "financial_investment_flow": _dict(
                liquidity_snapshot.get("financial_investment_flow")
            ),
            "fund_flow": _dict(liquidity_snapshot.get("fund_flow")),
            "foreign_institution_overlap": _list(
                liquidity_snapshot.get("foreign_institution_overlap")
            ),
            "program_trade": _dict(liquidity_snapshot.get("program_trade")),
            "etf_theme_flows": _list(liquidity_snapshot.get("etf_theme_flows")),
            "records": _list(liquidity_snapshot.get("records")),
        },
        "events": _list(raw_data.get("events")),
        "macro_snapshot": _dict(raw_data.get("macro_snapshot")),
        "after_hours_snapshot": _dict(raw_data.get("after_hours_snapshot")),
        "stock_daily": _list(raw_data.get("stock_daily")),
        "etf_flows": _list(raw_data.get("etf_flows")),
        "mapping_metadata": _dict(raw_data.get("mapping_metadata")),
    }
    normalized["macro_snapshot"].setdefault("records", [])
    normalized["after_hours_snapshot"].setdefault("records", [])
    return normalized


def build_analysis_input_from_collection(
    *,
    briefing_type: str,
    raw_data: dict[str, Any],
    source_health: dict[str, Any],
) -> dict[str, Any]:
    collected_sources = [
        source_id
        for source_id, health in source_health.items()
        if isinstance(health, dict) and health.get("status") == "collected"
    ]
    source_risks = [
        f"{source_id}:{health.get('status')}"
        for source_id, health in source_health.items()
        if isinstance(health, dict) and health.get("status") != "collected"
    ]
    market_records = _list(_dict(raw_data.get("market_snapshot")).get("records"))
    liquidity_records = _list(_dict(raw_data.get("liquidity_snapshot")).get("records"))
    macro_records = _list(_dict(raw_data.get("macro_snapshot")).get("records"))
    events = _list(raw_data.get("events"))

    return {
        "market_context": {
            "market_character_candidate": _market_character_candidate(
                briefing_type=briefing_type,
                market_records=market_records,
                liquidity_records=liquidity_records,
                events=events,
            ),
            "dominant_sectors": [],
            "weak_sectors": [],
            "macro_pressure": _metric_ids(macro_records),
            "collected_sources": collected_sources,
        },
        "liquidity_context": {
            "foreign_flow_view": "공식 수집 record의 수급 항목을 근거로 외국인 흐름을 판단한다.",
            "institution_flow_view": "공식 수집 record의 수급 항목을 근거로 기관 흐름을 판단한다.",
            "overlap_view": "외국인과 기관의 동시 관심 여부는 개별 source record가 제공하는 종목 단위 근거로만 판단한다.",
            "program_trade_view": "프로그램 매매 판단은 KRX 계열 공식 source record가 있을 때만 확정한다.",
            "etf_flow_view": "ETF와 테마 흐름은 KRX/공식 source record가 있을 때만 확정한다.",
        },
        "industry_context": {
            "event_count": len(events),
            "macro_record_count": len(macro_records),
        },
        "risk_context": {
            "macro_risks": _metric_ids(macro_records),
            "sector_risks": [],
            "source_risks": source_risks,
        },
    }


def _load_or_merge_raw_data(
    run_dir: Path,
    manifest: dict[str, Any],
    *,
    dataset_mapping: SourceDatasetMapping | None = None,
) -> dict[str, Any]:
    candidate_path = run_dir / "raw_data_candidate.json"
    if candidate_path.exists():
        return apply_dataset_mapping(load_json_file(candidate_path), dataset_mapping)

    snapshots: list[dict[str, Any]] = []
    for source in manifest.get("sources", []):
        if not isinstance(source, dict):
            continue
        raw_path = run_dir / str(source.get("raw_snapshot_path", ""))
        if raw_path.exists():
            snapshots.append(load_json_file(raw_path))
    return merge_raw_snapshots(snapshots, dataset_mapping=dataset_mapping)


def _delivery_schedule(
    *,
    job: dict[str, Any],
    as_of_kst: str,
    raw_data: dict[str, Any],
) -> dict[str, Any]:
    date_kst = output_date_from_as_of(as_of_kst)
    schedule_type = (
        "non_regular"
        if job.get("delivery_mode") == "conditional_send"
        else "regular"
    )
    schedule = {
        "send_at_kst": f"{date_kst} {job['send_time_kst']}",
        "data_cutoff_kst": as_of_kst,
        "cutoff_rule": "send_at_kst - 10m",
        "schedule_type": schedule_type,
        "delivery_required": job.get("delivery_mode") == "fixed_send",
        "quality_gate_mode": (
            "gate_then_send" if schedule_type == "non_regular" else "repair_then_send"
        ),
    }
    if schedule_type == "non_regular":
        trigger = _conditional_trigger(raw_data)
        if trigger:
            schedule["conditional_trigger"] = trigger
        else:
            schedule["conditional_trigger"] = None
    return schedule


def _conditional_trigger(raw_data: dict[str, Any]) -> str | None:
    confirmed_events = [
        event
        for event in _list(raw_data.get("events"))
        if isinstance(event, dict)
        and str(event.get("headline", "")).strip()
        and event.get("verification_status") == "confirmed"
    ]
    if confirmed_events:
        return "Confirmed post-market event record collected"
    after_hours_records = [
        record
        for record in _list(_dict(raw_data.get("after_hours_snapshot")).get("records"))
        if isinstance(record, dict)
        and str(record.get("record_type", "")) != "official_webpage_snapshot"
    ]
    if after_hours_records:
        return "After-hours market detail record collected"
    return None


def _status_counts(source_health: dict[str, Any]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for health in source_health.values():
        if not isinstance(health, dict):
            continue
        status = str(health.get("status", "unknown"))
        counts[status] = counts.get(status, 0) + 1
    return counts


def _market_character_candidate(
    *,
    briefing_type: str,
    market_records: list[Any],
    liquidity_records: list[Any],
    events: list[Any],
) -> str:
    if "intraday" in briefing_type or briefing_type in {"afternoon_briefing", "closing_briefing"}:
        if liquidity_records or market_records:
            return "공식 시장·수급 source record 기반 흐름 점검 장세"
        return "수급 확인을 우선하는 장중 점검 장세"
    if events:
        return "공식 이벤트와 매크로 변수를 한국장 수급 반응으로 연결하는 장세"
    return "공식 source record를 우선 확인하는 브리핑 입력"


def _metric_ids(records: list[Any]) -> list[str]:
    result: list[str] = []
    for record in records:
        if not isinstance(record, dict):
            continue
        metric_id = str(record.get("metric_id", "")).strip()
        if metric_id and metric_id not in result:
            result.append(metric_id)
    return result


def _projectish_path(path: Path) -> str:
    return path.as_posix()


def _mapping_stage(raw_data: dict[str, Any]) -> str:
    metadata = _dict(raw_data.get("mapping_metadata"))
    return str(metadata.get("mapping_stage", "not_applied"))


def _compact_timestamp(value: str) -> str:
    return (
        value.replace("-", "")
        .replace(":", "")
        .replace(" ", "_")
        .replace("T", "_")
    )


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []
