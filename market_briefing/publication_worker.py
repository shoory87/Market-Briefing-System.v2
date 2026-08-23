from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import hashlib
import json

from .publication_builder import (
    PUBLICATION_SOURCE_FILENAMES,
    PublicationSourceBundle,
    build_publication_package,
)
from .publication_models import (
    PublicationAsset,
    PublicationManifest,
)
from .publication_storage import (
    PublicationArtifactReader,
    PublicationArtifactWriter,
    PublicationStorageError,
    publication_prefix,
    validate_publication_object_key,
)
from .renderer.html import render_publication_html
from .renderer.pdf import (
    HtmlToPdfEngine,
    PublicationPdfError,
    render_publication_pdf,
)


@dataclass(frozen=True, slots=True)
class PublicationBuildRequest:
    source_prefix: str
    namespace: str
    publication_prefix: str = "publications"
    include_pdf: bool = False


@dataclass(frozen=True, slots=True)
class PublicationBuildServices:
    reader: PublicationArtifactReader
    writer: PublicationArtifactWriter
    existing_reader: PublicationArtifactReader | None = None
    pdf_engine: HtmlToPdfEngine | None = None


def build_publication(
    request: PublicationBuildRequest,
    services: PublicationBuildServices,
    *,
    created_at: datetime | None = None,
) -> PublicationManifest:
    if request.source_prefix:
        validate_publication_object_key(request.source_prefix)
    validate_publication_object_key(request.publication_prefix)
    artifacts = {
        filename: services.reader.read_bytes(
            _join_key(request.source_prefix, filename)
        )
        for filename in PUBLICATION_SOURCE_FILENAMES
    }
    bundle = PublicationSourceBundle.from_bytes(
        artifacts,
        namespace=request.namespace,
    )
    package = build_publication_package(
        bundle,
        created_at=created_at,
    )
    immutable_prefix = publication_prefix(
        package,
        request.publication_prefix,
    )
    html = render_publication_html(package)
    assets: list[PublicationAsset] = [
        _asset(
            channel="html",
            asset_id="report_html",
            format_name="html",
            object_key=f"{immutable_prefix}/report.html",
            mime_type="text/html; charset=utf-8",
            payload=html,
        )
    ]
    pdf: bytes | None = None
    if request.include_pdf:
        if services.pdf_engine is None:
            raise PublicationPdfError("pdf_engine_unavailable")
        _write_idempotent(
            services,
            f"{immutable_prefix}/report.html",
            html,
            "text/html; charset=utf-8",
        )
        pdf = render_publication_pdf(html, services.pdf_engine)
        assets.append(
            _asset(
                channel="pdf",
                asset_id="report_pdf",
                format_name="pdf",
                object_key=f"{immutable_prefix}/report.pdf",
                mime_type="application/pdf",
                payload=pdf,
            )
        )

    package = package.model_copy(update={"channel_assets": tuple(assets)})
    package_bytes = _json_bytes(package.model_dump(mode="json"))
    manifest = PublicationManifest(
        schema_version="publication_manifest.v1",
        identity=package.identity,
        status="QA_PASS",
        immutable_prefix=immutable_prefix,
        package_checksum=_checksum(package_bytes),
        assets=tuple(assets),
    )
    manifest_bytes = _json_bytes(manifest.model_dump(mode="json"))

    _write_idempotent(
        services,
        f"{immutable_prefix}/publication_package.json",
        package_bytes,
        "application/json",
    )
    if not request.include_pdf:
        _write_idempotent(
            services,
            f"{immutable_prefix}/report.html",
            html,
            "text/html; charset=utf-8",
        )
    if pdf is not None:
        _write_idempotent(
            services,
            f"{immutable_prefix}/report.pdf",
            pdf,
            "application/pdf",
        )
    _write_idempotent(
        services,
        f"{immutable_prefix}/publication_manifest.json",
        manifest_bytes,
        "application/json",
    )
    return manifest


def _join_key(prefix: str, filename: str) -> str:
    return f"{prefix}/{filename}" if prefix else filename


def _checksum(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _asset(
    *,
    channel: str,
    asset_id: str,
    format_name: str,
    object_key: str,
    mime_type: str,
    payload: bytes,
) -> PublicationAsset:
    return PublicationAsset(
        channel=channel,
        asset_id=asset_id,
        format=format_name,
        object_key=object_key,
        mime_type=mime_type,
        checksum=_checksum(payload),
        generation_status="GENERATED",
        qa_status="QA_PASS",
    )


def _json_bytes(payload: object) -> bytes:
    return json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        indent=2,
    ).encode("utf-8")


def _write_idempotent(
    services: PublicationBuildServices,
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
            raise PublicationStorageError(
                "artifact_content_mismatch"
            ) from exc
