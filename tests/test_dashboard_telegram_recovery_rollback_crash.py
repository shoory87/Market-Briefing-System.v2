from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from tests.dashboard_recovery_deployment_test_support import FakeGcloudHarness
from tests.dashboard_recovery_rollback_crash_support import (
    CrashKind,
    crash_scenario,
    has_owned_entries,
    isolate_receipt_ownership,
    matching_calls,
    read_receipts,
    receipts_are_empty,
)
from tests.dashboard_recovery_security_test_support import (
    ROLLBACK_SCRIPT,
    enable_recovery,
    generate_recovery_plan,
    recovery_request,
    run_recovery_script,
    run_recovery_with_receipt_failure,
)


class DashboardTelegramRecoveryRollbackCrashTests(unittest.TestCase):
    def test_storage_binding_checkpoint_crash_recovers(self) -> None:
        self._assert_checkpoint_crash_recovers(CrashKind.STORAGE_BINDINGS)

    def test_secret_binding_checkpoint_crash_recovers(self) -> None:
        self._assert_checkpoint_crash_recovers(CrashKind.SECRET_BINDINGS)

    def test_custom_role_checkpoint_crash_recovers(self) -> None:
        self._assert_checkpoint_crash_recovers(CrashKind.CUSTOM_ROLES)

    def test_cloud_run_environment_checkpoint_crash_recovers(self) -> None:
        self._assert_checkpoint_crash_recovers(CrashKind.CLOUD_RUN_ENV)

    def test_cloud_run_secret_reference_checkpoint_crash_recovers(self) -> None:
        self._assert_checkpoint_crash_recovers(CrashKind.CLOUD_RUN_SECRETS)

    def _assert_checkpoint_crash_recovers(self, kind: CrashKind) -> None:
        # Given
        with TemporaryDirectory() as temp_dir:
            root = generate_recovery_plan(recovery_request(Path(temp_dir)))
            harness = FakeGcloudHarness.create(Path(temp_dir) / "fake")
            self.assertEqual(enable_recovery(root, harness), [0, 0, 0])
            receipts = isolate_receipt_ownership(root, kind, harness)
            scenario = crash_scenario(kind)
            harness.clear_argv()

            # When
            crashed = run_recovery_with_receipt_failure(
                root,
                harness,
                "atomic_replace",
            )
            first_mutations = matching_calls(harness.argv(), scenario.mutation_prefix)
            harness.clear_argv()
            resumed = run_recovery_script(root, harness, ROLLBACK_SCRIPT)
            second_mutations = matching_calls(harness.argv(), scenario.mutation_prefix)
            converged = read_receipts(root)
            harness.clear_argv()
            repeated = run_recovery_script(root, harness, ROLLBACK_SCRIPT)
            final_calls = harness.argv()

        # Then
        self.assertTrue(has_owned_entries(receipts))
        self.assertNotEqual(crashed, 0)
        self.assertEqual(len(first_mutations), 1)
        if kind is CrashKind.CUSTOM_ROLES:
            self.assertIn("--etag=custom-role-etag", first_mutations[0])
        self.assertEqual(resumed, 0)
        self.assertEqual(
            len(second_mutations),
            scenario.resumed_mutation_count,
        )
        self.assertNotIn(first_mutations[0], second_mutations)
        self.assertTrue(receipts_are_empty(converged))
        self.assertEqual(repeated, 0)
        self.assertEqual(final_calls, [])


if __name__ == "__main__":
    _ = unittest.main()
