from __future__ import annotations

import os
import re
from datetime import date
from pathlib import Path
from typing import Final

from .current_documentation_sync import current_documentation_sync
from .errors import MarketBriefingError
from .final_regression_models import (
    CollectorScope,
    FinalRegressionCloseoutReport,
    FinalRegressionCloseoutRequest,
    RegressionCheck,
    RegressionCommandResult,
    RegressionCommandRunner,
)
from .final_regression_runner import SubprocessRegressionRunner
from .jsonio import write_json_file

DEFAULT_OUTPUT_DIR: Final = Path("outputs") / "final_regression_closeout"
SCHEMA_VERSION: Final = "final_regression_report.v3"
COLLECTOR_SCOPE_ENV: Final = "FINAL_REGRESSION_COLLECTOR_SCOPE"
MINIMUM_UNITTEST_COUNT: Final = 1246
_UNITTEST_COUNT: Final = re.compile(r"Ran\s+(\d+)\s+tests?")
_EVAL_COUNT: Final = re.compile(r"passed:\s*(\d+)/(\d+)")
_READY_COUNT: Final = re.compile(r"ready_count:\s*(\d+)")
_MISSING_COUNT: Final = re.compile(r"missing_count:\s*(\d+)")
_SKIPPED_COUNT: Final = re.compile(r"skipped=(\d+)")
_SENTINEL: Final = re.compile(
    r"NO_LIVE_CALL_SENTINEL armed=(true|false) exercised=(true|false)"
)
_BOOTSTRAP: Final = re.compile(
    r'TELEGRAM_RECOVERY_BOOTSTRAP \{"accepted":true,'
    + r'"bootstrap_order":"sentinel_before_fixtures",'
    + r'"schema_version":"telegram_recovery_bootstrap.v1"\}'
)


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
        and unittest_count >= MINIMUM_UNITTEST_COUNT
    )
    recovery_passed, recovery_count, sentinel_armed, sentinel_exercised = (
        _telegram_recovery_result(results[RegressionCheck.TELEGRAM_PARTIAL_RECOVERY])
    )
    sample_passed = results[RegressionCheck.SAMPLE_VALIDATION].return_code == 0
    eval_passed, eval_count = _eval_result(results[RegressionCheck.EVAL_REPORT])
    collector_passed, collector_count = _collector_result(
        results[RegressionCheck.COLLECTOR_READINESS]
    )
    collector_scope = _collector_scope()
    operational_credentials_verified = (
        collector_scope == "operational_credentials" and collector_passed
    )
    documentation_passed = current_documentation_sync(request.project_root)
    issues = _issues(
        unittest_passed=unittest_passed,
        recovery_passed=recovery_passed,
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
        "telegram_partial_recovery_passed": recovery_passed,
        "telegram_partial_recovery_test_count": recovery_count,
        "telegram_partial_recovery_sentinel_armed": sentinel_armed,
        "telegram_partial_recovery_sentinel_exercised": sentinel_exercised,
        "sample_validation_passed": sample_passed,
        "eval_passed": eval_passed,
        "eval_case_count": eval_count,
        "collector_scope": collector_scope,
        "collector_scope_passed": collector_passed,
        "collector_operational_credentials_verified": (
            operational_credentials_verified
        ),
        "collector_ready_count": collector_count,
        "documentation_sync_passed": documentation_passed,
        "issues": issues,
        "command_output_persisted": False,
        "external_mutation_performed": False,
        "gcp_mutation_performed": False,
        "telegram_api_call_performed": False,
    }
    report_dir = (request.output_dir / request.date_kst).resolve()
    write_json_file(report_dir / "final_regression_report.json", dict(report))
    _ = (report_dir / "final_regression_report.md").write_text(
        _markdown(report),
        encoding="utf-8",
    )
    return report


def _unittest_count(result: RegressionCommandResult) -> int:
    match = _UNITTEST_COUNT.search(f"{result.stdout}\n{result.stderr}")
    return int(match.group(1)) if match is not None else 0


def _telegram_recovery_result(
    result: RegressionCommandResult,
) -> tuple[bool, int, bool, bool]:
    output = f"{result.stdout}\n{result.stderr}"
    count = _unittest_count(result)
    sentinel = _SENTINEL.search(output)
    armed = sentinel is not None and sentinel.group(1) == "true"
    exercised = sentinel is not None and sentinel.group(2) == "true"
    skipped = _SKIPPED_COUNT.search(output)
    skipped_count = int(skipped.group(1)) if skipped is not None else 0
    bootstrap_passed = _BOOTSTRAP.search(output) is not None
    passed = (
        result.return_code == 0
        and count > 0
        and skipped_count == 0
        and bootstrap_passed
        and armed
        and exercised
    )
    return passed, count, armed, exercised


def _eval_result(result: RegressionCommandResult) -> tuple[bool, int]:
    match = _EVAL_COUNT.search(result.stdout)
    if match is None:
        return False, 0
    passed = int(match.group(1))
    total = int(match.group(2))
    return result.return_code == 0 and passed == total and total >= 70, total


def _collector_scope() -> CollectorScope:
    value = os.environ.get(COLLECTOR_SCOPE_ENV, "operational_credentials")
    if value == "operational_credentials":
        return "operational_credentials"
    if value == "secret_free_contract":
        return "secret_free_contract"
    message = (
        f"{COLLECTOR_SCOPE_ENV} must be operational_credentials "
        "or secret_free_contract."
    )
    raise FinalRegressionCloseoutError(message)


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
    recovery_passed: bool,
    sample_passed: bool,
    eval_passed: bool,
    collector_passed: bool,
    documentation_passed: bool,
) -> list[str]:
    checks = (
        ("unittest_failed", unittest_passed),
        ("telegram_partial_recovery_failed", recovery_passed),
        ("sample_validation_failed", sample_passed),
        ("eval_report_failed", eval_passed),
        ("collector_scope_failed", collector_passed),
        ("documentation_sync_failed", documentation_passed),
    )
    return [name for name, passed in checks if not passed]


def _validate_request(request: FinalRegressionCloseoutRequest) -> None:
    try:
        _ = date.fromisoformat(request.date_kst)
    except ValueError as exc:
        raise FinalRegressionCloseoutError("date_kst must be YYYY-MM-DD.") from exc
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
            (
                "- Telegram partial recovery: "
                f"`{report['telegram_partial_recovery_passed']}` "
                f"({report['telegram_partial_recovery_test_count']} tests)"
            ),
            (
                "- no-live-call sentinel: "
                f"armed=`{report['telegram_partial_recovery_sentinel_armed']}` "
                f"exercised=`{report['telegram_partial_recovery_sentinel_exercised']}`"
            ),
            f"- sample validation: `{report['sample_validation_passed']}`",
            f"- evaluation cases: `{report['eval_case_count']}`",
            f"- collector scope: `{report['collector_scope']}`",
            f"- collector scope passed: `{report['collector_scope_passed']}`",
            (
                "- operational credentials verified: "
                f"`{report['collector_operational_credentials_verified']}`"
            ),
            f"- collector scope count: `{report['collector_ready_count']}`",
            f"- documentation sync: `{report['documentation_sync_passed']}`",
            f"- issues: `{issues}`",
            "- command output persisted: `false`",
            "- external mutation performed: `false`",
            "",
        ]
    )
