from __future__ import annotations

import hashlib
import json
import subprocess
import unittest
from dataclasses import asdict, dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from tests.dashboard_recovery_deployment_test_support import FakeGcloudHarness
from tests.dashboard_recovery_rollback_crash_support import (
    CrashScenario,
    DeploymentReceipt,
    read_receipts,
    receipts_are_empty,
    set_receipt_ownership,
)
from tests.dashboard_recovery_security_test_support import (
    ROLLBACK_SCRIPT,
    enable_recovery,
    generate_recovery_plan,
    recovery_request,
    run_recovery_script,
)

_RECEIPT_NAME = "telegram_recovery_deployment_receipt.json"
_DEPLOYMENT_ONLY = CrashScenario(
    receipt_name=_RECEIPT_NAME,
    mutation_prefix=("run", "services", "update"),
    resumed_mutation_count=0,
    owns_deployment=True,
)
_FAILURE_STAGES = (
    "temp_create",
    "post_write",
    "post_flush",
    "close",
    "post_replace",
    "cleanup",
)


@dataclass(frozen=True, slots=True)
class ReceiptFaultObservation:
    stage: str
    return_code: int
    failure_injected: bool
    target_sha_before: str
    target_sha_after: str
    target_schema_valid: bool
    temporary_file_count: int


class DashboardTelegramRecoveryReceiptFaultMatrixTests(unittest.TestCase):
    def test_exact_receipt_failure_matrix_is_atomic_and_recoverable(self) -> None:
        for stage in _FAILURE_STAGES:
            with self.subTest(stage=stage), TemporaryDirectory() as temp_dir:
                # Given
                root = generate_recovery_plan(recovery_request(Path(temp_dir)))
                harness = FakeGcloudHarness.create(Path(temp_dir) / "fake")
                self.assertEqual(enable_recovery(root, harness), [0, 0, 0])
                _ = set_receipt_ownership(root, _DEPLOYMENT_ONLY, harness)
                target = root / _RECEIPT_NAME
                before_sha = _sha256(target)
                harness.clear_argv()

                # When
                failed = _invoke_fault(root, harness, stage=stage)
                parsed = DeploymentReceipt.model_validate_json(target.read_bytes())
                observation = ReceiptFaultObservation(
                    stage=stage,
                    return_code=failed.returncode,
                    failure_injected="failure_injected=true" in failed.stderr,
                    target_sha_before=before_sha,
                    target_sha_after=_sha256(target),
                    target_schema_valid=True,
                    temporary_file_count=len(_receipt_temps(root)),
                )
                print(
                    "RECEIPT_FAULT_OBSERVATION="
                    + json.dumps(
                        asdict(observation), separators=(",", ":"), sort_keys=True
                    )
                )
                first_mutations = _cloud_run_mutations(harness.argv())
                harness.clear_argv()
                recovered = run_recovery_script(root, harness, ROLLBACK_SCRIPT)
                resumed_mutations = _cloud_run_mutations(harness.argv())

                # Then
                self.assertNotEqual(observation.return_code, 0)
                self.assertTrue(observation.failure_injected)
                self.assertTrue(observation.target_schema_valid)
                self.assertEqual(observation.temporary_file_count, 0)
                self.assertEqual(len(first_mutations), 1)
                if stage == "post_replace":
                    self.assertNotEqual(
                        observation.target_sha_after,
                        observation.target_sha_before,
                    )
                    self.assertFalse(parsed.deployment_added)
                else:
                    self.assertEqual(
                        observation.target_sha_after,
                        observation.target_sha_before,
                    )
                    self.assertTrue(parsed.deployment_added)
                self.assertEqual(recovered, 0)
                self.assertEqual(resumed_mutations, [])
                self.assertTrue(receipts_are_empty(read_receipts(root)))
                self.assertEqual(_receipt_temps(root), ())

    def test_create_new_collision_never_truncates_peer_temp(self) -> None:
        with TemporaryDirectory() as temp_dir:
            # Given
            root = generate_recovery_plan(recovery_request(Path(temp_dir)))
            harness = FakeGcloudHarness.create(Path(temp_dir) / "fake")
            self.assertEqual(enable_recovery(root, harness), [0, 0, 0])
            _ = set_receipt_ownership(root, _DEPLOYMENT_ONLY, harness)
            target = root / _RECEIPT_NAME
            before_sha = _sha256(target)
            token = "forced-collision"
            peer = root / f".{_RECEIPT_NAME}.test.{token}.tmp"
            peer_payload = b"peer-writer-private-bytes"
            _ = peer.write_bytes(peer_payload)
            peer_sha = _sha256(peer)
            harness.clear_argv()

            # When
            collided = _invoke_fault(root, harness, temp_token=token)
            parsed = DeploymentReceipt.model_validate_json(target.read_bytes())
            observation = ReceiptFaultObservation(
                stage="temp_collision",
                return_code=collided.returncode,
                failure_injected="failure_injected=true" in collided.stderr,
                target_sha_before=before_sha,
                target_sha_after=_sha256(target),
                target_schema_valid=True,
                temporary_file_count=len(_receipt_temps(root)),
            )
            print(
                "RECEIPT_FAULT_OBSERVATION="
                + json.dumps(asdict(observation), separators=(",", ":"), sort_keys=True)
            )
            peer_after_sha = _sha256(peer)
            peer_after_payload = peer.read_bytes()
            peer.unlink()
            harness.clear_argv()
            recovered = run_recovery_script(root, harness, ROLLBACK_SCRIPT)
            resumed_mutations = _cloud_run_mutations(harness.argv())

            # Then
            self.assertNotEqual(observation.return_code, 0)
            self.assertTrue(observation.failure_injected)
            self.assertTrue(observation.target_schema_valid)
            self.assertTrue(parsed.deployment_added)
            self.assertEqual(
                observation.target_sha_before, observation.target_sha_after
            )
            self.assertEqual(observation.temporary_file_count, 1)
            self.assertEqual(peer_after_sha, peer_sha)
            self.assertEqual(peer_after_payload, peer_payload)
            self.assertEqual(recovered, 0)
            self.assertEqual(resumed_mutations, [])
            self.assertTrue(receipts_are_empty(read_receipts(root)))
            self.assertEqual(_receipt_temps(root), ())

    def test_unknown_fault_label_fails_before_mutation(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = generate_recovery_plan(recovery_request(Path(temp_dir)))
            harness = FakeGcloudHarness.create(Path(temp_dir) / "fake")
            self.assertEqual(enable_recovery(root, harness), [0, 0, 0])
            _ = set_receipt_ownership(root, _DEPLOYMENT_ONLY, harness)
            before_sha = _sha256(root / _RECEIPT_NAME)
            harness.clear_argv()

            result = _invoke_fault(root, harness, stage="unsupported-label")

            self.assertNotEqual(result.returncode, 0)
            self.assertIn("unsupported_receipt_failure_label", result.stderr)
            self.assertEqual(_cloud_run_mutations(harness.argv()), [])
            self.assertEqual(_sha256(root / _RECEIPT_NAME), before_sha)
            self.assertEqual(_receipt_temps(root), ())

    def test_fault_switch_cannot_bypass_rollback_confirmation(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = generate_recovery_plan(recovery_request(Path(temp_dir)))
            harness = FakeGcloudHarness.create(Path(temp_dir) / "fake")

            result = harness.run_script(
                root / ROLLBACK_SCRIPT.filename,
                (),
                {
                    "MARKET_BRIEFING_TEST_RECEIPT_FAILURE": "post_replace",
                    "MARKET_BRIEFING_TEST_RECEIPT_TEMP_TOKEN": "no-confirmation",
                },
            )

            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(harness.argv(), [])


def _invoke_fault(
    root: Path,
    harness: FakeGcloudHarness,
    *,
    stage: str | None = None,
    temp_token: str | None = None,
) -> subprocess.CompletedProcess[str]:
    environment: dict[str, str] = {}
    if stage is not None:
        environment["MARKET_BRIEFING_TEST_RECEIPT_FAILURE"] = stage
    if temp_token is not None:
        environment["MARKET_BRIEFING_TEST_RECEIPT_TEMP_TOKEN"] = temp_token
    return harness.run_script(
        root / ROLLBACK_SCRIPT.filename,
        ROLLBACK_SCRIPT.arguments,
        environment,
    )


def _receipt_temps(root: Path) -> tuple[Path, ...]:
    return tuple(root.glob(f".{_RECEIPT_NAME}.*.tmp"))


def _cloud_run_mutations(argv: list[list[str]]) -> list[list[str]]:
    return [call for call in argv if call[:3] == ["run", "services", "update"]]


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


if __name__ == "__main__":
    _ = unittest.main()
