from __future__ import annotations

import argparse

from .cli_handlers_instagram import (
    instagram_build_command,
    instagram_build_gcs_command,
)


def register_instagram_commands(
    subparsers: argparse._SubParsersAction[argparse.ArgumentParser],
) -> None:
    local = subparsers.add_parser(
        "instagram-build",
        help="Build a review-only Instagram asset package locally.",
    )
    local.add_argument("--store-dir", required=True)
    local.add_argument("--publication-prefix", required=True)
    local.set_defaults(func=instagram_build_command)

    gcs = subparsers.add_parser(
        "instagram-build-gcs",
        help="Build a review-only Instagram asset package in GCS.",
    )
    gcs.add_argument("--bucket", required=True)
    gcs.add_argument("--publication-prefix", required=True)
    gcs.add_argument("--project-id")
    gcs.set_defaults(func=instagram_build_gcs_command)
