from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from pydantic import TypeAdapter

from market_briefing.dashboard_operations_deployment_plan import (
    DashboardOperationsDeploymentRequest,
    generate_dashboard_operations_deployment_plan,
)
from market_briefing.dashboard_telegram_recovery_policy import RecoveryStoragePolicy

_POLICY = TypeAdapter(RecoveryStoragePolicy)


def _generate(output_dir: Path) -> Path:
    request = DashboardOperationsDeploymentRequest(
        date_kst="2026-08-24",
        output_dir=output_dir,
        project_id="marketsignalnote-v2",
        region="asia-northeast3",
        repository="market-briefing",
        image_name="market-briefing-system-v2",
        image_tag="dashboard-recovery-20260824",
        service_name="market-briefing-dashboard",
        runtime_service_account="market-briefing-dashboard",
        artifact_bucket="marketsignalnote-v2-briefing-artifacts",
    )
    _ = generate_dashboard_operations_deployment_plan(request)
    return output_dir / "2026-08-24"


class DashboardAuditRepairIamTests(unittest.TestCase):
    def test_dedicated_repair_role_has_create_get_only_on_exact_prefixes(self) -> None:
        # Given / When
        with TemporaryDirectory() as directory:
            root = _generate(Path(directory))
            policy = _POLICY.validate_json(
                (root / "telegram_recovery_storage_policy.json").read_bytes()
            )

        # Then
        roles = {item["role_id"]: item for item in policy["roles"]}
        repair = roles["marketBriefing.telegramAuditRepair"]
        self.assertEqual(
            repair["permissions"],
            ["storage.objects.create", "storage.objects.get"],
        )
        condition = repair["condition_expression"]
        self.assertIn("telegram_recovery_audit_repairs/v1/intents/", condition)
        self.assertIn("telegram_recovery_audit_repairs/v1/claims/", condition)
        self.assertIn("telegram_recovery_audit_repair_receipts/v1/receipts/", condition)
        self.assertNotIn("storage.objects.list", str(repair))
        self.assertNotIn("storage.objects.update", str(repair))
        self.assertNotIn("storage.objects.delete", str(repair))
