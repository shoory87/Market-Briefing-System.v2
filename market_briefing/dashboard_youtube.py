from __future__ import annotations

from dataclasses import dataclass
from datetime import date
import hashlib
from io import BytesIO
import re
from typing import Protocol
import zipfile

from pydantic import ValidationError

from .errors import MarketBriefingError
from .publication_models import PublicationPackage, canonical_content_hash
from .publication_safety import validate_publication_text
from .youtube_builder import build_youtube_package
from .youtube_models import (
    YouTubeManifest,
    YouTubePackage,
    canonical_youtube_hash,
    iter_youtube_fact_values,
)
from .youtube_renderer import render_youtube_artifacts, youtube_adapter_version
from .youtube_worker import deterministic_youtube_zip


_ASSET_CONTRACT = {
    "youtube-package-json": (
        "package_json",
        "youtube_package.json",
        "application/json",
    ),
    "long-script": (
        "long_script",
        "long_script.md",
        "text/markdown; charset=utf-8",
    ),
    "shorts-script": (
        "shorts_script",
        "shorts_script.md",
        "text/markdown; charset=utf-8",
    ),
    "video-prompt": (
        "video_prompt",
        "video_prompt.md",
        "text/markdown; charset=utf-8",
    ),
    "youtube-package-zip": (
        "package_zip",
        "youtube-package.zip",
        "application/zip",
    ),
}
_ZIP_ENTRY_NAMES = frozenset(
    (
        "youtube_package.json",
        "long_script.md",
        "shorts_script.md",
        "video_prompt.md",
    )
)
_MAX_MANIFEST_CANDIDATES = 64
_MAX_TEXT_ASSET_BYTES = 2 * 1024 * 1024
_MAX_ZIP_BYTES = 8 * 1024 * 1024
_MAX_ZIP_EXPANDED_BYTES = 8 * 1024 * 1024
_CHAPTER_TITLES = {
    "opening": "브리핑 개요",
    "market_character": "시장 성격",
    "judgment": "핵심 판단",
    "liquidity": "수급과 거래대금",
    "context": "산업과 이벤트",
    "base_case": "기본 시나리오",
    "risk_case": "위험 시나리오",
    "checkpoints": "다음 체크포인트",
    "disclosure": "자료 이용 안내",
}
_KNOWN_PREVIOUS_ADAPTERS: frozenset[str] = frozenset()
_LONG_TRANSITIONS = {
    "opening": "opening_context",
    "market_character": "market_bridge",
    "judgment": "evidence_bridge",
    "liquidity": "evidence_bridge",
    "context": "evidence_bridge",
    "base_case": "scenario_bridge",
    "risk_case": "scenario_bridge",
    "checkpoints": "checkpoint_bridge",
    "disclosure": "closing_check",
}
_LONG_ROLE_RANK = {role: index for index, role in enumerate(_LONG_TRANSITIONS)}
_SHORT_ROLE_RANK = {
    role: index
    for index, role in enumerate(
        ("opening", "judgment", "liquidity", "checkpoints", "disclosure")
    )
}
_LIQUIDITY_TEXT_TERMS = ("수급", "거래대금", "프로그램")
_LIQUIDITY_ENGLISH_TOKENS = frozenset(
    ("liquidity", "flow", "turnover", "program")
)


class DashboardYouTubeError(MarketBriefingError):
    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


class DashboardYouTubeStore(Protocol):
    def list_keys(
        self,
        prefix: str,
        *,
        max_keys: int | None = None,
        match_glob: str | None = None,
    ) -> tuple[str, ...]: ...

    def read_bytes(self, key: str, *, max_bytes: int | None = None) -> bytes: ...


class DashboardYouTubeIdentity(Protocol):
    date_kst: date
    briefing_type: str
    namespace: str
    content_hash: str


@dataclass(frozen=True, slots=True)
class DashboardYouTubeBundle:
    package: YouTubePackage
    manifest: YouTubeManifest
    prefix: str


class DashboardYouTubeRepository:
    def __init__(self, store: DashboardYouTubeStore, root_prefix: str) -> None:
        normalized = root_prefix.rstrip("/")
        if not _safe_prefix(normalized):
            raise ValueError("invalid publication root prefix")
        self._store = store
        self._root_prefix = normalized

    def load(
        self,
        identity: DashboardYouTubeIdentity,
    ) -> DashboardYouTubeBundle:
        base_prefix = self._base_prefix(identity)
        try:
            base_package = PublicationPackage.model_validate_json(
                self._store.read_bytes(
                    base_prefix + "/publication_package.json",
                    max_bytes=_MAX_TEXT_ASSET_BYTES,
                )
            )
            if (
                not _identity_matches(base_package.identity, identity)
                or canonical_content_hash(base_package) != identity.content_hash
            ):
                raise ValueError("base_identity_mismatch")
            current_package = build_youtube_package(
                base_package,
                adapter_version=youtube_adapter_version(),
            )
        except (
            KeyError,
            OSError,
            MarketBriefingError,
            ValidationError,
            ValueError,
        ) as exc:
            raise DashboardYouTubeError("invalid_youtube_contract") from exc
        current_prefix = "/".join(
            (
                base_prefix,
                "youtube",
                current_package.adapter_version,
                current_package.package_hash,
            )
        )
        current_manifest_key = current_prefix + "/youtube_manifest.json"
        try:
            manifest_keys = self._manifest_candidates(
                base_prefix,
                current_manifest_key,
            )
        except (KeyError, OSError, MarketBriefingError, ValueError) as exc:
            raise DashboardYouTubeError("youtube_not_available") from exc
        if not manifest_keys:
            raise DashboardYouTubeError("youtube_not_available")
        last_error: Exception | None = None
        for manifest_key in manifest_keys:
            try:
                return self._load_candidate(
                    identity,
                    base_package,
                    manifest_key,
                )
            except (
                KeyError,
                OSError,
                MarketBriefingError,
                UnicodeError,
                ValidationError,
                ValueError,
            ) as exc:
                if manifest_key == current_manifest_key:
                    raise DashboardYouTubeError(
                        "invalid_youtube_contract"
                    ) from exc
                last_error = exc
        raise DashboardYouTubeError("invalid_youtube_contract") from last_error

    def read_asset(
        self,
        identity: DashboardYouTubeIdentity,
        asset_id: str,
    ) -> bytes:
        if asset_id not in _ASSET_CONTRACT:
            raise DashboardYouTubeError("invalid_asset_id")
        bundle = self.load(identity)
        return self.read_asset_from_bundle(bundle, asset_id)

    def validate_bundle(
        self,
        identity: DashboardYouTubeIdentity,
    ) -> DashboardYouTubeBundle:
        bundle = self.load(identity)
        for asset in bundle.manifest.assets:
            self.read_asset_from_bundle(bundle, asset.asset_id)
        return bundle

    def read_asset_from_bundle(
        self,
        bundle: DashboardYouTubeBundle,
        asset_id: str,
    ) -> bytes:
        if asset_id not in _ASSET_CONTRACT:
            raise DashboardYouTubeError("invalid_asset_id")
        try:
            asset = next(
                item
                for item in bundle.manifest.assets
                if item.asset_id == asset_id
            )
        except StopIteration as exc:
            raise DashboardYouTubeError("asset_not_available") from exc
        try:
            payload = self._store.read_bytes(
                asset.object_key,
                max_bytes=(
                    _MAX_ZIP_BYTES
                    if asset_id == "youtube-package-zip"
                    else _MAX_TEXT_ASSET_BYTES
                ),
            )
        except (KeyError, OSError, MarketBriefingError) as exc:
            raise DashboardYouTubeError("asset_read_failed") from exc
        if _checksum(payload) != asset.checksum:
            raise DashboardYouTubeError("asset_checksum_mismatch")
        if asset_id == "youtube-package-zip":
            try:
                expected_entries = self._zip_entries(bundle)
                _validate_zip(payload, bundle.package, expected_entries)
            except (
                KeyError,
                OSError,
                MarketBriefingError,
                UnicodeError,
                ValidationError,
                ValueError,
                zipfile.BadZipFile,
                RuntimeError,
            ) as exc:
                raise DashboardYouTubeError("invalid_youtube_zip") from exc
        else:
            try:
                _validate_text_asset(
                    payload,
                    package=(
                        bundle.package
                        if asset_id == "youtube-package-json"
                        else None
                    ),
                )
            except (UnicodeError, ValidationError, ValueError) as exc:
                raise DashboardYouTubeError("invalid_youtube_asset") from exc
        current_adapter = bundle.package.adapter_version == youtube_adapter_version()
        if current_adapter or bundle.package.adapter_version in _KNOWN_PREVIOUS_ADAPTERS:
            rendered = render_youtube_artifacts(bundle.package)
            expected_payload = (
                deterministic_youtube_zip(rendered)
                if asset_id == "youtube-package-zip"
                else rendered[_ASSET_CONTRACT[asset_id][1]]
            )
            if payload != expected_payload:
                raise DashboardYouTubeError("asset_content_mismatch")
        return payload

    def _base_prefix(self, identity: DashboardYouTubeIdentity) -> str:
        return "/".join(
            (
                self._root_prefix,
                identity.date_kst.isoformat(),
                identity.briefing_type,
                identity.namespace,
                identity.content_hash,
            )
        )

    def _manifest_candidates(
        self,
        base_prefix: str,
        current_manifest_key: str,
    ) -> tuple[str, ...]:
        youtube_prefix = base_prefix + "/youtube/"
        current_exists = current_manifest_key in self._store.list_keys(
            current_manifest_key,
            max_keys=1,
        )
        manifests = sorted(
            (
                key
                for key in self._store.list_keys(
                    youtube_prefix,
                    max_keys=_MAX_MANIFEST_CANDIDATES,
                    match_glob=youtube_prefix + "**/youtube_manifest.json",
                )
                if _is_candidate_manifest_key(key, youtube_prefix)
                and key != current_manifest_key
            ),
            reverse=True,
        )
        remaining = _MAX_MANIFEST_CANDIDATES - int(current_exists)
        return (
            ((current_manifest_key,) if current_exists else ())
            + tuple(manifests[:remaining])
        )

    def _load_candidate(
        self,
        identity: DashboardYouTubeIdentity,
        base_package: PublicationPackage,
        manifest_key: str,
    ) -> DashboardYouTubeBundle:
        suffix = "/youtube_manifest.json"
        prefix = manifest_key.removesuffix(suffix)
        if prefix == manifest_key:
            raise ValueError("invalid_manifest_key")
        package_key = prefix + "/youtube_package.json"
        package_bytes = self._store.read_bytes(
            package_key,
            max_bytes=_MAX_TEXT_ASSET_BYTES,
        )
        _validate_text_asset(package_bytes)
        manifest = YouTubeManifest.model_validate_json(
            self._store.read_bytes(
                manifest_key,
                max_bytes=_MAX_TEXT_ASSET_BYTES,
            )
        )
        package = YouTubePackage.model_validate_json(package_bytes)
        expected_prefix = "/".join(
            (
                self._base_prefix(identity),
                "youtube",
                package.adapter_version,
                package.package_hash,
            )
        )
        if (
            manifest.status != "QA_PASS"
            or prefix != expected_prefix
            or manifest.immutable_prefix != prefix
            or not _identity_matches(manifest.base_identity, identity)
            or not _identity_matches(package.base_identity, identity)
            or manifest.base_identity != package.base_identity
            or manifest.package_checksum != _checksum(package_bytes)
            or package.package_hash != canonical_youtube_hash(package)
        ):
            raise ValueError("identity_or_checksum_mismatch")
        if package.adapter_version == youtube_adapter_version():
            expected_package = build_youtube_package(
                base_package,
                adapter_version=package.adapter_version,
            )
            if package != expected_package:
                raise ValueError("current_youtube_package_mismatch")
        else:
            _validate_previous_package(base_package, package)
        _validate_assets(package, manifest, prefix, package_bytes)
        return DashboardYouTubeBundle(
            package=package,
            manifest=manifest,
            prefix=prefix,
        )

    def _zip_entries(
        self,
        bundle: DashboardYouTubeBundle,
    ) -> dict[str, bytes]:
        entries: dict[str, bytes] = {}
        for asset in bundle.manifest.assets:
            if asset.kind == "package_zip":
                continue
            payload = self._store.read_bytes(
                asset.object_key,
                max_bytes=_MAX_TEXT_ASSET_BYTES,
            )
            if _checksum(payload) != asset.checksum:
                raise ValueError("zip_source_checksum_mismatch")
            _validate_text_asset(
                payload,
                package=bundle.package if asset.kind == "package_json" else None,
            )
            entries[_ASSET_CONTRACT[asset.asset_id][1]] = payload
        if set(entries) != _ZIP_ENTRY_NAMES:
            raise ValueError("invalid_zip_source_set")
        return entries


def _validate_assets(
    package: YouTubePackage,
    manifest: YouTubeManifest,
    prefix: str,
    package_bytes: bytes,
) -> None:
    if {asset.asset_id for asset in manifest.assets} != set(_ASSET_CONTRACT):
        raise ValueError("asset_set_mismatch")
    for asset in manifest.assets:
        try:
            kind, filename, mime_type = _ASSET_CONTRACT[asset.asset_id]
        except KeyError as exc:
            raise ValueError("invalid_youtube_asset") from exc
        if (
            asset.kind != kind
            or asset.object_key != f"{prefix}/{filename}"
            or asset.mime_type != mime_type
            or asset.generation_status != "GENERATED"
            or asset.qa_status != "QA_PASS"
        ):
            raise ValueError("invalid_youtube_asset")
        if (
            asset.kind == "package_json"
            and asset.checksum != _checksum(package_bytes)
        ):
            raise ValueError("package_asset_checksum_mismatch")
    if package.package_hash != canonical_youtube_hash(package):
        raise ValueError("invalid_youtube_package_hash")


def _validate_previous_package(
    base_package: PublicationPackage,
    package: YouTubePackage,
) -> None:
    if package.adapter_version not in _KNOWN_PREVIOUS_ADAPTERS:
        raise ValueError("unknown_previous_youtube_adapter")
    source_values = dict(iter_youtube_fact_values(base_package))
    source_texts = set(source_values.values())
    expected_labels = tuple(
        dict.fromkeys(source.label for source in base_package.editorial.sources)
    )[:20] or ("내부 검증 근거",)
    fact_paths = tuple(fact.source_path for fact in package.editorial.facts)
    if (
        len(set(fact_paths)) != len(fact_paths)
        or package.editorial.source_labels != expected_labels
        or package.editorial.disclosure != base_package.editorial.disclosure
        or package.editorial.title_candidates[0] != base_package.editorial.title
    ):
        raise ValueError("previous_youtube_grounding_mismatch")
    allowed_refs = _approved_data_refs(base_package)
    for fact in package.editorial.facts:
        if (
            source_values.get(fact.source_path) != fact.text
            or fact.source_labels != expected_labels
            or not set(fact.data_refs) <= allowed_refs.get(fact.source_path, set())
        ):
            raise ValueError("previous_youtube_fact_mismatch")
    _validate_previous_script_semantics(base_package, package)
    allowed_titles = {base_package.editorial.title} | {
        f"{base_package.editorial.title} | {text}" for text in source_texts
    }
    if not set(package.editorial.title_candidates) <= allowed_titles:
        raise ValueError("previous_youtube_title_mismatch")
    if not set(package.editorial.thumbnail_candidates) <= source_texts:
        raise ValueError("previous_youtube_thumbnail_mismatch")
    _validate_previous_chapters(package)
    allowed_description_lines = (
        source_texts
        | set(package.editorial.title_candidates)
        | {
            package.editorial.disclosure,
            "출처: " + ", ".join(expected_labels),
        }
    )
    if not set(package.editorial.description.splitlines()) <= allowed_description_lines:
        raise ValueError("previous_youtube_description_mismatch")
    allowed_pinned_lines = source_texts | {
        package.editorial.disclosure,
        "설명란의 검증 근거를 확인해 주세요.",
    }
    if not set(package.editorial.pinned_comment.splitlines()) <= allowed_pinned_lines:
        raise ValueError("previous_youtube_pinned_comment_mismatch")
    for value in _iter_strings(package.model_dump(mode="json")):
        validate_publication_text(value)
    render_youtube_artifacts(package)
    compatibility_package = build_youtube_package(
        base_package,
        adapter_version=package.adapter_version,
    )
    if package != compatibility_package:
        raise ValueError("previous_youtube_compatibility_mismatch")


def _validate_previous_script_semantics(
    base_package: PublicationPackage,
    package: YouTubePackage,
) -> None:
    expected_roles = _approved_fact_roles(base_package)
    fact_map = {fact.fact_id: fact for fact in package.editorial.facts}
    long_fact_ids: list[str] = []
    long_ranks: list[int] = []
    for segment in package.editorial.long_script.segments:
        roles = {
            expected_roles.get(fact_map[fact_id].source_path)
            for fact_id in segment.fact_ids
        }
        if (
            roles != {segment.role}
            or segment.transition_id != _LONG_TRANSITIONS[segment.role]
        ):
            raise ValueError("previous_youtube_segment_grounding_mismatch")
        long_ranks.append(_LONG_ROLE_RANK[segment.role])
        long_fact_ids.extend(segment.fact_ids)
    if (
        long_ranks != sorted(long_ranks)
        or len(long_fact_ids) != len(set(long_fact_ids))
        or set(long_fact_ids) != set(fact_map)
    ):
        raise ValueError("previous_youtube_long_order_mismatch")
    short_roles: list[str] = []
    short_fact_ids: list[str] = []
    for index, segment in enumerate(package.editorial.shorts_script.segments):
        if len(segment.fact_ids) != 1 or segment.role not in _SHORT_ROLE_RANK:
            raise ValueError("previous_youtube_shorts_grounding_mismatch")
        fact_id = segment.fact_ids[0]
        expected_transition = (
            "short_hook"
            if index == 0
            else "short_close"
            if segment.role == "disclosure"
            else "short_bridge"
        )
        if (
            expected_roles.get(fact_map[fact_id].source_path) != segment.role
            or segment.transition_id != expected_transition
        ):
            raise ValueError("previous_youtube_shorts_grounding_mismatch")
        short_roles.append(segment.role)
        short_fact_ids.append(fact_id)
    short_ranks = [_SHORT_ROLE_RANK[role] for role in short_roles]
    if (
        not short_roles
        or short_roles[-1] != "disclosure"
        or short_ranks != sorted(short_ranks)
        or len(short_fact_ids) != len(set(short_fact_ids))
        or not set(short_fact_ids) <= set(long_fact_ids)
    ):
        raise ValueError("previous_youtube_shorts_order_mismatch")


def _approved_fact_roles(base_package: PublicationPackage) -> dict[str, str]:
    roles = {
        "editorial.title": "opening",
        "editorial.summary": "opening",
        "editorial.market_character": "market_character",
        "editorial.core_judgment": "judgment",
        "editorial.liquidity_quality": "liquidity",
        "editorial.base_case": "base_case",
        "editorial.risk_case": "risk_case",
        "editorial.disclosure": "disclosure",
    }
    for index, _ in enumerate(base_package.editorial.checkpoints, start=1):
        roles[f"editorial.checkpoints.{index:02d}"] = "checkpoints"
    for index, section in enumerate(base_package.editorial.sections, start=1):
        semantic_text = " ".join(
            (section.section_id, section.title, *section.data_refs)
        ).casefold()
        english_tokens = frozenset(re.findall(r"[a-z0-9]+", semantic_text))
        role = (
            "liquidity"
            if any(term in semantic_text for term in _LIQUIDITY_TEXT_TERMS)
            or bool(english_tokens & _LIQUIDITY_ENGLISH_TOKENS)
            else "context"
        )
        base_path = f"editorial.sections.{index:02d}"
        roles[base_path + ".title"] = role
        for line_index, _ in enumerate(section.lines, start=1):
            roles[base_path + f".lines.{line_index:02d}"] = role
        if section.analyst_comment:
            roles[base_path + ".analyst_comment"] = role
    return roles


def _validate_previous_chapters(package: YouTubePackage) -> None:
    segments = {
        segment.segment_id: segment
        for segment in package.editorial.long_script.segments
    }
    role_counts: dict[str, int] = {}
    for chapter in package.editorial.chapters:
        if len(chapter.segment_ids) != 1:
            raise ValueError("previous_youtube_chapter_mismatch")
        segment = segments.get(chapter.segment_ids[0])
        if segment is None:
            raise ValueError("previous_youtube_chapter_mismatch")
        role_counts[segment.role] = role_counts.get(segment.role, 0) + 1
        count = role_counts[segment.role]
        expected = _CHAPTER_TITLES[segment.role] + (f" {count}" if count > 1 else "")
        if chapter.title != expected:
            raise ValueError("previous_youtube_chapter_mismatch")


def _approved_data_refs(
    base_package: PublicationPackage,
) -> dict[str, set[str]]:
    approved = {path: set() for path, _ in iter_youtube_fact_values(base_package)}
    all_section_refs: set[str] = set()
    for index, section in enumerate(base_package.editorial.sections, start=1):
        refs = set(section.data_refs)
        all_section_refs.update(refs)
        base_path = f"editorial.sections.{index:02d}"
        approved[base_path + ".title"] = refs
        for line_index, _ in enumerate(section.lines, start=1):
            approved[base_path + f".lines.{line_index:02d}"] = refs
        if section.analyst_comment:
            approved[base_path + ".analyst_comment"] = refs
    approved["editorial.liquidity_quality"] = all_section_refs
    return approved


def _iter_strings(value: object):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _iter_strings(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _iter_strings(item)


def _validate_text_asset(
    payload: bytes,
    *,
    package: YouTubePackage | None = None,
) -> None:
    if not payload or len(payload) > _MAX_TEXT_ASSET_BYTES:
        raise ValueError("invalid_youtube_asset_size")
    text = payload.decode("utf-8")
    if "\r" in text or not text.endswith("\n"):
        raise ValueError("invalid_youtube_asset_newline")
    if package is not None:
        if YouTubePackage.model_validate_json(payload) != package:
            raise ValueError("youtube_package_asset_mismatch")
    elif "<script" in text.casefold():
        raise ValueError("unsafe_youtube_asset")


def _validate_zip(
    payload: bytes,
    package: YouTubePackage,
    expected_entries: dict[str, bytes],
) -> None:
    if not payload or len(payload) > _MAX_ZIP_BYTES:
        raise ValueError("invalid_youtube_zip_size")
    with zipfile.ZipFile(BytesIO(payload), mode="r") as archive:
        infos = archive.infolist()
        names = tuple(info.filename for info in infos)
        if (
            len(infos) != len(_ZIP_ENTRY_NAMES)
            or set(names) != _ZIP_ENTRY_NAMES
            or archive.comment
        ):
            raise ValueError("invalid_youtube_zip_entries")
        expanded = 0
        for info in infos:
            if (
                info.is_dir()
                or info.flag_bits & 0x1
                or info.compress_type != zipfile.ZIP_STORED
                or _unsafe_zip_name(info.filename)
                or _zip_entry_is_symlink(info)
                or info.file_size <= 0
                or info.file_size > _MAX_TEXT_ASSET_BYTES
            ):
                raise ValueError("unsafe_youtube_zip_entry")
            expanded += info.file_size
            if expanded > _MAX_ZIP_EXPANDED_BYTES:
                raise ValueError("youtube_zip_expanded_too_large")
            with archive.open(info, mode="r") as source:
                entry = source.read(_MAX_TEXT_ASSET_BYTES + 1)
                if len(entry) > _MAX_TEXT_ASSET_BYTES or source.read(1):
                    raise ValueError("youtube_zip_entry_too_large")
            if entry != expected_entries[info.filename]:
                raise ValueError("youtube_zip_entry_mismatch")
            _validate_text_asset(
                entry,
                package=package if info.filename == "youtube_package.json" else None,
            )


def _identity_matches(
    base_identity: object,
    identity: DashboardYouTubeIdentity,
) -> bool:
    return all(
        getattr(base_identity, name) == getattr(identity, name)
        for name in (
            "date_kst",
            "briefing_type",
            "namespace",
            "content_hash",
        )
    )


def _checksum(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _safe_prefix(value: str) -> bool:
    parts = value.split("/")
    return bool(
        value
        and not value.startswith("/")
        and "\\" not in value
        and ".." not in parts
        and all(parts)
    )


def _is_candidate_manifest_key(key: str, youtube_prefix: str) -> bool:
    if not key.startswith(youtube_prefix):
        return False
    relative = key.removeprefix(youtube_prefix).split("/")
    return bool(
        len(relative) == 3
        and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,119}", relative[0])
        and re.fullmatch(r"[a-f0-9]{64}", relative[1])
        and relative[2] == "youtube_manifest.json"
    )


def _unsafe_zip_name(value: str) -> bool:
    parts = value.split("/")
    return bool(
        not value
        or value.startswith("/")
        or "\\" in value
        or ".." in parts
        or any(not part for part in parts)
    )


def _zip_entry_is_symlink(info: zipfile.ZipInfo) -> bool:
    mode = (info.external_attr >> 16) & 0o170000
    return info.create_system == 3 and mode == 0o120000
