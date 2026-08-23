from __future__ import annotations

import argparse
from pathlib import Path

from .publication_storage import (
    GcsPublicationArtifactReader,
    GcsPublicationArtifactWriter,
    LocalPublicationArtifactStore,
)
from .publication_worker import (
    PublicationBuildRequest,
    PublicationBuildServices,
    build_publication,
)
from .renderer.pdf import PlaywrightPdfEngine


def publication_build_command(args: argparse.Namespace) -> int:
    output_store = LocalPublicationArtifactStore(Path(args.output_dir))
    manifest = build_publication(
        PublicationBuildRequest(
            source_prefix="",
            namespace=args.namespace,
            publication_prefix="publications",
            include_pdf=args.pdf,
        ),
        PublicationBuildServices(
            reader=LocalPublicationArtifactStore(Path(args.input_dir)),
            writer=output_store,
            existing_reader=output_store,
            pdf_engine=PlaywrightPdfEngine() if args.pdf else None,
        ),
    )
    _print_manifest_summary(manifest)
    return 0


def publication_build_gcs_command(args: argparse.Namespace) -> int:
    reader = GcsPublicationArtifactReader.from_default_credentials(
        args.bucket,
        project_id=args.project_id,
    )
    writer = GcsPublicationArtifactWriter.from_default_credentials(
        args.bucket,
        project_id=args.project_id,
    )
    manifest = build_publication(
        PublicationBuildRequest(
            source_prefix=args.source_prefix,
            namespace=args.namespace,
            publication_prefix=args.publication_prefix,
            include_pdf=args.pdf,
        ),
        PublicationBuildServices(
            reader=reader,
            writer=writer,
            existing_reader=reader,
            pdf_engine=PlaywrightPdfEngine() if args.pdf else None,
        ),
    )
    _print_manifest_summary(manifest)
    return 0


def _print_manifest_summary(manifest: object) -> None:
    status = getattr(manifest, "status")
    immutable_prefix = getattr(manifest, "immutable_prefix")
    assets = getattr(manifest, "assets")
    print(f"status: {status}")
    print(f"publication_prefix: {immutable_prefix}")
    print("assets: " + ", ".join(asset.asset_id for asset in assets))
