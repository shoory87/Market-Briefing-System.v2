from __future__ import annotations

import unittest
from dataclasses import dataclass
from enum import StrEnum, unique
from pathlib import Path
from tempfile import TemporaryDirectory

from tests.dashboard_recovery_deployment_test_support import (
    FakeGcloudHarness,
    FakeMutationDrift,
)
from tests.dashboard_recovery_rollback_crash_support import (
    CrashScenario,
    ReceiptSet,
    read_receipts,
    set_receipt_ownership,
)
from tests.dashboard_recovery_security_test_support import (
    ROLLBACK_SCRIPT,
    enable_recovery,
    generate_recovery_plan,
    recovery_request,
    run_recovery_script,
)

_STORAGE_TRIGGER = (
    "storage",
    "buckets",
    "remove-iam-policy-binding",
)
_FULL_OWNERSHIP = CrashScenario(
    receipt_name="",
    mutation_prefix=(),
    resumed_mutation_count=0,
    owns_bindings=True,
    owns_accessors=True,
    owns_roles=True,
    owns_deployment=True,
    owns_service_refs=True,
    owns_activation=True,
)


@unique
class _TargetClass(StrEnum):
    STORAGE_BINDING = "storage_binding"
    SECRET_BINDING = "secret_binding"
    CUSTOM_ROLE = "custom_role"
    CLOUD_RUN_ENV = "cloud_run_env"
    CLOUD_RUN_SECRET = "cloud_run_secret"


@dataclass(frozen=True, slots=True)
class _ToctouScenario:
    drift: FakeMutationDrift
    mutation_prefix: tuple[str, ...]
    forbidden_argument: str


class DashboardTelegramRecoveryRollbackToctouTests(unittest.TestCase):
    def test_storage_binding_rechecks_after_earlier_storage_action(self) -> None:
        self._assert_drift_blocks_target(_TargetClass.STORAGE_BINDING)

    def test_secret_binding_rechecks_after_earlier_storage_action(self) -> None:
        self._assert_drift_blocks_target(_TargetClass.SECRET_BINDING)

    def test_custom_role_rechecks_after_earlier_storage_action(self) -> None:
        self._assert_drift_blocks_target(_TargetClass.CUSTOM_ROLE)

    def test_cloud_run_environment_rechecks_after_earlier_storage_action(self) -> None:
        self._assert_drift_blocks_target(_TargetClass.CLOUD_RUN_ENV)

    def test_cloud_run_secret_rechecks_after_earlier_storage_action(self) -> None:
        self._assert_drift_blocks_target(_TargetClass.CLOUD_RUN_SECRET)

    def _assert_drift_blocks_target(self, target: _TargetClass) -> None:
        # Given
        with TemporaryDirectory() as temp_dir:
            root = generate_recovery_plan(recovery_request(Path(temp_dir)))
            harness = FakeGcloudHarness.create(Path(temp_dir) / "fake")
            self.assertEqual(enable_recovery(root, harness), [0, 0, 0])
            _ = set_receipt_ownership(root, _FULL_OWNERSHIP, harness)
            scenario = _scenario(target)
            harness.arm_post_mutation_drift(scenario.drift)
            harness.clear_argv()

            # When
            result = run_recovery_script(root, harness, ROLLBACK_SCRIPT)
            mutations = _target_mutations(
                harness.argv(),
                scenario.mutation_prefix,
            )
            retained = read_receipts(root)

        # Then
        self.assertNotEqual(result, 0)
        self.assertTrue(
            all(
                scenario.forbidden_argument not in argument
                for call in mutations
                for argument in call
            )
        )
        _assert_remaining_ownership(self, target, retained)


def _scenario(target: _TargetClass) -> _ToctouScenario:
    return {
        _TargetClass.STORAGE_BINDING: _ToctouScenario(
            FakeMutationDrift(
                _STORAGE_TRIGGER,
                "storage_binding",
                "telegram-recovery-audit-create-prefixes",
            ),
            ("storage", "buckets", "remove-iam-policy-binding"),
            "marketBriefing.telegramRecoveryAuditCreate",
        ),
        _TargetClass.SECRET_BINDING: _ToctouScenario(
            FakeMutationDrift(
                _STORAGE_TRIGGER,
                "secret_binding",
                "TELEGRAM_BOT_TOKEN",
            ),
            ("secrets", "remove-iam-policy-binding"),
            "TELEGRAM_BOT_TOKEN",
        ),
        _TargetClass.CUSTOM_ROLE: _ToctouScenario(
            FakeMutationDrift(
                _STORAGE_TRIGGER,
                "custom_role",
                "marketBriefing.telegramRecoveryState",
            ),
            ("iam", "roles", "delete"),
            "marketBriefing.telegramRecoveryState",
        ),
        _TargetClass.CLOUD_RUN_ENV: _ToctouScenario(
            FakeMutationDrift(
                _STORAGE_TRIGGER,
                "cloud_run_env",
                "TELEGRAM_PARTIAL_RECOVERY_ENABLED",
            ),
            ("run", "services", "update"),
            "--remove-env-vars=",
        ),
        _TargetClass.CLOUD_RUN_SECRET: _ToctouScenario(
            FakeMutationDrift(
                _STORAGE_TRIGGER,
                "cloud_run_secret",
                "TELEGRAM_BOT_TOKEN",
            ),
            ("run", "services", "update"),
            "--remove-secrets=",
        ),
    }[target]


def _target_mutations(
    argv: list[list[str]],
    prefix: tuple[str, ...],
) -> list[list[str]]:
    return [call for call in argv if call[: len(prefix)] == list(prefix)]


def _assert_remaining_ownership(
    test: unittest.TestCase,
    target: _TargetClass,
    receipts: ReceiptSet,
) -> None:
    actual = (
        bool(receipts.iam.bindings_added),
        bool(receipts.secret.accessors_added),
        bool(receipts.iam.roles_created),
        receipts.deployment.deployment_added,
        bool(receipts.secret.service_refs_added),
    )
    expected = {
        _TargetClass.STORAGE_BINDING: (True, True, True, True, True),
        _TargetClass.SECRET_BINDING: (False, True, True, True, True),
        _TargetClass.CUSTOM_ROLE: (False, False, True, True, True),
        _TargetClass.CLOUD_RUN_ENV: (False, False, False, True, True),
        _TargetClass.CLOUD_RUN_SECRET: (False, False, False, False, True),
    }
    test.assertEqual(actual, expected[target])


if __name__ == "__main__":
    _ = unittest.main()
