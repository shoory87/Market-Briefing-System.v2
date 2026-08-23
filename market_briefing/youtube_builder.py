from __future__ import annotations

from dataclasses import dataclass
from math import ceil
import re

from pydantic import ValidationError

from .publication_models import PublicationPackage, PublicationSection
from .publication_safety import validate_publication_text
from .youtube_models import (
    YouTubeChapter,
    YouTubeContractError,
    YouTubeDurationProfile,
    YouTubeEditorial,
    YouTubeFact,
    YouTubePackage,
    YouTubeSceneSuggestion,
    YouTubeScript,
    YouTubeSegment,
    canonical_youtube_hash,
    format_youtube_timecode,
    validate_youtube_eligibility,
)


YOUTUBE_TRANSITIONS: dict[str, str] = {
    "opening_context": "검증된 브리핑의 사실을 순서대로 살펴보겠습니다.",
    "market_bridge": "먼저 시장의 성격을 확인합니다.",
    "evidence_bridge": "이 판단을 뒷받침하는 수급과 근거를 보겠습니다.",
    "scenario_bridge": "이어서 기본 시나리오와 위험 시나리오를 구분합니다.",
    "checkpoint_bridge": "마지막으로 다음 확인 지점을 정리합니다.",
    "closing_check": "끝으로 자료의 이용 범위를 확인합니다.",
    "short_hook": "이번 브리핑의 핵심 사실입니다.",
    "short_bridge": "다음 근거를 함께 확인합니다.",
    "short_close": "마지막 확인 사항입니다.",
}
_ROLE_ORDER = {
    role: index
    for index, role in enumerate(
        (
            "opening",
            "market_character",
            "judgment",
            "liquidity",
            "context",
            "base_case",
            "risk_case",
            "checkpoints",
            "disclosure",
        )
    )
}
_ROLE_TRANSITION = {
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
_ROLE_CHAPTER = {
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
_LIQUIDITY_TEXT_TERMS = ("수급", "거래대금", "프로그램")
_LIQUIDITY_ENGLISH_TOKENS = frozenset(
    ("liquidity", "flow", "turnover", "program")
)
_ENGLISH_TOKEN_PATTERN = re.compile(r"[a-z0-9]+")
_MAX_SEGMENT_CHARACTERS = 680
_MIN_LONG_SECONDS = 300
_MAX_LONG_SECONDS = 480
_MAX_SHORTS_SECONDS = 60


@dataclass(frozen=True, slots=True)
class _Candidate:
    source_path: str
    text: str
    role: str
    source_labels: tuple[str, ...]
    data_refs: tuple[str, ...] = ()
    optional: bool = False


def build_youtube_package(
    publication: PublicationPackage,
    *,
    adapter_version: str = "youtube-adapter.v1",
) -> YouTubePackage:
    validate_youtube_eligibility(publication)
    source_labels = tuple(
        dict.fromkeys(source.label for source in publication.editorial.sources)
    )[:20] or ("내부 검증 근거",)
    candidates = _fact_candidates(publication, source_labels)
    selected = _select_long_candidates(candidates)
    for candidate in selected:
        for data_ref in candidate.data_refs:
            validate_publication_text(data_ref)
    try:
        facts = tuple(
            YouTubeFact(
                fact_id=f"fact-{index:03d}",
                source_path=candidate.source_path,
                text=candidate.text,
                source_labels=candidate.source_labels,
                data_refs=tuple(dict.fromkeys(candidate.data_refs)),
            )
            for index, candidate in enumerate(selected, start=1)
        )
    except ValidationError:
        raise YouTubeContractError("youtube_content_out_of_bounds") from None
    fact_ids = {
        candidate.source_path: fact.fact_id
        for candidate, fact in zip(selected, facts)
    }
    long_script = _build_long_script(selected, fact_ids)
    shorts_script = _build_shorts_script(selected, fact_ids)
    titles, thumbnails = _build_candidates(publication)
    description = "\n".join(
        (
            titles[0],
            publication.editorial.summary,
            "출처: " + ", ".join(source_labels),
            publication.editorial.disclosure,
        )
    )
    pinned_comment = "\n".join(
        (
            (
                publication.editorial.checkpoints[0]
                if publication.editorial.checkpoints
                else "설명란의 검증 근거를 확인해 주세요."
            ),
            publication.editorial.disclosure,
        )
    )
    values_to_validate = (
        *titles,
        *thumbnails,
        description,
        pinned_comment,
        publication.editorial.disclosure,
        *source_labels,
        *YOUTUBE_TRANSITIONS.values(),
        *(fact.text for fact in facts),
        *(data_ref for fact in facts for data_ref in fact.data_refs),
    )
    for value in values_to_validate:
        validate_publication_text(value)
    chapters = _build_chapters(long_script)
    scenes = _build_scenes(long_script, facts)
    try:
        seed = YouTubePackage(
            schema_version="youtube_package.v1",
            base_identity=publication.identity,
            adapter_version=adapter_version,
            duration_profile=YouTubeDurationProfile(
                profile_id="ko-spoken-chars.v1",
                chars_per_second=4,
            ),
            editorial=YouTubeEditorial(
                facts=facts,
                title_candidates=titles,
                thumbnail_candidates=thumbnails,
                description=description,
                long_script=long_script,
                shorts_script=shorts_script,
                chapters=chapters,
                pinned_comment=pinned_comment,
                scenes=scenes,
                source_labels=source_labels,
                disclosure=publication.editorial.disclosure,
            ),
            package_hash="0" * 64,
        )
    except ValidationError as exc:
        raise YouTubeContractError("youtube_content_out_of_bounds") from exc
    return seed.model_copy(update={"package_hash": canonical_youtube_hash(seed)})


def _fact_candidates(
    publication: PublicationPackage,
    source_labels: tuple[str, ...],
) -> tuple[_Candidate, ...]:
    editorial = publication.editorial
    candidates: list[_Candidate] = [
        _Candidate("editorial.title", editorial.title, "opening", source_labels),
        _Candidate("editorial.summary", editorial.summary, "opening", source_labels),
        _Candidate(
            "editorial.market_character",
            editorial.market_character,
            "market_character",
            source_labels,
        ),
        _Candidate(
            "editorial.core_judgment",
            editorial.core_judgment,
            "judgment",
            source_labels,
        ),
    ]
    liquidity_refs = tuple(
        dict.fromkeys(
            data_ref
            for section in editorial.sections
            if _is_liquidity_section(section)
            for data_ref in section.data_refs
        )
    )
    if editorial.liquidity_quality:
        candidates.append(
            _Candidate(
                "editorial.liquidity_quality",
                editorial.liquidity_quality,
                "liquidity",
                source_labels,
                liquidity_refs,
            )
        )
    if editorial.base_case:
        candidates.append(
            _Candidate(
                "editorial.base_case",
                editorial.base_case,
                "base_case",
                source_labels,
            )
        )
    if editorial.risk_case:
        candidates.append(
            _Candidate(
                "editorial.risk_case",
                editorial.risk_case,
                "risk_case",
                source_labels,
            )
        )
    candidates.extend(
        _Candidate(
            f"editorial.checkpoints.{index:02d}",
            text,
            "checkpoints",
            source_labels,
        )
        for index, text in enumerate(editorial.checkpoints, start=1)
    )
    for section_index, section in enumerate(editorial.sections, start=1):
        role = "liquidity" if _is_liquidity_section(section) else "context"
        base_path = f"editorial.sections.{section_index:02d}"
        candidates.append(
            _Candidate(
                base_path + ".title",
                section.title,
                role,
                source_labels,
                section.data_refs,
                optional=True,
            )
        )
        candidates.extend(
            _Candidate(
                base_path + f".lines.{line_index:02d}",
                text,
                role,
                source_labels,
                section.data_refs,
                optional=True,
            )
            for line_index, text in enumerate(section.lines, start=1)
        )
        if section.analyst_comment:
            candidates.append(
                _Candidate(
                    base_path + ".analyst_comment",
                    section.analyst_comment,
                    role,
                    source_labels,
                    section.data_refs,
                    optional=True,
                )
            )
    candidates.append(
        _Candidate(
            "editorial.disclosure",
            editorial.disclosure,
            "disclosure",
            source_labels,
        )
    )
    deduplicated: list[_Candidate] = []
    seen: set[str] = set()
    for candidate in candidates:
        if candidate.text not in seen:
            seen.add(candidate.text)
            deduplicated.append(candidate)
    return tuple(deduplicated)


def _select_long_candidates(
    candidates: tuple[_Candidate, ...],
) -> tuple[_Candidate, ...]:
    required = [candidate for candidate in candidates if not candidate.optional]
    optional = [candidate for candidate in candidates if candidate.optional]
    selected = list(required)
    if _estimate_candidates_seconds(selected) > _MAX_LONG_SECONDS:
        raise YouTubeContractError("youtube_content_out_of_bounds")
    context_added = False
    for candidate in optional:
        trial = [*selected, candidate]
        seconds = _estimate_candidates_seconds(trial)
        if seconds > _MAX_LONG_SECONDS:
            continue
        selected.append(candidate)
        context_added = context_added or candidate.role == "context"
        if seconds >= _MIN_LONG_SECONDS and (
            context_added or not any(item.role == "context" for item in optional)
        ):
            break
    selected.sort(
        key=lambda candidate: (
            _ROLE_ORDER[candidate.role],
            candidates.index(candidate),
        )
    )
    seconds = _estimate_candidates_seconds(selected)
    if seconds < _MIN_LONG_SECONDS:
        raise YouTubeContractError("insufficient_youtube_facts")
    if seconds > _MAX_LONG_SECONDS:
        raise YouTubeContractError("youtube_content_out_of_bounds")
    return tuple(selected)


def _estimate_candidates_seconds(candidates: list[_Candidate]) -> int:
    return sum(
        _estimated_seconds(chunk, _ROLE_TRANSITION[role])
        for role in _ROLE_ORDER
        for chunk in _chunks_for_role(candidates, role)
    )


def _chunks_for_role(
    candidates: list[_Candidate] | tuple[_Candidate, ...],
    role: str,
) -> tuple[tuple[_Candidate, ...], ...]:
    role_candidates = [candidate for candidate in candidates if candidate.role == role]
    chunks: list[list[_Candidate]] = []
    current: list[_Candidate] = []
    current_characters = 0
    for candidate in role_candidates:
        characters = _spoken_characters(candidate.text)
        if characters > _MAX_SEGMENT_CHARACTERS:
            raise YouTubeContractError("youtube_content_out_of_bounds")
        if current and (
            len(current) >= 20
            or current_characters + characters > _MAX_SEGMENT_CHARACTERS
        ):
            chunks.append(current)
            current = []
            current_characters = 0
        current.append(candidate)
        current_characters += characters
    if current:
        chunks.append(current)
    return tuple(tuple(chunk) for chunk in chunks)


def _build_long_script(
    selected: tuple[_Candidate, ...],
    fact_ids: dict[str, str],
) -> YouTubeScript:
    segments: list[YouTubeSegment] = []
    for role in _ROLE_ORDER:
        transition_id = _ROLE_TRANSITION[role]
        for chunk in _chunks_for_role(selected, role):
            segments.append(
                YouTubeSegment(
                    segment_id=f"long-{len(segments) + 1:03d}",
                    sequence=len(segments) + 1,
                    role=role,
                    fact_ids=tuple(fact_ids[item.source_path] for item in chunk),
                    transition_id=transition_id,
                    estimated_seconds=_estimated_seconds(chunk, transition_id),
                )
            )
    total = sum(segment.estimated_seconds for segment in segments)
    if not _MIN_LONG_SECONDS <= total <= _MAX_LONG_SECONDS:
        raise YouTubeContractError("youtube_duration_out_of_bounds")
    return YouTubeScript(estimated_seconds=total, segments=tuple(segments))


def _build_shorts_script(
    selected: tuple[_Candidate, ...],
    fact_ids: dict[str, str],
) -> YouTubeScript:
    preferred_roles = (
        "opening",
        "judgment",
        "liquidity",
        "checkpoints",
        "disclosure",
    )
    choices: list[_Candidate] = []
    for role in preferred_roles:
        role_items = [candidate for candidate in selected if candidate.role == role]
        if role_items:
            choices.append(role_items[-1] if role == "opening" else role_items[0])
    segments: list[YouTubeSegment] = []
    for candidate in choices:
        transition_id = (
            "short_hook"
            if not segments
            else "short_close"
            if candidate.role == "disclosure"
            else "short_bridge"
        )
        duration = _estimated_seconds((candidate,), transition_id)
        if sum(item.estimated_seconds for item in segments) + duration > _MAX_SHORTS_SECONDS:
            if candidate.role == "disclosure":
                while segments and (
                    sum(item.estimated_seconds for item in segments) + duration
                    > _MAX_SHORTS_SECONDS
                ):
                    segments.pop()
            else:
                continue
        segments.append(
            YouTubeSegment(
                segment_id=f"short-{len(segments) + 1:03d}",
                sequence=len(segments) + 1,
                role=candidate.role,
                fact_ids=(fact_ids[candidate.source_path],),
                transition_id=transition_id,
                estimated_seconds=duration,
            )
        )
    if not segments or segments[-1].role != "disclosure":
        raise YouTubeContractError("youtube_shorts_out_of_bounds")
    total = sum(segment.estimated_seconds for segment in segments)
    return YouTubeScript(estimated_seconds=total, segments=tuple(segments))


def _build_candidates(
    publication: PublicationPackage,
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    editorial = publication.editorial
    fragments = [
        editorial.market_character,
        *(section.title for section in editorial.sections),
        editorial.summary,
    ]
    titles: list[str] = [editorial.title]
    for fragment in fragments:
        candidate = f"{editorial.title} | {fragment}"
        if candidate not in titles and len(candidate) <= 180:
            titles.append(candidate)
        if len(titles) == 3:
            break
    thumbnails: list[str] = []
    for fragment in (editorial.title, *fragments, editorial.core_judgment):
        if fragment not in thumbnails and len(fragment) <= 60:
            thumbnails.append(fragment)
        if len(thumbnails) == 3:
            break
    if len(titles) != 3 or len(thumbnails) < 2:
        raise YouTubeContractError("youtube_content_out_of_bounds")
    return tuple(titles), tuple(thumbnails)


def _build_chapters(long_script: YouTubeScript) -> tuple[YouTubeChapter, ...]:
    chapters: list[YouTubeChapter] = []
    start_seconds = 0
    role_counts: dict[str, int] = {}
    for segment in long_script.segments:
        role_counts[segment.role] = role_counts.get(segment.role, 0) + 1
        suffix = (
            f" {role_counts[segment.role]}"
            if role_counts[segment.role] > 1
            else ""
        )
        chapters.append(
            YouTubeChapter(
                chapter_id=f"chapter-{len(chapters) + 1:03d}",
                sequence=len(chapters) + 1,
                start_seconds=start_seconds,
                timecode=format_youtube_timecode(start_seconds),
                title=_ROLE_CHAPTER[segment.role] + suffix,
                segment_ids=(segment.segment_id,),
            )
        )
        start_seconds += segment.estimated_seconds
    return tuple(chapters)


def _build_scenes(
    long_script: YouTubeScript,
    facts: tuple[YouTubeFact, ...],
) -> tuple[YouTubeSceneSuggestion, ...]:
    fact_map = {fact.fact_id: fact for fact in facts}
    category_by_role = {
        "opening": "market_board",
        "market_character": "market_board",
        "judgment": "neutral_background",
        "liquidity": "data_chart",
        "context": "industry_facility",
        "base_case": "neutral_background",
        "risk_case": "neutral_background",
        "checkpoints": "calendar",
        "disclosure": "source_card",
    }
    scenes: list[YouTubeSceneSuggestion] = []
    for segment in long_script.segments:
        data_refs = tuple(
            dict.fromkeys(
                data_ref
                for fact_id in segment.fact_ids
                for data_ref in fact_map[fact_id].data_refs
            )
        )[:20]
        scenes.append(
            YouTubeSceneSuggestion(
                scene_id=f"scene-{len(scenes) + 1:03d}",
                sequence=len(scenes) + 1,
                segment_id=segment.segment_id,
                broll_category=category_by_role[segment.role],
                chart_data_refs=data_refs,
            )
        )
    return tuple(scenes)


def _estimated_seconds(
    candidates: tuple[_Candidate, ...] | list[_Candidate],
    transition_id: str,
) -> int:
    characters = _spoken_characters(YOUTUBE_TRANSITIONS[transition_id]) + sum(
        _spoken_characters(candidate.text) for candidate in candidates
    )
    return max(1, ceil(characters / 4))


def _spoken_characters(text: str) -> int:
    return len("".join(text.split()))


def _is_liquidity_section(section: PublicationSection) -> bool:
    semantic_text = " ".join(
        (section.section_id, section.title, *section.data_refs)
    ).casefold()
    english_tokens = frozenset(_ENGLISH_TOKEN_PATTERN.findall(semantic_text))
    return any(term in semantic_text for term in _LIQUIDITY_TEXT_TERMS) or bool(
        english_tokens & _LIQUIDITY_ENGLISH_TOKENS
    )
