from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from market_briefing.dashboard_operations_deployment_plan import (
    DashboardOperationsDeploymentRequest,
    generate_dashboard_operations_deployment_plan,
)
from tests.dashboard_recovery_deployment_test_support import FakeGcloudHarness


class _RecoveryPlanIdentity(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="ignore", frozen=True)

    plan_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")


@dataclass(frozen=True, slots=True)
class RecoveryScriptInvocation:
    filename: str
    arguments: tuple[str, ...]


IAM_SCRIPT = RecoveryScriptInvocation(
    "gcloud_18_telegram_recovery_iam_enable.operator_run.ps1",
    ("-ConfirmRecoveryIam",),
)
SECRET_SCRIPT = RecoveryScriptInvocation(
    "gcloud_18_telegram_recovery_secret_bindings.operator_run.ps1",
    ("-ConfirmRecoverySecretBindings",),
)
DEPLOY_SCRIPT = RecoveryScriptInvocation(
    "gcloud_18_telegram_recovery_prepare.operator_run.ps1",
    ("-ConfirmRecoveryPreparation",),
)
PRE_ENABLE_SCRIPT = RecoveryScriptInvocation(
    "gcloud_18_telegram_recovery_pre_enable_verify.dry_run.ps1",
    (),
)
ACTIVATE_SCRIPT = RecoveryScriptInvocation(
    "gcloud_18_telegram_recovery_activate.operator_run.ps1",
    (),
)
VERIFY_SCRIPT = RecoveryScriptInvocation(
    "gcloud_18_telegram_recovery_verify.dry_run.ps1",
    (),
)
ROLLBACK_SCRIPT = RecoveryScriptInvocation(
    "gcloud_18_telegram_recovery_rollback.operator_run.ps1",
    ("-ConfirmRecoveryRollback",),
)


def recovery_request(output_dir: Path) -> DashboardOperationsDeploymentRequest:
    return DashboardOperationsDeploymentRequest(
        date_kst="2026-08-24",
        output_dir=output_dir,
        project_id="marketsignalnote-v2",
        region="asia-northeast3",
        repository="market-briefing",
        image_name="market-briefing-system-v2",
        image_tag="dashboard-recovery-security-20260824",
        service_name="market-briefing-dashboard",
        runtime_service_account="market-briefing-dashboard",
        artifact_bucket="marketsignalnote-v2-briefing-artifacts",
    )


def generate_recovery_plan(request: DashboardOperationsDeploymentRequest) -> Path:
    _ = generate_dashboard_operations_deployment_plan(request)
    return request.output_dir / request.date_kst


def run_recovery_script(
    root: Path,
    harness: FakeGcloudHarness,
    invocation: RecoveryScriptInvocation,
) -> int:
    return harness.run_script(
        root / invocation.filename,
        invocation.arguments,
    ).returncode


def invoke_recovery_with_receipt_failure(
    root: Path,
    harness: FakeGcloudHarness,
    stage: str,
) -> subprocess.CompletedProcess[str]:
    return harness.run_script(
        root / ROLLBACK_SCRIPT.filename,
        ROLLBACK_SCRIPT.arguments,
        {"MARKET_BRIEFING_TEST_RECEIPT_FAILURE": stage},
    )


def run_recovery_with_receipt_failure(
    root: Path,
    harness: FakeGcloudHarness,
    stage: str,
) -> int:
    return invoke_recovery_with_receipt_failure(root, harness, stage).returncode


def count_calls(argv: list[list[str]], prefix: tuple[str, ...]) -> int:
    return sum(call[: len(prefix)] == list(prefix) for call in argv)


def prepare_recovery(root: Path, harness: FakeGcloudHarness) -> list[int]:
    return [
        run_recovery_script(root, harness, IAM_SCRIPT),
        run_recovery_script(root, harness, SECRET_SCRIPT),
    ]


def enable_recovery(root: Path, harness: FakeGcloudHarness) -> list[int]:
    preparation = prepare_recovery(root, harness)
    prepared = run_recovery_script(root, harness, DEPLOY_SCRIPT)
    if preparation != [0, 0] or prepared != 0:
        return [*preparation, prepared]
    plan = _RecoveryPlanIdentity.model_validate_json(
        (root / "dashboard_telegram_recovery_deployment_plan.json").read_bytes()
    )
    _ = (root / "telegram_recovery_route_boundary_pre_enable.json").write_text(
        json.dumps(
            {
                "schema_version": "telegram_recovery_route_boundary.v1",
                "plan_fingerprint": plan.plan_fingerprint,
                "stage": "PRE_ENABLE",
                "unauthenticated_status": 401,
                "disabled_authenticated_status": 503,
                "authenticated_routes_executable": False,
            },
            separators=(",", ":"),
        ),
        encoding="utf-8",
    )
    verified = harness.run_script(root / PRE_ENABLE_SCRIPT.filename)
    if verified.returncode != 0:
        return [*preparation, verified.returncode]
    marker = "pre_enable_receipt_sha256="
    receipt_sha = next(
        line.removeprefix(marker)
        for line in verified.stdout.splitlines()
        if line.startswith(marker)
    )
    activated = harness.run_script(
        root / ACTIVATE_SCRIPT.filename,
        ("-ConfirmRecoveryActivation", "-PreEnableReceiptSha256", receipt_sha),
    )
    return [*preparation, activated.returncode]
