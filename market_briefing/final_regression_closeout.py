from __future__ import annotations

from datetime import date
from pathlib import Path
import re
from typing import Final

from .current_documentation_sync import current_documentation_sync
from .errors import MarketBriefingError
from .final_regression_models import (
    FinalRegressionCloseoutReport,
    FinalRegressionCloseoutRequest,
    RegressionCheck,
    RegressionCommandResult,
    RegressionCommandRunner,
)
from .final_regression_runner import SubprocessRegressionRunner
from .jsonio import write_json_file


DEFAULT_OUTPUT_DIR: Final = Path("outputs") / "final_regression_closeout"
SCHEMA_VERSION: Final = "final_regression_report.v1"
_UNITTEST_COUNT: Final = re.compile(r"Ran\s+(\d+)\s+tests?")
_EVAL_COUNT: Final = re.compile(r"passed:\s*(\d+)/(\d+)")
_READY_COUNT: Final = re.compile(r"ready_count:\s*(\d+)")
_MISSING_COUNT: Final = re.compile(r"missing_count:\s*(\d+)")


class FinalRegressionCloseoutError(MarketBriefingError):
    """Raised when the final regression closeout cannot be completed."""


def run_final_regression_closeout(
    request: FinalRegressionCloseoutRequest,
    *,
    runner: RegressionCommandRunner | None = None,
) -> FinalRegressionCloseoutReport:
    _validate_request(request)
    resolved_runner = runner or SubprocessRegressionRunner()
    results = {
        check: resolved_runner.run(
            check,
            project_root=request.project_root.resolve(),
        )
        for check in RegressionCheck
    }
    unittest_count = _unittest_count(results[RegressionCheck.UNITTEST])
    unittest_passed = (
        results[RegressionCheck.UNITTEST].return_code == 0
        and unittest_count > 0
    )
    sample_passed = (
        results[RegressionCheck.SAMPLE_VALIDATION].return_code == 0
    )
    eval_passed, eval_count = _eval_result(
        results[RegressionCheck.EVAL_REPORT]
    )
    collector_passed, collector_count = _collector_result(
        results[RegressionCheck.COLLECTOR_READINESS]
    )
    documentation_passed = current_documentation_sync(request.project_root)
    issues = _issues(
        unittest_passed=unittest_passed,
        sample_passed=sample_passed,
        eval_passed=eval_passed,
        collector_passed=collector_passed,
        documentation_passed=documentation_passed,
    )
    report: FinalRegressionCloseoutReport = {
        "schema_version": SCHEMA_VERSION,
        "phase": "final_regression_validation",
        "date_kst": request.date_kst,
        "status": "PASS" if not issues else "FAIL",
        "unittest_passed": unittest_passed,
        "unittest_count": unittest_count,
        "sample_validation_passed": sample_passed,
        "eval_passed": eval_passed,
        "eval_case_count": eval_count,
        "collector_readiness_passed": collector_passed,
        "collector_ready_count": collector_count,
        "documentation_sync_passed": documentation_passed,
        "issues": issues,
        "command_output_persisted": False,
        "external_mutation_performed": False,
        "gcp_mutation_performed": False,
        "telegram_api_call_performed": False,
    }
    report_dir = (request.output_dir / request.date_kst).resolve()
    write_json_file(report_dir / "final_regression_report.json", report)
    (report_dir / "final_regression_report.md").write_text(
        _markdown(report),
        encoding="utf-8",
    )
    return report


def _unittest_count(result: RegressionCommandResult) -> int:
    match = _UNITTEST_COUNT.search(f"{result.stdout}\n{result.stderr}")
    return int(match.group(1)) if match is not None else 0


def _eval_result(result: RegressionCommandResult) -> tuple[bool, int]:
    match = _EVAL_COUNT.search(result.stdout)
    if match is None:
        return False, 0
    passed = int(match.group(1))
    total = int(match.group(2))
    return result.return_code == 0 and passed == total and total >= 70, total


def _collector_result(
    result: RegressionCommandResult,
) -> tuple[bool, int]:
    ready_match = _READY_COUNT.search(result.stdout)
    missing_match = _MISSING_COUNT.search(result.stdout)
    if ready_match is None or missing_match is None:
        return False, 0
    ready = int(ready_match.group(1))
    missing = int(missing_match.group(1))
    return result.return_code == 0 and ready >= 21 and missing == 0, ready


def _issues(
    *,
    unittest_passed: bool,
    sample_passed: bool,
    eval_passed: bool,
    collector_passed: bool,
    documentation_passed: bool,
) -> list[str]:
    checks = (
        ("unittest_failed", unittest_passed),
        ("sample_validation_failed", sample_passed),
        ("eval_report_failed", eval_passed),
        ("collector_readiness_failed", collector_passed),
        ("documentation_sync_failed", documentation_passed),
    )
    return [name for name, passed in checks if not passed]


def _validate_request(request: FinalRegressionCloseoutRequest) -> None:
    try:
        date.fromisoformat(request.date_kst)
    except ValueError as exc:
        raise FinalRegressionCloseoutError(
            "date_kst must be YYYY-MM-DD."
        ) from exc
    if not request.project_root.is_dir():
        raise FinalRegressionCloseoutError("project_root does not exist.")


def _markdown(report: FinalRegressionCloseoutReport) -> str:
    issues = ", ".join(report["issues"]) if report["issues"] else "none"
    return "\n".join(
        [
            "# Final Regression Closeout",
            "",
            f"- status: `{report['status']}`",
            f"- unittest: `{report['unittest_count']}`",
            f"- sample validation: `{report['sample_validation_passed']}`",
            f"- evaluation cases: `{report['eval_case_count']}`",
            f"- collectors ready: `{report['collector_ready_count']}`",
            f"- documentation sync: `{report['documentation_sync_passed']}`",
            f"- issues: `{issues}`",
            "- command output persisted: `false`",
            "- external mutation performed: `false`",
            "",
        ]
    )
