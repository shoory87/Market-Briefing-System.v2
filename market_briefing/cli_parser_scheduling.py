from __future__ import annotations

import argparse

from .cli_handlers_automation import (
    automation_plan_command,
    scheduled_briefing_job_command,
)


def register_scheduling_commands(
    subparsers: argparse._SubParsersAction[argparse.ArgumentParser],
) -> None:
    automation_plan = subparsers.add_parser(
        "automation-plan",
        help="Create a local dry-run automation plan for scheduled briefing jobs.",
    )
    automation_plan.add_argument(
        "--schedule",
        default="configs/automation_schedule.example.json",
        help="Project-relative automation schedule JSON path.",
    )
    automation_plan.add_argument(
        "--calendar",
        default="configs/market_calendar.example.json",
        help="Project-relative market calendar JSON path.",
    )
    automation_plan.add_argument(
        "--date-kst",
        default=None,
        help="KST date for the automation plan. Defaults to current KST date.",
    )
    automation_plan.add_argument(
        "--llm-mode",
        choices=["sample", "live"],
        default="sample",
        help="LLM mode to place in generated run commands.",
    )
    automation_plan.add_argument(
        "--collector-mode",
        choices=["planned", "live"],
        default="planned",
        help="Collector mode to place in generated collect-sources commands.",
    )
    automation_plan.add_argument(
        "--due-only",
        action="store_true",
        help="Only include jobs due on --date-kst according to the market calendar.",
    )
    automation_plan.add_argument(
        "--briefing-type",
        default=None,
        help="Optional briefing type filter.",
    )
    automation_plan.add_argument(
        "--output-dir",
        default=None,
        help="Override output directory. Defaults to OUTPUT_DIR or outputs.",
    )
    automation_plan.set_defaults(func=automation_plan_command)

    scheduled_job = subparsers.add_parser(
        "scheduled-briefing-job",
        help="Run one scheduled briefing job: collect, generate, and prepare Telegram delivery.",
    )
    scheduled_job.add_argument(
        "--briefing-type",
        required=True,
        help="Briefing type to execute.",
    )
    scheduled_job.add_argument(
        "--date-kst",
        default=None,
        help="KST date to execute. Defaults to current KST date.",
    )
    scheduled_job.add_argument(
        "--schedule",
        default="configs/automation_schedule.example.json",
        help="Project-relative automation schedule JSON path.",
    )
    scheduled_job.add_argument(
        "--calendar",
        default="configs/market_calendar.example.json",
        help="Project-relative market calendar JSON path.",
    )
    scheduled_job.add_argument(
        "--registry",
        default="configs/source_registry.example.json",
        help="Project-relative source registry JSON path.",
    )
    scheduled_job.add_argument(
        "--dataset-mapping",
        default="configs/source_dataset_mapping.example.json",
        help="Project-relative source dataset mapping JSON path.",
    )
    scheduled_job.add_argument(
        "--routing",
        default="configs/model_routing.example.json",
        help="Project-relative model routing JSON path.",
    )
    scheduled_job.add_argument(
        "--env-file",
        default=".env",
        help="Project-relative env file. Missing file is allowed in Cloud Run.",
    )
    scheduled_job.add_argument(
        "--output-dir",
        default=None,
        help="Override output directory. Defaults to OUTPUT_DIR or outputs.",
    )
    scheduled_job.add_argument(
        "--collector-mode",
        choices=["planned", "live"],
        default=None,
        help="Collector mode for this scheduled job.",
    )
    scheduled_job.add_argument(
        "--llm-mode",
        choices=["sample", "live"],
        default=None,
        help="LLM mode for this scheduled job.",
    )
    scheduled_job.add_argument(
        "--telegram-mode",
        choices=["preview", "dry_run", "live"],
        default=None,
        help="Telegram delivery mode. live still requires --confirm-live-send.",
    )
    scheduled_job.add_argument(
        "--due-only",
        action="store_true",
        help="Skip execution when the market-calendar gate says this briefing is not due.",
    )
    scheduled_job.add_argument(
        "--confirm-live-send",
        action="store_true",
        help="Required before scheduled Telegram live API calls can be made.",
    )
    scheduled_job.set_defaults(func=scheduled_briefing_job_command)
