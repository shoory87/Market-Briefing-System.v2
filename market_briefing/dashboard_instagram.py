from __future__ import annotations

from dataclasses import dataclass
from datetime import date
import hashlib
import re
from typing import Protocol

from pydantic import ValidationError

from .errors import MarketBriefingError
from .instagram_builder import build_instagram_package
from .instagram_models import (
    InstagramAsset,
    InstagramManifest,
    InstagramPackage,
    canonical_instagram_hash,
    layout_dimensions,
)
from .renderer.instagram import InstagramImageError, validate_instagram_png
from .renderer.instagram import instagram_renderer_version
from .publication_models import PublicationPackage, canonical_content_hash


_CARD_ASSET_ID = re.compile(r"(?:4x5|1x1|9x16)-card-0[1-5]")
_DOWNLOAD_ASSET_IDS = {
    "caption",
    "hashtags",
    "alt-text",
    "instagram-package-zip",
}
_TEXT_CONTRACT = {
    "caption": ("caption", "caption.txt", "text/plain; charset=utf-8"),
    "hashtags": ("hashtags", "hashtags.txt", "text/plain; charset=utf-8"),
    "alt-text": ("alt_text", "alt-text.json", "application/json"),
    "instagram-package-zip": (
        "package_zip",
        "instagram-package.zip",
        "application/zip",
    ),
    "instagram-package-json": (
        "package_json",
        "instagram_package.json",
        "application/json",
    ),
}


class DashboardInstagramError(MarketBriefingError):
    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


class DashboardInstagramStore(Protocol):
    def list_keys(self, prefix: str) -> tuple[str, ...]: ...

    def read_bytes(self, key: str) -> bytes: ...


class DashboardInstagramIdentity(Protocol):
    date_kst: date
    briefing_type: str
    namespace: str
    content_hash: str


@dataclass(frozen=True, slots=True)
class DashboardInstagramBundle:
    package: InstagramPackage
    manifest: InstagramManifest
    prefix: str

    @property
    def cards(self) -> tuple[InstagramAsset, ...]:
        return tuple(
            asset for asset in self.manifest.assets if asset.kind == "card_png"
        )


class DashboardInstagramRepository:
    def __init__(self, store: DashboardInstagramStore, root_prefix: str) -> None:
        normalized = root_prefix.rstrip("/")
        if not _safe_prefix(normalized):
            raise ValueError("invalid publication root prefix")
        self._store = store
        self._root_prefix = normalized

    def load(
        self,
        identity: DashboardInstagramIdentity,
    ) -> DashboardInstagramBundle:
        base_prefix = self._base_prefix(identity)
        try:
            base_package = PublicationPackage.model_validate_json(
                self._store.read_bytes(
                    base_prefix + "/publication_package.json"
                )
            )
            if (
                not _identity_matches(base_package.identity, identity)
                or canonical_content_hash(base_package) != identity.content_hash
            ):
                raise ValueError("base_identity_mismatch")
            current_package = build_instagram_package(
                base_package,
                renderer_version=instagram_renderer_version(),
            )
        except (
            KeyError,
            OSError,
            MarketBriefingError,
            ValidationError,
            ValueError,
        ) as exc:
            raise DashboardInstagramError(
                "invalid_instagram_contract"
            ) from exc
        current_prefix = "/".join(
            (
                base_prefix,
                "instagram",
                current_package.renderer_version,
                current_package.package_hash,
            )
        )
        current_manifest_key = current_prefix + "/instagram_manifest.json"
        try:
            manifest_keys = self._manifest_candidates(
                base_prefix,
                current_manifest_key,
            )
        except (KeyError, OSError, MarketBriefingError, ValueError) as exc:
            raise DashboardInstagramError("instagram_not_available") from exc
        if not manifest_keys:
            raise DashboardInstagramError("instagram_not_available")
        last_error: Exception | None = None
        for manifest_key in manifest_keys:
            try:
                return self._load_candidate(
                    identity,
                    base_package,
                    manifest_key,
                )
            except (
                KeyError,
                OSError,
                MarketBriefingError,
                ValidationError,
                ValueError,
            ) as exc:
                if manifest_key == current_manifest_key:
                    raise DashboardInstagramError(
                        "invalid_instagram_contract"
                    ) from exc
                last_error = exc
        raise DashboardInstagramError("invalid_instagram_contract") from last_error

    def read_asset(
        self,
        identity: DashboardInstagramIdentity,
        asset_id: str,
    ) -> bytes:
        if (
            asset_id not in _DOWNLOAD_ASSET_IDS
            and _CARD_ASSET_ID.fullmatch(asset_id) is None
        ):
            raise DashboardInstagramError("invalid_asset_id")
        bundle = self.load(identity)
        return self.read_asset_from_bundle(bundle, asset_id)

    def validate_bundle(
        self,
        identity: DashboardInstagramIdentity,
    ) -> DashboardInstagramBundle:
        bundle = self.load(identity)
        for asset in bundle.manifest.assets:
            self.read_asset_from_bundle(bundle, asset.asset_id)
        return bundle

    def read_asset_from_bundle(
        self,
        bundle: DashboardInstagramBundle,
        asset_id: str,
    ) -> bytes:
        if (
            asset_id not in _DOWNLOAD_ASSET_IDS
            and asset_id != "instagram-package-json"
            and _CARD_ASSET_ID.fullmatch(asset_id) is None
        ):
            raise DashboardInstagramError("invalid_asset_id")
        try:
            asset = next(
                item for item in bundle.manifest.assets if item.asset_id == asset_id
            )
        except StopIteration as exc:
            raise DashboardInstagramError("asset_not_available") from exc
        try:
            payload = self._store.read_bytes(asset.object_key)
        except (KeyError, OSError, MarketBriefingError) as exc:
            raise DashboardInstagramError("asset_read_failed") from exc
        if _checksum(payload) != asset.checksum:
            raise DashboardInstagramError("asset_checksum_mismatch")
        if asset.kind == "card_png":
            try:
                validate_instagram_png(
                    payload,
                    (asset.width, asset.height),
                )
            except InstagramImageError as exc:
                raise DashboardInstagramError("invalid_instagram_png") from exc
        return payload

    def _base_prefix(self, identity: DashboardInstagramIdentity) -> str:
        return "/".join(
            (
                self._root_prefix,
                identity.date_kst.isoformat(),
                identity.briefing_type,
                identity.namespace,
                identity.content_hash,
            )
        )

    def _manifest_candidates(
        self,
        base_prefix: str,
        current_manifest_key: str,
    ) -> tuple[str, ...]:
        instagram_prefix = base_prefix + "/instagram/"
        list_keys = getattr(self._store, "list_keys", None)
        if not callable(list_keys):
            return (current_manifest_key,)
        keys = tuple(list_keys(instagram_prefix))
        manifests = sorted(
            (
                key
                for key in keys
                if _is_candidate_manifest_key(key, instagram_prefix)
            ),
            reverse=True,
        )
        if current_manifest_key in manifests:
            manifests.remove(current_manifest_key)
            manifests.insert(0, current_manifest_key)
        return tuple(manifests[:64])

    def _load_candidate(
        self,
        identity: DashboardInstagramIdentity,
        base_package: PublicationPackage,
        manifest_key: str,
    ) -> DashboardInstagramBundle:
        suffix = "/instagram_manifest.json"
        prefix = manifest_key.removesuffix(suffix)
        if prefix == manifest_key:
            raise ValueError("invalid_manifest_key")
        package_bytes = self._store.read_bytes(
            prefix + "/instagram_package.json"
        )
        manifest = InstagramManifest.model_validate_json(
            self._store.read_bytes(manifest_key)
        )
        package = InstagramPackage.model_validate_json(package_bytes)
        expected_package = build_instagram_package(
            base_package,
            renderer_version=package.renderer_version,
        )
        expected_prefix = "/".join(
            (
                self._base_prefix(identity),
                "instagram",
                package.renderer_version,
                package.package_hash,
            )
        )
        if (
            manifest.status != "QA_PASS"
            or prefix != expected_prefix
            or manifest.immutable_prefix != prefix
            or not _identity_matches(manifest.base_identity, identity)
            or not _identity_matches(package.base_identity, identity)
            or manifest.base_identity != package.base_identity
            or manifest.package_checksum != _checksum(package_bytes)
            or package.package_hash != canonical_instagram_hash(package)
            or package != expected_package
        ):
            raise ValueError("identity_or_checksum_mismatch")
        _validate_assets(package, manifest, prefix, package_bytes)
        return DashboardInstagramBundle(
            package=package,
            manifest=manifest,
            prefix=prefix,
        )


def _validate_assets(
    package: InstagramPackage,
    manifest: InstagramManifest,
    prefix: str,
    package_bytes: bytes,
) -> None:
    cards = package.editorial.cards
    expected_card_ids = {
        f"{layout}-card-{card.sequence:02d}"
        for layout in package.layouts
        for card in cards
    }
    expected_ids = expected_card_ids | set(_TEXT_CONTRACT)
    actual_ids = {asset.asset_id for asset in manifest.assets}
    if actual_ids != expected_ids:
        raise ValueError("asset_set_mismatch")
    for asset in manifest.assets:
        if (
            asset.qa_status != "QA_PASS"
            or asset.generation_status != "GENERATED"
        ):
            raise ValueError("asset_not_approved")
        if asset.kind == "card_png":
            if asset.layout is None or asset.sequence is None:
                raise ValueError("invalid_card_asset")
            width, height = layout_dimensions(asset.layout)
            expected_key = (
                f"{prefix}/{asset.layout}/carousel-{asset.sequence:02d}.png"
            )
            if (
                asset.object_key != expected_key
                or asset.mime_type != "image/png"
                or (asset.width, asset.height) != (width, height)
            ):
                raise ValueError("invalid_card_asset")
        else:
            try:
                kind, filename, mime_type = _TEXT_CONTRACT[asset.asset_id]
            except KeyError as exc:
                raise ValueError("invalid_text_asset") from exc
            if (
                asset.kind != kind
                or asset.object_key != f"{prefix}/{filename}"
                or asset.mime_type != mime_type
            ):
                raise ValueError("invalid_text_asset")
            if (
                asset.asset_id == "instagram-package-json"
                and asset.checksum != _checksum(package_bytes)
            ):
                raise ValueError("package_asset_checksum_mismatch")


def _identity_matches(
    base_identity: object,
    identity: DashboardInstagramIdentity,
) -> bool:
    return all(
        getattr(base_identity, name) == getattr(identity, name)
        for name in (
            "date_kst",
            "briefing_type",
            "namespace",
            "content_hash",
        )
    )


def _checksum(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _safe_prefix(value: str) -> bool:
    parts = value.split("/")
    return bool(
        value
        and not value.startswith("/")
        and "\\" not in value
        and ".." not in parts
        and all(parts)
    )


def _is_candidate_manifest_key(key: str, instagram_prefix: str) -> bool:
    if not key.startswith(instagram_prefix):
        return False
    relative = key.removeprefix(instagram_prefix).split("/")
    return bool(
        len(relative) == 3
        and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,119}", relative[0])
        and re.fullmatch(r"[a-f0-9]{64}", relative[1])
        and relative[2] == "instagram_manifest.json"
    )
