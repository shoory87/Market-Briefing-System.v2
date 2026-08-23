from __future__ import annotations

import argparse

from .cli_handlers_publication import (
    publication_build_command,
    publication_build_gcs_command,
)


def register_publication_commands(
    subparsers: argparse._SubParsersAction[argparse.ArgumentParser],
) -> None:
    local = subparsers.add_parser(
        "publication-build",
        help="Build immutable local HTML/PDF publication artifacts.",
    )
    local.add_argument("--input-dir", required=True)
    local.add_argument("--namespace", required=True)
    local.add_argument("--output-dir", required=True)
    local.add_argument("--pdf", action="store_true")
    local.set_defaults(func=publication_build_command)

    gcs = subparsers.add_parser(
        "publication-build-gcs",
        help="Build immutable HTML/PDF publication artifacts in GCS.",
    )
    gcs.add_argument("--bucket", required=True)
    gcs.add_argument("--source-prefix", required=True)
    gcs.add_argument("--namespace", required=True)
    gcs.add_argument("--publication-prefix", default="publications")
    gcs.add_argument("--project-id")
    gcs.add_argument("--pdf", action="store_true")
    gcs.set_defaults(func=publication_build_gcs_command)
