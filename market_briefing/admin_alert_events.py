from __future__ import annotations

import json
import re
from typing import Final, TypedDict

from .admin_alert_relay import AdminAlertRelayResult


ADMIN_ALERT_EVENT_SCHEMA_VERSION: Final = "admin_alert_operational_event.v1"
_DIGEST_PATTERN: Final = re.compile(r"^[0-9a-f]{64}$")
_SAFE_ERROR_CATEGORIES: Final = frozenset(
    {
        "idempotency_store_error",
        "invalid_pubsub_payload",
        "network_error",
        "provider_error",
        "telegram_api_error",
    }
)


class AdminAlertOperationalEvent(TypedDict):
    schema_version: str
    event_type: str
    severity: str
    status: str
    api_call_performed: bool
    error_category: str
    notification_key_digest: str


def build_admin_alert_operational_event(
    result: AdminAlertRelayResult,
) -> AdminAlertOperationalEvent:
    digest = result.notification_key_digest or ""
    return {
        "schema_version": ADMIN_ALERT_EVENT_SCHEMA_VERSION,
        "event_type": "admin_alert_delivery",
        "severity": "ERROR" if result.status == "failed" else "INFO",
        "status": result.status,
        "api_call_performed": result.api_call_performed,
        "error_category": _safe_error_category(result.error_category),
        "notification_key_digest": (
            digest if _DIGEST_PATTERN.fullmatch(digest) is not None else ""
        ),
    }


def emit_admin_alert_operational_event(
    result: AdminAlertRelayResult,
) -> None:
    event = build_admin_alert_operational_event(result)
    print(json.dumps(event, ensure_ascii=True, separators=(",", ":")))


def _safe_error_category(value: str | None) -> str:
    if value is None:
        return ""
    return value if value in _SAFE_ERROR_CATEGORIES else "relay_error"
