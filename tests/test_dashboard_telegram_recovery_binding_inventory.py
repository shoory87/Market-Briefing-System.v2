from __future__ import annotations

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from tests.dashboard_recovery_deployment_test_support import (
    FakeBindingDrift,
    FakeGcloudHarness,
)
from tests.dashboard_recovery_security_test_support import (
    DEPLOY_SCRIPT,
    generate_recovery_plan,
    prepare_recovery,
    recovery_request,
    run_recovery_script,
)

_INSPECT = "gcloud_18_telegram_recovery_inspect.dry_run.ps1"
_PRE_ENABLE = "gcloud_18_telegram_recovery_pre_enable_verify.dry_run.ps1"
_ACTIVATE = "gcloud_18_telegram_recovery_activate.operator_run.ps1"
_CORE_VERIFY = "gcloud_18_telegram_recovery_verify.dry_run.ps1"
_POST_VERIFY = "gcloud_18_telegram_recovery_post_enable_verify.dry_run.ps1"
_ROLES = (
    "marketBriefing.telegramRecoveryState",
    "marketBriefing.telegramRecoveryAuditCreate",
    "marketBriefing.telegramRecoveryAuditRead",
    "marketBriefing.telegramRecoveryEvidence",
    "marketBriefing.telegramAuditRepair",
)
_CONDITION_VARIANTS = (
    "wrong_title",
    "missing_title",
    "wrong_expression",
    "wrong_prefix",
    "wrong_version",
)
_DRIFTS = (
    "broader_same_member",
    "duplicate_exact",
    "additional_member",
    *_CONDITION_VARIANTS,
    "unconditional",
)


class _PlanIdentity(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="ignore", frozen=True)

    plan_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")


class _Inspection(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="ignore", frozen=True)

    status: str
    storage_bindings_exact: bool


class _Verification(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="ignore", frozen=True)

    status: str
    storage_bindings_exact: bool


class DashboardTelegramRecoveryBindingInventoryTests(unittest.TestCase):
    def test_every_role_rejects_non_total_binding_inventory_across_all_stages(
        self,
    ) -> None:
        # Given
        with TemporaryDirectory() as temp_dir:
            root = generate_recovery_plan(recovery_request(Path(temp_dir)))
            harness = FakeGcloudHarness.create(Path(temp_dir) / "fake")
            self.assertEqual(prepare_recovery(root, harness), [0, 0])
            self.assertEqual(run_recovery_script(root, harness, DEPLOY_SCRIPT), 0)
            plan = _PlanIdentity.model_validate_json(
                (root / "dashboard_telegram_recovery_deployment_plan.json").read_bytes()
            )
            self._write_route_artifact(root, plan.plan_fingerprint, "PRE_ENABLE")
            baseline = harness.run_script(root / _PRE_ENABLE)
            self.assertEqual(baseline.returncode, 0, baseline.stderr)
            receipt_path = root / "telegram_recovery_pre_enable_receipt.json"
            canonical_receipt = receipt_path.read_bytes()
            receipt_sha = self._receipt_sha(baseline.stdout)
            self._write_route_artifact(root, plan.plan_fingerprint, "POST_ENABLE")

            for role_id in _ROLES:
                for drift in _DRIFTS:
                    with self.subTest(role_id=role_id, drift=drift):
                        condition_variant = (
                            drift if drift in _CONDITION_VARIANTS else None
                        )
                        drift_kind = (
                            "wrong_condition"
                            if condition_variant is not None
                            else drift
                        )
                        harness.set_binding_drift(
                            FakeBindingDrift(role_id, drift_kind, condition_variant)
                        )

                        # When: inspect and pre-enable verification
                        inspected = harness.run_script(root / _INSPECT)
                        inspection = _Inspection.model_validate_json(
                            (root / "telegram_recovery_inspection.json").read_bytes()
                        )
                        _ = receipt_path.write_bytes(canonical_receipt)
                        pre_enabled = harness.run_script(root / _PRE_ENABLE)
                        receipt_available = receipt_path.exists()

                        # When: unavailable receipt and restored stale receipt activation
                        harness.clear_argv()
                        unavailable_activation = harness.run_script(
                            root / _ACTIVATE,
                            (
                                "-ConfirmRecoveryActivation",
                                "-PreEnableReceiptSha256",
                                receipt_sha,
                            ),
                        )
                        unavailable_activation_argv = harness.argv()
                        _ = receipt_path.write_bytes(canonical_receipt)
                        harness.clear_argv()
                        stale_activation = harness.run_script(
                            root / _ACTIVATE,
                            (
                                "-ConfirmRecoveryActivation",
                                "-PreEnableReceiptSha256",
                                receipt_sha,
                            ),
                        )
                        stale_activation_updates = self._service_updates(harness.argv())

                        # When: core and composed post-enable verification
                        core = harness.run_script(root / _CORE_VERIFY)
                        verification = _Verification.model_validate_json(
                            (root / "telegram_recovery_verification.json").read_bytes()
                        )
                        post = harness.run_script(root / _POST_VERIFY)
                        harness.clear_binding_drift()

                        # Then
                        self.assertEqual(inspected.returncode, 0)
                        self.assertEqual(inspection.status, "DRIFT_REVIEW_REQUIRED")
                        self.assertFalse(inspection.storage_bindings_exact)
                        self.assertNotEqual(pre_enabled.returncode, 0)
                        self.assertFalse(receipt_available)
                        self.assertNotEqual(unavailable_activation.returncode, 0)
                        self.assertEqual(unavailable_activation_argv, [])
                        self.assertNotEqual(stale_activation.returncode, 0)
                        self.assertEqual(stale_activation_updates, [])
                        self.assertNotEqual(core.returncode, 0)
                        self.assertEqual(verification.status, "FAIL")
                        self.assertFalse(verification.storage_bindings_exact)
                        self.assertNotEqual(post.returncode, 0)
                        self.assertEqual(
                            harness.plain_environment_value(
                                "TELEGRAM_PARTIAL_RECOVERY_ENABLED"
                            ),
                            "false",
                        )

    @staticmethod
    def _write_route_artifact(root: Path, fingerprint: str, stage: str) -> None:
        payload = {
            "schema_version": "telegram_recovery_route_boundary.v1",
            "plan_fingerprint": fingerprint,
            "stage": stage,
            "unauthenticated_status": 401,
            "authenticated_routes_executable": stage == "POST_ENABLE",
        }
        if stage == "PRE_ENABLE":
            payload["disabled_authenticated_status"] = 503
        _ = (
            root / f"telegram_recovery_route_boundary_{stage.lower()}.json"
        ).write_text(
            json.dumps(payload, separators=(",", ":")),
            encoding="utf-8",
        )

    @staticmethod
    def _receipt_sha(stdout: str) -> str:
        marker = "pre_enable_receipt_sha256="
        return next(
            line.removeprefix(marker)
            for line in stdout.splitlines()
            if line.startswith(marker)
        )

    @staticmethod
    def _service_updates(argv: list[list[str]]) -> list[list[str]]:
        return [call for call in argv if call[:3] == ["run", "services", "update"]]


if __name__ == "__main__":
    _ = unittest.main()
