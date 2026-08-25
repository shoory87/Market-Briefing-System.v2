from __future__ import annotations

import hmac
from dataclasses import dataclass
from typing import TypeVar

from fastapi import Request, Response
from pydantic import BaseModel, ValidationError
from typing_extensions import override

from .dashboard_iap import DashboardIapError, IapIdentity
from .dashboard_telegram_recovery_services import (
    DashboardTelegramRecoveryRouteContext,
)
from .strict_json import StrictJsonError, require_strict_json

MAX_RECOVERY_BODY_BYTES = 2_048
CSRF_COOKIE = "msn_telegram_recovery_csrf"


@dataclass(frozen=True, slots=True)
class RecoveryHttpError(Exception):
    status_code: int
    code: str

    @override
    def __str__(self) -> str:
        return self.code


_ModelT = TypeVar("_ModelT", bound=BaseModel)


def require_json_accept(request: Request) -> None:
    values = _header_values(request, b"accept")
    if len(values) != 1 or values[0].strip().lower() != "application/json":
        raise RecoveryHttpError(415, "unsupported_response_type")


def authenticate_recovery_actor(
    request: Request,
    context: DashboardTelegramRecoveryRouteContext,
) -> IapIdentity:
    verifier = context.identity_verifier
    audience = context.iap_audience
    assertions = _header_values(request, b"x-goog-iap-jwt-assertion")
    if len(assertions) == 0:
        raise RecoveryHttpError(401, "authentication_required")
    if len(assertions) != 1:
        raise RecoveryHttpError(400, "ambiguous_authentication")
    assertion = assertions[0].strip()
    if verifier is None or audience is None or not audience.strip():
        raise RecoveryHttpError(503, "recovery_unavailable")
    if not assertion or len(assertion) > 8_192:
        raise RecoveryHttpError(403, "authentication_invalid")
    try:
        identity = verifier.verify(assertion, audience)
    except DashboardIapError as exc:
        raise RecoveryHttpError(403, "authentication_invalid") from exc
    claimed = _header_values(request, b"x-goog-authenticated-user-email")
    if len(claimed) > 1:
        raise RecoveryHttpError(400, "ambiguous_authentication")
    expected = f"accounts.google.com:{identity.email}"
    if claimed and not hmac.compare_digest(claimed[0], expected):
        raise RecoveryHttpError(403, "authentication_invalid")
    return identity


def verify_recovery_csrf(
    request: Request,
    context: DashboardTelegramRecoveryRouteContext,
) -> None:
    expected = context.csrf_token
    headers = _header_values(request, b"x-csrf-token")
    cookies = _header_values(request, b"cookie")
    if expected is None or len(headers) != 1 or len(cookies) != 1:
        raise RecoveryHttpError(403, "request_forbidden")
    if cookies[0].count(f"{CSRF_COOKIE}=") != 1:
        raise RecoveryHttpError(403, "request_forbidden")
    supplied_cookie = request.cookies.get(CSRF_COOKIE, "")
    if not headers[0] or not supplied_cookie:
        raise RecoveryHttpError(403, "request_forbidden")
    if not hmac.compare_digest(headers[0], expected):
        raise RecoveryHttpError(403, "request_forbidden")
    if not hmac.compare_digest(supplied_cookie, expected):
        raise RecoveryHttpError(403, "request_forbidden")


async def parse_recovery_json(
    request: Request,
    model: type[_ModelT],
) -> _ModelT:
    content_types = _header_values(request, b"content-type")
    if (
        len(content_types) != 1
        or content_types[0].strip().lower() != "application/json"
    ):
        raise RecoveryHttpError(415, "unsupported_media_type")
    lengths = _header_values(request, b"content-length")
    if len(lengths) > 1:
        raise RecoveryHttpError(400, "invalid_request")
    if lengths:
        try:
            declared_length = int(lengths[0])
        except ValueError as exc:
            raise RecoveryHttpError(400, "invalid_request") from exc
        if declared_length < 0:
            raise RecoveryHttpError(400, "invalid_request")
        if declared_length > MAX_RECOVERY_BODY_BYTES:
            raise RecoveryHttpError(413, "request_too_large")
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > MAX_RECOVERY_BODY_BYTES:
            raise RecoveryHttpError(413, "request_too_large")
    try:
        require_strict_json(bytes(body), max_bytes=MAX_RECOVERY_BODY_BYTES)
    except StrictJsonError as exc:
        raise RecoveryHttpError(400, "invalid_json") from exc
    try:
        return model.model_validate_json(body)
    except ValidationError as exc:
        raise RecoveryHttpError(422, "invalid_request") from exc


def set_recovery_csrf_cookie(
    response: Response,
    context: DashboardTelegramRecoveryRouteContext,
) -> None:
    token = context.csrf_token
    if token is None:
        return
    response.headers["X-CSRF-Token"] = token
    response.set_cookie(
        CSRF_COOKIE,
        token,
        httponly=True,
        secure=context.secure_cookies,
        samesite="strict",
        path="/operations/telegram-recovery",
    )


def _header_values(request: Request, name: bytes) -> tuple[str, ...]:
    return tuple(
        value.decode("latin-1")
        for header_name, value in request.headers.raw
        if header_name.lower() == name
    )
