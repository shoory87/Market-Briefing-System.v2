from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from tests.dashboard_recovery_deployment_test_support import FakeGcloudHarness
from tests.dashboard_recovery_security_test_support import (
    DEPLOY_SCRIPT,
    generate_recovery_plan,
    prepare_recovery,
    recovery_request,
    run_recovery_script,
)

_PREPARE = "gcloud_18_telegram_recovery_prepare.operator_run.ps1"
_PRE_ENABLE = "gcloud_18_telegram_recovery_pre_enable_verify.dry_run.ps1"
_ACTIVATE = "gcloud_18_telegram_recovery_activate.operator_run.ps1"
_POST_ENABLE = "gcloud_18_telegram_recovery_post_enable_verify.dry_run.ps1"


class _FakeEnvironmentItem(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="ignore", frozen=True)

    name: str
    value: str | None = None


class _FakeGcloudState(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="ignore", frozen=True)

    env: tuple[_FakeEnvironmentItem, ...]


class _RecoveryPlan(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="ignore", frozen=True)

    plan_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    artifacts: tuple[str, ...]


class DashboardTelegramRecoveryRolloutStagingTests(unittest.TestCase):
    def test_generated_workflow_separates_preparation_verification_and_activation(
        self,
    ) -> None:
        # Given
        with TemporaryDirectory() as temp_dir:
            root = generate_recovery_plan(recovery_request(Path(temp_dir)))

            # When
            scripts = {
                name: (root / name).read_text(encoding="utf-8")
                for name in (_PREPARE, _PRE_ENABLE, _ACTIVATE, _POST_ENABLE)
            }

        # Then
        self.assertIn("TELEGRAM_PARTIAL_RECOVERY_ENABLED = 'false'", scripts[_PREPARE])
        self.assertNotIn("TELEGRAM_PARTIAL_RECOVERY_ENABLED=true", scripts[_PREPARE])
        self.assertIn("telegram_recovery_pre_enable_receipt.json", scripts[_PRE_ENABLE])
        self.assertIn("Read-StrictPreEnableReceipt", scripts[_ACTIVATE])
        self.assertIn("-ConfirmRecoveryActivation", scripts[_ACTIVATE])
        self.assertIn("TELEGRAM_PARTIAL_RECOVERY_ENABLED=true", scripts[_ACTIVATE])
        self.assertIn("POST_ENABLE", scripts[_POST_ENABLE])

    def test_exact_partial_preparation_is_completed_while_feature_stays_disabled(
        self,
    ) -> None:
        # Given
        with TemporaryDirectory() as temp_dir:
            root = generate_recovery_plan(recovery_request(Path(temp_dir)))
            harness = FakeGcloudHarness.create(Path(temp_dir) / "fake")
            self.assertEqual(prepare_recovery(root, harness), [0, 0])
            harness.add_plain_environment(
                "TELEGRAM_PARTIAL_RECOVERY_ENABLED",
                "false",
            )
            harness.clear_argv()

            # When
            result = run_recovery_script(root, harness, DEPLOY_SCRIPT)
            state = _FakeGcloudState.model_validate_json(
                harness.state_path.read_bytes()
            )
            plain = {
                item.name: item.value for item in state.env if item.value is not None
            }

            # Then
            self.assertEqual(result, 0)
            self.assertEqual(plain["TELEGRAM_PARTIAL_RECOVERY_ENABLED"], "false")
            self.assertEqual(
                plain["TELEGRAM_PARTIAL_RECOVERY_GCS_PREFIX"], "telegram_recovery/"
            )
            updates = [
                call
                for call in harness.argv()
                if call[:3] == ["run", "services", "update"]
            ]
            self.assertEqual(len(updates), 1)
            self.assertNotIn(
                "TELEGRAM_PARTIAL_RECOVERY_ENABLED=false",
                next(arg for arg in updates[0] if arg.startswith("--update-env-vars=")),
            )

    def test_activation_without_canonical_pre_enable_receipt_makes_no_mutation(
        self,
    ) -> None:
        # Given
        with TemporaryDirectory() as temp_dir:
            root = generate_recovery_plan(recovery_request(Path(temp_dir)))
            harness = FakeGcloudHarness.create(Path(temp_dir) / "fake")

            # When
            result = harness.run_script(
                root / _ACTIVATE,
                ("-ConfirmRecoveryActivation",),
            )

            # Then
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(harness.argv(), [])

    def test_inspection_inventory_includes_fifth_role_and_iam_readiness(self) -> None:
        # Given
        with TemporaryDirectory() as temp_dir:
            root = generate_recovery_plan(recovery_request(Path(temp_dir)))

            # When
            script = (
                root / "gcloud_18_telegram_recovery_inspect.dry_run.ps1"
            ).read_text(encoding="utf-8")

        # Then
        self.assertIn("marketBriefing.telegramAuditRepair", script)
        self.assertIn("storage_roles_exact", script)
        self.assertIn("storage_bindings_exact", script)
        self.assertIn("iap_only_invoker", script)
        self.assertIn("configuration_classification", script)

    def test_pre_and_post_verification_require_stage_bound_route_artifacts(
        self,
    ) -> None:
        # Given
        with TemporaryDirectory() as temp_dir:
            root = generate_recovery_plan(recovery_request(Path(temp_dir)))

            # When
            pre = (root / _PRE_ENABLE).read_text(encoding="utf-8")
            post = (root / _POST_ENABLE).read_text(encoding="utf-8")
            plan = _RecoveryPlan.model_validate_json(
                (root / "dashboard_telegram_recovery_deployment_plan.json").read_bytes()
            )

        # Then
        self.assertIn("telegram_recovery_route_boundary_pre_enable.json", pre)
        self.assertIn("disabled_authenticated_status", pre)
        self.assertIn("unauthenticated_status", pre)
        self.assertIn("telegram_recovery_route_boundary_post_enable.json", post)
        self.assertIn("authenticated_routes_executable", post)
        self.assertIn(_PRE_ENABLE, plan.artifacts)
        self.assertIn(_ACTIVATE, plan.artifacts)
        self.assertIn(_POST_ENABLE, plan.artifacts)


if __name__ == "__main__":
    _ = unittest.main()
