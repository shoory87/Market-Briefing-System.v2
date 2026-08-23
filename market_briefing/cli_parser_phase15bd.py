from __future__ import annotations

import argparse

from .cli_handlers_phase15bd import (
    phase15bd_closeout_plan_command,
    phase15bd_closeout_verify_command,
    phase15bd_controlled_production_rollout_plan_command,
)
from .phase15bd_closeout import DEFAULT_OUTPUT_DIR as PHASE15BD_CLOSEOUT_OUTPUT_DIR
from .phase15bd_controlled_rollout import PHASE15BD_DEFAULT_OUTPUT_DIR


def register_phase15bd_commands(
    subparsers: argparse._SubParsersAction[argparse.ArgumentParser],
) -> None:
    phase15bd = subparsers.add_parser(
        "phase15bd-controlled-production-rollout-plan",
        help="Plan the approval-gated core-three Telegram production rollout.",
    )
    phase15bd.add_argument("--date-kst", required=True)
    phase15bd.add_argument("--phase15bb-closeout-report", required=True)
    phase15bd.add_argument("--phase15bc-report", required=True)
    phase15bd.add_argument("--phase15i-report", required=True)
    phase15bd.add_argument(
        "--output-dir",
        default=str(PHASE15BD_DEFAULT_OUTPUT_DIR),
    )
    phase15bd.set_defaults(func=phase15bd_controlled_production_rollout_plan_command)

    closeout_plan = subparsers.add_parser(
        "phase15bd-closeout-plan",
        help="Generate the read-only Phase 15BD final runtime snapshot plan.",
    )
    closeout_plan.add_argument("--date-kst", required=True)
    closeout_plan.add_argument("--project-id", required=True)
    closeout_plan.add_argument("--region", default="asia-northeast3")
    closeout_plan.add_argument(
        "--output-dir",
        default=str(PHASE15BD_CLOSEOUT_OUTPUT_DIR),
    )
    closeout_plan.set_defaults(func=phase15bd_closeout_plan_command)

    closeout_verify = subparsers.add_parser(
        "phase15bd-closeout-verify",
        help="Aggregate three strict rollout days and the final runtime snapshot.",
    )
    closeout_verify.add_argument("--date-kst", required=True)
    closeout_verify.add_argument(
        "--daily-report",
        action="append",
        required=True,
        help="Repeat exactly three times in chronological business-day order.",
    )
    closeout_verify.add_argument("--runtime-snapshot", required=True)
    closeout_verify.add_argument(
        "--calendar",
        default="configs/market_calendar.example.json",
    )
    closeout_verify.add_argument("--project-id", required=True)
    closeout_verify.add_argument("--region", default="asia-northeast3")
    closeout_verify.add_argument(
        "--output-dir",
        default=str(PHASE15BD_CLOSEOUT_OUTPUT_DIR),
    )
    closeout_verify.set_defaults(func=phase15bd_closeout_verify_command)
