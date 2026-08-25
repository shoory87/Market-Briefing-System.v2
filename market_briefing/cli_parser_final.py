from __future__ import annotations

import argparse
from pathlib import Path
from typing import Protocol

from .final_regression_closeout import (
    DEFAULT_OUTPUT_DIR,
    run_final_regression_closeout,
)
from .final_regression_models import FinalRegressionCloseoutRequest
from .time_utils import now_kst


class FinalRegressionArgs(Protocol):
    project_root: str
    date_kst: str
    output_dir: str


class FinalSubparsers(Protocol):
    def add_parser(self, name: str, *, help: str) -> argparse.ArgumentParser: ...


def final_regression_closeout_command(args: FinalRegressionArgs) -> int:
    report = run_final_regression_closeout(
        FinalRegressionCloseoutRequest(
            project_root=Path(args.project_root),
            date_kst=args.date_kst,
            output_dir=Path(args.output_dir),
        )
    )
    print(f"status: {report['status']}")
    recovery_summary = "".join(
        (
            "telegram_partial_recovery: ",
            f"passed={report['telegram_partial_recovery_passed']} ",
            f"tests={report['telegram_partial_recovery_test_count']}",
        )
    )
    print(recovery_summary)
    print("external_mutation_performed: False")
    return 0 if report["status"] == "PASS" else 2


def register_final_commands(subparsers: FinalSubparsers) -> None:
    closeout = subparsers.add_parser(
        "final-regression-closeout",
        help="Run and aggregate final local regression and documentation checks.",
    )
    _ = closeout.add_argument("--project-root", default=".")
    _ = closeout.add_argument(
        "--date-kst",
        default=now_kst().date().isoformat(),
    )
    _ = closeout.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR))
    closeout.set_defaults(func=final_regression_closeout_command)
