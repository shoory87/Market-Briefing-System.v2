from __future__ import annotations

import argparse
from .phase14_deployment_dry_run import PHASE14_DEFAULT_OUTPUT_DIR
from .phase14b_deployment_hardening import PHASE14B_DEFAULT_OUTPUT_DIR
from .cli_handlers_phase13_14 import (
    phase14_deployment_dry_run_command,
    phase14b_deployment_hardening_command,
)


def register_phase14_commands(
    subparsers: argparse._SubParsersAction[argparse.ArgumentParser],
) -> None:
    phase14 = subparsers.add_parser(
        "phase14-deployment-dry-run",
        help="Create local Cloud Run/Scheduler deployment dry-run artifacts without calling GCP.",
    )
    phase14.add_argument(
        "--date-kst",
        default=None,
        help="KST date for scheduler dry-run. Defaults to current KST date.",
    )
    phase14.add_argument(
        "--schedule",
        default="configs/automation_schedule.example.json",
        help="Project-relative automation schedule JSON path.",
    )
    phase14.add_argument(
        "--calendar",
        default="configs/market_calendar.example.json",
        help="Project-relative market calendar JSON path.",
    )
    phase14.add_argument(
        "--output-dir",
        default=str(PHASE14_DEFAULT_OUTPUT_DIR),
        help="Output directory for Phase 14 dry-run artifacts.",
    )
    phase14.add_argument(
        "--env-file",
        default=".env",
        help="Project-relative local env file used only for readiness checks.",
    )
    phase14.add_argument(
        "--briefing-type",
        default=None,
        help="Optional briefing type filter.",
    )
    phase14.add_argument(
        "--due-only",
        action="store_true",
        help="Only include jobs due on --date-kst according to the market calendar.",
    )
    phase14.add_argument(
        "--llm-mode",
        choices=["sample", "live"],
        default="sample",
        help="Planned LLM mode for generated job commands.",
    )
    phase14.add_argument(
        "--collector-mode",
        choices=["planned", "live"],
        default="planned",
        help="Planned collector mode for generated job commands.",
    )
    phase14.add_argument(
        "--telegram-mode",
        choices=["preview", "dry_run", "live"],
        default="dry_run",
        help="Planned Telegram mode for generated job commands. No Telegram API call is made in Phase 14.",
    )
    phase14.set_defaults(func=phase14_deployment_dry_run_command)

    phase14b = subparsers.add_parser(
        "phase14b-deployment-hardening",
        help="Create hardened container and gcloud command dry-run artifacts without calling GCP.",
    )
    phase14b.add_argument(
        "--date-kst",
        default=None,
        help="KST date for command dry-run. Defaults to current KST date.",
    )
    phase14b.add_argument(
        "--schedule",
        default="configs/automation_schedule.example.json",
        help="Project-relative automation schedule JSON path.",
    )
    phase14b.add_argument(
        "--calendar",
        default="configs/market_calendar.example.json",
        help="Project-relative market calendar JSON path.",
    )
    phase14b.add_argument(
        "--output-dir",
        default=str(PHASE14B_DEFAULT_OUTPUT_DIR),
        help="Output directory for Phase 14B artifacts.",
    )
    phase14b.add_argument(
        "--env-file",
        default=".env",
        help="Project-relative local env file used only for metadata resolution.",
    )
    phase14b.add_argument(
        "--briefing-type",
        default=None,
        help="Optional briefing type filter.",
    )
    phase14b.add_argument(
        "--due-only",
        action="store_true",
        help="Only include jobs due on --date-kst according to the market calendar.",
    )
    phase14b.add_argument(
        "--llm-mode",
        choices=["sample", "live"],
        default="live",
        help="Planned LLM mode for generated Cloud Run job args.",
    )
    phase14b.add_argument(
        "--collector-mode",
        choices=["planned", "live"],
        default="live",
        help="Planned collector mode for generated Cloud Run job args.",
    )
    phase14b.add_argument(
        "--telegram-mode",
        choices=["preview", "dry_run", "live"],
        default="dry_run",
        help="Planned Telegram mode for generated Cloud Run job args. No Telegram API call is made.",
    )
    phase14b.set_defaults(func=phase14b_deployment_hardening_command)

