from __future__ import annotations

import argparse
from .phase15aa_live_approval_checklist import (
    PHASE15AA_DEFAULT_OUTPUT_DIR,
    PHASE15AA_DEFAULT_PHASE15H_REPORTS,
    PHASE15AA_DEFAULT_PHASE15I_REPORTS,
    PHASE15AA_DEFAULT_SAMPLE_RUN_DIR,
)
from .phase15ab_limited_scheduled_dry_run import (
    PHASE15AB_DEFAULT_OUTPUT_DIR,
    PHASE15AB_DEFAULT_TARGET_BRIEFINGS,
)
from .phase15ad_live_canary_plan import (
    PHASE15AD_DEFAULT_OUTPUT_DIR,
    PHASE15AD_DEFAULT_PHASE15H_REPORT,
    PHASE15AD_DEFAULT_PHASE15I_REPORT,
    PHASE15AD_DEFAULT_TARGET_BRIEFING,
)
from .cli_handlers_phase15aa_ad import (
    phase15aa_live_approval_checklist_command,
    phase15ab_limited_scheduled_dry_run_command,
    phase15ad_live_canary_plan_command,
    phase15ad_live_canary_verification_command,
)


def register_phase15aa_ad_commands(
    subparsers: argparse._SubParsersAction[argparse.ArgumentParser],
) -> None:
    phase15aa = subparsers.add_parser(
        "phase15aa-live-approval-checklist",
        help="Create the broad scheduled Telegram live approval checklist without enabling live.",
    )
    phase15aa.add_argument(
        "--phase15h-reports",
        default=",".join(str(path) for path in PHASE15AA_DEFAULT_PHASE15H_REPORTS),
        help="Comma-separated Phase 15H strict PASS report paths.",
    )
    phase15aa.add_argument(
        "--phase15i-reports",
        default=",".join(str(path) for path in PHASE15AA_DEFAULT_PHASE15I_REPORTS),
        help="Comma-separated Phase 15I security gate PASS report paths.",
    )
    phase15aa.add_argument(
        "--sample-run-dir",
        default=str(PHASE15AA_DEFAULT_SAMPLE_RUN_DIR),
        help="Phase 15Y all-type sample/no-network run date directory.",
    )
    phase15aa.add_argument(
        "--output-dir",
        default=str(PHASE15AA_DEFAULT_OUTPUT_DIR),
        help="Output directory for Phase 15AA approval checklist artifacts.",
    )
    phase15aa.add_argument(
        "--date-kst",
        default=None,
        help="Optional KST date override for the report directory.",
    )
    phase15aa.set_defaults(func=phase15aa_live_approval_checklist_command)

    phase15ab = subparsers.add_parser(
        "phase15ab-limited-scheduled-dry-run",
        help="Create a limited scheduled dry-run batch plan without executing GCP commands.",
    )
    phase15ab.add_argument(
        "--date-kst",
        default=None,
        help="KST date to plan. Defaults to current KST date.",
    )
    phase15ab.add_argument(
        "--target-briefing-types",
        default=",".join(PHASE15AB_DEFAULT_TARGET_BRIEFINGS),
        help="Comma-separated target briefing types. Phase 15AB allows at most 3.",
    )
    phase15ab.add_argument(
        "--schedule",
        default="configs/automation_schedule.example.json",
        help="Project-relative automation schedule JSON path.",
    )
    phase15ab.add_argument(
        "--calendar",
        default="configs/market_calendar.example.json",
        help="Project-relative market calendar JSON path.",
    )
    phase15ab.add_argument(
        "--output-dir",
        default=str(PHASE15AB_DEFAULT_OUTPUT_DIR),
        help="Output directory for Phase 15AB artifacts.",
    )
    phase15ab.add_argument(
        "--env-file",
        default=".env",
        help="Project-relative local env file used only for non-secret metadata.",
    )
    phase15ab.add_argument(
        "--durable-output-bucket",
        default=None,
        help="Optional non-secret GCS bucket override for scheduled output monitoring.",
    )
    phase15ab.add_argument(
        "--llm-run-call-budget",
        type=int,
        default=8,
        help="Temporary per-job LLM call budget for target scheduled dry-run jobs.",
    )
    phase15ab.add_argument(
        "--restore-llm-run-call-budget",
        type=int,
        default=2,
        help="LLM call budget restored by the generated restore script.",
    )
    phase15ab.set_defaults(func=phase15ab_limited_scheduled_dry_run_command)

    phase15ad = subparsers.add_parser(
        "phase15ad-live-canary-plan",
        help="Create a one-briefing Telegram live canary plan without executing GCP commands.",
    )
    phase15ad.add_argument(
        "--date-kst",
        default=None,
        help="KST target date for the canary. Defaults to current KST date.",
    )
    phase15ad.add_argument(
        "--target-briefing-type",
        default=PHASE15AD_DEFAULT_TARGET_BRIEFING,
        help="Single briefing type for the live canary.",
    )
    phase15ad.add_argument(
        "--phase15h-report",
        default=str(PHASE15AD_DEFAULT_PHASE15H_REPORT),
        help="Phase 15H strict PASS report used as dry-run evidence.",
    )
    phase15ad.add_argument(
        "--phase15i-report",
        default=str(PHASE15AD_DEFAULT_PHASE15I_REPORT),
        help="Phase 15I security PASS report used as pre-live evidence.",
    )
    phase15ad.add_argument(
        "--schedule",
        default="configs/automation_schedule.example.json",
        help="Project-relative automation schedule JSON path.",
    )
    phase15ad.add_argument(
        "--calendar",
        default="configs/market_calendar.example.json",
        help="Project-relative market calendar JSON path.",
    )
    phase15ad.add_argument(
        "--output-dir",
        default=str(PHASE15AD_DEFAULT_OUTPUT_DIR),
        help="Output directory for Phase 15AD artifacts.",
    )
    phase15ad.add_argument(
        "--env-file",
        default=".env",
        help="Project-relative local env file used only for non-secret metadata.",
    )
    phase15ad.add_argument(
        "--durable-output-bucket",
        default=None,
        help="Optional non-secret GCS bucket override for canary manifest monitoring.",
    )
    phase15ad.add_argument(
        "--llm-run-call-budget",
        type=int,
        default=8,
        help="Temporary per-job LLM call budget for the single live canary execution.",
    )
    phase15ad.add_argument(
        "--restore-llm-run-call-budget",
        type=int,
        default=2,
        help="Expected default LLM call budget before and after the canary.",
    )
    phase15ad.set_defaults(func=phase15ad_live_canary_plan_command)

    phase15ad_verify = subparsers.add_parser(
        "phase15ad-live-canary-verification",
        help="Verify one Phase 15AD Telegram live canary from downloaded manifests.",
    )
    phase15ad_verify.add_argument(
        "--phase15ad-report",
        required=True,
        help="Phase 15AD live canary plan JSON path.",
    )
    phase15ad_verify.add_argument(
        "--manifest-dir",
        required=True,
        help="Directory containing fetched canary manifests.",
    )
    phase15ad_verify.add_argument(
        "--output-dir",
        default=str(PHASE15AD_DEFAULT_OUTPUT_DIR),
        help="Output directory for Phase 15AD verification artifacts.",
    )
    phase15ad_verify.add_argument(
        "--strict-after-canary",
        action="store_true",
        help="Treat missing target manifests as FAIL after the canary was expected to run.",
    )
    phase15ad_verify.set_defaults(func=phase15ad_live_canary_verification_command)

