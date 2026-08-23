from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict


@dataclass(frozen=True, slots=True)
class ReadinessSnapshot:
    ready: bool
    failed_checks: tuple[str, ...] = ()


def healthy_readiness() -> ReadinessSnapshot:
    return ReadinessSnapshot(ready=True)


def not_ready_readiness(*checks: str) -> ReadinessSnapshot:
    failed_checks = tuple(sorted(set(checks)))
    return ReadinessSnapshot(ready=False, failed_checks=failed_checks)


class ReadinessResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    status: Literal["ok", "not_ready"]
    failed_checks: tuple[str, ...] = ()

    @classmethod
    def from_snapshot(cls, snapshot: ReadinessSnapshot) -> "ReadinessResponse":
        return cls(
            status="ok" if snapshot.ready else "not_ready",
            failed_checks=snapshot.failed_checks,
        )
