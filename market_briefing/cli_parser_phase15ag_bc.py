from __future__ import annotations

import argparse

from .llm_budget import REGULAR_BRIEFING_REPAIR_CALL_BUDGET
from .phase11_live_llm_dry_run import PHASE11_DEFAULT_PHASE10_REPORT
from .phase15ag_provider_capacity_decision import (
    PHASE15AG_DEFAULT_AFTERNOON_PHASE15H_REPORT,
    PHASE15AG_DEFAULT_AFTERNOON_PHASE15I_REPORT,
    PHASE15AG_DEFAULT_MORNING_PHASE15H_REPORT,
    PHASE15AG_DEFAULT_MORNING_PHASE15I_REPORT,
    PHASE15AG_DEFAULT_OUTPUT_DIR,
)
from .phase15az_fix_pack_deployment import PHASE15AZ_DEFAULT_OUTPUT_DIR
from .phase15ba_scheduled_closing import PHASE15BA_DEFAULT_OUTPUT_DIR
from .phase15bc_campaign import (
    PHASE15BC_DEFAULT_INPUT_DIR,
    PHASE15BC_DEFAULT_OUTPUT_DIR,
)
from .cli_handlers_phase15_campaign import (
    phase15ag_provider_capacity_decision_command,
    phase15az_fix_pack_deployment_plan_command,
    phase15ba_scheduled_closing_plan_command,
    phase15ba_scheduled_closing_verification_command,
    phase15bc_nine_briefing_campaign_command,
)


def register_phase15ag_bc_commands(
    subparsers: argparse._SubParsersAction[argparse.ArgumentParser],
) -> None:
    phase15ag = subparsers.add_parser(
        "phase15ag-provider-capacity-decision",
        help="Summarize Phase 15AF provider capacity evidence without executing GCP or Telegram calls.",
    )
    phase15ag.add_argument(
        "--date-kst",
        required=True,
        help="KST date for the provider capacity decision artifact.",
    )
    phase15ag.add_argument(
        "--morning-phase15h-report",
        default=str(PHASE15AG_DEFAULT_MORNING_PHASE15H_REPORT),
        help="Morning intraday Phase 15H PASS evidence report.",
    )
    phase15ag.add_argument(
        "--morning-phase15i-report",
        default=str(PHASE15AG_DEFAULT_MORNING_PHASE15I_REPORT),
        help="Morning intraday Phase 15I PASS evidence report.",
    )
    phase15ag.add_argument(
        "--afternoon-phase15h-report",
        default=str(PHASE15AG_DEFAULT_AFTERNOON_PHASE15H_REPORT),
        help="Afternoon Phase 15H PASS evidence report.",
    )
    phase15ag.add_argument(
        "--afternoon-phase15i-report",
        default=str(PHASE15AG_DEFAULT_AFTERNOON_PHASE15I_REPORT),
        help="Afternoon Phase 15I PASS evidence report.",
    )
    phase15ag.add_argument(
        "--output-dir",
        default=str(PHASE15AG_DEFAULT_OUTPUT_DIR),
        help="Output directory for Phase 15AG artifacts.",
    )
    phase15ag.add_argument(
        "--target-llm-timeout-seconds",
        type=int,
        default=120,
        help="Recommended timeout for the next guarded target rollout jobs.",
    )
    phase15ag.add_argument(
        "--restore-llm-timeout-seconds",
        type=int,
        default=60,
        help="Recommended timeout for restore-to-dry-run jobs.",
    )
    phase15ag.set_defaults(func=phase15ag_provider_capacity_decision_command)

    phase15az = subparsers.add_parser(
        "phase15az-fix-pack-deployment-plan",
        help="Generate an approval-gated image-only Phase 15AZ deployment plan.",
    )
    phase15az.add_argument("--date-kst", required=True, help="KST plan and smoke date.")
    phase15az.add_argument(
        "--output-dir",
        default=str(PHASE15AZ_DEFAULT_OUTPUT_DIR),
        help="Output directory for Phase 15AZ plan artifacts.",
    )
    phase15az.add_argument("--project-id", default="marketsignalnote-v2")
    phase15az.add_argument("--region", default="asia-northeast3")
    phase15az.add_argument("--repository", default="market-briefing")
    phase15az.add_argument("--image-name", default="market-briefing-system-v2")
    phase15az.add_argument(
        "--current-image-tag",
        required=True,
        help="Immutable image tag currently deployed to all nine Jobs.",
    )
    phase15az.add_argument(
        "--target-image-tag",
        required=True,
        help="New immutable image tag. The value 'latest' is rejected.",
    )
    phase15az.add_argument(
        "--runtime-profile",
        choices=("legacy_mixed", "all_sample"),
        default="legacy_mixed",
        help="Expected base Job LLM mode profile for read-only guards.",
    )
    phase15az.add_argument(
        "--closing-smoke-budget",
        type=int,
        default=REGULAR_BRIEFING_REPAIR_CALL_BUDGET,
        help="Repair-capable call budget for the separately approved closing smoke.",
    )
    phase15az.set_defaults(func=phase15az_fix_pack_deployment_plan_command)

    phase15ba = subparsers.add_parser(
        "phase15ba-scheduled-closing-plan",
        help="Generate one scheduled closing live-LLM dry-run window with automatic restore.",
    )
    phase15ba.add_argument("--date-kst", required=True)
    phase15ba.add_argument(
        "--output-dir",
        default=str(PHASE15BA_DEFAULT_OUTPUT_DIR),
    )
    phase15ba.add_argument(
        "--calendar",
        default="configs/market_calendar.example.json",
    )
    phase15ba.add_argument("--project-id", default="marketsignalnote-v2")
    phase15ba.add_argument("--region", default="asia-northeast3")
    phase15ba.add_argument(
        "--durable-output-bucket",
        default="marketsignalnote-v2-briefing-artifacts",
    )
    phase15ba.add_argument("--expected-image", required=True)
    phase15ba.add_argument(
        "--live-budget",
        type=int,
        default=REGULAR_BRIEFING_REPAIR_CALL_BUDGET,
    )
    phase15ba.add_argument("--restore-budget", type=int, default=2)
    phase15ba.set_defaults(func=phase15ba_scheduled_closing_plan_command)

    phase15ba_verify = subparsers.add_parser(
        "phase15ba-scheduled-closing-verification",
        help="Verify one scheduled closing live-LLM dry-run without calling GCP or Telegram.",
    )
    phase15ba_verify.add_argument("--phase15ba-report", required=True)
    phase15ba_verify.add_argument("--manifest-dir", required=True)
    phase15ba_verify.add_argument(
        "--output-dir",
        default=str(PHASE15BA_DEFAULT_OUTPUT_DIR),
    )
    phase15ba_verify.add_argument("--strict-after-window", action="store_true")
    phase15ba_verify.set_defaults(func=phase15ba_scheduled_closing_verification_command)

    phase15bc = subparsers.add_parser(
        "phase15bc-nine-briefing-campaign",
        help="Run or aggregate the three-batch nine-briefing provider and Telegram dry-run campaign.",
    )
    phase15bc.add_argument(
        "--input-dir",
        default=str(PHASE15BC_DEFAULT_INPUT_DIR),
        help="Directory containing nine source-enriched briefing inputs.",
    )
    phase15bc.add_argument(
        "--output-dir",
        default=str(PHASE15BC_DEFAULT_OUTPUT_DIR),
        help="Output directory for isolated batch artifacts and the aggregate report.",
    )
    phase15bc.add_argument(
        "--phase10-report",
        default=str(PHASE11_DEFAULT_PHASE10_REPORT),
        help="Optional Phase 10 baseline report used for provider score deltas.",
    )
    phase15bc.add_argument(
        "--phase15bb-closeout-report",
        default=None,
        help=(
            "Required PASS closeout report for provider-executing batches and "
            "aggregate mode once saved batches exist."
        ),
    )
    phase15bc.add_argument(
        "--routing",
        default="configs/model_routing.example.json",
        help="Project-relative model routing JSON path.",
    )
    phase15bc.add_argument(
        "--env-file",
        default=".env",
        help="Project-relative local env file used for live provider calls.",
    )
    phase15bc.add_argument(
        "--batch",
        choices=("all", "batch-1", "batch-2", "batch-3", "aggregate"),
        default="all",
        help="Run all batches, one named batch, or aggregate already saved batch reports.",
    )
    phase15bc.add_argument(
        "--llm-max-retries",
        type=int,
        default=0,
        help="Campaign-scoped retry override. Default 0 prevents repeated quota-consuming calls.",
    )
    phase15bc.add_argument(
        "--llm-run-call-budget",
        type=int,
        default=6,
        help="Maximum live provider calls per briefing. Default 6; use a positive value.",
    )
    phase15bc.add_argument(
        "--inter-briefing-delay-seconds",
        type=int,
        default=65,
        help="Pause between briefing runs to respect free provider rate limits. Default 65.",
    )
    phase15bc.add_argument(
        "--retry-failed-only",
        action="store_true",
        help=(
            "Preserve successful artifacts in the selected saved batch and rerun "
            "only provider results currently marked FAIL."
        ),
    )
    phase15bc.set_defaults(func=phase15bc_nine_briefing_campaign_command)

