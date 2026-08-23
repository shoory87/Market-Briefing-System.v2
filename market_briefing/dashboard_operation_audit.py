from __future__ import annotations

from datetime import datetime
from typing import Literal, TypeAlias

from pydantic import BaseModel, ConfigDict, Field

from .dashboard_operation_models import (
    DashboardOperationKind,
    OperationRisk,
)

DashboardOperationAuditStatus: TypeAlias = Literal[
    "requested",
    "confirmed",
    "accepted",
    "failed",
    "recovery_started",
    "recovered",
]


class DashboardOperationAuditEvent(BaseModel):
    model_config = ConfigDict(frozen=True)

    request_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    sequence: int = Field(ge=1, le=99)
    created_at: datetime
    actor_id: str = Field(min_length=1, max_length=320)
    operation_kind: DashboardOperationKind
    risk: OperationRisk
    target_briefings: tuple[str, ...]
    status: DashboardOperationAuditStatus
    plan_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    runtime_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    operation_name: str | None = Field(default=None, max_length=512)
    safe_error_category: str | None = Field(
        default=None,
        pattern=r"^[a-z0-9_]{1,64}$",
    )
