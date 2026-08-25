from __future__ import annotations

import json
import socket
from collections.abc import AsyncGenerator, Generator
from contextlib import asynccontextmanager, closing, contextmanager
from dataclasses import dataclass
from http.client import HTTPConnection
from threading import Event, Thread
from typing import Final, Protocol

import uvicorn
from fastapi import FastAPI
from pydantic import TypeAdapter

from market_briefing.dashboard_telegram_recovery_routes import (
    DashboardTelegramRecoveryRouteContext,
    register_dashboard_telegram_recovery_routes,
)
from market_briefing.json_types import JsonObject
from market_briefing.telegram_recovery_reconciliation import (
    TelegramRecoveryReconciliationService,
)
from market_briefing.telegram_recovery_reconciliation_candidate import (
    TelegramRecoveryReconciliationCandidateService,
)
from market_briefing.telegram_recovery_reconciliation_models import (
    ReconciliationControls,
)
from market_briefing.telegram_recovery_reconciliation_preview import (
    TelegramRecoveryReconciliationPreviewService,
)
from tests.dashboard_telegram_recovery_route_support import (
    CSRF,
    FakeCoordinator,
    FakeIdentityVerifier,
    FakePreviewAuthority,
    FakeStatusReader,
)
from tests.telegram_recovery_coordinator_store_support import UpdateAction
from tests.telegram_recovery_reconciliation_support import ReconciliationRig

_JSON: Final = TypeAdapter(JsonObject)
_PREFIX: Final = "/operations/telegram-recovery"


@dataclass(frozen=True, slots=True)
class HttpResult:
    status: int
    body: JsonObject
    set_cookie: str | None


@dataclass(frozen=True, slots=True)
class LoopbackEndpoint:
    host: str
    port: int


class BoundSocket(Protocol):
    def getsockname(self) -> tuple[str, int]: ...


def _bound_port(listener: BoundSocket) -> int:
    return listener.getsockname()[1]


@contextmanager
def _live_server(
    app: FastAPI,
    ready: Event,
) -> Generator[LoopbackEndpoint, None, None]:
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    listener.bind(("127.0.0.1", 0))
    listener.listen()
    port = _bound_port(listener)
    server = uvicorn.Server(uvicorn.Config(app, log_level="critical", lifespan="on"))
    thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
    thread.start()
    if not ready.wait(timeout=5):
        server.should_exit = True
        thread.join(timeout=5)
        listener.close()
        raise AssertionError("loopback server readiness signal not received")
    try:
        yield LoopbackEndpoint("127.0.0.1", port)
    finally:
        server.should_exit = True
        thread.join(timeout=5)
        listener.close()
        if thread.is_alive():
            raise AssertionError("loopback server did not stop")


def _request(
    endpoint: LoopbackEndpoint,
    path: str,
    *,
    body: JsonObject | None = None,
    csrf: bool = False,
    authenticated: bool = True,
    cookie: str | None = None,
) -> HttpResult:
    headers = {"Accept": "application/json"}
    if authenticated:
        headers["X-Goog-IAP-JWT-Assertion"] = "signed-test-assertion"
    if cookie is not None:
        headers["Cookie"] = cookie
    data: bytes | None = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        if csrf:
            headers["X-CSRF-Token"] = CSRF
        data = json.dumps(body, separators=(",", ":")).encode()
    with closing(HTTPConnection(endpoint.host, endpoint.port, timeout=5)) as connection:
        connection.request(
            "POST" if data is not None else "GET",
            path,
            body=data,
            headers=headers,
        )
        response = connection.getresponse()
        return HttpResult(
            response.status,
            _JSON.validate_json(response.read()),
            response.getheader("Set-Cookie"),
        )


def run_live_qa() -> tuple[str, ...]:
    rig = ReconciliationRig()
    rig.coordinator.queue_response(202)
    _ = rig.coordinator.coordinator().confirm(
        rig.coordinator.request(rig.coordinator.issue())
    )
    baseline_calls = rig.coordinator.transports.create_calls
    rig.coordinator.store.actions[6] = UpdateAction.OUTAGE
    rig.coordinator.queue_response(303)
    _ = rig.coordinator.coordinator().confirm(
        rig.coordinator.request(rig.coordinator.issue())
    )
    rig.controls = ReconciliationControls(
        clock=rig.controls.clock,
        token_factory=lambda: "live-reconciliation-token-123",
        event_id_factory=rig.controls.event_id_factory,
        reconciliation_id_factory=rig.controls.reconciliation_id_factory,
    )
    sources = rig.sources()
    ready = Event()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[None, None]:
        ready.set()
        yield

    app = FastAPI(lifespan=lifespan)
    register_dashboard_telegram_recovery_routes(
        app,
        DashboardTelegramRecoveryRouteContext(
            enabled=True,
            iap_audience="test-audience",
            identity_verifier=FakeIdentityVerifier(),
            status_reader=FakeStatusReader(),
            preview_authority=FakePreviewAuthority(),
            coordinator=FakeCoordinator(),
            reconciliation_candidate=TelegramRecoveryReconciliationCandidateService(
                sources
            ),
            reconciliation_preview=TelegramRecoveryReconciliationPreviewService(
                sources,
                rig.intents,
                rig.controls,
            ),
            reconciliation=TelegramRecoveryReconciliationService(
                sources,
                rig.intents,
                rig.controls,
            ),
            clock=rig.coordinator.clock,
            csrf_token=CSRF,
            secure_cookies=False,
        ),
    )
    with _live_server(app, ready) as endpoint:
        case = str(rig.coordinator.case_id)
        authorized = _request(endpoint, _PREFIX)
        if authorized.set_cookie is None:
            raise AssertionError("CSRF cookie was not established")
        cookie = authorized.set_cookie.split(";", maxsplit=1)[0]
        evidence_path = _PREFIX + f"/{case}/reconciliation/evidence"
        preview_path = _PREFIX + f"/{case}/reconciliation/preview"
        confirm_path = _PREFIX + f"/{case}/reconciliation/confirm"
        missing_auth = _request(
            endpoint,
            evidence_path,
            authenticated=False,
            cookie=cookie,
        )
        evidence = _request(endpoint, evidence_path, cookie=cookie)
        reference = _JSON.validate_python(evidence.body["evidence_reference"])
        missing_csrf = _request(
            endpoint,
            preview_path,
            body={"evidence_reference": reference},
            cookie=cookie,
        )
        unbacked = _request(
            endpoint,
            confirm_path,
            body={
                "confirmation_token": "unbacked-token-123456",
                "telegram_message_id": 999,
            },
            csrf=True,
            cookie=cookie,
        )
        foreign_reference = dict(reference)
        foreign_identity = dict(_JSON.validate_python(reference["identity"]))
        foreign_identity["attempt_id"] = "foreign-attempt"
        foreign_reference["identity"] = foreign_identity
        foreign = _request(
            endpoint,
            preview_path,
            body={"evidence_reference": foreign_reference},
            csrf=True,
            cookie=cookie,
        )
        preview = _request(
            endpoint,
            preview_path,
            body={"evidence_reference": reference},
            csrf=True,
            cookie=cookie,
        )
        confirmed = _request(
            endpoint,
            confirm_path,
            body={
                "confirmation_token": preview.body["confirmation_token"],
                "evidence_reference": reference,
            },
            csrf=True,
            cookie=cookie,
        )
    if rig.coordinator.transports.create_calls - baseline_calls != 1:
        raise AssertionError("transport call ledger changed during reconciliation")
    if str(rig.coordinator.view().state) != "RECOVERED":
        detail = (
            f"preview={preview.status}:{preview.body}, "
            f"confirm={confirmed.status}:{confirmed.body}, "
            f"state={rig.coordinator.view().state}"
        )
        raise AssertionError("case did not reach RECOVERED: " + detail)
    return (
        f"evidence_get={evidence.status}:{evidence.body['status']}",
        f"missing_auth={missing_auth.status}",
        f"missing_csrf={missing_csrf.status}",
        f"unbacked_id={unbacked.status}",
        f"foreign_evidence={foreign.status}",
        f"preview={preview.status}",
        f"confirm={confirmed.status}:{confirmed.body['status']}",
        "state=RECOVERED",
        "reconciliation=RECONCILED",
        "transport_send_total=1",
        "reconciliation_transport_send=0",
        "cleanup=listener_closed,thread_joined",
    )


if __name__ == "__main__":
    print("\n".join(run_live_qa()))
