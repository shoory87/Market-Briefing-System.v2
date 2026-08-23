from __future__ import annotations

import argparse
from pathlib import Path

from .final_regression_closeout import (
    DEFAULT_OUTPUT_DIR,
    run_final_regression_closeout,
)
from .final_regression_models import FinalRegressionCloseoutRequest
from .time_utils import now_kst


def final_regression_closeout_command(args: argparse.Namespace) -> int:
    report = run_final_regression_closeout(
        FinalRegressionCloseoutRequest(
            project_root=Path(args.project_root),
            date_kst=args.date_kst,
            output_dir=Path(args.output_dir),
        )
    )
    print(f"status: {report['status']}")
    print("external_mutation_performed: False")
    return 0 if report["status"] == "PASS" else 2


def register_final_commands(
    subparsers: argparse._SubParsersAction[argparse.ArgumentParser],
) -> None:
    closeout = subparsers.add_parser(
        "final-regression-closeout",
        help="Run and aggregate final local regression and documentation checks.",
    )
    closeout.add_argument("--project-root", default=".")
    closeout.add_argument("--date-kst", default=now_kst().date().isoformat())
    closeout.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR))
    closeout.set_defaults(func=final_regression_closeout_command)
