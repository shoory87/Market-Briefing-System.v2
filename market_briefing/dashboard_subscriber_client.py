"""Typed Dashboard-to-Core boundary for subscriber-control mutations.

Production transport wiring intentionally belongs to a later deployment task.  This
module keeps Dashboard routes independent of transport and makes local tests use a
deterministic fake Core client.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from .dashboard_iap import IapIdentity


@dataclass(frozen=True, slots=True)
class OneTimeInvite:
    """The raw link is an immediate-response value and must not be retained."""

    invite_id: str
    label: str
    expires_at: datetime
    invite_link: str


@dataclass(frozen=True, slots=True)
class PublishPreview:
    """Safe, Core-verified approval metadata displayed before publishing."""

    approval_id: str
    issue_id: str
    briefing_type: str
    issue_date: str
    content_hash: str
    manifest_checksum: str
    package_checksum: str


class DashboardSubscriberClient(Protocol):
    def get_publish_preview(
        self, *, approval_id: str, actor: IapIdentity
    ) -> PublishPreview: ...

    def create_subscriber_invite(
        self, *, label: str, expires_at: datetime, actor: IapIdentity
    ) -> OneTimeInvite: ...

    def publish_release(
        self, *, approval_id: str, idempotency_key: str, actor: IapIdentity
    ) -> object: ...

    def withdraw_release(
        self, *, public_version_id: str, reason_code: str, actor: IapIdentity
    ) -> object: ...
