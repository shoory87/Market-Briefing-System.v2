from __future__ import annotations

import socket
from collections.abc import Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from http.client import HTTPConnection, HTTPResponse
from threading import Event, Thread
from typing import Protocol, TypeVar, final

import uvicorn
from fastapi import FastAPI
from pydantic import BaseModel

from market_briefing.dashboard_iap import IapIdentity
from market_briefing.dashboard_telegram_recovery_routes import (
    DashboardTelegramRecoveryRouteContext,
    register_dashboard_telegram_recovery_routes,
)
from market_briefing.telegram_recovery_audit_repair_candidate import (
    TelegramRecoveryAuditRepairCandidateService,
)
from market_briefing.telegram_recovery_audit_repair_models import AuditRepairControls
from market_briefing.telegram_recovery_audit_repair_service import (
    TelegramRecoveryAuditRepairService,
)
from tests.dashboard_telegram_recovery_candidate_support import (
    FakeReconciliationCandidate,
)
from tests.telegram_recovery_audit_repair_support import (
    NOW,
    TOKEN,
    MemoryAuditRepairBackend,
    MemoryEventStore,
    MemoryIntentStore,
    MemoryReceiptStore,
)
from tests.telegram_recovery_dashboard_fixture_support import (
    FIXTURE_CSRF,
    FixtureCoordinator,
    FixtureReconciliation,
    FixtureRecoveryBackend,
)

IAP_ASSERTION = "signed-operator"
FOREIGN_IAP_ASSERTION = "signed-foreign"
_Result = TypeVar("_Result")


class _BoundSocket(Protocol):
    def getsockname(self) -> tuple[str, int]: ...


@dataclass(frozen=True, slots=True)
class LiveRequest:
    method: str
    path: str
    headers: dict[str, str]
    body: bytes | None = None


@dataclass(frozen=True, slots=True)
class LivePost:
    path: str
    payload: BaseModel
    cookie: str
    assertion: str = IAP_ASSERTION


@final
class QaVerifier:
    def verify(self, token: str, audience: str) -> IapIdentity:
        if audience != "fixture-audience":
            raise AssertionError("unexpected audience")
        subject = (
            "foreign-operator" if token == FOREIGN_IAP_ASSERTION else "fixture-operator"
        )
        return IapIdentity(subject, f"{subject}@example.test")


def build_app(repair: MemoryAuditRepairBackend, ready: Event) -> FastAPI:
    recovery = FixtureRecoveryBackend()
    candidates = TelegramRecoveryAuditRepairCandidateService(repair)
    tokens = iter((TOKEN, TOKEN + "-resume"))
    service = TelegramRecoveryAuditRepairService(
        candidates,
        MemoryIntentStore(repair),
        MemoryEventStore(repair),
        MemoryReceiptStore(repair),
        AuditRepairControls(lambda: NOW, lambda: next(tokens)),
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        ready.set()
        yield

    app = FastAPI(lifespan=lifespan)
    register_dashboard_telegram_recovery_routes(
        app,
        DashboardTelegramRecoveryRouteContext(
            enabled=True,
            iap_audience="fixture-audience",
            identity_verifier=QaVerifier(),
            status_reader=recovery,
            preview_authority=recovery,
            coordinator=FixtureCoordinator(recovery),
            reconciliation_candidate=FakeReconciliationCandidate(),
            reconciliation_preview=recovery,
            reconciliation=FixtureReconciliation(recovery),
            audit_repair_candidates=candidates,
            audit_repair=service,
            clock=lambda: NOW,
            csrf_token=FIXTURE_CSRF,
            secure_cookies=False,
        ),
    )
    return app


def request(port: int, spec: LiveRequest) -> tuple[HTTPResponse, bytes]:
    connection = HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        connection.request(spec.method, spec.path, body=spec.body, headers=spec.headers)
        response = connection.getresponse()
        return response, response.read()
    finally:
        connection.close()


def json_headers(assertion: str = IAP_ASSERTION) -> dict[str, str]:
    return {
        "Accept": "application/json",
        "Content-Type": "application/json",
        "X-Goog-IAP-JWT-Assertion": assertion,
    }


def post(port: int, spec: LivePost) -> tuple[HTTPResponse, bytes]:
    headers = json_headers(spec.assertion)
    headers["Cookie"] = spec.cookie
    headers["X-CSRF-Token"] = FIXTURE_CSRF
    return request(
        port,
        LiveRequest(
            "POST", spec.path, headers, spec.payload.model_dump_json().encode()
        ),
    )


def run_server(
    receipt_failures: int,
    exercise: Callable[[int, MemoryAuditRepairBackend], _Result],
) -> _Result:
    repair = MemoryAuditRepairBackend()
    repair.receipt_failures = receipt_failures
    ready = Event()
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        port = _bound_port(listener)
        server = uvicorn.Server(
            uvicorn.Config(build_app(repair, ready), log_level="error", lifespan="on")
        )
        thread = Thread(target=server.run, kwargs={"sockets": [listener]})
        thread.start()
        if not ready.wait(timeout=5):
            raise AssertionError("loopback server readiness timeout")
        try:
            return exercise(port, repair)
        finally:
            server.should_exit = True
            thread.join(timeout=5)
            if thread.is_alive():
                raise AssertionError("loopback server teardown timeout")


def _bound_port(listener: _BoundSocket) -> int:
    return listener.getsockname()[1]
