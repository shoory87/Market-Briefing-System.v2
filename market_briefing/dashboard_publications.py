from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
import hashlib
import re
from typing import TYPE_CHECKING, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from .errors import MarketBriefingError
from .dashboard_instagram import (
    DashboardInstagramBundle,
    DashboardInstagramError,
    DashboardInstagramRepository,
)
from .dashboard_youtube import (
    DashboardYouTubeBundle,
    DashboardYouTubeError,
    DashboardYouTubeRepository,
)
from .publication_models import (
    PublicationAsset,
    PublicationEditorial,
    PublicationManifest,
    PublicationPackage,
    PublicationSafety,
    canonical_content_hash,
)

if TYPE_CHECKING:
    from .dashboard_channel_releases import ChannelReleaseSnapshot


_MODEL_CONFIG = ConfigDict(extra="forbid", frozen=True)
_HASH_PATTERN = re.compile(r"[0-9a-f]{64}")
_SEGMENT_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,255}")
_BRIEFING_TYPES = {
    "morning_briefing",
    "morning_intraday_briefing",
    "afternoon_briefing",
    "afternoon_intraday_briefing",
    "closing_briefing",
    "weekend_news_briefing",
    "weekly_strategy_report",
    "monthly_strategy_report",
    "after_hours_briefing",
}
_VISIBLE_STATUSES = {"QA_PASS", "APPROVED", "NEEDS_REVIEW"}
_DOWNLOADABLE_STATUSES = {"QA_PASS", "APPROVED"}
_ASSET_IDS = {"html": "report_html", "pdf": "report_pdf"}
_EXPECTED_ASSET_CONTRACT = {
    "html": ("report.html", "text/html; charset=utf-8"),
    "pdf": ("report.pdf", "application/pdf"),
}


class DashboardPublicationError(MarketBriefingError):
    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


class DashboardPublicationIdentity(BaseModel):
    model_config = _MODEL_CONFIG

    date_kst: date
    briefing_type: str
    namespace: str
    content_hash: str

    @field_validator("briefing_type")
    @classmethod
    def validate_briefing_type(cls, value: str) -> str:
        if value not in _BRIEFING_TYPES:
            raise ValueError("invalid_briefing_type")
        return value

    @field_validator("namespace")
    @classmethod
    def validate_namespace(cls, value: str) -> str:
        if _SEGMENT_PATTERN.fullmatch(value) is None:
            raise ValueError("invalid_namespace")
        return value

    @field_validator("content_hash")
    @classmethod
    def validate_content_hash(cls, value: str) -> str:
        if _HASH_PATTERN.fullmatch(value) is None:
            raise ValueError("invalid_content_hash")
        return value


class DashboardPublicationAsset(BaseModel):
    model_config = _MODEL_CONFIG

    asset_id: str
    channel: str
    format: str
    mime_type: str
    checksum: str
    qa_status: str


class DashboardPublication(BaseModel):
    model_config = _MODEL_CONFIG

    identity: DashboardPublicationIdentity
    status: Literal["QA_PASS", "APPROVED", "NEEDS_REVIEW"]
    title: str
    summary: str
    created_at: datetime
    editorial: PublicationEditorial
    safety: PublicationSafety
    assets: tuple[DashboardPublicationAsset, ...]
    download_enabled: bool
    package_checksum: str | None = Field(
        default=None,
        pattern=r"^[0-9a-f]{64}$",
    )
    available_release_channels: tuple[
        Literal["html_pdf", "instagram", "youtube"],
        ...,
    ] = ()
    is_latest_verified: bool = False
    release_snapshot: ChannelReleaseSnapshot | None = None


@dataclass(frozen=True, slots=True)
class DashboardPublicationLoadIssue:
    code: str


@dataclass(frozen=True, slots=True)
class DashboardPublicationSnapshot:
    date_kst: date
    publications: tuple[DashboardPublication, ...]
    issues: tuple[DashboardPublicationLoadIssue, ...]


class DashboardPublicationStore(Protocol):
    def list_keys(self, prefix: str) -> tuple[str, ...]: ...

    def read_text(self, key: str) -> str: ...

    def read_bytes(self, key: str) -> bytes: ...


class DashboardPublicationRepository:
    def __init__(
        self,
        store: DashboardPublicationStore,
        root_prefix: str,
    ) -> None:
        normalized = root_prefix.rstrip("/")
        if not _safe_root_prefix(normalized):
            raise ValueError("invalid publication root prefix")
        self._store = store
        self._root_prefix = normalized
        self._instagram_repository = DashboardInstagramRepository(
            store,
            normalized,
        )
        self._youtube_repository = DashboardYouTubeRepository(
            store,
            normalized,
        )

    def load_instagram(
        self,
        identity: DashboardPublicationIdentity,
    ) -> DashboardInstagramBundle:
        return self._instagram_repository.load(identity)

    def read_instagram_asset(
        self,
        identity: DashboardPublicationIdentity,
        asset_id: str,
    ) -> bytes:
        return self._instagram_repository.read_asset(identity, asset_id)

    def load_youtube(
        self,
        identity: DashboardPublicationIdentity,
    ) -> DashboardYouTubeBundle:
        return self._youtube_repository.load(identity)

    def read_youtube_asset(
        self,
        identity: DashboardPublicationIdentity,
        asset_id: str,
    ) -> bytes:
        return self._youtube_repository.read_asset(identity, asset_id)

    def read_youtube_asset_from_bundle(
        self,
        bundle: DashboardYouTubeBundle,
        asset_id: str,
    ) -> bytes:
        return self._youtube_repository.read_asset_from_bundle(bundle, asset_id)

    def load_date(self, date_kst: date) -> DashboardPublicationSnapshot:
        date_prefix = f"{self._root_prefix}/{date_kst.isoformat()}/"
        grouped: dict[
            DashboardPublicationIdentity,
            dict[str, str],
        ] = {}
        issues: list[DashboardPublicationLoadIssue] = []
        try:
            keys = self._store.list_keys(date_prefix)
        except OSError:
            return DashboardPublicationSnapshot(
                date_kst=date_kst,
                publications=(),
                issues=(DashboardPublicationLoadIssue("publication_list_failed"),),
            )
        for key in keys:
            parsed = self._parse_key(key, date_prefix, date_kst)
            if parsed is None:
                if key.endswith("publication_manifest.json"):
                    issues.append(
                        DashboardPublicationLoadIssue("invalid_publication_key")
                    )
                continue
            identity, filename = parsed
            grouped.setdefault(identity, {})[filename] = key

        publications: list[DashboardPublication] = []
        for identity, group in grouped.items():
            if "publication_manifest.json" not in group:
                continue
            publication, issue = self._load_group(identity, group)
            if issue is not None:
                issues.append(issue)
            elif publication is not None:
                publications.append(publication)
        publications.sort(key=lambda item: item.created_at, reverse=True)
        publications = _mark_latest_verified(publications)
        return DashboardPublicationSnapshot(
            date_kst=date_kst,
            publications=tuple(publications),
            issues=tuple(issues),
        )

    def load_detail(
        self,
        identity: DashboardPublicationIdentity,
    ) -> DashboardPublication:
        prefix = self._identity_prefix(identity)
        group = {
            "publication_manifest.json": f"{prefix}/publication_manifest.json",
            "publication_package.json": f"{prefix}/publication_package.json",
        }
        publication, issue = self._load_group(identity, group)
        if issue is not None:
            raise DashboardPublicationError(issue.code)
        if publication is None:
            raise DashboardPublicationError("publication_not_found")
        return publication

    def read_asset(
        self,
        identity: DashboardPublicationIdentity,
        asset_id: Literal["html", "pdf"],
    ) -> bytes:
        if asset_id not in _ASSET_IDS:
            raise DashboardPublicationError("invalid_asset_id")
        publication = self.load_detail(identity)
        if not publication.download_enabled:
            raise DashboardPublicationError("asset_not_downloadable")
        return self._read_validated_asset(
            identity,
            publication.assets,
            asset_id,
        )

    def _read_validated_asset(
        self,
        identity: DashboardPublicationIdentity,
        assets: (
            tuple[DashboardPublicationAsset, ...]
            | tuple[PublicationAsset, ...]
        ),
        asset_id: Literal["html", "pdf"],
    ) -> bytes:
        manifest_asset_id = _ASSET_IDS[asset_id]
        try:
            manifest_asset = next(
                asset
                for asset in assets
                if asset.asset_id == manifest_asset_id
            )
        except StopIteration as exc:
            raise DashboardPublicationError("asset_not_available") from exc
        filename, mime_type = _EXPECTED_ASSET_CONTRACT[asset_id]
        object_key = f"{self._identity_prefix(identity)}/{filename}"
        if manifest_asset.mime_type != mime_type:
            raise DashboardPublicationError("invalid_asset_contract")
        try:
            payload = self._store.read_bytes(object_key)
        except (KeyError, OSError, MarketBriefingError) as exc:
            raise DashboardPublicationError("asset_read_failed") from exc
        if hashlib.sha256(payload).hexdigest() != manifest_asset.checksum:
            raise DashboardPublicationError("asset_checksum_mismatch")
        return payload

    def _load_group(
        self,
        identity: DashboardPublicationIdentity,
        group: dict[str, str],
    ) -> tuple[DashboardPublication | None, DashboardPublicationLoadIssue | None]:
        try:
            manifest = PublicationManifest.model_validate_json(
                self._store.read_text(group["publication_manifest.json"])
            )
            if manifest.status not in _VISIBLE_STATUSES:
                return None, None
            expected_prefix = self._identity_prefix(identity)
            if (
                manifest.immutable_prefix != expected_prefix
                or _dashboard_identity(manifest) != identity
            ):
                raise ValueError("identity_mismatch")
            package_key = f"{expected_prefix}/publication_package.json"
            package_bytes = self._store.read_bytes(package_key)
            if hashlib.sha256(package_bytes).hexdigest() != manifest.package_checksum:
                raise ValueError("package_checksum_mismatch")
            package = PublicationPackage.model_validate_json(package_bytes)
            if (
                _dashboard_identity(package) != identity
                or canonical_content_hash(package) != identity.content_hash
                or package.channel_assets != manifest.assets
            ):
                raise ValueError("package_contract_mismatch")
            _validate_assets(manifest.assets, expected_prefix)
            _validate_publication_eligibility(package, manifest)
        except (
            KeyError,
            OSError,
            UnicodeDecodeError,
            ValidationError,
            ValueError,
        ):
            return None, DashboardPublicationLoadIssue(
                "invalid_publication_contract"
            )
        return (
            DashboardPublication(
                identity=identity,
                status=manifest.status,
                title=package.editorial.title,
                summary=package.editorial.summary,
                created_at=package.identity.created_at,
                editorial=package.editorial,
                safety=package.safety,
                assets=tuple(_dashboard_asset(asset) for asset in manifest.assets),
                download_enabled=manifest.status in _DOWNLOADABLE_STATUSES,
                package_checksum=manifest.package_checksum,
                available_release_channels=self._available_release_channels(
                    identity,
                    manifest.assets,
                ),
            ),
            None,
        )

    def _available_release_channels(
        self,
        identity: DashboardPublicationIdentity,
        assets: tuple[PublicationAsset, ...],
    ) -> tuple[Literal["html_pdf", "instagram", "youtube"], ...]:
        available: list[Literal["html_pdf", "instagram", "youtube"]] = []
        asset_ids = {asset.asset_id for asset in assets}
        if {"report_html", "report_pdf"}.issubset(asset_ids):
            try:
                self._read_validated_asset(identity, assets, "html")
                self._read_validated_asset(identity, assets, "pdf")
            except DashboardPublicationError:
                html_pdf_available = False
            else:
                html_pdf_available = True
            if html_pdf_available:
                available.append("html_pdf")
        prefix = self._identity_prefix(identity)
        try:
            instagram_keys = self._store.list_keys(prefix + "/instagram/")
        except OSError:
            instagram_keys = ()
        if instagram_keys:
            try:
                self._instagram_repository.validate_bundle(identity)
            except DashboardInstagramError:
                instagram_available = False
            else:
                instagram_available = True
            if instagram_available:
                available.append("instagram")
        try:
            youtube_keys = self._store.list_keys(prefix + "/youtube/")
        except OSError:
            youtube_keys = ()
        if youtube_keys:
            try:
                self._youtube_repository.validate_bundle(identity)
            except DashboardYouTubeError:
                youtube_available = False
            else:
                youtube_available = True
            if youtube_available:
                available.append("youtube")
        return tuple(available)

    def _parse_key(
        self,
        key: str,
        date_prefix: str,
        date_kst: date,
    ) -> tuple[DashboardPublicationIdentity, str] | None:
        if not key.startswith(date_prefix):
            return None
        parts = key.removeprefix(date_prefix).split("/")
        if len(parts) != 4 or any(not part for part in parts):
            return None
        briefing_type, namespace, content_hash, filename = parts
        try:
            identity = DashboardPublicationIdentity(
                date_kst=date_kst,
                briefing_type=briefing_type,
                namespace=namespace,
                content_hash=content_hash,
            )
        except ValidationError:
            return None
        return identity, filename

    def _identity_prefix(
        self,
        identity: DashboardPublicationIdentity,
    ) -> str:
        return "/".join(
            (
                self._root_prefix,
                identity.date_kst.isoformat(),
                identity.briefing_type,
                identity.namespace,
                identity.content_hash,
            )
        )


def _dashboard_identity(
    payload: PublicationManifest | PublicationPackage,
) -> DashboardPublicationIdentity:
    identity = payload.identity
    return DashboardPublicationIdentity(
        date_kst=identity.date_kst,
        briefing_type=identity.briefing_type,
        namespace=identity.namespace,
        content_hash=identity.content_hash,
    )


def _dashboard_asset(asset: PublicationAsset) -> DashboardPublicationAsset:
    return DashboardPublicationAsset(
        asset_id=asset.asset_id,
        channel=asset.channel,
        format=asset.format,
        mime_type=asset.mime_type,
        checksum=asset.checksum,
        qa_status=asset.qa_status,
    )


def _validate_assets(
    assets: tuple[PublicationAsset, ...],
    immutable_prefix: str,
) -> None:
    for asset in assets:
        if not asset.object_key.startswith(immutable_prefix + "/"):
            raise ValueError("asset_outside_prefix")
        if asset.generation_status != "GENERATED":
            raise ValueError("asset_not_generated")
        if asset.asset_id == "report_html":
            expected = ("html", "text/html; charset=utf-8", "report.html")
        elif asset.asset_id == "report_pdf":
            expected = ("pdf", "application/pdf", "report.pdf")
        else:
            continue
        channel, mime_type, filename = expected
        if (
            asset.channel != channel
            or asset.mime_type != mime_type
            or asset.object_key != f"{immutable_prefix}/{filename}"
        ):
            raise ValueError("invalid_asset_contract")


def _validate_publication_eligibility(
    package: PublicationPackage,
    manifest: PublicationManifest,
) -> None:
    if manifest.status not in _DOWNLOADABLE_STATUSES:
        return
    safety = package.safety
    if (
        not safety.facts_locked
        or not safety.publish_eligible
        or safety.unresolved_blocks
        or any(asset.qa_status != "QA_PASS" for asset in manifest.assets)
    ):
        raise ValueError("publication_not_download_eligible")


def _mark_latest_verified(
    publications: list[DashboardPublication],
) -> list[DashboardPublication]:
    seen: set[str] = set()
    marked: list[DashboardPublication] = []
    for publication in publications:
        latest = (
            publication.status in _DOWNLOADABLE_STATUSES
            and publication.identity.briefing_type not in seen
        )
        if latest:
            seen.add(publication.identity.briefing_type)
        marked.append(publication.model_copy(update={"is_latest_verified": latest}))
    return marked


def _safe_root_prefix(value: str) -> bool:
    segments = value.split("/")
    return bool(
        value
        and not value.startswith("/")
        and "\\" not in value
        and ".." not in segments
        and all(segment for segment in segments)
    )


from .dashboard_channel_releases import ChannelRelease, ChannelReleaseSnapshot

ChannelRelease.model_rebuild(
    _types_namespace={"DashboardPublicationIdentity": DashboardPublicationIdentity}
)
DashboardPublication.model_rebuild(
    _types_namespace={"ChannelReleaseSnapshot": ChannelReleaseSnapshot}
)
