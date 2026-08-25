from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import unittest
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, TypeAdapter

from tests.dashboard_recovery_fake_gcloud_source import fake_gcloud_source

_ARGV_ADAPTER = TypeAdapter(list[list[str]])


class _SecretKeyReference(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="ignore", frozen=True)

    name: str


class _SecretValueFrom(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="ignore", frozen=True)

    secretKeyRef: _SecretKeyReference | None = None


class _EnvironmentItem(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="ignore", frozen=True)

    name: str
    value: str | None = None
    valueFrom: _SecretValueFrom | None = None


class _FakeEnvironmentState(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="ignore", frozen=True)

    env: tuple[_EnvironmentItem, ...]


@dataclass(frozen=True, slots=True)
class FakeEnvironmentDrift:
    name: str
    secret_bound: bool
    value: str


@dataclass(frozen=True, slots=True)
class FakeBindingDrift:
    role_id: str
    kind: str
    condition_variant: str | None = None


@dataclass(frozen=True, slots=True)
class FakeMutationDrift:
    trigger_prefix: tuple[str, ...]
    kind: str
    target: str


@dataclass(frozen=True, slots=True)
class FakeGcloudHarness:
    root: Path
    recorder_path: Path
    state_path: Path
    failure_path: Path
    hook_path: Path
    binding_drift_path: Path

    @classmethod
    def create(cls, root: Path) -> FakeGcloudHarness:
        root.mkdir(parents=True, exist_ok=True)
        recorder = root / "gcloud-argv.jsonl"
        state = root / "gcloud-state.json"
        _ = state.write_text(
            json.dumps(
                {
                    "roles": {},
                    "bucket_bindings": [],
                    "secret_bindings": {},
                    "env": [],
                }
            ),
            encoding="utf-8",
        )
        failure = root / "gcloud-failure.json"
        hook = root / "gcloud-post-mutation-hook.json"
        binding_drift = root / "gcloud-binding-drift.json"
        fake_script = root / "fake_gcloud.py"
        _ = fake_script.write_text(
            fake_gcloud_source(recorder, state, failure),
            encoding="utf-8",
        )
        launcher = root / "gcloud.cmd"
        _ = launcher.write_text(
            f'@"{sys.executable}" "{fake_script}" %*\r\n',
            encoding="ascii",
        )
        return cls(root, recorder, state, failure, hook, binding_drift)

    def arm_environment_drift(self, drift: FakeEnvironmentDrift) -> None:
        self.arm_post_mutation_drift(
            FakeMutationDrift(
                ("run", "services", "describe"),
                "cloud_run_env_append",
                self._encoded_environment_drift(drift),
            )
        )

    def append_environment_drift(self, drift: FakeEnvironmentDrift) -> None:
        original = self.state_path.read_text(encoding="utf-8")
        marker = '"env": ['
        start = original.index(marker) + len(marker)
        separator = "" if original[start] == "]" else ","
        _ = self.state_path.write_text(
            original[:start]
            + self._encoded_environment_drift(drift)
            + separator
            + original[start:],
            encoding="utf-8",
        )

    def restore_state(self, payload: bytes) -> None:
        _ = self.state_path.write_bytes(payload)
        self.hook_path.unlink(missing_ok=True)

    @staticmethod
    def _encoded_environment_drift(drift: FakeEnvironmentDrift) -> str:
        if not drift.secret_bound:
            return json.dumps({"name": drift.name, "value": drift.value})
        return json.dumps(
            {
                "name": drift.name,
                "valueFrom": {"secretKeyRef": {"name": drift.value}},
            }
        )

    def arm_post_mutation_drift(self, drift: FakeMutationDrift) -> None:
        _ = self.hook_path.write_text(
            json.dumps(
                {
                    "trigger_prefix": drift.trigger_prefix,
                    "kind": drift.kind,
                    "target": drift.target,
                }
            ),
            encoding="utf-8",
        )

    def set_binding_drift(self, drift: FakeBindingDrift) -> None:
        _ = self.binding_drift_path.write_text(
            json.dumps(
                {
                    "role_id": drift.role_id,
                    "kind": drift.kind,
                    "condition_variant": drift.condition_variant,
                }
            ),
            encoding="utf-8",
        )

    def clear_binding_drift(self) -> None:
        self.binding_drift_path.unlink(missing_ok=True)

    def arm_failure(self, argv_prefix: tuple[str, ...]) -> None:
        _ = self.failure_path.write_text(
            json.dumps(argv_prefix),
            encoding="utf-8",
        )

    def clear_argv(self) -> None:
        self.recorder_path.unlink(missing_ok=True)

    def add_plain_environment(self, name: str, value: str) -> None:
        original = self.state_path.read_text(encoding="utf-8")
        marker = '"env": ['
        start = original.index(marker) + len(marker)
        encoded = json.dumps({"name": name, "value": value})
        separator = "" if original[start] == "]" else ","
        _ = self.state_path.write_text(
            original[:start] + encoded + separator + original[start:],
            encoding="utf-8",
        )

    def add_secret_environment(self, name: str, secret: str) -> None:
        original = self.state_path.read_text(encoding="utf-8")
        marker = '"env": ['
        start = original.index(marker) + len(marker)
        encoded = json.dumps(
            {"name": name, "valueFrom": {"secretKeyRef": {"name": secret}}}
        )
        separator = "" if original[start] == "]" else ","
        _ = self.state_path.write_text(
            original[:start] + encoded + separator + original[start:],
            encoding="utf-8",
        )

    def set_plain_environment(self, name: str, value: str) -> int:
        result = subprocess.run(
            [
                str(self.root / "gcloud.cmd"),
                "run",
                "services",
                "update",
                "market-briefing-dashboard",
                f"--update-env-vars={name}={value}",
            ],
            check=False,
            capture_output=True,
            text=True,
            env=self.scrubbed_environment(),
        )
        return result.returncode

    def plain_environment_value(self, name: str) -> str | None:
        state = _FakeEnvironmentState.model_validate_json(self.state_path.read_bytes())
        return next((item.value for item in state.env if item.name == name), None)

    def secret_environment_value(self, name: str) -> str | None:
        state = _FakeEnvironmentState.model_validate_json(self.state_path.read_bytes())
        return next(
            (
                item.valueFrom.secretKeyRef.name
                for item in state.env
                if item.name == name
                and item.valueFrom is not None
                and item.valueFrom.secretKeyRef is not None
            ),
            None,
        )

    def drift_role_permissions(self, role_id: str, permission: str) -> None:
        original = self.state_path.read_text(encoding="utf-8")
        marker = f'"{role_id}": ['
        start = original.index(marker) + len(marker)
        updated = original[:start] + f'"{permission}", ' + original[start:]
        _ = self.state_path.write_text(updated, encoding="utf-8")

    def run_script(
        self,
        script: Path,
        arguments: tuple[str, ...] = (),
        extra_environment: Mapping[str, str] | None = None,
    ) -> subprocess.CompletedProcess[str]:
        executable = shutil.which("pwsh")
        if executable is None:
            raise unittest.SkipTest("PowerShell 7 is required")
        environment = self.scrubbed_environment()
        if extra_environment is not None:
            environment.update(extra_environment)
        return subprocess.run(
            [
                executable,
                "-NoLogo",
                "-NoProfile",
                "-NonInteractive",
                "-File",
                str(script),
                *arguments,
            ],
            check=False,
            capture_output=True,
            text=True,
            env=environment,
        )

    def scrubbed_environment(self) -> dict[str, str]:
        system_root = os.environ.get("SystemRoot", r"C:\Windows")
        return {
            "PATH": str(self.root),
            "PATHEXT": ".CMD;.EXE;.BAT",
            "SystemRoot": system_root,
            "ComSpec": str(Path(system_root) / "System32" / "cmd.exe"),
            "TEMP": str(self.root),
            "TMP": str(self.root),
        }

    def argv(self) -> list[list[str]]:
        if not self.recorder_path.exists():
            return []
        payload = (
            "["
            + ",".join(self.recorder_path.read_text(encoding="utf-8").splitlines())
            + "]"
        )
        return _ARGV_ADAPTER.validate_json(payload)
