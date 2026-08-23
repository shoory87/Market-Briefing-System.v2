from __future__ import annotations

import base64
import binascii
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
import json
import re
from typing import Final
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from .errors import MarketBriefingError


_MAX_SUMMARY_CHARS: Final = 700
_MAX_LABEL_CHARS: Final = 160
_MAX_MESSAGE_CHARS: Final = 3500
_SECRET_ASSIGNMENT: Final = re.compile(
    r"(?i)\b(?:authorization|api[_ -]?key|access[_ -]?token|"
    r"refresh[_ -]?token|client[_ -]?secret|password|"
    r"telegram[_ -]?admin[_ -]?chat[_ -]?id|bot[_ -]?token|"
    r"private[_ -]?key|token|secret)\b"
    r"\s*[:=]\s*(?:bearer\s+)?[^\s,;]+"
)
_TELEGRAM_TOKEN: Final = re.compile(r"\b\d{6,12}:[A-Za-z0-9_-]{20,}\b")


class AdminAlertPayloadError(MarketBriefingError):
    """Raised when a Pub/Sub monitoring notification is not safe to process."""


class AlertState(StrEnum):
    OPEN = "open"
    CLOSED = "closed"


class _PubSubMessage(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    data: str
    message_id: str = Field(default="", alias="messageId")


class _PubSubEnvelope(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    message: _PubSubMessage


class _MonitoringResource(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    type: str = ""
    labels: dict[str, str] = Field(default_factory=dict)


class _MonitoringIncident(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    incident_id: str = Field(min_length=1, max_length=512)
    state: AlertState
    summary: str
    policy_name: str = Field(min_length=1, max_length=512)
    started_at: int | None = None
    ended_at: int | None = None
    url: str | None = None
    resource: _MonitoringResource = Field(default_factory=_MonitoringResource)

    @field_validator("state", mode="before")
    @classmethod
    def normalize_state(cls, value: str) -> str:
        return value.strip().lower() if isinstance(value, str) else value

    @field_validator("incident_id", "policy_name", mode="before")
    @classmethod
    def normalize_required_text(cls, value: str) -> str:
        return value.strip() if isinstance(value, str) else value


class _MonitoringNotification(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    incident: _MonitoringIncident


@dataclass(frozen=True, slots=True)
class AdminAlertIncident:
    incident_id: str
    state: AlertState
    summary: str
    policy_name: str
    started_at: int | None
    ended_at: int | None
    url: str | None
    resource_type: str
    job_name: str
    location: str
    project_id: str


def parse_pubsub_monitoring_alert(body: bytes) -> AdminAlertIncident:
    try:
        envelope_value = json.loads(body)
        envelope = _PubSubEnvelope.model_validate(envelope_value)
        decoded = base64.b64decode(envelope.message.data, validate=True)
        notification_value = json.loads(decoded)
        notification = _MonitoringNotification.model_validate(
            notification_value
        )
    except (
        UnicodeDecodeError,
        json.JSONDecodeError,
        binascii.Error,
        ValidationError,
    ) as exc:
        raise AdminAlertPayloadError("invalid_pubsub_payload") from exc

    incident = notification.incident
    labels = incident.resource.labels
    return AdminAlertIncident(
        incident_id=_safe_text(incident.incident_id, _MAX_LABEL_CHARS),
        state=incident.state,
        summary=_safe_text(incident.summary, _MAX_SUMMARY_CHARS),
        policy_name=_safe_text(incident.policy_name, _MAX_LABEL_CHARS),
        started_at=_safe_epoch(incident.started_at),
        ended_at=_safe_epoch(incident.ended_at),
        url=_safe_https_url(incident.url),
        resource_type=_safe_text(incident.resource.type, _MAX_LABEL_CHARS),
        job_name=_safe_text(labels.get("job_name", ""), _MAX_LABEL_CHARS),
        location=_safe_text(labels.get("location", ""), _MAX_LABEL_CHARS),
        project_id=_safe_text(labels.get("project_id", ""), _MAX_LABEL_CHARS),
    )


def render_admin_alert_message(incident: AdminAlertIncident) -> str:
    if incident.state is AlertState.OPEN:
        title = "[MarketSignalNote] 운영 경보 발생"
        state_label = "발생"
        timestamp = _format_epoch(incident.started_at)
    else:
        title = "[MarketSignalNote] 운영 경보 해제"
        state_label = "복구"
        timestamp = _format_epoch(incident.ended_at or incident.started_at)
    target = incident.job_name or incident.resource_type or "운영 파이프라인"
    lines = [
        title,
        f"상태: {state_label}",
        f"정책: {incident.policy_name}",
        f"대상: {target}",
        f"요약: {incident.summary}",
    ]
    if timestamp:
        lines.append(f"시각: {timestamp}")
    if incident.url:
        lines.append(f"상세: {incident.url}")
    return "\n".join(lines)[:_MAX_MESSAGE_CHARS]


def _safe_text(value: str, max_chars: int) -> str:
    printable = "".join(" " if ord(char) < 32 else char for char in value)
    collapsed = " ".join(printable.split())
    redacted = _SECRET_ASSIGNMENT.sub("[redacted]", collapsed)
    redacted = _TELEGRAM_TOKEN.sub("[redacted]", redacted)
    return redacted[:max_chars].strip()


def _safe_https_url(value: str | None) -> str | None:
    if not value:
        return None
    parsed = urlparse(value)
    if (
        parsed.scheme != "https"
        or not parsed.netloc
        or parsed.username is not None
        or parsed.password is not None
    ):
        return None
    return parsed._replace(query="", fragment="").geturl()[:1000]


def _safe_epoch(value: int | None) -> int | None:
    if value is None or isinstance(value, bool) or value <= 0:
        return None
    return value


def _format_epoch(value: int | None) -> str:
    if value is None:
        return ""
    try:
        observed = datetime.fromtimestamp(
            value,
            tz=ZoneInfo("Asia/Seoul"),
        )
    except (OverflowError, OSError, ValueError):
        return ""
    return observed.strftime("%Y-%m-%d %H:%M KST")
