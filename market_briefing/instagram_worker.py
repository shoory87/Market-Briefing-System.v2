from __future__ import annotations

from dataclasses import dataclass
from contextlib import nullcontext
import hashlib
from io import BytesIO
import json
import zipfile

from pydantic import ValidationError

from .errors import MarketBriefingError
from .instagram_builder import build_instagram_package
from .instagram_models import (
    InstagramAsset,
    InstagramManifest,
    InstagramPackage,
)
from .publication_models import (
    PublicationManifest,
    PublicationPackage,
    canonical_content_hash,
)
from .publication_storage import (
    PublicationArtifactReader,
    PublicationArtifactWriter,
    PublicationStorageError,
    validate_publication_object_key,
)
from .renderer.instagram import (
    InstagramImageEngine,
    instagram_renderer_version,
    render_instagram_card_document,
    render_instagram_png,
)


@dataclass(frozen=True, slots=True)
class InstagramBuildRequest:
    publication_prefix: str


@dataclass(frozen=True, slots=True)
class InstagramBuildServices:
    reader: PublicationArtifactReader
    writer: PublicationArtifactWriter
    image_engine: InstagramImageEngine
    existing_reader: PublicationArtifactReader | None = None


class InstagramBuildError(MarketBriefingError):
    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


@dataclass(frozen=True, slots=True)
class _PendingArtifact:
    key: str
    payload: bytes
    content_type: str
    asset: InstagramAsset


def build_instagram_publication(
    request: InstagramBuildRequest,
    services: InstagramBuildServices,
) -> InstagramManifest:
    validate_publication_object_key(request.publication_prefix)
    publication, base_manifest = _load_base(request, services.reader)
    instagram = build_instagram_package(
        publication,
        renderer_version=instagram_renderer_version(),
    )
    instagram_prefix = "/".join(
        (
            request.publication_prefix,
            "instagram",
            instagram.renderer_version,
            instagram.package_hash,
        )
    )

    pending: list[_PendingArtifact] = []
    zip_entries: dict[str, bytes] = {}
    total_cards = len(instagram.editorial.cards)
    engine_context = (
        services.image_engine
        if callable(getattr(services.image_engine, "__enter__", None))
        and callable(getattr(services.image_engine, "__exit__", None))
        else nullcontext(services.image_engine)
    )
    with engine_context as image_engine:
        for layout in instagram.layouts:
            for card in instagram.editorial.cards:
                html = render_instagram_card_document(
                    card,
                    layout,
                    total_cards=total_cards,
                )
                png = render_instagram_png(html, layout, image_engine)
                relative = f"{layout}/carousel-{card.sequence:02d}.png"
                zip_entries[relative] = png
                width, height = _layout_dimensions_from_png_asset(layout)
                pending.append(
                    _pending(
                        key=f"{instagram_prefix}/{relative}",
                        payload=png,
                        content_type="image/png",
                        asset_id=f"{layout}-card-{card.sequence:02d}",
                        kind="card_png",
                        layout=layout,
                        sequence=card.sequence,
                        width=width,
                        height=height,
                    )
                )

    caption = (instagram.editorial.caption + "\n").encode("utf-8")
    hashtags = (
        " ".join(instagram.editorial.hashtags) + "\n"
    ).encode("utf-8")
    alt_text = _json_bytes(
        {
            "schema_version": "instagram_alt_text.v1",
            "base_content_hash": publication.identity.content_hash,
            "cards": [
                {
                    "card_id": card.card_id,
                    "sequence": card.sequence,
                    "alt_text": card.alt_text,
                }
                for card in instagram.editorial.cards
            ],
        }
    )
    package_bytes = _json_bytes(instagram.model_dump(mode="json"))
    for filename, payload, content_type, asset_id, kind in (
        ("caption.txt", caption, "text/plain; charset=utf-8", "caption", "caption"),
        ("hashtags.txt", hashtags, "text/plain; charset=utf-8", "hashtags", "hashtags"),
        ("alt-text.json", alt_text, "application/json", "alt-text", "alt_text"),
    ):
        zip_entries[filename] = payload
        pending.append(
            _pending(
                key=f"{instagram_prefix}/{filename}",
                payload=payload,
                content_type=content_type,
                asset_id=asset_id,
                kind=kind,
            )
        )
    zip_entries["instagram_package.json"] = package_bytes
    zip_payload = _deterministic_zip(zip_entries)
    pending.append(
        _pending(
            key=f"{instagram_prefix}/instagram-package.zip",
            payload=zip_payload,
            content_type="application/zip",
            asset_id="instagram-package-zip",
            kind="package_zip",
        )
    )
    pending.append(
        _pending(
            key=f"{instagram_prefix}/instagram_package.json",
            payload=package_bytes,
            content_type="application/json",
            asset_id="instagram-package-json",
            kind="package_json",
        )
    )

    manifest = InstagramManifest(
        schema_version="instagram_manifest.v1",
        base_identity=publication.identity,
        status="QA_PASS",
        immutable_prefix=instagram_prefix,
        package_checksum=_checksum(package_bytes),
        assets=tuple(item.asset for item in pending),
    )
    manifest_bytes = _json_bytes(manifest.model_dump(mode="json"))
    for artifact in pending:
        _write_idempotent(
            services,
            artifact.key,
            artifact.payload,
            artifact.content_type,
        )
    _write_idempotent(
        services,
        f"{instagram_prefix}/instagram_manifest.json",
        manifest_bytes,
        "application/json",
    )
    del base_manifest
    return manifest


def _load_base(
    request: InstagramBuildRequest,
    reader: PublicationArtifactReader,
) -> tuple[PublicationPackage, PublicationManifest]:
    package_key = request.publication_prefix + "/publication_package.json"
    manifest_key = request.publication_prefix + "/publication_manifest.json"
    try:
        package_bytes = reader.read_bytes(package_key)
        manifest_bytes = reader.read_bytes(manifest_key)
        publication = PublicationPackage.model_validate_json(package_bytes)
        manifest = PublicationManifest.model_validate_json(manifest_bytes)
    except (ValidationError, ValueError, UnicodeError) as exc:
        raise InstagramBuildError("invalid_base_publication") from exc
    if manifest.identity != publication.identity:
        raise InstagramBuildError("base_identity_mismatch")
    if manifest.immutable_prefix != request.publication_prefix:
        raise InstagramBuildError("base_prefix_mismatch")
    if manifest.package_checksum != _checksum(package_bytes):
        raise InstagramBuildError("base_package_checksum_mismatch")
    if publication.channel_assets != manifest.assets:
        raise InstagramBuildError("base_asset_contract_mismatch")
    if canonical_content_hash(publication) != publication.identity.content_hash:
        raise InstagramBuildError("base_content_hash_mismatch")
    if manifest.status not in {"QA_PASS", "APPROVED"}:
        raise InstagramBuildError("base_publication_not_approved")
    if any(
        asset.generation_status != "GENERATED"
        or asset.qa_status != "QA_PASS"
        for asset in manifest.assets
    ):
        raise InstagramBuildError("base_asset_not_approved")
    return publication, manifest


def _pending(
    *,
    key: str,
    payload: bytes,
    content_type: str,
    asset_id: str,
    kind: str,
    layout: str | None = None,
    sequence: int | None = None,
    width: int | None = None,
    height: int | None = None,
) -> _PendingArtifact:
    asset = InstagramAsset(
        asset_id=asset_id,
        kind=kind,
        object_key=key,
        mime_type=content_type,
        checksum=_checksum(payload),
        generation_status="GENERATED",
        qa_status="QA_PASS",
        layout=layout,
        sequence=sequence,
        width=width,
        height=height,
    )
    return _PendingArtifact(
        key=key,
        payload=payload,
        content_type=content_type,
        asset=asset,
    )


def _deterministic_zip(entries: dict[str, bytes]) -> bytes:
    output = BytesIO()
    with zipfile.ZipFile(
        output,
        mode="w",
        compression=zipfile.ZIP_DEFLATED,
        compresslevel=9,
    ) as archive:
        for name in sorted(entries):
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = 0o644 << 16
            archive.writestr(info, entries[name], compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    return output.getvalue()


def _write_idempotent(
    services: InstagramBuildServices,
    key: str,
    payload: bytes,
    content_type: str,
) -> None:
    try:
        services.writer.write_create_only(key, payload, content_type)
    except PublicationStorageError as exc:
        if (
            exc.code != "artifact_already_exists"
            or services.existing_reader is None
        ):
            raise
        if services.existing_reader.read_bytes(key) != payload:
            raise PublicationStorageError("artifact_content_mismatch") from exc


def _layout_dimensions_from_png_asset(layout: str) -> tuple[int, int]:
    from .instagram_models import layout_dimensions

    return layout_dimensions(layout)


def _checksum(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _json_bytes(payload: object) -> bytes:
    return json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        indent=2,
    ).encode("utf-8")
