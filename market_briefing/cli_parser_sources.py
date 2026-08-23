from __future__ import annotations

import argparse

from .cli_handlers_automation import promote_collection_command
from .cli_handlers_sources import collect_sources_command


def register_source_collection_commands(
    subparsers: argparse._SubParsersAction[argparse.ArgumentParser],
) -> None:
    collect_sources = subparsers.add_parser(
        "collect-sources",
        help="Create a local collection manifest and raw source snapshot stubs.",
    )
    collect_sources.add_argument(
        "--briefing-type",
        default="morning_intraday_briefing",
        help="Briefing type to collect for.",
    )
    collect_sources.add_argument(
        "--as-of-kst",
        default=None,
        help="Data cutoff timestamp in KST. Defaults to current KST time.",
    )
    collect_sources.add_argument(
        "--registry",
        default="configs/source_registry.example.json",
        help="Project-relative source registry JSON path.",
    )
    collect_sources.add_argument(
        "--schedule",
        default="configs/automation_schedule.example.json",
        help="Project-relative automation schedule path used to promote briefing_input.json.",
    )
    collect_sources.add_argument(
        "--dataset-mapping",
        default="configs/source_dataset_mapping.example.json",
        help="Project-relative source dataset mapping JSON path.",
    )
    collect_sources.add_argument(
        "--env-file",
        default=".env",
        help="Project-relative local env file. Missing file is allowed.",
    )
    collect_sources.add_argument(
        "--output-dir",
        default=None,
        help="Override output directory. Defaults to OUTPUT_DIR or outputs.",
    )
    collect_sources.add_argument(
        "--plan-only",
        action="store_true",
        help="Write collection_manifest.json without raw_data source stubs.",
    )
    collect_sources.add_argument(
        "--collector-mode",
        choices=["planned", "live"],
        default="planned",
        help="planned writes local placeholders; live calls configured official collectors.",
    )
    collect_sources.set_defaults(func=collect_sources_command)

    promote_collection = subparsers.add_parser(
        "promote-collection",
        help="Promote a collection run directory to a formal briefing_input.json.",
    )
    promote_collection.add_argument(
        "--collection-dir",
        required=True,
        help="Run directory containing collection_manifest.json.",
    )
    promote_collection.add_argument(
        "--schedule",
        default="configs/automation_schedule.example.json",
        help="Project-relative automation schedule path.",
    )
    promote_collection.add_argument(
        "--dataset-mapping",
        default="configs/source_dataset_mapping.example.json",
        help="Project-relative source dataset mapping JSON path.",
    )
    promote_collection.add_argument(
        "--output",
        default=None,
        help="Optional output path. Defaults to briefing_input.json in the collection directory.",
    )
    promote_collection.set_defaults(func=promote_collection_command)
