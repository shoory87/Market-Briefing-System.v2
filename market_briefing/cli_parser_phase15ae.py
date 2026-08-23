from __future__ import annotations

import argparse
from .phase15ae_limited_live_rollout import (
    PHASE15AE_DEFAULT_OUTPUT_DIR,
    PHASE15AE_DEFAULT_PHASE15AD_VERIFICATION_REPORT,
    PHASE15AE_DEFAULT_PHASE15H_REPORT,
    PHASE15AE_DEFAULT_PHASE15I_REPORT,
    PHASE15AE_DEFAULT_TARGET_BRIEFINGS,
)
from .cli_handlers_phase15ae import (
    phase15ae_limited_live_rollout_plan_command,
    phase15ae_limited_live_rollout_verification_command,
)


def register_phase15ae_commands(
    subparsers: argparse._SubParsersAction[argparse.ArgumentParser],
) -> None:
    phase15ae = subparsers.add_parser(
        "phase15ae-limited-live-rollout-plan",
        help="Create a three-briefing limited scheduled Telegram live rollout plan without executing GCP commands.",
    )
    phase15ae.add_argument(
        "--date-kst",
        required=True,
        help="KST target date for the limited live rollout.",
    )
    phase15ae.add_argument(
        "--target-briefing-types",
        default=",".join(PHASE15AE_DEFAULT_TARGET_BRIEFINGS),
        help="Comma-separated target briefing types. Phase 15AE allows at most 3.",
    )
    phase15ae.add_argument(
        "--phase15h-report",
        default=str(PHASE15AE_DEFAULT_PHASE15H_REPORT),
        help="Phase 15H strict PASS report used as dry-run evidence.",
    )
    phase15ae.add_argument(
        "--phase15i-report",
        default=str(PHASE15AE_DEFAULT_PHASE15I_REPORT),
        help="Phase 15I PASS report used as pre-live security evidence.",
    )
    phase15ae.add_argument(
        "--phase15ad-verification-report",
        default=str(PHASE15AE_DEFAULT_PHASE15AD_VERIFICATION_REPORT),
        help="Phase 15AD live canary PASS report used as live-send evidence.",
    )
    phase15ae.add_argument(
        "--schedule",
        default="configs/automation_schedule.example.json",
        help="Project-relative automation schedule JSON path.",
    )
    phase15ae.add_argument(
        "--calendar",
        default="configs/market_calendar.example.json",
        help="Project-relative market calendar JSON path.",
    )
    phase15ae.add_argument(
        "--output-dir",
        default=str(PHASE15AE_DEFAULT_OUTPUT_DIR),
        help="Output directory for Phase 15AE artifacts.",
    )
    phase15ae.add_argument(
        "--env-file",
        default=".env",
        help="Project-relative local env file used only for non-secret metadata.",
    )
    phase15ae.add_argument(
        "--durable-output-bucket",
        default=None,
        help="Optional non-secret GCS bucket override for rollout manifest monitoring.",
    )
    phase15ae.add_argument(
        "--llm-run-call-budget",
        type=int,
        default=8,
        help="Temporary per-job LLM call budget for target live rollout jobs.",
    )
    phase15ae.add_argument(
        "--restore-llm-run-call-budget",
        type=int,
        default=2,
        help="LLM call budget restored by the generated restore script.",
    )
    phase15ae.add_argument(
        "--llm-timeout-seconds",
        type=int,
        default=120,
        help="Temporary LLM timeout for target live rollout jobs.",
    )
    phase15ae.add_argument(
        "--restore-llm-timeout-seconds",
        type=int,
        default=60,
        help="LLM timeout restored by the generated restore script.",
    )
    phase15ae.set_defaults(func=phase15ae_limited_live_rollout_plan_command)

    phase15ae_verify = subparsers.add_parser(
        "phase15ae-limited-live-rollout-verification",
        help="Verify a Phase 15AE limited live rollout from downloaded manifests.",
    )
    phase15ae_verify.add_argument(
        "--phase15ae-report",
        required=True,
        help="Phase 15AE limited live rollout plan JSON path.",
    )
    phase15ae_verify.add_argument(
        "--manifest-dir",
        required=True,
        help="Directory containing fetched rollout manifests.",
    )
    phase15ae_verify.add_argument(
        "--output-dir",
        default=str(PHASE15AE_DEFAULT_OUTPUT_DIR),
        help="Output directory for Phase 15AE verification artifacts.",
    )
    phase15ae_verify.add_argument(
        "--strict-after-rollout",
        action="store_true",
        help="Treat missing target manifests as FAIL after the rollout window.",
    )
    phase15ae_verify.set_defaults(func=phase15ae_limited_live_rollout_verification_command)

