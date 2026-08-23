from __future__ import annotations

import hashlib
from collections.abc import Callable, Mapping
from datetime import date
from typing import Final, Literal

from pydantic import BaseModel, ConfigDict, Field

from .durable_idempotency import (
    DurableIdempotencyError,
    DurableIdempotencyStore,
)
from .subscriber_freshness import (
    AggregateFreshnessStatus,
    SubscriberFreshnessReport,
)


_EXECUTION_NAMESPACE: Final = "subscriber-freshness-scheduled:v1"
_SCHEDULE_KEY_PATTERN: Final = r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,255}$"
ScheduleKey = Literal["weekly", "monthly", "both"]
RunStatus = Literal["completed", "duplicate", "failed"]
RunErrorCategory = Literal["idempotency_store_error", "freshness_monitor_error"]


class SubscriberFreshnessScheduleRequest(BaseModel):
    """Validated scheduler input for one channel-neutral freshness run."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schedule_key: ScheduleKey
    idempotency_key: str = Field(
        min_length=1,
        max_length=256,
        pattern=_SCHEDULE_KEY_PATTERN,
    )


class SubscriberFreshnessRunResult(BaseModel):
    """Secret-free result returned to an operator or future scheduler."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal["subscriber_freshness_schedule_result.v1"] = (
        "subscriber_freshness_schedule_result.v1"
    )
    status: RunStatus
    schedule_key: ScheduleKey
    execution_key_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    evaluated_date: date | None = None
    freshness_status: AggregateFreshnessStatus | None = None
    report_digest: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    external_delivery: Literal["disabled"] = "disabled"
    api_call_performed: Literal[False] = False
    error_category: RunErrorCategory | None = None


class _StoredRunRecord(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal["subscriber_freshness_schedule_run.v1"] = (
        "subscriber_freshness_schedule_run.v1"
    )
    dispatch_status: Literal["pending", "completed"]
    schedule_key: ScheduleKey
    execution_key_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    evaluated_date: date | None = None
    freshness_status: AggregateFreshnessStatus | None = None
    report_digest: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    external_delivery: Literal["disabled"] = "disabled"
    api_call_performed: Literal[False] = False


class SubscriberFreshnessScheduledRunner:
    """Runs freshness evidence once per scheduler idempotency key."""

    def __init__(
        self,
        *,
        monitor: Callable[[], SubscriberFreshnessReport],
        idempotency_store: DurableIdempotencyStore,
    ) -> None:
        self._monitor = monitor
        self._idempotency_store = idempotency_store

    def run(self, request: SubscriberFreshnessScheduleRequest) -> SubscriberFreshnessRunResult:
        execution_key_digest = self._execution_key_digest(request)
        pending = _StoredRunRecord(
            dispatch_status="pending",
            schedule_key=request.schedule_key,
            execution_key_digest=execution_key_digest,
        )
        try:
            claim = self._idempotency_store.claim(
                execution_key_digest,
                pending.model_dump(mode="json"),
            )
        except (DurableIdempotencyError, OSError):
            return self._failure(request.schedule_key, execution_key_digest)
        if not claim.claimed:
            if claim.error_category != "duplicate_send":
                return self._failure(request.schedule_key, execution_key_digest)
            return self._duplicate_result(
                request.schedule_key,
                execution_key_digest,
                claim.existing_record,
            )

        try:
            report = self._monitor()
        except (OSError, RuntimeError, ValueError):
            return self._failure(
                request.schedule_key,
                execution_key_digest,
                error_category="freshness_monitor_error",
            )
        completed = _StoredRunRecord(
            dispatch_status="completed",
            schedule_key=request.schedule_key,
            execution_key_digest=execution_key_digest,
            evaluated_date=report.evaluated_date,
            freshness_status=report.status,
            report_digest=report.event_digest,
        )
        try:
            self._idempotency_store.update(
                execution_key_digest,
                completed.model_dump(mode="json"),
            )
        except (DurableIdempotencyError, OSError):
            return self._failure(request.schedule_key, execution_key_digest)
        return self._result_from_record(completed, status="completed")

    @staticmethod
    def _execution_key_digest(request: SubscriberFreshnessScheduleRequest) -> str:
        material = f"{_EXECUTION_NAMESPACE}:{request.schedule_key}:{request.idempotency_key}"
        return hashlib.sha256(material.encode("utf-8")).hexdigest()

    @staticmethod
    def _result_from_record(
        record: _StoredRunRecord,
        *,
        status: RunStatus,
    ) -> SubscriberFreshnessRunResult:
        return SubscriberFreshnessRunResult(
            status=status,
            schedule_key=record.schedule_key,
            execution_key_digest=record.execution_key_digest,
            evaluated_date=record.evaluated_date,
            freshness_status=record.freshness_status,
            report_digest=record.report_digest,
        )

    @classmethod
    def _duplicate_result(
        cls,
        schedule_key: ScheduleKey,
        execution_key_digest: str,
        existing_record: Mapping[str, str | bool | None] | None,
    ) -> SubscriberFreshnessRunResult:
        if existing_record is None:
            return cls._failure(schedule_key, execution_key_digest)
        try:
            record = _StoredRunRecord.model_validate(existing_record)
        except (TypeError, ValueError):
            return cls._failure(schedule_key, execution_key_digest)
        return cls._result_from_record(record, status="duplicate")

    @staticmethod
    def _failure(
        schedule_key: ScheduleKey,
        execution_key_digest: str,
        *,
        error_category: RunErrorCategory = "idempotency_store_error",
    ) -> SubscriberFreshnessRunResult:
        return SubscriberFreshnessRunResult(
            status="failed",
            schedule_key=schedule_key,
            execution_key_digest=execution_key_digest,
            error_category=error_category,
        )
