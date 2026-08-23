from __future__ import annotations

import argparse
from .cli_handlers_briefing import validate_command
from .cli_handlers_sources import (
    collector_secrets_command,
    source_plan_command,
    validate_samples_command,
)


def register_core_commands(
    subparsers: argparse._SubParsersAction[argparse.ArgumentParser],
) -> None:
    validate = subparsers.add_parser(
        "validate",
        help="Load runtime config, model routing, and an input fixture.",
    )
    validate.add_argument(
        "--input",
        default="fixtures/intraday_sample_input.json",
        help="Project-relative fixture JSON path.",
    )
    validate.add_argument(
        "--routing",
        default="configs/model_routing.example.json",
        help="Project-relative model routing JSON path.",
    )
    validate.add_argument(
        "--env-file",
        default=".env",
        help="Project-relative local env file. Missing file is allowed.",
    )
    validate.add_argument(
        "--output-dir",
        default=None,
        help="Override output directory. Defaults to OUTPUT_DIR or outputs.",
    )
    validate.add_argument(
        "--require-secrets",
        action="store_true",
        help="Fail when required LLM secrets are missing.",
    )
    validate.add_argument(
        "--no-write-metadata",
        action="store_true",
        help="Load and validate inputs without writing run_metadata.json.",
    )
    validate.set_defaults(func=validate_command)

    validate_samples = subparsers.add_parser(
        "validate-samples",
        help="Validate schemas and expected sample JSON files.",
    )
    validate_samples.set_defaults(func=validate_samples_command)

    source_plan = subparsers.add_parser(
        "source-plan",
        help="Show official source requirements for a briefing type.",
    )
    source_plan.add_argument(
        "--briefing-type",
        default="afternoon_intraday_briefing",
        help="Briefing type to inspect.",
    )
    source_plan.add_argument(
        "--registry",
        default="configs/source_registry.example.json",
        help="Project-relative source registry JSON path.",
    )
    source_plan.add_argument(
        "--output-dir",
        default=None,
        help="Optional output directory for source_plan.json.",
    )
    source_plan.set_defaults(func=source_plan_command)

    collector_secrets = subparsers.add_parser(
        "collector-secrets",
        help="Show collector secret readiness without printing secret values.",
    )
    collector_secrets.add_argument(
        "--briefing-type",
        default=None,
        help="Optional briefing type filter. Defaults to all registered sources.",
    )
    collector_secrets.add_argument(
        "--registry",
        default="configs/source_registry.example.json",
        help="Project-relative source registry JSON path.",
    )
    collector_secrets.add_argument(
        "--env-file",
        default=".env",
        help="Project-relative local env file. Missing file is allowed.",
    )
    collector_secrets.set_defaults(func=collector_secrets_command)

