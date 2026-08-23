from __future__ import annotations

import argparse
from .cli_handlers_automation import build_evidence_command
from .cli_handlers_briefing import (
    llm_check_command,
    quality_review_command,
    render_telegram_command,
    run_command,
    send_telegram_command,
)
from .cli_handlers_reports import eval_report_command


def register_output_commands(
    subparsers: argparse._SubParsersAction[argparse.ArgumentParser],
) -> None:
    evidence = subparsers.add_parser(
        "build-evidence",
        help="Generate evidence_pack.json from the morning intraday fixture.",
    )
    evidence.add_argument(
        "--input",
        default="fixtures/intraday_sample_input.json",
        help="Project-relative fixture JSON path.",
    )
    evidence.add_argument(
        "--output-dir",
        default=None,
        help="Override output directory. Defaults to OUTPUT_DIR or outputs.",
    )
    evidence.add_argument(
        "--require-match",
        action="store_true",
        help="Fail if generated evidence differs from expected_evidence_pack.",
    )
    evidence.set_defaults(func=build_evidence_command)

    quality = subparsers.add_parser(
        "quality-review",
        help="Run the first-pass Quality Gate for structured briefing JSON.",
    )
    quality.add_argument(
        "--structured",
        default="samples/expected/structured_briefing.sample.json",
        help="Project-relative structured briefing JSON path.",
    )
    quality.add_argument(
        "--evidence",
        default="samples/expected/evidence_pack.sample.json",
        help="Project-relative evidence pack JSON path.",
    )
    quality.add_argument(
        "--output-dir",
        default=None,
        help="Override output directory. Defaults to OUTPUT_DIR or outputs.",
    )
    quality.set_defaults(func=quality_review_command)

    render = subparsers.add_parser(
        "render-telegram",
        help="Render telegram_preview.txt from structured briefing JSON.",
    )
    render.add_argument(
        "--structured",
        default="samples/expected/structured_briefing.sample.json",
        help="Project-relative structured briefing JSON path.",
    )
    render.add_argument(
        "--output-dir",
        default=None,
        help="Override output directory. Defaults to OUTPUT_DIR or outputs.",
    )
    render.set_defaults(func=render_telegram_command)

    send_telegram = subparsers.add_parser(
        "send-telegram",
        help="Create Telegram delivery payload/manifest and optionally send live.",
    )
    send_telegram.add_argument(
        "--run-dir",
        required=True,
        help="Run directory containing final_briefing.json and review artifacts.",
    )
    send_telegram.add_argument(
        "--mode",
        choices=["preview", "dry_run", "live"],
        default="dry_run",
        help="preview/dry_run do not call Telegram API; live sends only with confirmation.",
    )
    send_telegram.add_argument(
        "--env-file",
        default=".env",
        help="Project-relative local env file. Telegram secrets are required only for live mode.",
    )
    send_telegram.add_argument(
        "--confirm-live-send",
        action="store_true",
        help="Required for live Telegram API calls.",
    )
    send_telegram.set_defaults(func=send_telegram_command)

    llm = subparsers.add_parser(
        "llm-check",
        help="Check or execute a routed LLM call.",
    )
    llm.add_argument(
        "--briefing-type",
        default="morning_intraday_briefing",
        help="Briefing type to route.",
    )
    llm.add_argument(
        "--step",
        default="primary",
        choices=["primary", "fallback", "review"],
        help="Route step to use.",
    )
    llm.add_argument(
        "--prompt",
        default="Return a short JSON object with key ok and value true.",
        help="Prompt for --execute mode.",
    )
    llm.add_argument(
        "--routing",
        default="configs/model_routing.example.json",
        help="Project-relative model routing JSON path.",
    )
    llm.add_argument(
        "--execute",
        action="store_true",
        help="Actually call the selected LLM provider.",
    )
    llm.set_defaults(func=llm_check_command)

    run = subparsers.add_parser(
        "run",
        help="Run a supported briefing vertical slice pipeline.",
    )
    run.add_argument(
        "--input",
        default="fixtures/intraday_sample_input.json",
        help="Project-relative fixture JSON path.",
    )
    run.add_argument(
        "--routing",
        default="configs/model_routing.example.json",
        help="Project-relative model routing JSON path.",
    )
    run.add_argument(
        "--output-dir",
        default=None,
        help="Override output directory. Defaults to OUTPUT_DIR or outputs.",
    )
    run.add_argument(
        "--llm-mode",
        choices=["auto", "sample", "live"],
        default="auto",
        help="auto uses live when secrets exist, otherwise sample analysis.",
    )
    run.add_argument(
        "--require-evidence-match",
        action="store_true",
        help="Fail when generated evidence_pack differs from expected_evidence_pack.",
    )
    run.set_defaults(func=run_command)

    eval_parser = subparsers.add_parser(
        "eval-report",
        help="Generate operational quality case eval report.",
    )
    eval_parser.add_argument(
        "--output-dir",
        default="outputs/eval",
        help="Project-relative eval output directory.",
    )
    eval_parser.set_defaults(func=eval_report_command)

