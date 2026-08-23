from __future__ import annotations

from dataclasses import dataclass
from typing import Final
import re

from .json_types import JsonObject, JsonValue


FLOW_AXES: Final = {
    "foreign_flow": ("외국인",),
    "institution_flow": ("기관",),
    "individual_flow": ("개인",),
    "financial_investment_flow": ("금융투자", "증권사"),
    "fund_flow": ("기금", "연기금"),
    "program_trade": ("프로그램",),
    "etf_theme_flows": ("ETF", "테마"),
}
DIRECTION_PATTERN: Final = r"(?:순매수|순매도|매수|매도|순유입|순유출|유입|유출)"
NON_DIRECTION_ASSERTION_PATTERN: Final = (
    r"(?:자금\s*(?:유입|유출|집중)|"
    r"수급\s*(?:유입|유출|이탈)|"
    r"(?:유입|유출|집중|편중)(?:됐|되|한|이|을)|"
    r"(?:방어|지지)(?:했|한|하는|됐다|되며)|"
    r"압력(?:이|을|은))"
)
FORWARD_CONDITIONAL_PATTERN: Final = re.compile(
    r"^.{0,8}(?:하면|되면|이어지면|이어질\s*경우|전환되면|전환될\s*경우|"
    r"약해지면|약해질\s*경우)"
)
IDENTITY_STOP_PREFIXES: Final = (
    "ETF",
    "테마",
    "흐름",
    "순매수",
    "순매도",
    "순유입",
    "순유출",
    "방향",
)


@dataclass(frozen=True, slots=True)
class FlowEvidence:
    data_ref: str
    value: float
    fact_text: str


@dataclass(frozen=True, slots=True)
class FlowClaim:
    direction: str
    market: str | None


def has_unsupported_liquidity_direction(
    text: str,
    evidence_pack: JsonObject,
) -> bool:
    """Return true when a closing flow claim lacks or opposes verified facts."""

    for axis, labels in FLOW_AXES.items():
        prefix = f"raw_data.liquidity_snapshot.{axis}."
        evidence = _flow_evidence(evidence_pack, prefix)
        sentence_pattern = r"[.!?\n,;]+" if axis == "etf_theme_flows" else r"[.!?\n;]+"
        for sentence in re.split(sentence_pattern, text):
            if not any(label in sentence for label in labels):
                continue
            claims = _direction_claims(sentence, labels)
            asserted = bool(claims) or _has_non_direction_assertion(
                sentence,
                labels,
            )
            if not asserted:
                continue
            if not evidence:
                return True
            if not claims:
                continue
            for claim in claims:
                relevant = _relevant_evidence(
                    axis,
                    sentence,
                    claim.market,
                    evidence,
                )
                verified_direction = _evidence_direction(relevant)
                if verified_direction not in {"buy", "sell"}:
                    return True
                if claim.direction != verified_direction:
                    return True
    return False


def _flow_evidence(
    evidence_pack: JsonObject,
    data_ref_prefix: str,
) -> list[FlowEvidence]:
    evidence: list[FlowEvidence] = []
    for fact in _fact_dicts(evidence_pack.get("verified_facts")):
        data_refs = _string_items(fact.get("data_refs"))
        numeric_values = _numeric_items(fact.get("numeric_values"))
        fact_text = str(fact.get("text", ""))
        for index, data_ref in enumerate(data_refs):
            if not data_ref.startswith(data_ref_prefix) or index >= len(numeric_values):
                continue
            evidence.append(
                FlowEvidence(
                    data_ref=data_ref,
                    value=float(numeric_values[index]),
                    fact_text=fact_text,
                )
            )
    return evidence


def _evidence_direction(evidence: list[FlowEvidence]) -> str:
    if evidence and all(item.value > 0 for item in evidence):
        return "buy"
    if evidence and all(item.value < 0 for item in evidence):
        return "sell"
    return "mixed"


def _has_non_direction_assertion(
    sentence: str,
    labels: tuple[str, ...],
) -> bool:
    for label in labels:
        escaped_label = re.escape(label)
        patterns = (
            rf"{escaped_label}[^,;]{{0,60}}{NON_DIRECTION_ASSERTION_PATTERN}",
            rf"{NON_DIRECTION_ASSERTION_PATTERN}[^,;]{{0,60}}{escaped_label}",
        )
        if any(re.search(pattern, sentence) for pattern in patterns):
            return True
    return False


def _direction_claims(
    sentence: str,
    labels: tuple[str, ...],
) -> list[FlowClaim]:
    claims: list[FlowClaim] = []
    label_occurrences = _label_occurrences(sentence)
    if not label_occurrences:
        return claims
    market_occurrences = _market_occurrences(sentence)
    for match in re.finditer(DIRECTION_PATTERN, sentence):
        if _is_forward_conditional(sentence, match.end()):
            continue
        direction_center = (match.start() + match.end()) / 2
        nearest = min(
            label_occurrences,
            key=lambda item: abs(direction_center - ((item[0] + item[1]) / 2)),
        )
        if nearest[2] not in labels:
            continue
        direction = match.group(0)
        claims.append(
            FlowClaim(
                direction=(
                    "sell" if "매도" in direction or "유출" in direction else "buy"
                ),
                market=_market_for_claim(direction_center, market_occurrences),
            )
        )
    return claims


def _label_occurrences(sentence: str) -> list[tuple[int, int, str]]:
    occurrences: list[tuple[int, int, str]] = []
    for axis_labels in FLOW_AXES.values():
        for label in axis_labels:
            occurrences.extend(
                (match.start(), match.end(), label)
                for match in re.finditer(re.escape(label), sentence)
            )
    return occurrences


def _market_occurrences(sentence: str) -> list[tuple[int, int, str]]:
    return [
        (match.start(), match.end(), match.group(0))
        for match in re.finditer(r"KOSPI|KOSDAQ", sentence)
    ]


def _market_for_claim(
    direction_center: float,
    occurrences: list[tuple[int, int, str]],
) -> str | None:
    markets = {item[2] for item in occurrences}
    if len(markets) == 1:
        return next(iter(markets))
    if not occurrences:
        return None
    preceding = [item for item in occurrences if item[1] <= direction_center]
    if preceding:
        return max(preceding, key=lambda item: item[1])[2]
    nearest = min(
        occurrences,
        key=lambda item: abs(direction_center - ((item[0] + item[1]) / 2)),
    )
    return nearest[2]


def _is_forward_conditional(sentence: str, direction_end: int) -> bool:
    return bool(FORWARD_CONDITIONAL_PATTERN.search(sentence[direction_end : direction_end + 20]))


def _relevant_evidence(
    axis: str,
    sentence: str,
    market: str | None,
    evidence: list[FlowEvidence],
) -> list[FlowEvidence]:
    if axis == "etf_theme_flows":
        matched = [
            item
            for item in evidence
            if any(token in sentence for token in _identity_tokens(item.fact_text))
        ]
        return matched or evidence
    if market == "KOSPI":
        return [item for item in evidence if ".kospi_" in item.data_ref]
    if market == "KOSDAQ":
        return [item for item in evidence if ".kosdaq_" in item.data_ref]
    return evidence


def _identity_tokens(text: str) -> list[str]:
    return [
        token
        for token in re.findall(r"[A-Za-z0-9가-힣]+", text)
        if len(token) >= 2
        and not any(token.startswith(prefix) for prefix in IDENTITY_STOP_PREFIXES)
    ]


def _fact_dicts(value: JsonValue) -> list[JsonObject]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]


def _string_items(value: JsonValue) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, str)]


def _numeric_items(value: JsonValue) -> list[int | float]:
    if not isinstance(value, list):
        return []
    return [
        item
        for item in value
        if isinstance(item, (int, float)) and not isinstance(item, bool)
    ]
