from __future__ import annotations

from datetime import datetime
import hashlib
import re
from typing import Any, Literal, Protocol, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from .dashboard_publications import DashboardPublicationIdentity


_MODEL_CONFIG = ConfigDict(extra="forbid", frozen=True)
_HASH_PATTERN = re.compile(r"[a-f0-9]{64}")
_IDENTIFIER_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,119}")
_ACTION_PATTERN = re.compile(r"[a-z][a-z0-9_]{0,63}")
_REASON_PATTERN = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,63}")
_ASSET_IDS = {"html", "pdf"}


def sha256_secret_reference(domain: str, secret: str | bytes) -> str:
    """Return a domain-separated SHA-256 reference without retaining the secret."""
    if not _IDENTIFIER_PATTERN.fullmatch(domain):
        raise ValueError("invalid_secret_reference_domain")
    raw = secret.encode("utf-8") if isinstance(secret, str) else secret
    return hashlib.sha256(domain.encode("ascii") + b":" + raw).hexdigest()


class SubscriberAuditEvent(BaseModel):
    """A redacted, immutable record of one subscriber-facing action."""

    model_config = _MODEL_CONFIG

    event_id: str
    occurred_at: datetime
    request_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    actor_type: Literal["subscriber", "admin", "system"]
    actor_ref_hash: str
    action: str
    result: Literal["success", "failure", "pending"]
    reason_code: str | None = None
    subscriber_id: str | None = None
    session_ref_hash: str | None = None
    publication_identity: DashboardPublicationIdentity | None = None
    asset_id: str | None = None
    asset_checksum: str | None = None

    def __init__(self, **data: object) -> None:
        try:
            super().__init__(**data)
        except ValidationError:
            pass
        else:
            return
        # Deliberately raise after leaving the exception handler: `raise ...
        # from None` still retains the original Pydantic exception in
        # `__context__`, which can retain raw personal or secret input.
        raise ValueError("invalid_subscriber_audit_event")

    @classmethod
    def model_validate(cls, obj: Any, *args: Any, **kwargs: Any) -> Self:
        try:
            return super().model_validate(obj, *args, **kwargs)
        except ValidationError:
            pass
        raise ValueError("invalid_subscriber_audit_event")

    @classmethod
    def model_validate_json(cls, json_data: str | bytes | bytearray, *args: Any, **kwargs: Any) -> Self:
        try:
            return super().model_validate_json(json_data, *args, **kwargs)
        except ValidationError:
            pass
        raise ValueError("invalid_subscriber_audit_event")

    @classmethod
    def model_validate_strings(cls, obj: Any, *args: Any, **kwargs: Any) -> Self:
        try:
            return super().model_validate_strings(obj, *args, **kwargs)
        except ValidationError:
            pass
        raise ValueError("invalid_subscriber_audit_event")

    @field_validator("event_id")
    @classmethod
    def validate_event_id(cls, value: str) -> str:
        try:
            return str(UUID(value))
        except (ValueError, AttributeError) as exc:
            raise ValueError("invalid_event_id") from exc

    @field_validator("occurred_at")
    @classmethod
    def validate_occurred_at(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("invalid_occurred_at")
        return value

    @field_validator("actor_ref_hash", "session_ref_hash", "asset_checksum")
    @classmethod
    def validate_hash(cls, value: str | None) -> str | None:
        if value is not None and _HASH_PATTERN.fullmatch(value) is None:
            raise ValueError("invalid_hash_reference")
        return value

    @field_validator("action")
    @classmethod
    def validate_action(cls, value: str) -> str:
        if _ACTION_PATTERN.fullmatch(value) is None:
            raise ValueError("invalid_audit_action")
        return value

    @field_validator("reason_code")
    @classmethod
    def validate_reason_code(cls, value: str | None) -> str | None:
        if value is not None and _REASON_PATTERN.fullmatch(value) is None:
            raise ValueError("invalid_reason_code")
        return value

    @field_validator("subscriber_id")
    @classmethod
    def validate_subscriber_id(cls, value: str | None) -> str | None:
        if value is not None and _IDENTIFIER_PATTERN.fullmatch(value) is None:
            raise ValueError("invalid_subscriber_id")
        return value

    @field_validator("asset_id")
    @classmethod
    def validate_asset_id(cls, value: str | None) -> str | None:
        if value is not None and value not in _ASSET_IDS:
            raise ValueError("invalid_audit_asset_id")
        return value

    @model_validator(mode="after")
    def validate_pending_boundary(self) -> "SubscriberAuditEvent":
        if self.result == "pending" and (
            self.action != "withdrawal" or self.reason_code != "AUDIT_PENDING"
        ):
            raise ValueError("invalid_audit_pending_boundary")
        return self


class SubscriberAuditSink(Protocol):
    def append_create_only(self, event: SubscriberAuditEvent) -> None: ...


class ProtectedDeliveryResult(BaseModel):
    """The only audit boundary result Core may use to return protected bytes."""

    model_config = _MODEL_CONFIG

    status: Literal["authorized", "audit_failed", "delivery_not_attempted"]
    delivery_status: Literal["delivery_allowed", "delivery_not_attempted"]
    payload: bytes | None = None

    @model_validator(mode="after")
    def validate_delivery_boundary(self) -> "ProtectedDeliveryResult":
        if self.status == "authorized":
            if self.delivery_status != "delivery_allowed" or self.payload is None:
                raise ValueError("invalid_protected_delivery_result")
        elif self.delivery_status != "delivery_not_attempted" or self.payload is not None:
            raise ValueError("invalid_protected_delivery_result")
        return self


def authorize_protected_delivery(
    audit_sink: SubscriberAuditSink,
    event: SubscriberAuditEvent,
    payload: bytes,
) -> ProtectedDeliveryResult:
    """Write the success audit record before making protected bytes available."""
    if event.result != "success":
        return ProtectedDeliveryResult(
            status="delivery_not_attempted",
            delivery_status="delivery_not_attempted",
        )
    try:
        audit_sink.append_create_only(event)
    except Exception:
        return ProtectedDeliveryResult(
            status="audit_failed",
            delivery_status="delivery_not_attempted",
        )
    return ProtectedDeliveryResult(
        status="authorized",
        delivery_status="delivery_allowed",
        payload=payload,
    )
