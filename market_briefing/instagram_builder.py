from __future__ import annotations

import re

from pydantic import ValidationError

from .instagram_models import (
    InstagramCard,
    InstagramContractError,
    InstagramEditorial,
    InstagramPackage,
    canonical_instagram_hash,
    validate_instagram_eligibility,
)
from .publication_models import PublicationPackage, PublicationSection
from .publication_safety import validate_publication_text


_DISCLOSURE = "이 자료는 투자 판단을 위한 정보이며 투자 권유가 아닙니다."
_HASHTAGS = {
    "weekly_strategy_report": (
        "#MarketSignalNote",
        "#주간전략",
        "#시장브리핑",
        "#수급",
        "#투자정보",
    ),
    "monthly_strategy_report": (
        "#MarketSignalNote",
        "#월간전략",
        "#시장브리핑",
        "#수급",
        "#투자정보",
    ),
}
_EYEBROWS = {
    "weekly_strategy_report": "WEEKLY STRATEGY",
    "monthly_strategy_report": "MONTHLY STRATEGY",
}
_LIQUIDITY_TEXT_TERMS = ("수급", "거래대금", "프로그램")
_LIQUIDITY_ENGLISH_TOKENS = frozenset(
    ("liquidity", "flow", "turnover", "program")
)
_CONTEXT_TEXT_TERMS = (
    "산업",
    "업종",
    "이벤트",
    "정책",
    "공급망",
    "설비투자",
    "실적",
)
_CONTEXT_ENGLISH_TOKENS = frozenset(
    (
        "capex",
        "event",
        "industry",
        "sector",
        "supply",
        "chain",
        "earnings",
        "policy",
    )
)
_ENGLISH_TOKEN_PATTERN = re.compile(r"[a-z0-9]+")


def build_instagram_package(
    publication: PublicationPackage,
    *,
    renderer_version: str = "instagram-renderer.v1",
) -> InstagramPackage:
    validate_instagram_eligibility(publication)
    source_labels = tuple(
        dict.fromkeys(source.label for source in publication.editorial.sources)
    )[:8]
    cards = _build_cards(publication, source_labels)
    caption = _build_caption(publication, source_labels)
    texts = [
        caption,
        _DISCLOSURE,
        *(
            value
            for card in cards
            for value in (
                card.eyebrow,
                card.title,
                card.body,
                card.alt_text,
                *card.bullets,
                *card.source_labels,
            )
        ),
    ]
    for text in texts:
        validate_publication_text(text)
    try:
        seed = InstagramPackage(
            schema_version="instagram_package.v1",
            base_identity=publication.identity,
            renderer_version=renderer_version,
            layouts=("4x5", "1x1", "9x16"),
            editorial=InstagramEditorial(
                cards=cards,
                caption=caption,
                hashtags=_HASHTAGS[publication.identity.briefing_type],
                disclosure=_DISCLOSURE,
            ),
            package_hash="0" * 64,
        )
    except ValidationError as exc:
        raise InstagramContractError(
            "instagram_content_out_of_bounds"
        ) from exc
    return seed.model_copy(
        update={"package_hash": canonical_instagram_hash(seed)}
    )


def _build_cards(
    publication: PublicationPackage,
    source_labels: tuple[str, ...],
) -> tuple[InstagramCard, ...]:
    editorial = publication.editorial
    cards: list[InstagramCard] = [
        _card(
            sequence=1,
            card_id="cover",
            role="cover",
            eyebrow=_EYEBROWS[publication.identity.briefing_type],
            title=editorial.title,
            body="\n".join((editorial.market_character, editorial.summary)),
            bullets=(),
            source_labels=source_labels,
        ),
        _card(
            sequence=2,
            card_id="judgment",
            role="judgment",
            eyebrow="CORE JUDGMENT",
            title="핵심 판단",
            body=editorial.core_judgment,
            bullets=(),
            source_labels=source_labels,
        ),
    ]
    liquidity_section = _select_liquidity_section(editorial.sections)
    liquidity_body = editorial.liquidity_quality or liquidity_section.lines[0]
    liquidity_bullets = list(
        liquidity_section.lines
        if editorial.liquidity_quality
        else liquidity_section.lines[1:]
    )
    if liquidity_section.analyst_comment:
        liquidity_bullets.append(liquidity_section.analyst_comment)
    cards.append(
        _card(
            sequence=3,
            card_id="liquidity",
            role="liquidity",
            eyebrow="LIQUIDITY & FLOW",
            title=liquidity_section.title,
            body=liquidity_body,
            bullets=tuple(liquidity_bullets[:5]),
            source_labels=source_labels,
        )
    )
    context_section = _select_context_section(
        editorial.sections,
        liquidity_section,
    )
    if context_section is not None:
        section = context_section
        bullets = list(section.lines[1:])
        if section.analyst_comment:
            bullets.append(section.analyst_comment)
        cards.append(
            _card(
                sequence=4,
                card_id="context",
                role="context",
                eyebrow="INDUSTRY & EVENTS",
                title=section.title,
                body=section.lines[0],
                bullets=tuple(bullets[:5]),
                source_labels=source_labels,
            )
        )
    cards.append(
        _card(
            sequence=len(cards) + 1,
            card_id="checkpoints",
            role="checkpoints",
            eyebrow="NEXT CHECKPOINTS",
            title="다음 체크포인트",
            body=_DISCLOSURE,
            bullets=editorial.checkpoints[:5],
            source_labels=source_labels,
        )
    )
    return tuple(cards)


def _select_liquidity_section(
    sections: tuple[PublicationSection, ...],
) -> PublicationSection:
    for section in sections:
        if _matches_section_semantics(
            section,
            text_terms=_LIQUIDITY_TEXT_TERMS,
            english_tokens=_LIQUIDITY_ENGLISH_TOKENS,
        ):
            return section
    return sections[0]


def _select_context_section(
    sections: tuple[PublicationSection, ...],
    liquidity_section: PublicationSection,
) -> PublicationSection | None:
    candidates = tuple(
        section for section in sections if section is not liquidity_section
    )
    for section in candidates:
        if _matches_section_semantics(
            section,
            text_terms=_CONTEXT_TEXT_TERMS,
            english_tokens=_CONTEXT_ENGLISH_TOKENS,
        ):
            return section
    return candidates[0] if candidates else None


def _matches_section_semantics(
    section: PublicationSection,
    *,
    text_terms: tuple[str, ...],
    english_tokens: frozenset[str],
) -> bool:
    semantic_text = " ".join(
        (section.section_id, section.title, *section.data_refs)
    ).casefold()
    section_tokens = frozenset(_ENGLISH_TOKEN_PATTERN.findall(semantic_text))
    return any(term in semantic_text for term in text_terms) or not (
        section_tokens.isdisjoint(english_tokens)
    )


def _card(
    *,
    sequence: int,
    card_id: str,
    role: str,
    eyebrow: str,
    title: str,
    body: str,
    bullets: tuple[str, ...],
    source_labels: tuple[str, ...],
) -> InstagramCard:
    source_text = " · ".join(source_labels) or "내부 검증 근거"
    alt_text = " ".join(
        (
            eyebrow,
            title,
            body,
            *bullets,
            "FACTS LOCKED",
            source_text,
            "투자 권유 아님",
        )
    ).strip()
    try:
        return InstagramCard(
            card_id=card_id,
            sequence=sequence,
            role=role,
            eyebrow=eyebrow,
            title=title,
            body=body,
            bullets=bullets,
            source_labels=source_labels,
            alt_text=alt_text,
        )
    except ValidationError as exc:
        raise InstagramContractError(
            "instagram_content_out_of_bounds"
        ) from exc


def _build_caption(
    publication: PublicationPackage,
    source_labels: tuple[str, ...],
) -> str:
    editorial = publication.editorial
    source_text = ", ".join(source_labels) or "내부 검증 근거"
    lines = [
        editorial.title,
        "",
        editorial.summary,
        editorial.core_judgment,
    ]
    if editorial.checkpoints:
        lines.extend(("", "다음 체크포인트", *editorial.checkpoints[:5]))
    lines.extend(("", f"출처: {source_text}", _DISCLOSURE))
    return "\n".join(lines)
