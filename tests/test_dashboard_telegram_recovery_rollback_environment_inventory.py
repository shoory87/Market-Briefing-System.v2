from __future__ import annotations

import hashlib
import unittest
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from tests.dashboard_recovery_deployment_test_support import (
    FakeEnvironmentDrift,
    FakeGcloudHarness,
)
from tests.dashboard_recovery_security_test_support import (
    ROLLBACK_SCRIPT,
    enable_recovery,
    generate_recovery_plan,
    recovery_request,
    run_recovery_script,
)


@dataclass(frozen=True, slots=True)
class _InventoryCase:
    label: str
    drift: FakeEnvironmentDrift


_CASES = (
    _InventoryCase(
        "unknown_extra",
        FakeEnvironmentDrift("TELEGRAM_PARTIAL_RECOVERY_UNKNOWN", False, "x"),
    ),
    _InventoryCase(
        "duplicate_same",
        FakeEnvironmentDrift("TELEGRAM_PARTIAL_RECOVERY_ENABLED", False, "true"),
    ),
    _InventoryCase(
        "duplicate_conflicting",
        FakeEnvironmentDrift("TELEGRAM_PARTIAL_RECOVERY_ENABLED", False, "false"),
    ),
    _InventoryCase(
        "case_variant",
        FakeEnvironmentDrift("telegram_partial_recovery_enabled", False, "true"),
    ),
    _InventoryCase(
        "whitespace",
        FakeEnvironmentDrift("TELEGRAM_PARTIAL_RECOVERY_ENABLED ", False, "true"),
    ),
    _InventoryCase(
        "control",
        FakeEnvironmentDrift("TELEGRAM_PARTIAL_RECOVERY_ENABLED\n", False, "true"),
    ),
    _InventoryCase(
        "confusable",
        FakeEnvironmentDrift("TELEGRAM_PARTIAL_RECOVERΥ_ENABLED", False, "true"),
    ),
    _InventoryCase(
        "plain_secret_duplicate",
        FakeEnvironmentDrift(
            "TELEGRAM_PARTIAL_RECOVERY_ENABLED",
            True,
            "TELEGRAM_BOT_TOKEN",
        ),
    ),
    _InventoryCase(
        "secret_plain_duplicate",
        FakeEnvironmentDrift("TELEGRAM_BOT_TOKEN", False, "foreign"),
    ),
)


class DashboardTelegramRecoveryRollbackEnvironmentInventoryTests(unittest.TestCase):
    def test_invalid_inventory_fails_global_preflight_without_mutation(self) -> None:
        # Given
        with TemporaryDirectory() as temp_dir:
            root = generate_recovery_plan(recovery_request(Path(temp_dir)))
            harness = FakeGcloudHarness.create(Path(temp_dir) / "fake")
            self.assertEqual(enable_recovery(root, harness), [0, 0, 0])
            baseline_state = harness.state_path.read_bytes()
            baseline_receipts = self._receipt_bytes(root)

            for case in _CASES:
                with self.subTest(case=case.label):
                    harness.restore_state(baseline_state)
                    self._restore_receipts(baseline_receipts)
                    harness.append_environment_drift(case.drift)
                    drifted_state_sha = self._sha256(harness.state_path)
                    harness.clear_argv()

                    # When
                    result = run_recovery_script(root, harness, ROLLBACK_SCRIPT)

                    # Then
                    self.assertNotEqual(result, 0)
                    self.assertEqual(self._mutations(harness.argv()), [])
                    self.assertEqual(
                        self._sha256(harness.state_path), drifted_state_sha
                    )
                    self.assertEqual(self._receipt_bytes(root), baseline_receipts)

    def test_invalid_inventory_fails_immediate_reread_without_mutation(self) -> None:
        # Given
        with TemporaryDirectory() as temp_dir:
            root = generate_recovery_plan(recovery_request(Path(temp_dir)))
            harness = FakeGcloudHarness.create(Path(temp_dir) / "fake")
            self.assertEqual(enable_recovery(root, harness), [0, 0, 0])
            baseline_state = harness.state_path.read_bytes()
            baseline_receipts = self._receipt_bytes(root)

            for case in _CASES:
                with self.subTest(case=case.label):
                    harness.restore_state(baseline_state)
                    self._restore_receipts(baseline_receipts)
                    harness.arm_environment_drift(case.drift)
                    harness.clear_argv()

                    # When
                    result = run_recovery_script(root, harness, ROLLBACK_SCRIPT)

                    # Then
                    self.assertNotEqual(result, 0)
                    self.assertEqual(self._mutations(harness.argv()), [])
                    self.assertEqual(self._receipt_bytes(root), baseline_receipts)
                    self.assertEqual(
                        harness.plain_environment_value(
                            "TELEGRAM_PARTIAL_RECOVERY_ENABLED"
                        ),
                        "true",
                    )

    @staticmethod
    def _receipt_bytes(root: Path) -> tuple[tuple[Path, bytes], ...]:
        return tuple(
            (path, path.read_bytes())
            for path in sorted(root.glob("telegram_recovery_*receipt.json"))
        )

    @staticmethod
    def _restore_receipts(receipts: tuple[tuple[Path, bytes], ...]) -> None:
        for path, payload in receipts:
            _ = path.write_bytes(payload)

    @staticmethod
    def _mutations(argv: list[list[str]]) -> list[list[str]]:
        prefixes = (
            ("run", "services", "update"),
            ("storage", "buckets", "remove-iam-policy-binding"),
            ("secrets", "remove-iam-policy-binding"),
            ("iam", "roles", "delete"),
        )
        return [
            call
            for call in argv
            if any(call[: len(prefix)] == list(prefix) for prefix in prefixes)
        ]

    @staticmethod
    def _sha256(path: Path) -> str:
        return hashlib.sha256(path.read_bytes()).hexdigest()


if __name__ == "__main__":
    _ = unittest.main()
