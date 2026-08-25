from __future__ import annotations

import hashlib
import json
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from pydantic import ValidationError

from market_briefing.json_types import JsonObject
from tests.durable_idempotency_receipt_cases import (
    OwnershipEntry,
    OwnershipRegistry,
    OwnershipRegistryError,
)
from tests.telegram_sender_persistence_cases import TelegramSenderPersistenceTests
from tests.telegram_sender_policy_cases import TelegramSenderPolicyTests
from tests.telegram_sender_preparation_cases import TelegramSenderPreparationTests
from tests.telegram_sender_receipt_cases import TelegramSenderReceiptTests
from tests.telegram_sender_test_support import (
    audit_ownership,
    later_authorized_registry_paths,
    require_ownership,
)


class OwnershipRegistryTests(unittest.TestCase):
    def test_current_worktree_has_exact_verified_ownership_or_is_clean(self) -> None:
        # Given
        root = Path(__file__).resolve().parents[1]
        registry_path = root / ".omo/start-work/ownership-registry.json"
        if not registry_path.is_file():
            clean_checkout = subprocess.run(
                [
                    "git",
                    "status",
                    "--porcelain=v1",
                    "--untracked-files=all",
                ],
                cwd=root,
                capture_output=True,
                check=True,
            )
            self.assertEqual(clean_checkout.stdout, b"")
            return
        registry = OwnershipRegistry.model_validate_json(registry_path.read_bytes())
        later_paths = later_authorized_registry_paths(registry)

        # When
        audit = audit_ownership(root)

        # Then
        require_ownership(audit)
        self.assertEqual(audit.task6_undeclared_paths, 0)
        self.assertEqual(audit.later_authorized_paths, len(later_paths))
        self.assertEqual(audit.global_undeclared_paths, 0)
        self.assertEqual(audit.ownership_conflicts, 0)

    def test_later_owner_count_tracks_registry_growth_without_literal_update(
        self,
    ) -> None:
        # Given
        with TemporaryDirectory() as directory:
            root = Path(directory)
            registry_path = _ownership_fixture(root)
            baseline_registry = OwnershipRegistry.model_validate_json(
                registry_path.read_bytes()
            )
            additions = (
                OwnershipEntry(
                    task_owner=12,
                    path="owner12-route.py",
                    sha256=hashlib.sha256(b"route").hexdigest(),
                    evidence_source="task12-fixture",
                    status="active",
                ),
                OwnershipEntry(
                    task_owner=12,
                    path="owner12-test.py",
                    sha256=hashlib.sha256(b"test").hexdigest(),
                    evidence_source="task12-fixture",
                    status="verified",
                ),
            )
            _ = (root / "owner12-route.py").write_bytes(b"route")
            _ = (root / "owner12-test.py").write_bytes(b"test")
            extended_registry = OwnershipRegistry(
                schema_version="ownership_registry.v1",
                hash_method="native_raw_byte_sha256",
                entries=(*baseline_registry.entries, *additions),
            )
            _ = registry_path.write_text(
                extended_registry.model_dump_json(), encoding="utf-8"
            )

            # When
            baseline_paths = later_authorized_registry_paths(baseline_registry)
            extended_paths = later_authorized_registry_paths(extended_registry)
            audit = audit_ownership(
                root,
                ("owned.txt", "owner12-route.py", "owner12-test.py"),
                registry_path,
            )

        # Then
        self.assertEqual(baseline_paths, ())
        self.assertEqual(
            extended_paths,
            ("owner12-route.py", "owner12-test.py"),
        )
        self.assertEqual(audit.later_authorized_paths, len(extended_paths))
        self.assertEqual(audit.global_undeclared_paths, 0)
        self.assertEqual(audit.sha_mismatches, 0)

    def test_fake_extra_dirty_path_exits_ownership_gate(self) -> None:
        # Given
        with TemporaryDirectory() as directory:
            root = Path(directory)
            registry = _ownership_fixture(root)

            # When
            audit = audit_ownership(
                root,
                ("owned.txt", "fake-extra.txt"),
                registry,
            )

            # Then
            self.assertEqual(audit.global_undeclared_paths, 1)
            with self.assertRaises(OwnershipRegistryError):
                require_ownership(audit)

    def test_missing_and_conflicting_owners_fail_registry_parse(self) -> None:
        # Given / When / Then
        for mutation in ("missing", "conflict"):
            with self.subTest(mutation=mutation), TemporaryDirectory() as directory:
                root = Path(directory)
                registry = _ownership_fixture(root)
                entry: JsonObject = {
                    "task_owner": 6,
                    "path": "owned.txt",
                    "sha256": hashlib.sha256(b"owned").hexdigest(),
                    "evidence_source": "test-fixture",
                    "status": "active",
                }
                conflicting = {**entry, "task_owner": 8}
                payload: JsonObject = {
                    "schema_version": "ownership_registry.v1",
                    "hash_method": "native_raw_byte_sha256",
                    "entries": (
                        [
                            {
                                key: value
                                for key, value in entry.items()
                                if key != "task_owner"
                            }
                        ]
                        if mutation == "missing"
                        else [entry, conflicting]
                    ),
                }
                _ = registry.write_text(json.dumps(payload), encoding="utf-8")
                with self.assertRaises(OwnershipRegistryError):
                    _ = audit_ownership(root, ("owned.txt",), registry)

    def test_owner_range_rejects_zero_eighteen_and_boolean(self) -> None:
        # Given / When / Then
        for invalid in (0, 18, True):
            with self.subTest(task_owner=invalid), self.assertRaises(ValidationError):
                _ = OwnershipEntry(
                    task_owner=invalid,
                    path="owned.txt",
                    sha256="0" * 64,
                    evidence_source="test-fixture",
                    status="active",
                )

    def test_registry_rejects_unsupported_root_fields_and_statuses(self) -> None:
        # Given
        entry: JsonObject = {
            "task_owner": 11,
            "path": "owned.txt",
            "sha256": "0" * 64,
            "evidence_source": "test-fixture",
            "status": "active",
        }
        root_with_count: JsonObject = {
            "schema_version": "ownership_registry.v1",
            "hash_method": "native_raw_byte_sha256",
            "entries": [entry],
            "entry_count": 1,
        }
        pending_status: JsonObject = {
            "schema_version": "ownership_registry.v1",
            "hash_method": "native_raw_byte_sha256",
            "entries": [{**entry, "status": "pending_verification"}],
        }

        # When / Then
        for payload in (root_with_count, pending_status):
            with self.assertRaises(ValidationError):
                _ = OwnershipRegistry.model_validate(payload)

    def test_sha_mismatch_exits_ownership_gate(self) -> None:
        # Given
        with TemporaryDirectory() as directory:
            root = Path(directory)
            registry = _ownership_fixture(root, sha256="0" * 64)

            # When
            audit = audit_ownership(root, ("owned.txt",), registry)

            # Then
            self.assertEqual(audit.sha_mismatches, 1)
            with self.assertRaises(OwnershipRegistryError):
                require_ownership(audit)


def _ownership_fixture(root: Path, sha256: str | None = None) -> Path:
    (root / ".omo/start-work").mkdir(parents=True)
    _ = (root / "owned.txt").write_bytes(b"owned")
    _ = (root / ".omo/start-work/task6-baseline.json").write_text(
        json.dumps({"task6_owned_paths": ["owned.txt"], "protected_paths": []}),
        encoding="utf-8",
    )
    registry = root / ".omo/start-work/ownership-registry.json"
    _ = registry.write_text(
        OwnershipRegistry(
            schema_version="ownership_registry.v1",
            hash_method="native_raw_byte_sha256",
            entries=(
                OwnershipEntry(
                    task_owner=6,
                    path="owned.txt",
                    sha256=sha256 or hashlib.sha256(b"owned").hexdigest(),
                    evidence_source="test-fixture",
                    status="active",
                ),
            ),
        ).model_dump_json(),
        encoding="utf-8",
    )
    return registry


__all__ = [
    "OwnershipRegistryTests",
    "TelegramSenderPersistenceTests",
    "TelegramSenderPolicyTests",
    "TelegramSenderPreparationTests",
    "TelegramSenderReceiptTests",
]
