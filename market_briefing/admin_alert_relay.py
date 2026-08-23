from __future__ import annotations

from dataclasses import dataclass
import hashlib
from typing import Literal

from .admin_alert_contract import (
    AdminAlertPayloadError,
    parse_pubsub_monitoring_alert,
    render_admin_alert_message,
)
from .durable_idempotency import (
    DurableIdempotencyError,
    DurableIdempotencyStore,
)
from .telegram_sender import TelegramSendMessage, telegram_send_message


@dataclass(frozen=True, slots=True)
class AdminAlertSettings:
    bot_token: str
    admin_chat_id: str
    timeout_seconds: int


@dataclass(frozen=True, slots=True)
class AdminAlertRelayResult:
    status: Literal["sent", "duplicate", "ignored", "failed"]
    api_call_performed: bool
    error_category: str | None = None
    notification_key_digest: str | None = None


class AdminAlertRelay:
    def __init__(
        self,
        *,
        settings: AdminAlertSettings,
        idempotency_store: DurableIdempotencyStore,
        send_message: TelegramSendMessage = telegram_send_message,
    ) -> None:
        self._settings = settings
        self._idempotency_store = idempotency_store
        self._send_message = send_message

    def handle(self, body: bytes) -> AdminAlertRelayResult:
        try:
            incident = parse_pubsub_monitoring_alert(body)
        except AdminAlertPayloadError:
            return AdminAlertRelayResult(
                status="ignored",
                api_call_performed=False,
                error_category="invalid_pubsub_payload",
            )

        key = _idempotency_key(incident.incident_id, incident.state.value)
        pending_record = _delivery_record(
            key=key,
            state=incident.state.value,
            status="pending",
        )
        claim = self._idempotency_store.claim(key, pending_record)
        if not claim.claimed:
            if claim.error_category == "duplicate_send":
                return AdminAlertRelayResult(
                    status="duplicate",
                    api_call_performed=False,
                    notification_key_digest=key,
                )
            return AdminAlertRelayResult(
                status="failed",
                api_call_performed=False,
                error_category=(
                    claim.error_category or "idempotency_store_error"
                ),
                notification_key_digest=key,
            )

        payload = {
            "chat_id": self._settings.admin_chat_id,
            "text": render_admin_alert_message(incident),
            "disable_web_page_preview": True,
        }
        api_result = self._send_message(
            self._settings.bot_token,
            self._settings.admin_chat_id,
            payload,
            self._settings.timeout_seconds,
        )
        status = "sent" if api_result.status == "sent" else "failed"
        try:
            self._idempotency_store.update(
                key,
                _delivery_record(
                    key=key,
                    state=incident.state.value,
                    status=status,
                ),
            )
        except (DurableIdempotencyError, OSError):
            return AdminAlertRelayResult(
                status="failed",
                api_call_performed=True,
                error_category="idempotency_store_error",
                notification_key_digest=key,
            )
        return AdminAlertRelayResult(
            status=status,
            api_call_performed=True,
            error_category=(
                None
                if status == "sent"
                else api_result.error_category or "telegram_api_error"
            ),
            notification_key_digest=key,
        )


def _idempotency_key(incident_id: str, state: str) -> str:
    value = f"admin-alert:{incident_id}:{state}".encode("utf-8")
    return hashlib.sha256(value).hexdigest()


def _delivery_record(
    *,
    key: str,
    state: str,
    status: str,
) -> dict[str, str | bool]:
    return {
        "schema_version": "admin_alert_idempotency.v1",
        "notification_key_digest": key,
        "incident_state": state,
        "dispatch_status": status,
        "api_call_performed": status in {"sent", "failed"},
    }
