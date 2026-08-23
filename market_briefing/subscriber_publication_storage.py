from __future__ import annotations

from threading import Lock
from typing import Any, Protocol


class SubscriberPublicationStorage(Protocol):
    """Metadata-only persistence boundary with atomic release transitions."""

    def create_approval(self, approval: Any) -> Any: ...

    def get_approval(self, approval_id: str) -> Any | None: ...

    def publish_release(self, release: Any, idempotency_key: str, published_at: Any) -> Any: ...

    def withdraw_release(self, public_version_id: str, actor: str, reason_code: str, withdrawn_at: Any) -> Any: ...

    def get_release(self, public_version_id: str) -> Any | None: ...

    def list_releases(self, issue_id: str) -> tuple[Any, ...]: ...


class InMemorySubscriberPublicationStorage:
    """Deterministic, lock-protected metadata store for tests and local wiring."""

    def __init__(self) -> None:
        self.approvals: dict[str, Any] = {}
        self.releases: dict[str, Any] = {}
        self.idempotency: dict[str, tuple[str, str]] = {}
        self.fail_next_publish = False
        self._lock = Lock()

    def create_approval(self, approval: Any) -> Any:
        with self._lock:
            existing = self.approvals.get(approval.approval_id)
            if existing is None:
                self.approvals[approval.approval_id] = approval
                return approval
            immutable_fields = (
                "schema_version", "approval_id", "identity", "content_hash",
                "manifest_checksum", "package_checksum", "html_checksum",
                "pdf_checksum", "approved_by",
            )
            if any(getattr(existing, field) != getattr(approval, field) for field in immutable_fields):
                raise ValueError("approval_conflict")
            return existing

    def get_approval(self, approval_id: str) -> Any | None:
        with self._lock:
            return self.approvals.get(approval_id)

    def publish_release(self, release: Any, idempotency_key: str, published_at: Any) -> Any:
        """Atomically reserve idempotency, supersede the current version, and publish."""
        with self._lock:
            request = (release.approval_id, release.public_version_id)
            prior_request = self.idempotency.get(idempotency_key)
            if prior_request is not None:
                if prior_request != request:
                    raise ValueError("idempotency_conflict")
                return self.releases[prior_request[1]]
            if self.fail_next_publish:
                self.fail_next_publish = False
                raise ValueError("publish_failed")
            existing = self.releases.get(release.public_version_id)
            if existing is not None:
                self.idempotency[idempotency_key] = request
                return existing
            current = [item for item in self.releases.values() if item.issue_id == release.issue_id and item.state == "PUBLISHED"]
            if len(current) > 1:
                raise ValueError("current_release_conflict")
            published = release.model_copy(update={"state": "PUBLISHED", "published_at": published_at})
            # Validate all preconditions before any state change.
            predecessor = current[0] if current else None
            if predecessor is not None and predecessor.content_hash == published.content_hash:
                raise ValueError("current_release_conflict")
            if predecessor is not None:
                self.releases[predecessor.public_version_id] = predecessor.model_copy(
                    update={"state": "SUPERSEDED", "replacement_version_id": published.public_version_id}
                )
            self.releases[published.public_version_id] = published
            self.idempotency[idempotency_key] = request
            return published

    def withdraw_release(self, public_version_id: str, actor: str, reason_code: str, withdrawn_at: Any) -> Any:
        with self._lock:
            release = self.releases.get(public_version_id)
            if release is None:
                raise ValueError("release_not_found")
            if release.state != "PUBLISHED":
                raise ValueError("invalid_release_transition")
            withdrawn = release.model_copy(update={
                "state": "WITHDRAWN", "withdrawn_by": actor,
                "withdrawal_reason_code": reason_code, "withdrawn_at": withdrawn_at,
            })
            self.releases[public_version_id] = withdrawn
            return withdrawn

    def get_release(self, public_version_id: str) -> Any | None:
        with self._lock:
            return self.releases.get(public_version_id)

    def list_releases(self, issue_id: str) -> tuple[Any, ...]:
        with self._lock:
            return tuple(item for item in self.releases.values() if item.issue_id == issue_id)
