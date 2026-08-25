from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from types import MappingProxyType
from typing import Final

from .json_types import JsonObject, json_object, json_string
from .schema_validation_types import ValidationIssue
from .youtube_models import YouTubeManifest, YouTubePackage


def validate_instagram_prefix(
    data: JsonObject,
    path: str,
) -> list[ValidationIssue]:
    identity = json_object(data.get("base_identity"))
    prefix = json_string(data.get("immutable_prefix"))
    if not identity or prefix is None:
        return []
    date_kst = json_string(identity.get("date_kst"))
    briefing_type = json_string(identity.get("briefing_type"))
    namespace = json_string(identity.get("namespace"))
    content_hash = json_string(identity.get("content_hash"))
    if (
        date_kst is None
        or briefing_type is None
        or namespace is None
        or content_hash is None
    ):
        return []
    marker = f"{date_kst}/{briefing_type}/{namespace}/{content_hash}/instagram/"
    if prefix.startswith(marker):
        tail = prefix.removeprefix(marker)
    elif marker in prefix:
        tail = prefix.split(marker, maxsplit=1)[1]
    else:
        return [
            ValidationIssue(
                f"{path}.immutable_prefix",
                "does not match base_identity",
            )
        ]
    tail_parts = tail.split("/")
    if (
        len(tail_parts) != 2
        or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,255}", tail_parts[0]) is None
        or re.fullmatch(r"[a-f0-9]{64}", tail_parts[1]) is None
    ):
        return [
            ValidationIssue(
                f"{path}.immutable_prefix",
                "invalid Instagram immutable prefix",
            )
        ]
    return []


def validate_pydantic_contract(
    data: JsonObject,
    path: str,
    contract: str,
) -> list[ValidationIssue]:
    validator = _CONTRACT_VALIDATORS.get(contract)
    if validator is None:
        return []
    try:
        validator(data)
    except ValueError:
        return [ValidationIssue(path, f"invalid {contract} contract")]
    return []


def _validate_youtube_package(data: JsonObject) -> None:
    _ = YouTubePackage.model_validate(data)


def _validate_youtube_manifest(data: JsonObject) -> None:
    _ = YouTubeManifest.model_validate(data)


_CONTRACT_VALIDATORS: Final[Mapping[str, Callable[[JsonObject], None]]] = (
    MappingProxyType(
        {
            "youtube_package.v1": _validate_youtube_package,
            "youtube_manifest.v1": _validate_youtube_manifest,
        }
    )
)
