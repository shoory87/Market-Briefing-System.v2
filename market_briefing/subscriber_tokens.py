from __future__ import annotations

from datetime import datetime
import hashlib
import hmac
import re
import secrets
from typing import NamedTuple, Protocol


_SAFE_TOKEN_ID_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,255}")
_HMAC_PATTERN = re.compile(r"[0-9a-f]{64}")
_TOKEN_PURPOSES = frozenset({"initial_login", "re_login"})


class IssuedToken(NamedTuple):
    token: str
    token_id: str
    key_id: str
    secret_hmac: str
    expires_at: datetime

    def __repr__(self) -> str:
        return (
            "IssuedToken(token='[REDACTED]', "
            f"token_id={self.token_id!r}, key_id={self.key_id!r}, "
            "secret_hmac='[REDACTED]', "
            f"expires_at={self.expires_at!r})"
        )


class TokenKeyRing(Protocol):
    def current(self) -> tuple[str, bytes]: ...

    def verify_keys(self) -> tuple[tuple[str, bytes], ...]: ...


def issue_opaque_token(
    *,
    now: datetime,
    expires_at: datetime,
    purpose: str,
    key_id: str,
    key: bytes,
) -> IssuedToken:
    """Issue a one-time opaque token without exposing its secret in errors."""
    _require_timezone_aware(now)
    _require_timezone_aware(expires_at)
    if expires_at <= now:
        raise ValueError("invalid_token_expiry")
    if purpose not in _TOKEN_PURPOSES:
        raise ValueError("invalid_token_purpose")
    if _SAFE_TOKEN_ID_PATTERN.fullmatch(key_id) is None:
        raise ValueError("invalid_token_key")
    if not isinstance(key, bytes) or len(key) < 32:
        raise ValueError("invalid_token_key")

    token_id = f"subscriber-web-{purpose}-{secrets.token_urlsafe(16)}"
    secret = secrets.token_urlsafe(32)
    token = f"{token_id}.{secret}"
    return IssuedToken(
        token=token,
        token_id=token_id,
        key_id=key_id,
        secret_hmac=_hmac_digest(token, key),
        expires_at=expires_at,
    )


def verify_token_secret(*, presented: str, stored_hmac: str, key: bytes) -> bool:
    """Constant-time verification for a well-formed opaque token."""
    if not isinstance(key, bytes) or not key:
        return False
    if not _is_well_formed_token(presented):
        return False
    if _HMAC_PATTERN.fullmatch(stored_hmac) is None:
        return False
    return hmac.compare_digest(_hmac_digest(presented, key), stored_hmac)


def scrub_token_for_log(value: str) -> str:
    """Return only the public token identifier; never retain the secret."""
    if not _is_well_formed_token(value):
        return "[REDACTED]"
    token_id, _secret = value.split(".")
    return f"{token_id}.[REDACTED]"


def _require_timezone_aware(value: datetime) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("timezone_aware_required")


def _hmac_digest(value: str, key: bytes) -> str:
    return hmac.new(key, value.encode("utf-8"), hashlib.sha256).hexdigest()


def _is_well_formed_token(value: str) -> bool:
    if not isinstance(value, str) or value.count(".") != 1:
        return False
    token_id, secret = value.split(".")
    return bool(
        _SAFE_TOKEN_ID_PATTERN.fullmatch(token_id)
        and secret
        and re.fullmatch(r"[A-Za-z0-9_-]+", secret)
    )
