from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
import hashlib
from io import BytesIO
import json
import zipfile

from pydantic import ValidationError

from .errors import MarketBriefingError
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
from .youtube_builder import build_youtube_package
from .youtube_models import (
    YouTubeAsset,
    YouTubeManifest,
    YouTubePackage,
)
from .youtube_renderer import (
    render_youtube_artifacts,
    youtube_adapter_version,
)


YouTubeArtifactRenderer = Callable[[YouTubePackage], dict[str, bytes]]
_EXPECTED_ARTIFACTS = {
    "youtube_package.json": (
        "youtube-package-json",
        "package_json",
        "application/json",
    ),
    "long_script.md": (
        "long-script",
        "long_script",
        "text/markdown; charset=utf-8",
    ),
    "shorts_script.md": (
        "shorts-script",
        "shorts_script",
        "text/markdown; charset=utf-8",
    ),
    "video_prompt.md": (
        "video-prompt",
        "video_prompt",
        "text/markdown; charset=utf-8",
    ),
}
_MAX_TEXT_ARTIFACT_BYTES = 2 * 1024 * 1024
_MAX_ZIP_BYTES = 8 * 1024 * 1024


@dataclass(frozen=True, slots=True)
class YouTubeBuildRequest:
    publication_prefix: str


@dataclass(frozen=True, slots=True)
class YouTubeBuildServices:
    reader: PublicationArtifactReader
    writer: PublicationArtifactWriter
    existing_reader: PublicationArtifactReader | None = None
    artifact_renderer: YouTubeArtifactRenderer = render_youtube_artifacts


class YouTubeBuildError(MarketBriefingError):
    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


@dataclass(frozen=True, slots=True)
class _PendingArtifact:
    key: str
    payload: bytes
    content_type: str
    asset: YouTubeAsset


def build_youtube_publication(
    request: YouTubeBuildRequest,
    services: YouTubeBuildServices,
) -> YouTubeManifest:
    validate_publication_object_key(request.publication_prefix)
    publication = _load_base(request, services.reader)
    package = build_youtube_package(
        publication,
        adapter_version=youtube_adapter_version(),
    )
    youtube_prefix = "/".join(
        (
            request.publication_prefix,
            "youtube",
            package.adapter_version,
            package.package_hash,
        )
    )
    artifacts = services.artifact_renderer(package)
    _validate_rendered_artifacts(package, artifacts)
    pending: list[_PendingArtifact] = []
    for filename in _EXPECTED_ARTIFACTS:
        asset_id, kind, content_type = _EXPECTED_ARTIFACTS[filename]
        payload = artifacts[filename]
        pending.append(
            _pending(
                key=f"{youtube_prefix}/{filename}",
                payload=payload,
                content_type=content_type,
                asset_id=asset_id,
                kind=kind,
            )
        )
    zip_payload = deterministic_youtube_zip(artifacts)
    if len(zip_payload) > _MAX_ZIP_BYTES:
        raise YouTubeBuildError("youtube_zip_too_large")
    pending.append(
        _pending(
            key=f"{youtube_prefix}/youtube-package.zip",
            payload=zip_payload,
            content_type="application/zip",
            asset_id="youtube-package-zip",
            kind="package_zip",
        )
    )
    package_bytes = artifacts["youtube_package.json"]
    manifest = YouTubeManifest(
        schema_version="youtube_manifest.v1",
        base_identity=publication.identity,
        status="QA_PASS",
        immutable_prefix=youtube_prefix,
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
        f"{youtube_prefix}/youtube_manifest.json",
        manifest_bytes,
        "application/json",
    )
    return manifest


def _load_base(
    request: YouTubeBuildRequest,
    reader: PublicationArtifactReader,
) -> PublicationPackage:
    package_key = request.publication_prefix + "/publication_package.json"
    manifest_key = request.publication_prefix + "/publication_manifest.json"
    try:
        package_bytes = reader.read_bytes(
            package_key,
            max_bytes=_MAX_TEXT_ARTIFACT_BYTES,
        )
        manifest_bytes = reader.read_bytes(
            manifest_key,
            max_bytes=_MAX_TEXT_ARTIFACT_BYTES,
        )
        publication = PublicationPackage.model_validate_json(package_bytes)
        manifest = PublicationManifest.model_validate_json(manifest_bytes)
    except (ValidationError, ValueError, UnicodeError) as exc:
        raise YouTubeBuildError("invalid_base_publication") from exc
    if manifest.identity != publication.identity:
        raise YouTubeBuildError("base_identity_mismatch")
    if manifest.immutable_prefix != request.publication_prefix:
        raise YouTubeBuildError("base_prefix_mismatch")
    if manifest.package_checksum != _checksum(package_bytes):
        raise YouTubeBuildError("base_package_checksum_mismatch")
    if publication.channel_assets != manifest.assets:
        raise YouTubeBuildError("base_asset_contract_mismatch")
    if canonical_content_hash(publication) != publication.identity.content_hash:
        raise YouTubeBuildError("base_content_hash_mismatch")
    if manifest.status not in {"QA_PASS", "APPROVED"}:
        raise YouTubeBuildError("base_publication_not_approved")
    if any(
        asset.generation_status != "GENERATED" or asset.qa_status != "QA_PASS"
        for asset in manifest.assets
    ):
        raise YouTubeBuildError("base_asset_not_approved")
    return publication


def _validate_rendered_artifacts(
    package: YouTubePackage,
    artifacts: dict[str, bytes],
) -> None:
    if set(artifacts) != set(_EXPECTED_ARTIFACTS):
        raise YouTubeBuildError("invalid_youtube_artifact_set")
    for filename, payload in artifacts.items():
        if not isinstance(payload, bytes) or not payload:
            raise YouTubeBuildError("invalid_youtube_artifact")
        if len(payload) > _MAX_TEXT_ARTIFACT_BYTES:
            raise YouTubeBuildError("youtube_artifact_too_large")
        try:
            text = payload.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise YouTubeBuildError("invalid_youtube_artifact_utf8") from exc
        if "\r" in text or not text.endswith("\n"):
            raise YouTubeBuildError("invalid_youtube_artifact_newline")
        if filename.endswith(".md") and "<script" in text.casefold():
            raise YouTubeBuildError("unsafe_youtube_artifact")
    try:
        rendered_package = YouTubePackage.model_validate_json(
            artifacts["youtube_package.json"]
        )
    except ValidationError as exc:
        raise YouTubeBuildError("invalid_youtube_package_artifact") from exc
    if rendered_package != package:
        raise YouTubeBuildError("youtube_package_artifact_mismatch")


def _pending(
    *,
    key: str,
    payload: bytes,
    content_type: str,
    asset_id: str,
    kind: str,
) -> _PendingArtifact:
    asset = YouTubeAsset(
        asset_id=asset_id,
        kind=kind,
        object_key=key,
        mime_type=content_type,
        checksum=_checksum(payload),
        generation_status="GENERATED",
        qa_status="QA_PASS",
    )
    return _PendingArtifact(
        key=key,
        payload=payload,
        content_type=content_type,
        asset=asset,
    )


def deterministic_youtube_zip(entries: dict[str, bytes]) -> bytes:
    output = BytesIO()
    with zipfile.ZipFile(
        output,
        mode="w",
        compression=zipfile.ZIP_STORED,
    ) as archive:
        for name in sorted(entries):
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_STORED
            info.create_system = 3
            info.external_attr = 0o644 << 16
            archive.writestr(
                info,
                entries[name],
                compress_type=zipfile.ZIP_STORED,
            )
    return output.getvalue()


def _write_idempotent(
    services: YouTubeBuildServices,
    key: str,
    payload: bytes,
    content_type: str,
) -> None:
    try:
        services.writer.write_create_only(key, payload, content_type)
    except PublicationStorageError as exc:
        if exc.code != "artifact_already_exists" or services.existing_reader is None:
            raise
        if services.existing_reader.read_bytes(
            key,
            max_bytes=len(payload),
        ) != payload:
            raise PublicationStorageError("artifact_content_mismatch") from exc


def _checksum(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _json_bytes(payload: object) -> bytes:
    return json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        indent=2,
    ).encode("utf-8")
