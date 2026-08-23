from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta
import hashlib
import hmac
from secrets import token_urlsafe
from threading import Lock
from typing import Final

from pydantic import BaseModel, ConfigDict, Field

from .dashboard_operation_models import DashboardOperationKind
from .errors import MarketBriefingError


CONFIRMATION_TTL: Final = timedelta(seconds=120)


class ConfirmationError(MarketBriefingError):
    """Raised when an operation confirmation is missing, stale, or unsafe."""


class ConfirmationIntent(BaseModel):
    model_config = ConfigDict(frozen=True)

    request_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    actor_id: str = Field(min_length=1, max_length=320)
    operation_kind: DashboardOperationKind
    target_briefings: tuple[str, ...]
    plan_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    runtime_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    expires_at: datetime


class ConfirmationStore:
    """Keeps short-lived operation intents in one process using token digests."""

    def __init__(
        self,
        *,
        token_factory: Callable[[], str] | None = None,
    ) -> None:
        self._token_factory = token_factory or (lambda: token_urlsafe(32))
        self._records: dict[str, ConfirmationIntent] = {}
        self._lock = Lock()

    def issue(
        self,
        intent: ConfirmationIntent,
        *,
        now: datetime,
    ) -> str:
        if intent.expires_at <= now:
            raise ConfirmationError("confirmation_expiry_invalid")
        if intent.expires_at > now + CONFIRMATION_TTL:
            raise ConfirmationError("confirmation_ttl_exceeded")
        token = self._token_factory()
        if not token:
            raise ConfirmationError("confirmation_token_invalid")
        digest = _digest(token)
        with self._lock:
            self._purge_expired(now)
            if digest in self._records:
                raise ConfirmationError("confirmation_token_collision")
            self._records[digest] = intent
        return token

    def consume(
        self,
        token: str,
        *,
        actor_id: str,
        now: datetime,
    ) -> ConfirmationIntent:
        digest = _digest(token)
        with self._lock:
            intent = self._records.get(digest)
            if intent is None:
                raise ConfirmationError("confirmation_not_found")
            if intent.expires_at <= now:
                del self._records[digest]
                raise ConfirmationError("confirmation_expired")
            if not hmac.compare_digest(intent.actor_id, actor_id):
                raise ConfirmationError("confirmation_actor_mismatch")
            del self._records[digest]
            return intent

    def __repr__(self) -> str:
        with self._lock:
            return f"ConfirmationStore(active_count={len(self._records)})"

    def _purge_expired(self, now: datetime) -> None:
        expired = [
            digest
            for digest, intent in self._records.items()
            if intent.expires_at <= now
        ]
        for digest in expired:
            del self._records[digest]


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
