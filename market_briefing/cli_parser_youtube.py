from __future__ import annotations

import argparse

from .cli_handlers_youtube import (
    youtube_build_command,
    youtube_build_gcs_command,
)


def register_youtube_commands(
    subparsers: argparse._SubParsersAction[argparse.ArgumentParser],
) -> None:
    local = subparsers.add_parser(
        "youtube-build",
        help="Build a review-only YouTube content package locally.",
    )
    local.add_argument("--store-dir", required=True)
    local.add_argument("--publication-prefix", required=True)
    local.set_defaults(func=youtube_build_command)

    gcs = subparsers.add_parser(
        "youtube-build-gcs",
        help="Build a review-only YouTube content package in GCS.",
    )
    gcs.add_argument("--bucket", required=True)
    gcs.add_argument("--publication-prefix", required=True)
    gcs.set_defaults(func=youtube_build_gcs_command)
