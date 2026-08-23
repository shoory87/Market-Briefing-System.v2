"""Bounded, dependency-injected client for the private Subscriber Core."""
from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
from http.cookies import SimpleCookie
from typing import Any, Protocol
from urllib.parse import urlencode

from pydantic import BaseModel, ConfigDict, model_validator

from .subscriber_asset_contract import (
    SUBSCRIBER_ASSET_METADATA_HEADER,
    SubscriberAssetMetadata,
    decode_subscriber_asset_metadata,
)
from .subscriber_readiness import ReadinessResponse, ReadinessSnapshot, not_ready_readiness


class PdfPayload(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    public_version_id: str
    identity: SubscriberAssetMetadata | None = None
    payload: bytes = b""
    withdrawn: bool = False

    @model_validator(mode="after")
    def valid_disposition(self) -> "PdfPayload":
        if self.withdrawn:
            if self.identity is not None or self.payload:
                raise ValueError("invalid_withdrawn_pdf_payload")
        elif (
            self.identity is None
            or self.identity.asset_id != "pdf"
            or self.identity.public_version_id != self.public_version_id
        ):
            raise ValueError("invalid_pdf_payload")
        return self

    @property
    def filename(self) -> str:
        return "" if self.identity is None else self.identity.filename

    @property
    def checksum(self) -> str:
        return "" if self.identity is None else self.identity.checksum

    @property
    def disclosure(self) -> str:
        return "" if self.identity is None else self.identity.disclosure


class ServiceIdTokenProvider(Protocol):
    """Obtains an ID token for the Core audience using the Web service identity."""
    def id_token(self, *, audience: str) -> str: ...


class CoreHttpResponse(Protocol):
    status_code: int
    content: bytes
    headers: Any
    def json(self) -> dict[str, Any]: ...


class CoreHttpTransport(Protocol):
    """A production adapter may use HTTP; tests inject a deterministic transport."""
    def request(self, *, method: str, url: str, headers: dict[str, str], json: dict[str, Any] | None = None) -> CoreHttpResponse: ...


class CoreClientError(RuntimeError):
    """Public-web-safe failure: callers must not expose Core details."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int = 503,
        retry_after: int | None = None,
    ) -> None:
        if status_code == 429:
            if retry_after is None or not 1 <= retry_after <= 86_400:
                raise ValueError("invalid_core_rate_limit")
        elif retry_after is not None:
            raise ValueError("unexpected_core_retry_after")
        super().__init__(message)
        self.status_code = status_code
        self.retry_after = retry_after


class SubscriberCoreHttpClient:
    """Production-shaped Core client; session material is never a service token."""
    def __init__(self, *, base_url: str, audience: str, token_provider: ServiceIdTokenProvider, transport: CoreHttpTransport, clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc)) -> None:
        self._base_url = base_url.rstrip("/")
        self._audience = audience
        self._token_provider = token_provider
        self._transport = transport
        self._clock = clock

    def _request(
        self,
        method: str,
        path: str,
        *,
        session_cookie: str | None = None,
        body: dict[str, Any] | None = None,
        allow_statuses: frozenset[int] = frozenset(),
    ) -> CoreHttpResponse:
        token = self._token_provider.id_token(audience=self._audience)
        headers = {
            "Authorization": f"Bearer {token}",
            "X-Core-Caller": token,
            "Accept": "application/json",
        }
        if session_cookie is not None:
            headers["X-Core-Session"] = session_cookie
        response = self._transport.request(method=method, url=self._base_url + path, headers=headers, json=body)
        if response.status_code == 429:
            try:
                retry_after = int(response.headers.get("retry-after", ""))
                raise CoreClientError(
                    "rate_limited", status_code=429, retry_after=retry_after
                )
            except CoreClientError:
                raise
            except Exception as exc:
                raise CoreClientError("invalid_core_response") from exc
        if (response.status_code < 200 or response.status_code >= 300) and response.status_code not in allow_statuses:
            raise CoreClientError("core_unavailable")
        return response

    def check_readiness(self) -> ReadinessSnapshot:
        try:
            response = self._request("GET", "/readyz", allow_statuses=frozenset({503}))
            parsed = ReadinessResponse.model_validate(response.json())
        except (CoreClientError, KeyError, OSError, RuntimeError, TypeError, ValueError):
            return not_ready_readiness("core")
        if parsed.status == "ok":
            return ReadinessSnapshot(ready=True)
        return ReadinessSnapshot(
            ready=False,
            failed_checks=tuple(sorted(set(parsed.failed_checks))),
        )

    def exchange_invite(self, *, token: str, consent_version: str):
        from .subscriber_web_routes import SessionCookie
        response = self._request("POST", "/core/invites/consume", body={"token": token, "consent_version": consent_version})
        data = response.json()
        try:
            expires_at = datetime.fromisoformat(str(data["session_expires_at"]).replace("Z", "+00:00"))
            raw_cookie = self._cookie_value(response.headers.get("set-cookie", ""))
            now = self._clock()
            if (expires_at.tzinfo is None or now.tzinfo is None or not raw_cookie
                    or expires_at <= now or expires_at > now + timedelta(days=30)):
                raise ValueError("invalid")
            return SessionCookie(value=raw_cookie, expires_at=expires_at)
        except (KeyError, TypeError, ValueError) as exc: raise CoreClientError("invalid_core_response") from exc

    @staticmethod
    def _cookie_value(header: str) -> str:
        parsed = SimpleCookie()
        parsed.load(header)
        morsel = parsed.get("__Host-msn_subscriber_session")
        value = morsel.value if morsel is not None else ""
        if not 3 <= len(value) <= 1024:
            raise ValueError("invalid_cookie")
        return value

    def load_public_teaser(self, *, issue_id: str):
        from .subscriber_web_routes import PublicTeaser
        data = self._request("GET", f"/core/public-teaser/{issue_id}").json()
        try:
            return PublicTeaser.model_validate(data)
        except ValueError as exc: raise CoreClientError("invalid_core_response") from exc

    def load_public_sitemap(self):
        from .subscriber_web_routes import PublicTeaser
        data = self._request("GET", "/core/public-sitemap").json()
        try: return tuple(PublicTeaser.model_validate(item) for item in data["items"])
        except (KeyError, TypeError, ValueError) as exc: raise CoreClientError("invalid_core_response") from exc

    def load_library(self, *, session_cookie: str, filter):
        from .subscriber_web_routes import LibraryPage
        path = "/core/library?" + urlencode({"kind": filter.kind, "page": filter.page, "query": filter.query})
        data = self._request("GET", path, session_cookie=session_cookie).json()
        try: return LibraryPage.model_validate(data)
        except ValueError as exc: raise CoreClientError("invalid_core_response") from exc

    def read_report(self, *, session_cookie: str, public_version_id: str):
        from .subscriber_web_routes import ReaderPayload
        response = self._request("GET", f"/core/reports/{public_version_id}", session_cookie=session_cookie)
        if getattr(response, "headers", {}).get("content-type", "").startswith("application/json"):
            try:
                if response.json() == {"public_version_id": public_version_id, "withdrawn": True}:
                    return ReaderPayload(public_version_id=public_version_id, withdrawn=True)
            except Exception: pass
            raise CoreClientError("invalid_core_response")
        identity = self._validated_asset(
            response, public_version_id=public_version_id, asset_id="html"
        )
        try:
            html = response.content.decode("utf-8")
            return ReaderPayload(
                public_version_id=public_version_id,
                identity=identity,
                html=html,
            )
        except (UnicodeDecodeError, ValueError) as exc:
            raise CoreClientError("invalid_core_response") from exc

    def read_pdf(self, *, session_cookie: str, public_version_id: str) -> PdfPayload:
        response = self._request("GET", f"/core/reports/{public_version_id}/pdf", session_cookie=session_cookie)
        if getattr(response, "headers", {}).get("content-type", "").startswith("application/json"):
            try:
                if response.json() == {"public_version_id": public_version_id, "withdrawn": True}:
                    return PdfPayload(public_version_id=public_version_id, withdrawn=True)
            except Exception: pass
            raise CoreClientError("invalid_core_response")
        identity = self._validated_asset(
            response, public_version_id=public_version_id, asset_id="pdf"
        )
        try:
            return PdfPayload(
                public_version_id=public_version_id,
                identity=identity,
                payload=response.content,
            )
        except ValueError as exc:
            raise CoreClientError("invalid_core_response") from exc

    @staticmethod
    def _validated_asset(
        response: CoreHttpResponse,
        *,
        public_version_id: str,
        asset_id: str,
    ) -> SubscriberAssetMetadata:
        try:
            identity = decode_subscriber_asset_metadata(
                response.headers.get(SUBSCRIBER_ASSET_METADATA_HEADER, "")
            )
            content_type = response.headers.get("content-type", "")
            digest = hashlib.sha256(response.content).hexdigest()
            if (
                identity.public_version_id != public_version_id
                or identity.asset_id != asset_id
                or identity.mime_type != content_type
                or identity.content_length != len(response.content)
                or not hmac.compare_digest(identity.checksum, digest)
            ):
                raise ValueError("asset_identity_mismatch")
            return identity
        except Exception as exc:
            raise CoreClientError("invalid_core_response") from exc

    def load_sessions(self, *, session_cookie: str) -> tuple[dict[str, Any], ...]:
        return tuple(self._request("GET", "/core/sessions", session_cookie=session_cookie).json().get("items", ()))

    def revoke_session(self, *, session_cookie: str, session_id: str) -> None:
        self._request("POST", f"/core/sessions/{session_id}/revoke", session_cookie=session_cookie, body={})

    def revoke_current_session(self, *, session_cookie: str) -> None:
        self._request("POST", "/core/sessions/revoke", session_cookie=session_cookie, body={})

    def load_activity(self, *, session_cookie: str) -> tuple[dict[str, Any], ...]:
        return tuple(self._request("GET", "/core/activity", session_cookie=session_cookie).json().get("items", ()))
