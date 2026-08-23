from __future__ import annotations

from typing import Final
import re

from .json_types import JsonObject, JsonValue


UNSUPPORTED_EVENT_CAUSALITY: Final = "unsupported_event_causality"
UNCONFIRMED_HEADLINE_NUMERIC_REPLAY: Final = (
    "unconfirmed_headline_numeric_replay"
)
UNSUPPORTED_AFTER_HOURS_NXT_STATE: Final = "unsupported_after_hours_nxt_state"
UNSUPPORTED_AFTER_HOURS_MACRO_STATE: Final = "unsupported_after_hours_macro_state"
UNSUPPORTED_AFTER_HOURS_FLOW_STATE: Final = "unsupported_after_hours_flow_state"
EVENT_MARKER_PATTERN: Final = re.compile(
    r"(?:공시|IR|실적|이벤트|뉴스|보도|헤드라인|보고서)",
    re.IGNORECASE,
)
CAUSAL_ASSERTION_PATTERN: Final = re.compile(
    r"(?:영향(?:을|이)?\s*(?:줬|주었|미쳤|끼쳤|주었다)|"
    r"견인(?:했|한|했다)|압박(?:했|한|했다)|주도(?:했|한|했다)|"
    r"끌어(?:올렸|내렸)|때문에)",
)
NUMBER_PATTERN: Final = re.compile(
    r"(?<![0-9A-Za-z가-힣])(\d+(?:[.,]\d+)?)"
    r"(?=\s|$|[·…,'\"%]|조|억|만|천|원|포인트)"
)
WORD_PATTERN: Final = re.compile(r"[A-Za-z가-힣]{2,}")
SENTENCE_SPLIT_PATTERN: Final = re.compile(r"(?<=[.!?])\s+|[\n]+")
COMMON_HEADLINE_STEMS: Final = {
    "국내",
    "뉴스",
    "단계",
    "마감",
    "시장",
    "오늘",
    "일부",
    "종합",
    "지수",
    "확인",
}
COMMON_CAUSAL_TOKENS: Final = {
    "공시",
    "뉴스",
    "보고서",
    "시장",
    "영향",
    "이벤트",
    "오늘",
    "확인",
}
AFTER_HOURS_OBSERVATION_MARKERS: Final = (
    "확인",
    "검증",
    "관찰",
    "모니터링",
    "체크",
    "여부",
)
AFTER_HOURS_STATE_MARKERS: Final = (
    "제한적",
    "미미",
    "급증",
    "확대",
    "상승",
    "하락",
    "강세",
    "약세",
    "집중",
    "존재",
    "안정",
    "둔화",
    "완화",
)


def final_source_guard_issue_codes(
    *,
    final_briefing: JsonObject | None,
    structured_briefing: JsonObject,
    evidence_pack: JsonObject,
) -> list[str]:
    if not final_briefing:
        return []
    text = _final_text(final_briefing)
    codes: list[str] = []
    if _has_unsupported_event_causality(text, structured_briefing):
        codes.append(UNSUPPORTED_EVENT_CAUSALITY)
    if _has_unconfirmed_headline_numeric_replay(text, evidence_pack):
        codes.append(UNCONFIRMED_HEADLINE_NUMERIC_REPLAY)
    if structured_briefing.get("briefing_type") == "after_hours_briefing":
        if (
            not _has_after_hours_topic_evidence(evidence_pack, topic="flow")
            and _has_unsupported_after_hours_state(text, topic="flow")
        ):
            codes.append(UNSUPPORTED_AFTER_HOURS_FLOW_STATE)
        if (
            not _has_after_hours_topic_evidence(evidence_pack, topic="nxt")
            and _has_unsupported_after_hours_state(text, topic="nxt")
        ):
            codes.append(UNSUPPORTED_AFTER_HOURS_NXT_STATE)
        if (
            not _has_after_hours_topic_evidence(evidence_pack, topic="macro")
            and _has_unsupported_after_hours_state(text, topic="macro")
        ):
            codes.append(UNSUPPORTED_AFTER_HOURS_MACRO_STATE)
    return sorted(codes)


def _has_unsupported_event_causality(
    text: str,
    structured_briefing: JsonObject,
) -> bool:
    supported_statements = _supported_causal_statements(structured_briefing)
    for sentence in _sentences(text):
        if not EVENT_MARKER_PATTERN.search(sentence):
            continue
        if not CAUSAL_ASSERTION_PATTERN.search(sentence):
            continue
        if not _causality_supported(sentence, supported_statements):
            return True
    return False


def _supported_causal_statements(structured_briefing: JsonObject) -> list[str]:
    statements: list[str] = []
    for item in _dict_items(structured_briefing.get("judgment_refs")):
        statement = str(item.get("statement", "")).strip()
        if statement:
            statements.append(statement)
    return statements


def _causality_supported(sentence: str, statements: list[str]) -> bool:
    sentence_tokens = _identity_tokens(sentence)
    for statement in statements:
        shared_tokens = sentence_tokens.intersection(_identity_tokens(statement))
        if len(shared_tokens) < 2:
            continue
        if any(token not in COMMON_CAUSAL_TOKENS for token in shared_tokens):
            return True
    return False


def _has_unconfirmed_headline_numeric_replay(
    text: str,
    evidence_pack: JsonObject,
) -> bool:
    sentences = _sentences(text)
    for event in _dict_items(evidence_pack.get("needs_confirmation")):
        headline = str(event.get("headline", "")).strip()
        headline_numbers = set(NUMBER_PATTERN.findall(headline))
        if not headline_numbers:
            continue
        headline_stems = _identity_stems(headline)
        for sentence in sentences:
            if not headline_numbers.intersection(NUMBER_PATTERN.findall(sentence)):
                continue
            shared_stems = headline_stems.intersection(_identity_stems(sentence))
            if len(shared_stems) < 2:
                continue
            if any(stem not in COMMON_HEADLINE_STEMS for stem in shared_stems):
                return True
    return False


def _has_unsupported_after_hours_state(text: str, *, topic: str) -> bool:
    if topic == "flow":
        topic_markers = (
            "수급",
            "외국인",
            "기관",
            "프로그램 매매",
            "유동성",
            "자금 이동",
            "자금 흐름",
        )
    elif topic == "nxt":
        topic_markers = ("NXT", "애프터마켓", "시간외 거래")
    elif topic == "macro":
        topic_markers = (
            "미국 선물",
            "국채 금리",
            "금리",
            "환율",
            "달러",
            "원자재",
            "유가",
        )
    else:
        return False
    for sentence in _sentences(text):
        if not any(marker in sentence for marker in topic_markers):
            continue
        if any(marker in sentence for marker in AFTER_HOURS_OBSERVATION_MARKERS):
            continue
        if re.search(r"(?:하면|되면|약해지면|경우)", sentence):
            continue
        if any(marker in sentence for marker in AFTER_HOURS_STATE_MARKERS):
            return True
        if topic == "macro" and "영향" in sentence and "제한" in sentence:
            return True
    return False


def _has_after_hours_topic_evidence(
    evidence_pack: JsonObject,
    *,
    topic: str,
) -> bool:
    if topic == "flow":
        ref_markers = (
            "raw_data.liquidity_snapshot.",
            "raw_data.etf_flows.",
        )
        text_markers = (
            "수급",
            "외국인",
            "기관",
            "프로그램 매매",
            "유동성",
            "자금 이동",
            "자금 흐름",
        )
    elif topic == "nxt":
        ref_markers = ("raw_data.after_hours_snapshot.",)
        text_markers = ("NXT", "애프터마켓", "시간외 거래")
    elif topic == "macro":
        ref_markers = ("raw_data.macro_snapshot.",)
        text_markers = (
            "미국 선물",
            "국채 금리",
            "환율",
            "달러",
            "원자재",
            "유가",
        )
    else:
        return False
    for fact in _dict_items(evidence_pack.get("verified_facts")):
        if any(
            str(data_ref).startswith(marker)
            for data_ref in _string_items(fact.get("data_refs"))
            for marker in ref_markers
        ):
            return True
        if any(marker in str(fact.get("text", "")) for marker in text_markers):
            return True
    for event in _dict_items(evidence_pack.get("confirmed_events")):
        if str(event.get("verification_status", "")) != "confirmed":
            continue
        if any(marker in str(event.get("headline", "")) for marker in text_markers):
            return True
    return False


def _identity_tokens(text: str) -> set[str]:
    return {
        token.lower()
        for token in WORD_PATTERN.findall(text)
        if token not in {"공식", "확인", "시장", "오늘", "구조"}
    }


def _identity_stems(text: str) -> set[str]:
    return {
        token.lower() if len(token) <= 2 else token[:2].lower()
        for token in WORD_PATTERN.findall(text)
    }


def _final_text(final_briefing: JsonObject) -> str:
    parts = final_briefing.get("parts")
    if not isinstance(parts, list):
        return ""
    return "\n".join(part for part in parts if isinstance(part, str))


def _sentences(text: str) -> list[str]:
    return [part.strip() for part in SENTENCE_SPLIT_PATTERN.split(text) if part.strip()]


def _dict_items(value: JsonValue) -> list[JsonObject]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]


def _string_items(value: JsonValue) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, str)]
