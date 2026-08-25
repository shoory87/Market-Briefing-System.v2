from __future__ import annotations

from pathlib import Path
from typing import ClassVar, Final, Protocol

from pydantic import BaseModel, ConfigDict, TypeAdapter
from . import cli_handlers_automation
from .automation import AutomationSchedule, load_automation_schedule
from .collectors import collector_for_source
from .collection_promotion import promote_collection_run
from .config import RuntimeConfig
from .json_types import JsonObject
from .jsonio import write_json_file
from .paths import (
    find_project_root,
    resolve_project_path,
)
from .schema_validation import validate_expected_samples
from .source_dataset_mapping import load_source_dataset_mapping
from .source_collection import write_collection_skeleton
from .source_registry import load_source_registry
from .telegram_recovery_schema_validation import validate_telegram_recovery_contract


_JSON_OBJECT_ADAPTER: Final[TypeAdapter[JsonObject]] = TypeAdapter(JsonObject)


class _ScheduledJob(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        extra="ignore", frozen=True, strict=True
    )

    cutoff_time_kst: str


class _CollectorSource(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        extra="allow", frozen=True, strict=True
    )

    source_id: str


class _CollectionManifest(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        extra="ignore", frozen=True, strict=True
    )

    sources: list[_CollectorSource]


class _RegistryMetadata(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        extra="ignore", frozen=True, strict=True
    )

    timezone: str


class ValidateSamplesArgs(Protocol):
    pass


class SourcePlanArgs(Protocol):
    registry: str
    briefing_type: str
    output_dir: str


class CollectorSecretsArgs(Protocol):
    env_file: str
    registry: str
    briefing_type: str


class CollectSourcesArgs(Protocol):
    env_file: str
    registry: str
    schedule: str
    dataset_mapping: str
    output_dir: str
    as_of_kst: str
    briefing_type: str
    plan_only: bool
    collector_mode: str


def parse_path_list(value: str) -> tuple[str, ...]:
    return tuple(item.strip() for item in value.split(",") if item.strip())


def parse_briefing_types(value: str) -> tuple[str, ...] | None:
    if not value.strip():
        return None
    return tuple(item.strip() for item in value.split(",") if item.strip())


_parse_path_list = parse_path_list
_parse_briefing_types = parse_briefing_types


def scheduled_cutoff_as_of_kst(
    *,
    schedule: AutomationSchedule,
    briefing_type: str,
    timezone: str,
) -> str:
    job = _ScheduledJob.model_validate(schedule.jobs_for_briefing(briefing_type)[0])
    return f"{cli_handlers_automation.default_date_kst(timezone)} {job.cutoff_time_kst}"


def validate_samples_command(args: ValidateSamplesArgs) -> int:
    del args
    project_root = find_project_root(Path.cwd())
    report = validate_expected_samples(project_root)
    report.update(validate_telegram_recovery_contract(project_root))
    failed = {label: issues for label, issues in report.items() if issues}

    for label, issues in report.items():
        status = "FAIL" if issues else "OK"
        print(f"{status}: {label}")
        for issue in issues:
            print(f"  - {issue}")

    return 1 if failed else 0


def source_plan_command(args: SourcePlanArgs) -> int:
    project_root = find_project_root(Path.cwd())
    registry = load_source_registry(resolve_project_path(project_root, args.registry))
    sources = registry.sources_for_briefing(args.briefing_type)
    plan = {
        "schema_version": registry.schema_version,
        "briefing_type": args.briefing_type,
        "source_count": len(sources),
        "sources": [
            {
                "source_id": source["source_id"],
                "source_tier": source["source_tier"],
                "access_method": source["access_method"],
                "collector_stage": source["collector_stage"],
                "output_keys": source["output_keys"],
            }
            for source in sources
        ],
        "output_keys": registry.output_keys_for_briefing(args.briefing_type),
        "source_health_template": registry.source_health_template(args.briefing_type),
    }
    if args.output_dir:
        output_dir = resolve_project_path(project_root, args.output_dir)
        write_json_file(output_dir / "source_plan.json", plan)
        print(f"source_plan: {output_dir / 'source_plan.json'}")
    print(f"briefing_type: {plan['briefing_type']}")
    print(f"source_count: {plan['source_count']}")
    print("sources: " + ", ".join(source["source_id"] for source in sources))
    return 0


def collector_secrets_command(args: CollectorSecretsArgs) -> int:
    project_root = find_project_root(Path.cwd())
    runtime = RuntimeConfig.load(
        project_root,
        env_file=resolve_project_path(project_root, args.env_file),
    )
    registry = load_source_registry(resolve_project_path(project_root, args.registry))
    raw_sources = (
        registry.sources_for_briefing(args.briefing_type)
        if args.briefing_type
        else registry.sources
    )
    sources = tuple(_CollectorSource.model_validate(source) for source in raw_sources)
    ready_count = 0
    missing_count = 0
    print(f"source_count: {len(sources)}")
    for source in sources:
        source_id = source.source_id
        source_document = _JSON_OBJECT_ADAPTER.validate_json(source.model_dump_json())
        required = collector_for_source(source_document).required_env
        missing = [key for key in required if not runtime.value(key).strip()]
        status = "ready" if not missing else "missing_secret"
        if status == "ready":
            ready_count += 1
        else:
            missing_count += 1
        required_text = ", ".join(required) if required else "none"
        missing_text = ", ".join(missing) if missing else "none"
        print(
            "".join(
                (
                    f"{source_id}: {status} ",
                    f"(required: {required_text}; missing: {missing_text})",
                )
            )
        )
    print(f"ready_count: {ready_count}")
    print(f"missing_count: {missing_count}")
    return 0


def collect_sources_command(args: CollectSourcesArgs) -> int:
    project_root = find_project_root(Path.cwd())
    runtime = RuntimeConfig.load(
        project_root,
        env_file=resolve_project_path(project_root, args.env_file),
    )
    registry = load_source_registry(resolve_project_path(project_root, args.registry))
    schedule = load_automation_schedule(
        resolve_project_path(project_root, args.schedule)
    )
    dataset_mapping = load_source_dataset_mapping(
        resolve_project_path(project_root, args.dataset_mapping)
    )
    output_dir = (
        resolve_project_path(project_root, args.output_dir)
        if args.output_dir
        else runtime.output_dir
    )
    as_of_kst = args.as_of_kst or scheduled_cutoff_as_of_kst(
        schedule=schedule,
        briefing_type=args.briefing_type,
        timezone=_RegistryMetadata.model_validate(registry.data).timezone,
    )

    result = write_collection_skeleton(
        registry=registry,
        briefing_type=args.briefing_type,
        as_of_kst=as_of_kst,
        output_dir=output_dir,
        write_raw_stubs=not args.plan_only,
        collector_mode=args.collector_mode,
        runtime=runtime,
        dataset_mapping=dataset_mapping,
    )
    promotion = None
    if not args.plan_only:
        promotion = promote_collection_run(
            run_dir=result.run_dir,
            schedule=schedule,
            dataset_mapping=dataset_mapping,
        )

    print(f"collection_manifest: {result.manifest_path}")
    print(f"briefing_type: {result.manifest['briefing_type']}")
    print(f"collector_mode: {result.manifest['collector_mode']}")
    print(f"network_execution: {result.manifest['network_execution']}")
    print(f"source_count: {result.manifest['source_count']}")
    print(f"raw_snapshot_count: {len(result.raw_snapshot_paths)}")
    print(f"candidate_artifact_count: {len(result.candidate_paths)}")
    if promotion is not None:
        print(f"briefing_input: {promotion.input_path}")
    collection_manifest = _CollectionManifest.model_validate(result.manifest)
    print(
        "sources: "
        + ", ".join(source.source_id for source in collection_manifest.sources)
    )
    return 0
