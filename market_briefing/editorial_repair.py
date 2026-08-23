from __future__ import annotations

import copy
import re
from typing import Any


_SENTENCE_BOUNDARY = re.compile(r"(?<=[.!?])\s+")
_PARAGRAPH_BOUNDARY = re.compile(r"\n\s*\n")
_WHITESPACE = re.compile(r"\s+")


def clean_analysis_editorial_content(analysis: dict[str, Any]) -> dict[str, Any]:
    cleaned = copy.deepcopy(analysis)
    analyst_take = cleaned.get("analyst_take")
    if isinstance(analyst_take, dict):
        for key, value in analyst_take.items():
            if isinstance(value, str):
                analyst_take[key] = remove_exact_duplicate_sentences(value)
            if isinstance(value, list):
                analyst_take[key] = [
                    remove_exact_duplicate_sentences(item)
                    if isinstance(item, str)
                    else item
                    for item in value
                ]

    narrative_blocks = cleaned.get("narrative_blocks")
    if isinstance(narrative_blocks, list):
        for block in narrative_blocks:
            if not isinstance(block, dict):
                continue
            text = block.get("text")
            if isinstance(text, str):
                block["text"] = remove_exact_duplicate_sentences(text)
    return cleaned


def clean_structured_editorial_content(
    structured_briefing: dict[str, Any],
) -> dict[str, Any]:
    cleaned = copy.deepcopy(structured_briefing)
    for key in ("one_line", "market_character"):
        value = cleaned.get(key)
        if isinstance(value, str):
            cleaned[key] = remove_exact_duplicate_sentences(value)

    analyst_take = cleaned.get("analyst_take")
    if isinstance(analyst_take, dict):
        for key, value in analyst_take.items():
            if isinstance(value, str):
                analyst_take[key] = remove_exact_duplicate_sentences(value)

    narrative_blocks = cleaned.get("narrative_blocks")
    if isinstance(narrative_blocks, list):
        for block in narrative_blocks:
            if isinstance(block, dict) and isinstance(block.get("text"), str):
                block["text"] = remove_exact_duplicate_sentences(block["text"])

    for key in ("summary_bullets", "risk_notes"):
        values = cleaned.get(key)
        if isinstance(values, list):
            cleaned[key] = [
                remove_exact_duplicate_sentences(value)
                if isinstance(value, str)
                else value
                for value in values
            ]

    telegram = cleaned.get("telegram")
    if isinstance(telegram, dict) and isinstance(telegram.get("parts"), list):
        telegram["parts"] = [
            remove_exact_duplicate_sentences(part)
            if isinstance(part, str)
            else part
            for part in telegram["parts"]
        ]
    return cleaned


def analysis_content_changed(
    original: dict[str, Any],
    repaired: dict[str, Any],
) -> bool:
    return _content_view(original) != _content_view(repaired)


def editorial_repair_requested(analyst_review: dict[str, Any]) -> bool:
    editorial_markers = ("REPETIT", "TEMPLATE", "TRUNCAT")
    return any(
        any(marker in str(code).upper() for marker in editorial_markers)
        for code in analyst_review.get("issue_codes", [])
    )


def repair_content_is_effective(
    analyst_review: dict[str, Any],
    original: dict[str, Any],
    repaired: dict[str, Any],
) -> bool:
    return (
        not editorial_repair_requested(analyst_review)
        or analysis_content_changed(original, repaired)
    )


def remove_exact_duplicate_sentences(text: str) -> str:
    paragraphs = _PARAGRAPH_BOUNDARY.split(text.strip())
    sentences = [
        sentence
        for paragraph in paragraphs
        for sentence in _SENTENCE_BOUNDARY.split(paragraph.strip())
        if sentence.strip()
    ]
    if len(sentences) < 2:
        return text

    seen: set[str] = set()
    cleaned_paragraphs: list[str] = []
    kept_count = 0
    for paragraph in paragraphs:
        kept: list[str] = []
        for sentence in _SENTENCE_BOUNDARY.split(paragraph.strip()):
            key = _WHITESPACE.sub(" ", sentence.strip())
            if not key or key in seen:
                continue
            seen.add(key)
            kept.append(sentence.strip())
        if kept:
            cleaned_paragraphs.append(" ".join(kept))
            kept_count += len(kept)
    if kept_count == len(sentences):
        return text
    return "\n\n".join(cleaned_paragraphs)


def structured_has_exact_duplicate_sentences(
    structured_briefing: dict[str, Any],
) -> bool:
    for text in _structured_text_values(structured_briefing):
        sentences = _SENTENCE_BOUNDARY.split(text.strip())
        normalized = [
            _WHITESPACE.sub(" ", sentence.strip())
            for sentence in sentences
            if sentence.strip()
        ]
        if len(normalized) != len(set(normalized)):
            return True
    return False


def _content_view(analysis: dict[str, Any]) -> dict[str, Any]:
    return {
        key: value
        for key, value in analysis.items()
        if key != "analysis_flags"
    }


def _structured_text_values(
    structured_briefing: dict[str, Any],
) -> list[str]:
    values: list[str] = []
    for key in ("one_line", "market_character"):
        value = structured_briefing.get(key)
        if isinstance(value, str):
            values.append(value)

    analyst_take = structured_briefing.get("analyst_take")
    if isinstance(analyst_take, dict):
        values.extend(value for value in analyst_take.values() if isinstance(value, str))

    narrative_blocks = structured_briefing.get("narrative_blocks")
    if isinstance(narrative_blocks, list):
        values.extend(
            str(block.get("text", ""))
            for block in narrative_blocks
            if isinstance(block, dict)
        )

    for key in ("summary_bullets", "risk_notes"):
        items = structured_briefing.get(key)
        if isinstance(items, list):
            values.extend(item for item in items if isinstance(item, str))

    telegram = structured_briefing.get("telegram")
    if isinstance(telegram, dict):
        parts = telegram.get("parts")
        if isinstance(parts, list):
            values.extend(part for part in parts if isinstance(part, str))
    return values
