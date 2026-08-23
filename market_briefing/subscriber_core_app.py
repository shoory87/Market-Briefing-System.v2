"""Private, dependency-injected Subscriber Core application factory."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
import re
from threading import RLock
from typing import TYPE_CHECKING, Literal, Protocol, assert_never

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from .subscriber_audit import SubscriberAuditSink
from .subscriber_audit_storage import SubscriberActivityReader
from .subscriber_store import SubscriberStateStore
from .subscriber_tokens import TokenKeyRing
from .subscriber_rate_limit import InMemorySubscriberRateLimiter, SubscriberRateLimiter
from .subscriber_readiness import ReadinessResponse, ReadinessSnapshot, healthy_readiness

if TYPE_CHECKING:
    from .subscriber_freshness import SubscriberFreshnessReport
    from .subscriber_freshness_scheduled import (
        SubscriberFreshnessRunResult,
        SubscriberFreshnessScheduleRequest,
    )


CallerKind = Literal["dashboard_admin", "subscriber_web", "subscriber_scheduler"]


@dataclass(frozen=True)
class VerifiedCaller:
    kind: CallerKind
    actor_ref: str | None
    audience: str
    service_account: str
    expires_at: datetime


@dataclass(frozen=True, slots=True)
class SubscriberCoreConfigurationError(ValueError):
    """Raised when a Core deployment configuration violates its safety boundary."""

    reason: str

    def __str__(self) -> str:
        return self.reason


class CallerVerifier(Protocol):
    """Verifies an already-present service identity without network I/O."""

    def verify(self, value: str | None) -> VerifiedCaller | None: ...


@dataclass(frozen=True)
class VerifiedRelease:
    issue_id: str
    public_version_id: str
    issue_date: date
    state: Literal["PUBLISHED", "WITHDRAWING", "WITHDRAWN", "SUPERSEDED", "FAILED", "PENDING"]
    title: str
    date_label: str
    summary: str
    cover: str
    disclosure: str
    html_checksum: str
    pdf_checksum: str


@dataclass(frozen=True)
class VerifiedAsset:
    public_version_id: str
    asset_id: Literal["html", "pdf"]
    mime_type: Literal["text/html; charset=utf-8", "application/pdf"]
    checksum: str
    payload: bytes


@dataclass(frozen=True)
class LifecycleCommandResult:
    """Secret-free durable state for one request-known lifecycle command."""
    command: str
    command_id: str
    idempotency_key: str | None = None
    status: Literal["IN_PROGRESS", "SUCCEEDED", "AUDIT_PENDING", "FAILED"] = "SUCCEEDED"

    def __post_init__(self) -> None:
        safe_command = re.fullmatch(r"[a-z][a-z0-9_]{0,63}", self.command)
        safe_command_id = re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,255}", self.command_id)
        safe_key = self.idempotency_key is None or re.fullmatch(
            r"[A-Za-z0-9][A-Za-z0-9._-]{0,255}", self.idempotency_key
        )
        if safe_command is None or safe_command_id is None or safe_key is None:
            raise ValueError("invalid_lifecycle_command_result")


class LifecycleOutcomeStore(Protocol):
    """Durable secret-free command outcomes and atomic first-request claims."""
    def get_outcome(self, *, command: str, command_id: str, idempotency_key: str | None) -> LifecycleCommandResult | None: ...
    def claim(self, result: LifecycleCommandResult) -> bool: ...
    def record_terminal(self, result: LifecycleCommandResult) -> LifecycleCommandResult: ...
    def get_pending(self, *, command: str, command_id: str, idempotency_key: str | None) -> LifecycleCommandResult | None: ...
    def record_pending(self, result: LifecycleCommandResult) -> LifecycleCommandResult: ...


class InMemoryLifecycleOutcomeStore:
    """Deterministic fake/local implementation; production supplies durable storage."""
    def __init__(self) -> None:
        self._items: dict[tuple[str, str, str | None], LifecycleCommandResult] = {}
        self._lock = RLock()

    @staticmethod
    def _key(result: LifecycleCommandResult) -> tuple[str, str, str | None]:
        return (result.command, result.command_id, result.idempotency_key)

    def get_outcome(self, *, command: str, command_id: str, idempotency_key: str | None) -> LifecycleCommandResult | None:
        with self._lock:
            return self._items.get((command, command_id, idempotency_key))

    def claim(self, result: LifecycleCommandResult) -> bool:
        if result.status != "IN_PROGRESS":
            raise ValueError("lifecycle_claim_must_be_in_progress")
        with self._lock:
            key = self._key(result)
            if key in self._items:
                return False
            self._items[key] = result
            return True

    def record_terminal(self, result: LifecycleCommandResult) -> LifecycleCommandResult:
        if result.status == "IN_PROGRESS":
            raise ValueError("lifecycle_terminal_required")
        with self._lock:
            key = self._key(result)
            found = self._items.get(key)
            if found is not None and found.status != "IN_PROGRESS":
                return found
            self._items[key] = result
            return result

    def get_pending(self, *, command: str, command_id: str, idempotency_key: str | None) -> LifecycleCommandResult | None:
        found = self.get_outcome(command=command, command_id=command_id, idempotency_key=idempotency_key)
        return found if found is not None and found.status == "AUDIT_PENDING" else None

    def record_pending(self, result: LifecycleCommandResult) -> LifecycleCommandResult:
        if result.status != "AUDIT_PENDING":
            raise ValueError("audit_pending_result_required")
        return self.record_terminal(result)


class SubscriberPublicationReader(Protocol):
    def current(self, issue_id: str, now: date) -> VerifiedRelease | None: ...
    def recent(self, now: date, limit: int) -> tuple[VerifiedRelease, ...]: ...
    def get(self, public_version_id: str, now: date) -> VerifiedRelease | None: ...
    def read_verified_asset(self, release: VerifiedRelease, asset_id: Literal["html", "pdf"]) -> VerifiedAsset: ...
    def publish(self, *, actor: str, approval_id: str, idempotency_key: str) -> object: ...
    def withdraw(self, *, actor: str, public_version_id: str, reason_code: str) -> object: ...


class SubscriberReadState(Protocol):
    """Subscriber-scoped read state; production wiring owns its durable storage."""
    def is_read(self, *, subscriber_id: str, issue_id: str) -> bool: ...
    def mark_read(self, *, subscriber_id: str, issue_id: str) -> None: ...


@dataclass(frozen=True)
class SubscriberCoreServices:
    state: SubscriberStateStore
    publication: SubscriberPublicationReader
    audit: SubscriberAuditSink
    activity: SubscriberActivityReader
    read_state: SubscriberReadState
    token_keys: TokenKeyRing
    caller_verifier: CallerVerifier
    lifecycle_outcomes: LifecycleOutcomeStore
    session_token_keys: TokenKeyRing | None = None
    rate_limiter: SubscriberRateLimiter = field(default_factory=InMemorySubscriberRateLimiter)
    app_env: Literal["local", "cloud"] = "local"
    expected_audience: str = "subscriber-core"
    dashboard_service_accounts: frozenset[str] = frozenset()
    web_service_accounts: frozenset[str] = frozenset()
    scheduler_service_accounts: frozenset[str] = frozenset()
    clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc)
    readiness: Callable[[], ReadinessSnapshot] = healthy_readiness
    freshness_monitor: Callable[[], SubscriberFreshnessReport] | None = None
    freshness_scheduler: (
        Callable[[SubscriberFreshnessScheduleRequest], SubscriberFreshnessRunResult]
        | None
    ) = None

    def __post_init__(self) -> None:
        match self.app_env:
            case "local":
                return
            case "cloud":
                if isinstance(self.rate_limiter, InMemorySubscriberRateLimiter):
                    raise SubscriberCoreConfigurationError(
                        "cloud_requires_distributed_rate_limiter"
                    )
            case unreachable:
                assert_never(unreachable)


def create_subscriber_core_app(services: SubscriberCoreServices) -> FastAPI:
    """Create an import-safe Core; production wiring supplies all dependencies."""
    app = FastAPI(title="Subscriber Core", docs_url=None, redoc_url=None, openapi_url=None)

    @app.get("/healthz")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/core/healthz")
    def core_health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/readyz")
    def ready() -> JSONResponse:
        response = ReadinessResponse.from_snapshot(services.readiness())
        return JSONResponse(
            status_code=200 if response.status == "ok" else 503,
            content=response.model_dump(mode="json"),
        )

    from .subscriber_core_routes import install_subscriber_core_routes

    install_subscriber_core_routes(app, services)
    return app
