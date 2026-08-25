from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum, unique
from pathlib import Path
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from tests.dashboard_recovery_deployment_test_support import FakeGcloudHarness

_MODEL_CONFIG = ConfigDict(extra="forbid", frozen=True)


class IamReceipt(BaseModel):
    model_config: ClassVar[ConfigDict] = _MODEL_CONFIG

    schema_version: str
    plan_fingerprint: str
    project_id: str
    artifact_bucket: str
    runtime_member: str
    bindings_added: tuple[str, ...]
    roles_created: tuple[str, ...]


class SecretReceipt(BaseModel):
    model_config: ClassVar[ConfigDict] = _MODEL_CONFIG

    schema_version: str
    plan_fingerprint: str
    project_id: str
    region: str
    service_name: str
    runtime_member: str
    accessors_added: tuple[str, ...]
    service_refs_added: tuple[str, ...]
    preparation_attempted: bool
    preparation_completed: bool
    rollback_completed: bool


class DeploymentReceipt(BaseModel):
    model_config: ClassVar[ConfigDict] = _MODEL_CONFIG

    schema_version: str
    plan_fingerprint: str
    project_id: str
    region: str
    service_name: str
    environment_added: tuple[str, ...]
    preparation_attempted: bool
    preparation_completed: bool
    rollback_completed: bool
    deployment_added: bool


@dataclass(frozen=True, slots=True)
class ReceiptSet:
    iam: IamReceipt
    secret: SecretReceipt
    deployment: DeploymentReceipt


@unique
class CrashKind(StrEnum):
    STORAGE_BINDINGS = "storage_bindings"
    SECRET_BINDINGS = "secret_bindings"
    CUSTOM_ROLES = "custom_roles"
    CLOUD_RUN_ENV = "cloud_run_env"
    CLOUD_RUN_SECRETS = "cloud_run_secrets"


@dataclass(frozen=True, slots=True)
class CrashScenario:
    receipt_name: str
    mutation_prefix: tuple[str, ...]
    resumed_mutation_count: int
    owns_bindings: bool = False
    owns_accessors: bool = False
    owns_roles: bool = False
    owns_deployment: bool = False
    owns_service_refs: bool = False
    owns_activation: bool = False


def read_receipts(root: Path) -> ReceiptSet:
    return ReceiptSet(
        iam=IamReceipt.model_validate_json(
            (root / "telegram_recovery_iam_receipt.json").read_bytes()
        ),
        secret=SecretReceipt.model_validate_json(
            (root / "telegram_recovery_secret_binding_receipt.json").read_bytes()
        ),
        deployment=DeploymentReceipt.model_validate_json(
            (root / "telegram_recovery_deployment_receipt.json").read_bytes()
        ),
    )


def isolate_receipt_ownership(
    root: Path,
    kind: CrashKind,
    harness: FakeGcloudHarness,
) -> ReceiptSet:
    return set_receipt_ownership(root, crash_scenario(kind), harness)


def set_receipt_ownership(
    root: Path,
    scenario: CrashScenario,
    harness: FakeGcloudHarness,
) -> ReceiptSet:
    receipts = read_receipts(root)
    isolated = ReceiptSet(
        iam=IamReceipt(
            schema_version=receipts.iam.schema_version,
            plan_fingerprint=receipts.iam.plan_fingerprint,
            project_id=receipts.iam.project_id,
            artifact_bucket=receipts.iam.artifact_bucket,
            runtime_member=receipts.iam.runtime_member,
            bindings_added=(
                receipts.iam.bindings_added if scenario.owns_bindings else ()
            ),
            roles_created=receipts.iam.roles_created if scenario.owns_roles else (),
        ),
        secret=SecretReceipt(
            schema_version=receipts.secret.schema_version,
            plan_fingerprint=receipts.secret.plan_fingerprint,
            project_id=receipts.secret.project_id,
            region=receipts.secret.region,
            service_name=receipts.secret.service_name,
            runtime_member=receipts.secret.runtime_member,
            accessors_added=(
                receipts.secret.accessors_added if scenario.owns_accessors else ()
            ),
            service_refs_added=(
                receipts.secret.service_refs_added if scenario.owns_service_refs else ()
            ),
            preparation_attempted=(
                scenario.owns_accessors or scenario.owns_service_refs
            ),
            preparation_completed=(
                scenario.owns_accessors or scenario.owns_service_refs
            ),
            rollback_completed=False,
        ),
        deployment=DeploymentReceipt(
            schema_version=receipts.deployment.schema_version,
            plan_fingerprint=receipts.deployment.plan_fingerprint,
            project_id=receipts.deployment.project_id,
            region=receipts.deployment.region,
            service_name=receipts.deployment.service_name,
            environment_added=(
                receipts.deployment.environment_added
                if scenario.owns_deployment
                else ()
            ),
            preparation_attempted=scenario.owns_deployment,
            preparation_completed=scenario.owns_deployment,
            rollback_completed=False,
            deployment_added=scenario.owns_deployment,
        ),
    )
    write_receipts(root, isolated)
    if not scenario.owns_activation:
        (root / "telegram_recovery_activation_receipt.json").unlink(missing_ok=True)
    if scenario.owns_deployment and not scenario.owns_activation:
        assert (
            harness.set_plain_environment("TELEGRAM_PARTIAL_RECOVERY_ENABLED", "false")
            == 0
        )
        harness.clear_argv()
    return isolated


def write_receipts(root: Path, receipts: ReceiptSet) -> None:
    values = (
        ("telegram_recovery_iam_receipt.json", receipts.iam.model_dump_json()),
        (
            "telegram_recovery_secret_binding_receipt.json",
            receipts.secret.model_dump_json(),
        ),
        (
            "telegram_recovery_deployment_receipt.json",
            receipts.deployment.model_dump_json(),
        ),
    )
    for filename, payload in values:
        _ = (root / filename).write_text(payload + "\n", encoding="utf-8")


def crash_scenario(kind: CrashKind) -> CrashScenario:
    return {
        CrashKind.STORAGE_BINDINGS: CrashScenario(
            "telegram_recovery_iam_receipt.json",
            ("storage", "buckets", "remove-iam-policy-binding"),
            4,
            owns_bindings=True,
        ),
        CrashKind.SECRET_BINDINGS: CrashScenario(
            "telegram_recovery_secret_binding_receipt.json",
            ("secrets", "remove-iam-policy-binding"),
            2,
            owns_accessors=True,
        ),
        CrashKind.CUSTOM_ROLES: CrashScenario(
            "telegram_recovery_iam_receipt.json",
            ("iam", "roles", "delete"),
            4,
            owns_roles=True,
        ),
        CrashKind.CLOUD_RUN_ENV: CrashScenario(
            "telegram_recovery_deployment_receipt.json",
            ("run", "services", "update"),
            0,
            owns_deployment=True,
        ),
        CrashKind.CLOUD_RUN_SECRETS: CrashScenario(
            "telegram_recovery_secret_binding_receipt.json",
            ("run", "services", "update"),
            0,
            owns_service_refs=True,
        ),
    }[kind]


def matching_calls(argv: list[list[str]], prefix: tuple[str, ...]) -> list[list[str]]:
    return [call for call in argv if call[: len(prefix)] == list(prefix)]


def has_owned_entries(receipts: ReceiptSet) -> bool:
    return bool(
        receipts.iam.bindings_added
        or receipts.iam.roles_created
        or receipts.secret.accessors_added
        or receipts.secret.service_refs_added
        or receipts.deployment.environment_added
    )


def receipts_are_empty(receipts: ReceiptSet) -> bool:
    return not has_owned_entries(receipts)
