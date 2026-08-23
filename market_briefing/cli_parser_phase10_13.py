from __future__ import annotations

import argparse
from .phase10_sample_dry_run import (
    PHASE10_DEFAULT_INPUT_DIR,
    PHASE10_DEFAULT_OUTPUT_DIR,
)
from .phase11_live_llm_dry_run import (
    PHASE11_DEFAULT_INPUT_DIR,
    PHASE11_DEFAULT_OUTPUT_DIR,
    PHASE11_DEFAULT_PHASE10_REPORT,
)
from .phase13_telegram_dry_run import (
    PHASE13_DEFAULT_INPUT_DIR,
    PHASE13_DEFAULT_OUTPUT_DIR,
)
from .phase13_live_smoke import (
    PHASE13D_DEFAULT_INPUT_REPORT,
    PHASE13D_DEFAULT_OUTPUT_DIR,
)
from .cli_handlers_phase13_14 import (
    phase13_live_smoke_command,
    phase13_telegram_dry_run_command,
)
from .cli_handlers_reports import (
    phase10_sample_dry_run_command,
    phase11_live_llm_dry_run_command,
)


def register_phase10_13_commands(
    subparsers: argparse._SubParsersAction[argparse.ArgumentParser],
) -> None:
    phase10 = subparsers.add_parser(
        "phase10-sample-dry-run",
        help="Run Phase 10 sample LLM dry-run against Phase 9B live collection inputs.",
    )
    phase10.add_argument(
        "--input-dir",
        default=str(PHASE10_DEFAULT_INPUT_DIR),
        help="Directory containing 9 briefing_input.json files under briefing-type subdirectories.",
    )
    phase10.add_argument(
        "--output-dir",
        default=str(PHASE10_DEFAULT_OUTPUT_DIR),
        help="Output directory for Phase 10 sample pipeline artifacts and reports.",
    )
    phase10.add_argument(
        "--routing",
        default="configs/model_routing.example.json",
        help="Project-relative model routing JSON path.",
    )
    phase10.add_argument(
        "--env-file",
        default=".env",
        help="Project-relative local env file. No live LLM call is made in Phase 10 sample mode.",
    )
    phase10.set_defaults(func=phase10_sample_dry_run_command)

    phase11 = subparsers.add_parser(
        "phase11-live-llm-dry-run",
        help="Run Phase 11 selected live LLM dry-run against Phase 9B live collection inputs.",
    )
    phase11.add_argument(
        "--input-dir",
        default=str(PHASE11_DEFAULT_INPUT_DIR),
        help="Directory containing briefing_input.json files under briefing-type subdirectories.",
    )
    phase11.add_argument(
        "--output-dir",
        default=str(PHASE11_DEFAULT_OUTPUT_DIR),
        help="Output directory for Phase 11 live pipeline artifacts and reports.",
    )
    phase11.add_argument(
        "--phase10-report",
        default=str(PHASE11_DEFAULT_PHASE10_REPORT),
        help="Phase 10 report JSON path used for score deltas.",
    )
    phase11.add_argument(
        "--routing",
        default="configs/model_routing.example.json",
        help="Project-relative model routing JSON path.",
    )
    phase11.add_argument(
        "--env-file",
        default=".env",
        help="Project-relative local env file used for live LLM calls.",
    )
    phase11.add_argument(
        "--briefing-types",
        default="",
        help="Comma-separated Phase 11 briefing types to run. Defaults to all Phase 11 types.",
    )
    phase11.add_argument(
        "--llm-max-retries",
        type=int,
        default=None,
        help="Override LLM_MAX_RETRIES for this Phase 11 run. Use 0 for lightweight smoke tests.",
    )
    phase11.set_defaults(func=phase11_live_llm_dry_run_command)

    phase13 = subparsers.add_parser(
        "phase13-telegram-dry-run",
        help="Create Telegram dry-run manifests for completed briefing run directories.",
    )
    phase13.add_argument(
        "--input-dir",
        default=str(PHASE13_DEFAULT_INPUT_DIR),
        help="Directory containing completed briefing run directories.",
    )
    phase13.add_argument(
        "--output-dir",
        default=str(PHASE13_DEFAULT_OUTPUT_DIR),
        help="Output directory for copied run artifacts, manifests, and reports.",
    )
    phase13.add_argument(
        "--env-file",
        default=".env",
        help="Project-relative local env file. Telegram secrets are not required for dry_run.",
    )
    phase13.add_argument(
        "--briefing-types",
        default="",
        help="Comma-separated briefing types to process. Defaults to all 9 operating briefing types.",
    )
    phase13.set_defaults(func=phase13_telegram_dry_run_command)

    phase13_live = subparsers.add_parser(
        "phase13-live-smoke",
        help="Send one ready Telegram briefing to a test chat with explicit confirmation.",
    )
    phase13_live.add_argument(
        "--phase13-report",
        default=str(PHASE13D_DEFAULT_INPUT_REPORT),
        help="Phase 13C report used to select one ready_to_send run directory.",
    )
    phase13_live.add_argument(
        "--source-run-dir",
        default="",
        help="Optional explicit run directory to send instead of selecting from the Phase 13C report.",
    )
    phase13_live.add_argument(
        "--briefing-type",
        default="",
        help="Briefing type to select when the Phase 13C report has multiple ready_to_send candidates.",
    )
    phase13_live.add_argument(
        "--output-dir",
        default=str(PHASE13D_DEFAULT_OUTPUT_DIR),
        help="Output directory for the copied live smoke run and report.",
    )
    phase13_live.add_argument(
        "--env-file",
        default=".env",
        help="Project-relative local env file with TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID.",
    )
    phase13_live.add_argument(
        "--confirm-live-send",
        action="store_true",
        help="Required before any Telegram API call can be made.",
    )
    phase13_live.set_defaults(func=phase13_live_smoke_command)

