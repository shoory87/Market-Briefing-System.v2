from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Protocol

from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import Request as GoogleAuthRequest
from google.oauth2 import id_token
from pydantic import BaseModel, ConfigDict, Field, ValidationError


_IAP_CERTS_URL = "https://www.gstatic.com/iap/verify/public_key"


@dataclass(frozen=True, slots=True)
class DashboardIapError(Exception):
    code: str

    def __str__(self) -> str:
        return self.code


@dataclass(frozen=True, slots=True)
class IapIdentity:
    subject: str
    email: str


class IapIdentityVerifier(Protocol):
    def verify(self, token: str, audience: str) -> IapIdentity: ...


class _IapClaims(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    subject: str = Field(alias="sub", min_length=1, max_length=256)
    email: str = Field(min_length=3, max_length=320)
    issuer: Literal["https://cloud.google.com/iap"] = Field(alias="iss")
    audience: str = Field(alias="aud", min_length=1, max_length=512)


class GoogleIapIdentityVerifier:
    def verify(self, token: str, audience: str) -> IapIdentity:
        if not token or not audience:
            raise DashboardIapError(code="missing_iap_assertion")
        try:
            payload = id_token.verify_token(
                token,
                GoogleAuthRequest(),
                audience=audience,
                certs_url=_IAP_CERTS_URL,
            )
            claims = _IapClaims.model_validate(payload)
        except (GoogleAuthError, ValidationError, ValueError) as exc:
            raise DashboardIapError(code="invalid_iap_assertion") from exc
        if claims.audience != audience:
            raise DashboardIapError(code="invalid_iap_audience")
        return IapIdentity(subject=claims.subject, email=claims.email)
