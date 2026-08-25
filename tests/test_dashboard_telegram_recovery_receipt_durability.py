from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from tests.dashboard_recovery_deployment_test_support import FakeGcloudHarness
from tests.dashboard_recovery_rollback_crash_support import (
    CrashScenario,
    DeploymentReceipt,
    ReceiptSet,
    read_receipts,
    receipts_are_empty,
    set_receipt_ownership,
)
from tests.dashboard_recovery_security_test_support import (
    ROLLBACK_SCRIPT,
    enable_recovery,
    generate_recovery_plan,
    invoke_recovery_with_receipt_failure,
    recovery_request,
    run_recovery_script,
    run_recovery_with_receipt_failure,
)

_DEPLOYMENT_ONLY = CrashScenario(
    receipt_name="telegram_recovery_deployment_receipt.json",
    mutation_prefix=("run", "services", "update"),
    resumed_mutation_count=0,
    owns_deployment=True,
)
_STAGES = ("temp_write", "durable_flush", "atomic_replace")


class DashboardTelegramRecoveryReceiptDurabilityTests(unittest.TestCase):
    def test_mutation_checkpoint_failures_preserve_valid_receipt(self) -> None:
        for stage in _STAGES:
            with self.subTest(stage=stage), TemporaryDirectory() as temp_dir:
                # Given
                root = generate_recovery_plan(recovery_request(Path(temp_dir)))
                harness = FakeGcloudHarness.create(Path(temp_dir) / "fake")
                self.assertEqual(enable_recovery(root, harness), [0, 0, 0])
                before = set_receipt_ownership(root, _DEPLOYMENT_ONLY, harness)
                harness.clear_argv()

                # When
                failure = invoke_recovery_with_receipt_failure(
                    root,
                    harness,
                    stage,
                )
                after_failure = read_receipts(root)
                failure_mutations = _cloud_run_mutations(harness.argv())
                harness.clear_argv()
                recovered = run_recovery_script(root, harness, ROLLBACK_SCRIPT)
                recovery_mutations = _cloud_run_mutations(harness.argv())
                converged = read_receipts(root)
                temporary_files = tuple(root.glob("*.tmp")) + tuple(root.glob(".*.tmp"))

                # Then
                self.assertNotEqual(failure.returncode, 0)
                self.assertIn("failure_injected=true", failure.stderr)
                self.assertIn(after_failure, (before, _empty_deployment(before)))
                self.assertEqual(len(failure_mutations), 1)
                self.assertEqual(recovered, 0)
                self.assertEqual(recovery_mutations, [])
                self.assertTrue(receipts_are_empty(converged))
                self.assertEqual(temporary_files, ())

    def test_absent_reconciliation_checkpoint_failures_recover(self) -> None:
        for stage in _STAGES:
            with self.subTest(stage=stage), TemporaryDirectory() as temp_dir:
                # Given
                root = generate_recovery_plan(recovery_request(Path(temp_dir)))
                harness = FakeGcloudHarness.create(Path(temp_dir) / "fake")
                self.assertEqual(enable_recovery(root, harness), [0, 0, 0])
                before = set_receipt_ownership(root, _DEPLOYMENT_ONLY, harness)
                self.assertNotEqual(
                    run_recovery_with_receipt_failure(
                        root,
                        harness,
                        "atomic_replace",
                    ),
                    0,
                )
                harness.clear_argv()

                # When
                failure = invoke_recovery_with_receipt_failure(
                    root,
                    harness,
                    stage,
                )
                after_failure = read_receipts(root)
                failure_mutations = _cloud_run_mutations(harness.argv())
                harness.clear_argv()
                recovered = run_recovery_script(root, harness, ROLLBACK_SCRIPT)
                recovery_mutations = _cloud_run_mutations(harness.argv())
                converged = read_receipts(root)
                harness.clear_argv()
                repeated = run_recovery_script(root, harness, ROLLBACK_SCRIPT)
                final_calls = harness.argv()

                # Then
                self.assertNotEqual(failure.returncode, 0)
                self.assertIn("failure_injected=true", failure.stderr)
                self.assertEqual(after_failure, before)
                self.assertEqual(failure_mutations, [])
                self.assertEqual(recovered, 0)
                self.assertEqual(recovery_mutations, [])
                self.assertTrue(receipts_are_empty(converged))
                self.assertEqual(repeated, 0)
                self.assertEqual(final_calls, [])
                self.assertEqual(tuple(root.glob("*.tmp")), ())
                self.assertEqual(tuple(root.glob(".*.tmp")), ())


def _cloud_run_mutations(argv: list[list[str]]) -> list[list[str]]:
    return [call for call in argv if call[:3] == ["run", "services", "update"]]


def _empty_deployment(receipts: ReceiptSet) -> ReceiptSet:
    return ReceiptSet(
        iam=receipts.iam,
        secret=receipts.secret,
        deployment=DeploymentReceipt(
            schema_version=receipts.deployment.schema_version,
            plan_fingerprint=receipts.deployment.plan_fingerprint,
            project_id=receipts.deployment.project_id,
            region=receipts.deployment.region,
            service_name=receipts.deployment.service_name,
            environment_added=(),
            preparation_attempted=False,
            preparation_completed=False,
            rollback_completed=True,
            deployment_added=False,
        ),
    )


if __name__ == "__main__":
    _ = unittest.main()
