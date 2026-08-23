from __future__ import annotations

import argparse
from pathlib import Path

from .publication_storage import (
    GcsPublicationArtifactReader,
    GcsPublicationArtifactWriter,
    LocalPublicationArtifactStore,
)
from .youtube_worker import (
    YouTubeBuildRequest,
    YouTubeBuildServices,
    build_youtube_publication,
)


def youtube_build_command(args: argparse.Namespace) -> int:
    store = LocalPublicationArtifactStore(Path(args.store_dir))
    manifest = build_youtube_publication(
        YouTubeBuildRequest(publication_prefix=args.publication_prefix),
        YouTubeBuildServices(
            reader=store,
            writer=store,
            existing_reader=store,
        ),
    )
    _print_summary(manifest)
    return 0


def youtube_build_gcs_command(args: argparse.Namespace) -> int:
    reader = GcsPublicationArtifactReader.from_default_credentials(args.bucket)
    writer = GcsPublicationArtifactWriter.from_default_credentials(args.bucket)
    manifest = build_youtube_publication(
        YouTubeBuildRequest(publication_prefix=args.publication_prefix),
        YouTubeBuildServices(
            reader=reader,
            writer=writer,
            existing_reader=reader,
        ),
    )
    _print_summary(manifest)
    return 0


def _print_summary(manifest: object) -> None:
    status = getattr(manifest, "status")
    prefix = getattr(manifest, "immutable_prefix")
    assets = getattr(manifest, "assets")
    print(f"status: {status}")
    print(f"youtube_prefix: {prefix}")
    print(f"assets: {len(assets)}")
