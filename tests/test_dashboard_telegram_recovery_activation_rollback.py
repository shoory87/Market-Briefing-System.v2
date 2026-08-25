from __future__ import annotations

import json
import subprocess
import unittest
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from tests.dashboard_recovery_deployment_test_support import FakeGcloudHarness
from tests.dashboard_recovery_security_test_support import (
    DEPLOY_SCRIPT,
    ROLLBACK_SCRIPT,
    generate_recovery_plan,
    prepare_recovery,
    recovery_request,
    run_recovery_script,
)

_PRE_ENABLE = "gcloud_18_telegram_recovery_pre_enable_verify.dry_run.ps1"
_ACTIVATE = "gcloud_18_telegram_recovery_activate.operator_run.ps1"
_EXPECTED_PLAIN = (
    ("TELEGRAM_PARTIAL_RECOVERY_ENABLED", "false"),
    ("TELEGRAM_PARTIAL_RECOVERY_GCS_BUCKET", "marketsignalnote-v2-briefing-artifacts"),
    ("TELEGRAM_PARTIAL_RECOVERY_GCS_PREFIX", "telegram_recovery/"),
    ("TELEGRAM_PARTIAL_RECOVERY_BOT_TOKEN_SOURCE", "TELEGRAM_BOT_TOKEN"),
    ("TELEGRAM_PARTIAL_RECOVERY_CHAT_ID_SOURCE", "TELEGRAM_CHAT_ID"),
    (
        "TELEGRAM_PARTIAL_RECOVERY_TIMEOUT_SOURCE",
        "TELEGRAM_PARTIAL_RECOVERY_TIMEOUT_SECONDS",
    ),
    ("TELEGRAM_PARTIAL_RECOVERY_TIMEOUT_SECONDS", "10"),
    ("TELEGRAM_PARTIAL_RECOVERY_THREAD_ID_SOURCE", "TELEGRAM_MESSAGE_THREAD_ID"),
)
_EXPECTED_SECRETS = (
    ("TELEGRAM_BOT_TOKEN", "TELEGRAM_BOT_TOKEN"),
    ("TELEGRAM_CHAT_ID", "TELEGRAM_CHAT_ID"),
    ("TELEGRAM_MESSAGE_THREAD_ID", "TELEGRAM_MESSAGE_THREAD_ID"),
)


class _PlanIdentity(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="ignore", frozen=True)

    plan_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")


@dataclass(frozen=True, slots=True)
class _PreparedActivation:
    root: Path
    receipt_sha: str


class DashboardTelegramRecoveryActivationRollbackTests(unittest.TestCase):
    def test_failed_activation_false_is_noop_then_preparation_cleanup_continues(
        self,
    ) -> None:
        # Given
        with TemporaryDirectory() as temp_dir:
            harness = FakeGcloudHarness.create(Path(temp_dir) / "fake")
            prepared = self._prepare_activation(Path(temp_dir), harness)
            harness.arm_failure(("run", "services", "update"))
            activation = self._activate(prepared, harness)
            self.assertNotEqual(activation.returncode, 0)
            self.assertEqual(
                harness.plain_environment_value("TELEGRAM_PARTIAL_RECOVERY_ENABLED"),
                "false",
            )
            harness.clear_argv()

            # When
            rollback = run_recovery_script(prepared.root, harness, ROLLBACK_SCRIPT)
            argv = harness.argv()

            # Then
            self.assertEqual(rollback, 0)
            self.assertEqual(self._feature_false_updates(argv), [])
            self.assertTrue(
                any("--remove-env-vars=" in arg for call in argv for arg in call)
            )
            self.assertIsNone(
                harness.plain_environment_value("TELEGRAM_PARTIAL_RECOVERY_ENABLED")
            )

    def test_preexisting_exact_fields_survive_activation_and_rollback(self) -> None:
        # Given
        with TemporaryDirectory() as temp_dir:
            harness = FakeGcloudHarness.create(Path(temp_dir) / "fake")
            for name, value in _EXPECTED_PLAIN:
                harness.add_plain_environment(name, value)
            for name, secret in _EXPECTED_SECRETS:
                harness.add_secret_environment(name, secret)
            prepared = self._prepare_activation(Path(temp_dir), harness)
            activation = self._activate(prepared, harness)
            self.assertEqual(activation.returncode, 0, activation.stderr)
            harness.clear_argv()

            # When
            rollback = run_recovery_script(prepared.root, harness, ROLLBACK_SCRIPT)
            argv = harness.argv()

            # Then
            self.assertEqual(rollback, 0)
            self.assertEqual(len(self._feature_false_updates(argv)), 1)
            self.assertFalse(
                any("--remove-env-vars=" in arg for call in argv for arg in call)
            )
            self.assertFalse(
                any("--remove-secrets=" in arg for call in argv for arg in call)
            )
            for name, value in _EXPECTED_PLAIN:
                self.assertEqual(harness.plain_environment_value(name), value)
            for name, secret in _EXPECTED_SECRETS:
                self.assertEqual(harness.secret_environment_value(name), secret)

    def test_partial_preexisting_subset_removes_only_plan_added_keys(self) -> None:
        # Given
        with TemporaryDirectory() as temp_dir:
            harness = FakeGcloudHarness.create(Path(temp_dir) / "fake")
            preexisting_plain = _EXPECTED_PLAIN[:3]
            preexisting_secrets = _EXPECTED_SECRETS[:1]
            for name, value in preexisting_plain:
                harness.add_plain_environment(name, value)
            for name, secret in preexisting_secrets:
                harness.add_secret_environment(name, secret)
            prepared = self._prepare_activation(Path(temp_dir), harness)
            self.assertEqual(self._activate(prepared, harness).returncode, 0)
            harness.clear_argv()

            # When
            rollback = run_recovery_script(prepared.root, harness, ROLLBACK_SCRIPT)

            # Then
            self.assertEqual(rollback, 0)
            for name, value in preexisting_plain:
                self.assertEqual(harness.plain_environment_value(name), value)
            for name, _ in _EXPECTED_PLAIN[3:]:
                self.assertIsNone(harness.plain_environment_value(name))
            for name, secret in preexisting_secrets:
                self.assertEqual(harness.secret_environment_value(name), secret)
            for name, _ in _EXPECTED_SECRETS[1:]:
                self.assertIsNone(harness.secret_environment_value(name))

    def test_activation_and_rollback_checkpoint_crashes_converge(self) -> None:
        # Given: exact preexisting config and activation true before completion checkpoint
        with TemporaryDirectory() as temp_dir:
            harness = FakeGcloudHarness.create(Path(temp_dir) / "fake")
            for name, value in _EXPECTED_PLAIN:
                harness.add_plain_environment(name, value)
            for name, secret in _EXPECTED_SECRETS:
                harness.add_secret_environment(name, secret)
            prepared = self._prepare_activation(Path(temp_dir), harness)
            self.assertEqual(self._activate(prepared, harness).returncode, 0)
            activation_receipt = (
                prepared.root / "telegram_recovery_activation_receipt.json"
            )
            payload = activation_receipt.read_text(encoding="utf-8").replace(
                '"activation_completed":true',
                '"activation_completed":false',
            )
            _ = activation_receipt.write_text(payload, encoding="utf-8")
            harness.clear_argv()

            # When: rollback mutates true->false, then receipt checkpoint crashes
            crashed = harness.run_script(
                prepared.root / ROLLBACK_SCRIPT.filename,
                ROLLBACK_SCRIPT.arguments,
                {"MARKET_BRIEFING_TEST_RECEIPT_FAILURE": "atomic_replace"},
            )
            first_updates = self._feature_false_updates(harness.argv())
            harness.clear_argv()
            resumed = run_recovery_script(prepared.root, harness, ROLLBACK_SCRIPT)
            resumed_updates = self._feature_false_updates(harness.argv())
            harness.clear_argv()
            repeated = run_recovery_script(prepared.root, harness, ROLLBACK_SCRIPT)
            repeated_argv = harness.argv()

            # Then
            self.assertNotEqual(crashed.returncode, 0)
            self.assertEqual(len(first_updates), 1)
            self.assertEqual(resumed, 0)
            self.assertEqual(resumed_updates, [])
            self.assertEqual(repeated, 0)
            self.assertEqual(repeated_argv, [])
            self.assertEqual(
                harness.plain_environment_value("TELEGRAM_PARTIAL_RECOVERY_ENABLED"),
                "false",
            )

    def _prepare_activation(
        self,
        temp_dir: Path,
        harness: FakeGcloudHarness,
    ) -> _PreparedActivation:
        root = generate_recovery_plan(recovery_request(temp_dir))
        self.assertEqual(prepare_recovery(root, harness), [0, 0])
        self.assertEqual(run_recovery_script(root, harness, DEPLOY_SCRIPT), 0)
        plan = _PlanIdentity.model_validate_json(
            (root / "dashboard_telegram_recovery_deployment_plan.json").read_bytes()
        )
        route = {
            "schema_version": "telegram_recovery_route_boundary.v1",
            "plan_fingerprint": plan.plan_fingerprint,
            "stage": "PRE_ENABLE",
            "unauthenticated_status": 401,
            "disabled_authenticated_status": 503,
            "authenticated_routes_executable": False,
        }
        _ = (root / "telegram_recovery_route_boundary_pre_enable.json").write_text(
            json.dumps(route, separators=(",", ":")),
            encoding="utf-8",
        )
        verified = harness.run_script(root / _PRE_ENABLE)
        self.assertEqual(verified.returncode, 0, verified.stderr)
        marker = "pre_enable_receipt_sha256="
        receipt_sha = next(
            line.removeprefix(marker)
            for line in verified.stdout.splitlines()
            if line.startswith(marker)
        )
        return _PreparedActivation(root, receipt_sha)

    @staticmethod
    def _activate(
        prepared: _PreparedActivation,
        harness: FakeGcloudHarness,
    ) -> subprocess.CompletedProcess[str]:
        return harness.run_script(
            prepared.root / _ACTIVATE,
            (
                "-ConfirmRecoveryActivation",
                "-PreEnableReceiptSha256",
                prepared.receipt_sha,
            ),
        )

    @staticmethod
    def _feature_false_updates(argv: list[list[str]]) -> list[list[str]]:
        return [
            call
            for call in argv
            if call[:3] == ["run", "services", "update"]
            and any(
                arg == "--update-env-vars=TELEGRAM_PARTIAL_RECOVERY_ENABLED=false"
                for arg in call
            )
        ]


if __name__ == "__main__":
    _ = unittest.main()
