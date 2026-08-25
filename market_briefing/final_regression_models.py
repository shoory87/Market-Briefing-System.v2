from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Literal, Protocol, TypedDict

CollectorScope = Literal["operational_credentials", "secret_free_contract"]


class RegressionCheck(StrEnum):
    UNITTEST = "unittest"
    TELEGRAM_PARTIAL_RECOVERY = "telegram_partial_recovery"
    SAMPLE_VALIDATION = "sample_validation"
    EVAL_REPORT = "eval_report"
    COLLECTOR_READINESS = "collector_readiness"


@dataclass(frozen=True, slots=True)
class RegressionCommandResult:
    return_code: int
    stdout: str
    stderr: str


@dataclass(frozen=True, slots=True)
class FinalRegressionCloseoutRequest:
    project_root: Path
    date_kst: str
    output_dir: Path


class RegressionCommandRunner(Protocol):
    def run(
        self,
        check: RegressionCheck,
        *,
        project_root: Path,
    ) -> RegressionCommandResult: ...


class FinalRegressionCloseoutReport(TypedDict):
    schema_version: str
    phase: str
    date_kst: str
    status: Literal["PASS", "FAIL"]
    unittest_passed: bool
    unittest_count: int
    telegram_partial_recovery_passed: bool
    telegram_partial_recovery_test_count: int
    telegram_partial_recovery_sentinel_armed: bool
    telegram_partial_recovery_sentinel_exercised: bool
    sample_validation_passed: bool
    eval_passed: bool
    eval_case_count: int
    collector_scope: CollectorScope
    collector_scope_passed: bool
    collector_operational_credentials_verified: bool
    collector_ready_count: int
    documentation_sync_passed: bool
    issues: list[str]
    command_output_persisted: bool
    external_mutation_performed: bool
    gcp_mutation_performed: bool
    telegram_api_call_performed: bool
