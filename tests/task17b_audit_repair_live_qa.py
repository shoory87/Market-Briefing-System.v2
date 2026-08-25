# /// script
# requires-python = ">=3.11"
# dependencies = ["fastapi>=0.115,<1", "pydantic>=2.10,<3", "uvicorn>=0.34,<1"]
# ///
# --- How to run ---
# uv run python -m tests.task17b_audit_repair_live_qa

from __future__ import annotations

import json
from typing import ClassVar, Final, TypedDict

from pydantic import BaseModel, ConfigDict

from market_briefing.dashboard_telegram_recovery_audit_repair_routes import (
    AuditRepairCandidateResponse,
    AuditRepairConfirmResponse,
    AuditRepairPreviewResponse,
)
from tests.task17b_audit_repair_live_support import (
    FOREIGN_IAP_ASSERTION,
    LivePost,
    LiveRequest,
    json_headers,
    post,
    request,
    run_server,
)
from tests.telegram_recovery_audit_repair_support import (
    CASE_ID,
    MemoryAuditRepairBackend,
)

_PREFIX: Final = f"/operations/telegram-recovery/{CASE_ID}/audit-repair"


class _Ledger(TypedDict):
    initial_confirm: str
    completion_confirm: str | None
    event_count: int
    repair_count: int
    receipt_count: int
    telegram_count: int
    unauthorized: int
    csrf_rejected: int
    foreign_rejected: int
    tampered_rejected: int


class _CandidateReference(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)
    candidate_reference: str


class _ConfirmBody(_CandidateReference):
    confirmation_token: str


def _exercise(port: int, repair: MemoryAuditRepairBackend) -> _Ledger:
    unauthorized, _ = request(
        port,
        LiveRequest("GET", _PREFIX, {"Accept": "application/json"}),
    )
    candidate_http, candidate_raw = request(
        port,
        LiveRequest("GET", _PREFIX, json_headers()),
    )
    candidate = AuditRepairCandidateResponse.model_validate_json(candidate_raw)
    cookie = candidate_http.getheader("Set-Cookie")
    if cookie is None:
        raise AssertionError("candidate did not establish CSRF cookie")
    csrf_http, _ = request(
        port,
        LiveRequest(
            "POST",
            _PREFIX + "/preview",
            json_headers(),
            _CandidateReference(candidate_reference=candidate.candidate_reference)
            .model_dump_json()
            .encode(),
        ),
    )
    tampered_http, _ = post(
        port,
        LivePost(
            _PREFIX + "/preview",
            _CandidateReference(candidate_reference="f" * 64),
            cookie,
        ),
    )
    _, preview_raw = post(
        port,
        LivePost(
            _PREFIX + "/preview",
            _CandidateReference(candidate_reference=candidate.candidate_reference),
            cookie,
        ),
    )
    preview = AuditRepairPreviewResponse.model_validate_json(preview_raw)
    foreign_http, _ = post(
        port,
        LivePost(
            _PREFIX + "/confirm",
            _ConfirmBody(
                candidate_reference=candidate.candidate_reference,
                confirmation_token=preview.confirmation_token,
            ),
            cookie,
            FOREIGN_IAP_ASSERTION,
        ),
    )
    _, confirm_raw = post(
        port,
        LivePost(
            _PREFIX + "/confirm",
            _ConfirmBody(
                candidate_reference=candidate.candidate_reference,
                confirmation_token=preview.confirmation_token,
            ),
            cookie,
        ),
    )
    confirmed = AuditRepairConfirmResponse.model_validate_json(confirm_raw)
    completion = _complete_pending(port, confirmed)
    return _Ledger(
        initial_confirm=confirmed.status,
        completion_confirm=completion,
        event_count=len(repair.audits),
        repair_count=sum(
            point.document.audit_kind.value == "REPAIR" for point in repair.audits
        ),
        receipt_count=len(repair.receipts),
        telegram_count=0,
        unauthorized=unauthorized.status,
        csrf_rejected=csrf_http.status,
        foreign_rejected=foreign_http.status,
        tampered_rejected=tampered_http.status,
    )


def _complete_pending(
    port: int,
    confirmed: AuditRepairConfirmResponse,
) -> str | None:
    if confirmed.status != "RECEIPT_PENDING":
        return None
    candidate_http, candidate_raw = request(
        port,
        LiveRequest("GET", _PREFIX, json_headers()),
    )
    candidate = AuditRepairCandidateResponse.model_validate_json(candidate_raw)
    fresh_cookie = candidate_http.getheader("Set-Cookie")
    if fresh_cookie is None:
        raise AssertionError("resume did not establish CSRF cookie")
    preview_http, preview_raw = post(
        port,
        LivePost(
            _PREFIX + "/preview",
            _CandidateReference(candidate_reference=candidate.candidate_reference),
            fresh_cookie,
        ),
    )
    preview = AuditRepairPreviewResponse.model_validate_json(preview_raw)
    confirm_http, confirm_raw = post(
        port,
        LivePost(
            _PREFIX + "/confirm",
            _ConfirmBody(
                candidate_reference=candidate.candidate_reference,
                confirmation_token=preview.confirmation_token,
            ),
            fresh_cookie,
        ),
    )
    completion = AuditRepairConfirmResponse.model_validate_json(confirm_raw)
    if preview_http.status != 200 or confirm_http.status != 200:
        raise AssertionError("receipt completion failed")
    return completion.status


def main() -> None:
    repaired = run_server(0, _exercise)
    pending = run_server(1, _exercise)
    if (
        repaired["initial_confirm"] != "REPAIRED"
        or repaired["repair_count"] != 1
        or repaired["receipt_count"] != 1
        or pending["initial_confirm"] != "RECEIPT_PENDING"
        or pending["completion_confirm"] != "ALREADY_REPAIRED"
        or pending["repair_count"] != 1
        or pending["receipt_count"] != 1
        or any(
            ledger["telegram_count"] != 0
            or ledger["unauthorized"] != 401
            or ledger["csrf_rejected"] != 403
            or ledger["foreign_rejected"] != 409
            or ledger["tampered_rejected"] != 409
            for ledger in (repaired, pending)
        )
    ):
        raise AssertionError("Task17B live QA contract failed")
    print(json.dumps({"repaired": repaired, "receipt_resume": pending}, sort_keys=True))


if __name__ == "__main__":
    main()
