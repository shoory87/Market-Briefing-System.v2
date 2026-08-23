from __future__ import annotations

from datetime import date, datetime, timezone
import hashlib
from typing import Callable, Literal, NamedTuple, Protocol

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .dashboard_publications import (
    DashboardPublicationIdentity,
    DashboardPublicationRepository,
)
from .errors import MarketBriefingError
from .publication_models import PublicationManifest, PublicationPackage, canonical_content_hash
from .subscriber_publication_storage import SubscriberPublicationStorage


_MODEL_CONFIG = ConfigDict(extra="forbid", frozen=True)
_ELIGIBLE_TYPES = {"weekly_strategy_report", "monthly_strategy_report"}
_ASSET_CONTRACT = {
    "html": ("report_html", "html", "text/html; charset=utf-8", "report.html"),
    "pdf": ("report_pdf", "pdf", "application/pdf", "report.pdf"),
}


class SubscriberPublicationError(MarketBriefingError):
    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


class VerifiedPackage(NamedTuple):
    package: PublicationPackage
    manifest: PublicationManifest
    identity: DashboardPublicationIdentity
    manifest_checksum: str
    package_checksum: str


class SubscriberPublicationSource(Protocol):
    def load_verified_package(self, identity: DashboardPublicationIdentity) -> VerifiedPackage: ...

    def read_verified_asset(
        self, identity: DashboardPublicationIdentity, asset_id: Literal["html", "pdf"]
    ) -> bytes: ...


class DashboardSubscriberPublicationSource:
    """Adapter that keeps the Dashboard repository as the immutable verifier."""

    def __init__(self, repository: DashboardPublicationRepository) -> None:
        self._repository = repository

    def load_verified_package(
        self, identity: DashboardPublicationIdentity
    ) -> VerifiedPackage:
        # ``load_detail`` performs the established identity, manifest, package,
        # canonical-hash, prefix, safety, and asset-contract verification.
        self._repository.load_detail(identity)
        try:
            prefix = self._repository._identity_prefix(identity)  # type: ignore[attr-defined]
            store = self._repository._store  # type: ignore[attr-defined]
            manifest_bytes = store.read_bytes(f"{prefix}/publication_manifest.json")
            manifest = PublicationManifest.model_validate_json(manifest_bytes)
            package_bytes = store.read_bytes(f"{prefix}/publication_package.json")
            if hashlib.sha256(package_bytes).hexdigest() != manifest.package_checksum:
                raise ValueError("package_checksum_mismatch")
            package = PublicationPackage.model_validate_json(package_bytes)
        except Exception as exc:
            raise SubscriberPublicationError("verified_package_load_failed") from exc
        return VerifiedPackage(
            package=package,
            manifest=manifest,
            identity=identity,
            manifest_checksum=hashlib.sha256(manifest_bytes).hexdigest(),
            package_checksum=hashlib.sha256(package_bytes).hexdigest(),
        )

    def read_verified_asset(
        self, identity: DashboardPublicationIdentity, asset_id: Literal["html", "pdf"]
    ) -> bytes:
        return self._repository.read_asset(identity, asset_id)


class SubscriberWebApproval(BaseModel):
    model_config = _MODEL_CONFIG

    schema_version: Literal["subscriber_web_approval.v1"] = "subscriber_web_approval.v1"
    approval_id: str = Field(min_length=1, max_length=256)
    identity: DashboardPublicationIdentity
    content_hash: str = Field(pattern=r"[0-9a-f]{64}")
    manifest_checksum: str = Field(pattern=r"[0-9a-f]{64}")
    package_checksum: str = Field(pattern=r"[0-9a-f]{64}")
    html_checksum: str = Field(pattern=r"[0-9a-f]{64}")
    pdf_checksum: str = Field(pattern=r"[0-9a-f]{64}")
    approved_by: str = Field(min_length=1, max_length=256)
    approved_at: datetime

    @field_validator("approved_at")
    @classmethod
    def timezone_aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("timezone_aware_required")
        return value


class SubscriberRelease(BaseModel):
    model_config = _MODEL_CONFIG

    issue_id: str = Field(min_length=1, max_length=256)
    public_version_id: str = Field(min_length=1, max_length=256)
    identity: DashboardPublicationIdentity
    content_hash: str = Field(pattern=r"[0-9a-f]{64}")
    approval_id: str = Field(min_length=1, max_length=256)
    state: Literal["PENDING", "PUBLISHED", "WITHDRAWING", "WITHDRAWN", "SUPERSEDED", "FAILED"]
    published_at: datetime | None = None
    withdrawn_at: datetime | None = None
    withdrawn_by: str | None = None
    withdrawal_reason_code: str | None = None
    replacement_version_id: str | None = None


class SubscriberReleaseCoordinator:
    def __init__(
        self,
        *,
        source: SubscriberPublicationSource,
        storage: SubscriberPublicationStorage,
        now: Callable[[], datetime] | None = None,
    ) -> None:
        self._source = source
        self._storage = storage
        self._now = now or (lambda: datetime.now(timezone.utc))

    def approve(self, *, actor: str, identity: DashboardPublicationIdentity) -> SubscriberWebApproval:
        _require_actor(actor)
        if identity.briefing_type not in _ELIGIBLE_TYPES:
            raise SubscriberPublicationError("unsupported_briefing_type")
        try:
            verified = self._source.load_verified_package(identity)
        except SubscriberPublicationError:
            raise
        except Exception as exc:
            raise SubscriberPublicationError("verified_package_load_failed") from exc
        package, manifest = verified.package, verified.manifest
        if verified.identity != identity or _identity(package) != identity or _identity(manifest) != identity:
            raise SubscriberPublicationError("identity_mismatch")
        if canonical_content_hash(package) != identity.content_hash:
            raise SubscriberPublicationError("content_hash_mismatch")
        if manifest.status != "QA_PASS":
            raise SubscriberPublicationError("manifest_not_qa_pass")
        if verified.package_checksum != manifest.package_checksum:
            raise SubscriberPublicationError("package_checksum_mismatch")
        if package.channel_assets != manifest.assets:
            raise SubscriberPublicationError("package_manifest_mismatch")
        if not package.safety.facts_locked or not package.safety.publish_eligible or package.safety.unresolved_blocks:
            raise SubscriberPublicationError("package_not_safe")
        checksums = _validate_required_assets(manifest, identity)
        for asset_id, expected in checksums.items():
            try:
                body = self._source.read_verified_asset(identity, asset_id)  # type: ignore[arg-type]
            except Exception as exc:
                raise SubscriberPublicationError("asset_read_failed") from exc
            if hashlib.sha256(body).hexdigest() != expected:
                raise SubscriberPublicationError("asset_checksum_mismatch")
        approval = SubscriberWebApproval(
            approval_id=_approval_id(identity, manifest, checksums),
            identity=identity,
            content_hash=identity.content_hash,
            manifest_checksum=verified.manifest_checksum,
            package_checksum=manifest.package_checksum,
            html_checksum=checksums["html"],
            pdf_checksum=checksums["pdf"],
            approved_by=actor,
            approved_at=self._now(),
        )
        try:
            return self._storage.create_approval(approval)
        except ValueError as exc:
            raise SubscriberPublicationError("approval_conflict") from exc

    def publish(self, *, actor: str, approval_id: str, idempotency_key: str) -> SubscriberRelease:
        _require_actor(actor)
        if not idempotency_key:
            raise SubscriberPublicationError("invalid_idempotency_key")
        approval = self._storage.get_approval(approval_id)
        if approval is None:
            raise SubscriberPublicationError("approval_not_found")
        issue_id = _issue_id(approval.identity)
        version_id = _version_id(approval)
        pending = SubscriberRelease(issue_id=issue_id, public_version_id=version_id, identity=approval.identity,
            content_hash=approval.content_hash, approval_id=approval.approval_id, state="PENDING")
        try:
            return self._storage.publish_release(pending, idempotency_key, self._now())
        except ValueError as exc:
            raise SubscriberPublicationError(str(exc)) from exc

    def withdraw(self, *, actor: str, public_version_id: str, reason_code: str) -> SubscriberRelease:
        _require_actor(actor)
        if not reason_code or not reason_code.replace("_", "").isalnum():
            raise SubscriberPublicationError("invalid_reason_code")
        try:
            return self._storage.withdraw_release(
                public_version_id, actor, reason_code, self._now()
            )
        except ValueError as exc:
            raise SubscriberPublicationError(str(exc)) from exc

    def resolve_current(self, issue_id: str, *, now: date) -> SubscriberRelease | None:
        candidates = [item for item in self._storage.list_releases(issue_id) if item.state == "PUBLISHED" and _within_twelve_months(item.identity.date_kst, now)]
        if len(candidates) > 1:
            raise SubscriberPublicationError("current_release_conflict")
        return candidates[0] if candidates else None


def _identity(payload: PublicationPackage | PublicationManifest) -> DashboardPublicationIdentity:
    value = payload.identity
    return DashboardPublicationIdentity(date_kst=value.date_kst, briefing_type=value.briefing_type, namespace=value.namespace, content_hash=value.content_hash)


def _validate_required_assets(manifest: PublicationManifest, identity: DashboardPublicationIdentity) -> dict[str, str]:
    expected_suffix = f"/{identity.date_kst.isoformat()}/{identity.briefing_type}/{identity.namespace}/{identity.content_hash}"
    if not manifest.immutable_prefix.endswith(expected_suffix):
        raise SubscriberPublicationError("immutable_prefix_mismatch")
    result: dict[str, str] = {}
    for source_id, (asset_id, channel, mime_type, filename) in _ASSET_CONTRACT.items():
        found = [item for item in manifest.assets if item.asset_id == asset_id]
        if len(found) != 1:
            raise SubscriberPublicationError("required_asset_missing")
        asset = found[0]
        if asset.generation_status != "GENERATED" or asset.qa_status != "QA_PASS":
            raise SubscriberPublicationError("asset_not_qa_pass")
        if asset.channel != channel or asset.mime_type != mime_type or asset.object_key != f"{manifest.immutable_prefix}/{filename}":
            raise SubscriberPublicationError("invalid_asset_contract")
        result[source_id] = asset.checksum
    return result


def _approval_id(identity: DashboardPublicationIdentity, manifest: PublicationManifest, checksums: dict[str, str]) -> str:
    material = ":".join((identity.content_hash, manifest.package_checksum, checksums["html"], checksums["pdf"]))
    return "approval-" + hashlib.sha256(material.encode("utf-8")).hexdigest()


def _issue_id(identity: DashboardPublicationIdentity) -> str:
    return f"{identity.briefing_type}-{identity.date_kst.isoformat()}"


def _version_id(approval: SubscriberWebApproval) -> str:
    return "release-" + hashlib.sha256(f"{approval.identity.briefing_type}:{approval.identity.date_kst}:{approval.content_hash}".encode("utf-8")).hexdigest()


def _within_twelve_months(issue_date: date, now: date) -> bool:
    # Calendar month subtraction is deliberate: subscriber archive uses KST issue dates.
    cutoff = date(now.year - 1, now.month, min(now.day, _days_in_month(now.year - 1, now.month)))
    return cutoff <= issue_date <= now


def _days_in_month(year: int, month: int) -> int:
    if month == 12:
        return (date(year + 1, 1, 1) - date(year, month, 1)).days
    return (date(year, month + 1, 1) - date(year, month, 1)).days


def _require_actor(actor: str) -> None:
    if not actor or len(actor) > 256:
        raise SubscriberPublicationError("invalid_actor")
