from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .collectors import (
    LIVE_COLLECTION_STAGE,
    CollectorContext,
    collector_for_source,
    record_group_for_source,
)
from .config import RuntimeConfig
from .evidence_pack import generate_evidence_pack
from .event_clustering import build_event_clusters
from .fixture import FixtureInput
from .jsonio import write_json_file
from .paths import build_run_dir
from .source_dataset_mapping import SourceDatasetMapping, apply_dataset_mapping
from .source_registry import SourceRegistry
from .time_utils import now_kst


COLLECTION_MANIFEST_SCHEMA_VERSION = "collection_manifest.v1"
RAW_SOURCE_SNAPSHOT_SCHEMA_VERSION = "raw_source_snapshot.v1"
COLLECTION_STAGE = "phase3_local_skeleton"
COLLECTOR_MODES = {"planned", "live"}


@dataclass(frozen=True)
class CollectionResult:
    run_dir: Path
    manifest_path: Path
    raw_snapshot_paths: list[Path]
    manifest: dict[str, Any]
    candidate_paths: dict[str, Path] = field(default_factory=dict)


def default_as_of_kst(timezone: str = "Asia/Seoul") -> str:
    return now_kst(timezone).strftime("%Y-%m-%d %H:%M")


def build_collection_manifest(
    *,
    registry: SourceRegistry,
    briefing_type: str,
    as_of_kst: str,
    run_dir: Path,
    write_raw_stubs: bool = True,
    collector_mode: str = "planned",
    source_results: dict[str, Any] | None = None,
) -> dict[str, Any]:
    _validate_collector_mode(collector_mode)
    sources = registry.sources_for_briefing(briefing_type)
    source_entries = [
        _source_manifest_entry(
            source=source,
            run_dir=run_dir,
            write_raw_stubs=write_raw_stubs,
            collector_mode=collector_mode,
            source_result=(source_results or {}).get(str(source["source_id"])),
        )
        for source in sources
    ]
    collection_stage = _collection_stage(collector_mode)

    return {
        "schema_version": COLLECTION_MANIFEST_SCHEMA_VERSION,
        "collection_stage": collection_stage,
        "briefing_type": briefing_type,
        "as_of_kst": as_of_kst,
        "timezone": registry.data["timezone"],
        "cutoff_rule": registry.data["default_cutoff_rule"],
        "mode": "local_file_first",
        "collector_mode": collector_mode,
        "network_execution": _network_execution(collector_mode, write_raw_stubs),
        "source_count": len(source_entries),
        "sources": source_entries,
        "output_keys": registry.output_keys_for_briefing(briefing_type),
        "source_health": _collection_source_health(source_entries),
        "pipeline_candidate_paths": _pipeline_candidate_paths(write_raw_stubs),
    }


def write_collection_skeleton(
    *,
    registry: SourceRegistry,
    briefing_type: str,
    as_of_kst: str,
    output_dir: Path,
    write_raw_stubs: bool = True,
    collector_mode: str = "planned",
    runtime: RuntimeConfig | None = None,
    dataset_mapping: SourceDatasetMapping | None = None,
) -> CollectionResult:
    _validate_collector_mode(collector_mode)
    run_dir = build_run_dir(output_dir, as_of_kst, briefing_type)
    source_results: dict[str, Any] = {}
    if write_raw_stubs and collector_mode == "live":
        if runtime is None:
            raise ValueError("runtime is required for collector_mode=live")
        source_results = collect_live_sources(
            registry=registry,
            briefing_type=briefing_type,
            as_of_kst=as_of_kst,
            runtime=runtime,
        )

    manifest = build_collection_manifest(
        registry=registry,
        briefing_type=briefing_type,
        as_of_kst=as_of_kst,
        run_dir=run_dir,
        write_raw_stubs=write_raw_stubs,
        collector_mode=collector_mode,
        source_results=source_results,
    )
    manifest_path = run_dir / "collection_manifest.json"
    write_json_file(manifest_path, manifest)

    raw_paths: list[Path] = []
    raw_snapshots: list[dict[str, Any]] = []
    candidate_paths: dict[str, Path] = {}
    if write_raw_stubs:
        for source_entry in manifest["sources"]:
            raw_path = run_dir / source_entry["raw_snapshot_path"]
            snapshot = build_raw_source_snapshot(
                source_entry=source_entry,
                briefing_type=briefing_type,
                as_of_kst=as_of_kst,
                source_result=source_results.get(str(source_entry["source_id"])),
            )
            write_json_file(raw_path, snapshot)
            raw_paths.append(raw_path)
            raw_snapshots.append(snapshot)
        candidate_paths = write_collection_pipeline_candidates(
            run_dir=run_dir,
            manifest=manifest,
            raw_snapshots=raw_snapshots,
            dataset_mapping=dataset_mapping,
        )

    return CollectionResult(
        run_dir=run_dir,
        manifest_path=manifest_path,
        raw_snapshot_paths=raw_paths,
        manifest=manifest,
        candidate_paths=candidate_paths,
    )


def build_raw_source_snapshot(
    *,
    source_entry: dict[str, Any],
    briefing_type: str,
    as_of_kst: str,
    source_result: Any | None = None,
) -> dict[str, Any]:
    record_group = str(
        getattr(source_result, "record_group", "")
        or source_entry.get("record_group")
        or "records"
    )
    records = list(getattr(source_result, "records", []))
    status = str(getattr(source_result, "status", source_entry.get("status", "planned")))
    notes = list(getattr(source_result, "notes", []))
    if not notes:
        notes = [
            "Phase 3 local skeleton only. Official API/RSS/webpage connector execution is not enabled in this step.",
            "Do not infer missing facts or numbers from this placeholder snapshot.",
        ]
    return {
        "schema_version": RAW_SOURCE_SNAPSHOT_SCHEMA_VERSION,
        "collection_stage": source_entry.get("collection_stage", COLLECTION_STAGE),
        "briefing_type": briefing_type,
        "as_of_kst": as_of_kst,
        "source_id": source_entry["source_id"],
        "source_tier": source_entry["source_tier"],
        "access_method": source_entry["access_method"],
        "url": source_entry.get("url", ""),
        "collector_mode": source_entry.get("collector_mode", "planned"),
        "status": status,
        "collected_at_kst": as_of_kst if status == "collected" else None,
        "output_keys": source_entry["output_keys"],
        "record_group": record_group,
        "records": records,
        "raw_data": {record_group: records},
        "notes": notes,
        "error_code": getattr(source_result, "error_code", None),
        "error_message": getattr(source_result, "error_message", None),
    }


def collect_live_sources(
    *,
    registry: SourceRegistry,
    briefing_type: str,
    as_of_kst: str,
    runtime: RuntimeConfig,
) -> dict[str, Any]:
    results: dict[str, Any] = {}
    for source in registry.sources_for_briefing(briefing_type):
        context = CollectorContext(
            source=source,
            briefing_type=briefing_type,
            as_of_kst=as_of_kst,
            runtime=runtime,
        )
        collector = collector_for_source(source)
        results[str(source["source_id"])] = collector.collect(context)
    return results


def write_collection_pipeline_candidates(
    *,
    run_dir: Path,
    manifest: dict[str, Any],
    raw_snapshots: list[dict[str, Any]],
    dataset_mapping: SourceDatasetMapping | None = None,
) -> dict[str, Path]:
    raw_data = merge_raw_snapshots(raw_snapshots, dataset_mapping=dataset_mapping)
    fixture_data = {
        "fixture_id": f"collected_{manifest['briefing_type']}",
        "as_of_kst": manifest["as_of_kst"],
        "briefing_type": manifest["briefing_type"],
        "timezone": manifest["timezone"],
        "delivery_schedule": {
            "cutoff_rule": manifest["cutoff_rule"],
        },
        "raw_data": raw_data,
        "source_health": manifest["source_health"],
        "analysis_input": {},
        "expected_evidence_pack": {},
    }
    fixture = FixtureInput(
        path=run_dir / "collected_fixture_candidate.json",
        data=fixture_data,
    )
    evidence_pack = generate_evidence_pack(fixture)
    event_clusters = build_event_clusters(fixture=fixture, evidence_pack=evidence_pack)

    paths = {
        "raw_data_candidate": run_dir / "raw_data_candidate.json",
        "collected_fixture_candidate": run_dir / "collected_fixture_candidate.json",
        "evidence_pack": run_dir / "evidence_pack.json",
        "event_clusters": run_dir / "event_clusters.json",
    }
    write_json_file(paths["raw_data_candidate"], raw_data)
    write_json_file(paths["collected_fixture_candidate"], fixture_data)
    write_json_file(paths["evidence_pack"], evidence_pack)
    write_json_file(paths["event_clusters"], event_clusters)
    return paths


def merge_raw_snapshots(
    raw_snapshots: list[dict[str, Any]],
    *,
    dataset_mapping: SourceDatasetMapping | None = None,
) -> dict[str, Any]:
    raw_data: dict[str, Any] = {
        "events": [],
        "market_snapshot": {"records": []},
        "liquidity_snapshot": {"records": []},
        "after_hours_snapshot": {"records": []},
        "macro_snapshot": {"records": []},
    }
    for snapshot in raw_snapshots:
        group = str(snapshot.get("record_group", "records"))
        records = snapshot.get("records", [])
        if not isinstance(records, list):
            continue
        if group == "events":
            for record in records:
                if not isinstance(record, dict):
                    continue
                normalized = dict(record)
                normalized.setdefault("event_id", normalized.get("record_id", ""))
                raw_data["events"].append(normalized)
        elif group in {"market_snapshot", "liquidity_snapshot", "after_hours_snapshot", "macro_snapshot"}:
            raw_data[group]["records"].extend(record for record in records if isinstance(record, dict))
        else:
            raw_data.setdefault(group, {"records": []})
            if isinstance(raw_data[group], dict):
                raw_data[group].setdefault("records", [])
                raw_data[group]["records"].extend(record for record in records if isinstance(record, dict))
    return apply_dataset_mapping(raw_data, dataset_mapping)


def _source_manifest_entry(
    *,
    source: dict[str, Any],
    run_dir: Path,
    write_raw_stubs: bool,
    collector_mode: str = "planned",
    source_result: Any | None = None,
) -> dict[str, Any]:
    source_id = str(source["source_id"])
    raw_path = Path("raw_data") / f"{source_id}.json"
    status = str(getattr(source_result, "status", "planned"))
    collection_stage = _collection_stage(collector_mode)
    entry = {
        "source_id": source_id,
        "name": source["name"],
        "source_tier": source["source_tier"],
        "access_method": source["access_method"],
        "url": source.get("url", ""),
        "registry_collector_stage": source["collector_stage"],
        "collection_stage": collection_stage,
        "collector_mode": collector_mode,
        "status": status,
        "output_keys": source["output_keys"],
        "record_group": getattr(source_result, "record_group", record_group_for_source(source)),
        "raw_snapshot_path": raw_path.as_posix(),
    }
    if source_result is not None:
        entry["record_count"] = len(getattr(source_result, "records", []))
        entry["notes"] = list(getattr(source_result, "notes", []))
        entry["error_code"] = getattr(source_result, "error_code", None)
    if write_raw_stubs:
        entry["raw_snapshot_expected"] = str((run_dir / raw_path).resolve())
    return entry


def _collection_source_health(
    source_entries: list[dict[str, Any]],
) -> dict[str, dict[str, str]]:
    return {
        str(source["source_id"]): {
            "status": str(source.get("status", "planned")),
            "source_tier": str(source["source_tier"]),
            "access_method": str(source["access_method"]),
            "collection_stage": str(source.get("collection_stage", COLLECTION_STAGE)),
            "collector_mode": str(source.get("collector_mode", "planned")),
            "record_group": str(source.get("record_group", "records")),
        }
        for source in source_entries
    }


def _collection_stage(collector_mode: str) -> str:
    return LIVE_COLLECTION_STAGE if collector_mode == "live" else COLLECTION_STAGE


def _network_execution(collector_mode: str, write_raw_stubs: bool) -> str:
    if collector_mode == "live" and write_raw_stubs:
        return "executed"
    if collector_mode == "live":
        return "skipped_plan_only"
    return "not_executed"


def _pipeline_candidate_paths(write_raw_stubs: bool) -> dict[str, str]:
    if not write_raw_stubs:
        return {}
    return {
        "raw_data_candidate": "raw_data_candidate.json",
        "collected_fixture_candidate": "collected_fixture_candidate.json",
        "evidence_pack": "evidence_pack.json",
        "event_clusters": "event_clusters.json",
    }


def _validate_collector_mode(collector_mode: str) -> None:
    if collector_mode not in COLLECTOR_MODES:
        raise ValueError(f"collector_mode must be one of: {', '.join(sorted(COLLECTOR_MODES))}")
