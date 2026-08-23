from __future__ import annotations

import argparse
from pathlib import Path

from .instagram_worker import (
    InstagramBuildRequest,
    InstagramBuildServices,
    build_instagram_publication,
)
from .publication_storage import (
    GcsPublicationArtifactReader,
    GcsPublicationArtifactWriter,
    LocalPublicationArtifactStore,
)
from .renderer.instagram import PlaywrightInstagramImageEngine


def instagram_build_command(args: argparse.Namespace) -> int:
    store = LocalPublicationArtifactStore(Path(args.store_dir))
    manifest = build_instagram_publication(
        InstagramBuildRequest(publication_prefix=args.publication_prefix),
        InstagramBuildServices(
            reader=store,
            writer=store,
            existing_reader=store,
            image_engine=PlaywrightInstagramImageEngine(),
        ),
    )
    _print_summary(manifest)
    return 0


def instagram_build_gcs_command(args: argparse.Namespace) -> int:
    reader = GcsPublicationArtifactReader.from_default_credentials(
        args.bucket,
        project_id=args.project_id,
    )
    writer = GcsPublicationArtifactWriter.from_default_credentials(
        args.bucket,
        project_id=args.project_id,
    )
    manifest = build_instagram_publication(
        InstagramBuildRequest(publication_prefix=args.publication_prefix),
        InstagramBuildServices(
            reader=reader,
            writer=writer,
            existing_reader=reader,
            image_engine=PlaywrightInstagramImageEngine(),
        ),
    )
    _print_summary(manifest)
    return 0


def _print_summary(manifest: object) -> None:
    status = getattr(manifest, "status")
    prefix = getattr(manifest, "immutable_prefix")
    assets = getattr(manifest, "assets")
    card_count = sum(asset.kind == "card_png" for asset in assets)
    print(f"status: {status}")
    print(f"instagram_prefix: {prefix}")
    print(f"card_png: {card_count}")
    print(f"assets: {len(assets)}")
