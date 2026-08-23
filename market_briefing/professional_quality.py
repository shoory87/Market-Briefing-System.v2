from __future__ import annotations

from dataclasses import dataclass
from typing import Any


PROFESSIONAL_RUBRIC_VERSION = "professional_quality.v1"
PROFESSIONAL_QUALITY_THRESHOLD = 88
WEAK_CHECKPOINT_MARKERS = (
    "확인 필요",
    "데이터 없음",
    "자료 없음",
    "확인 불가",
    "데이터 공백",
    "수급 데이터 공백",
    "수집 제한",
    "데이터 제한",
    "확정 데이터",
    "검증해야 합니다",
    "확정 데이터를 검증",
    "지지선",
    "추격 매수",
    "현금 비중",
    "포트폴리오 비중",
)


@dataclass(frozen=True)
class DimensionResult:
    code: str
    label: str
    max_points: int
    score: int
    rationale: str
    issue_code: str | None = None

    def as_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "code": self.code,
            "label": self.label,
            "max_points": self.max_points,
            "score": self.score,
            "rationale": self.rationale,
        }
        if self.issue_code:
            data["issue_code"] = self.issue_code
        return data


def evaluate_professional_quality(
    structured_briefing: dict[str, Any],
    evidence_pack: dict[str, Any],
) -> dict[str, Any]:
    """Evaluate whether a briefing reads like professional analyst work.

    This score is intentionally separate from the safety Quality Gate. The
    safety gate blocks prohibited output; this rubric measures judgment depth.
    """

    dimensions = [
        _purpose_fit(structured_briefing),
        _conclusion_clarity(structured_briefing),
        _liquidity_interpretation(structured_briefing, evidence_pack),
        _turnover_program_etf(structured_briefing, evidence_pack),
        _industry_linkage(structured_briefing, evidence_pack),
        _market_character(structured_briefing),
        _risk_balance(structured_briefing),
        _source_handling(structured_briefing),
        _telegram_readability(structured_briefing),
        _prohibited_language_absent(structured_briefing),
    ]
    base_score = sum(item.score for item in dimensions)
    issue_codes = _issue_codes_without_threshold(
        structured_briefing,
        evidence_pack,
        dimensions,
    )
    score = max(0, min(100, base_score - _issue_penalty(issue_codes)))
    if score < PROFESSIONAL_QUALITY_THRESHOLD:
        issue_codes.append("professional_quality_below_threshold")
    issue_codes = sorted({code for code in issue_codes if code})
    rewrite_targets = _rewrite_targets(issue_codes)
    evidence_trace = _evidence_trace(structured_briefing, evidence_pack)

    return {
        "rubric_version": PROFESSIONAL_RUBRIC_VERSION,
        "threshold": PROFESSIONAL_QUALITY_THRESHOLD,
        "score": max(0, min(100, score)),
        "passed": score >= PROFESSIONAL_QUALITY_THRESHOLD and not issue_codes,
        "dimensions": [item.as_dict() for item in dimensions],
        "issue_codes": issue_codes,
        "rewrite_targets": rewrite_targets,
        "evidence_trace": evidence_trace,
        "reviewer_contract": "schemas/analyst-review.schema.json",
    }


def professional_issue_messages() -> dict[str, str]:
    return {
        "professional_quality_below_threshold": "전문 애널리스트 품질 점수가 운영 기준보다 낮다.",
        "purpose_mismatch": "브리핑 목적과 실제 문장 초점이 맞지 않는다.",
        "weak_core_conclusion": "초반 핵심 판단이 선명하지 않다.",
        "no_liquidity_quality_view": "수급의 질에 대한 판단이 부족하다.",
        "no_turnover_view": "거래대금 위치 해석이 부족하다.",
        "no_program_trade_view": "프로그램 매매 해석이 부족하다.",
        "weak_industry_linkage": "산업·공급망·CAPEX 연결이 약하다.",
        "no_market_character": "오늘 시장 성격 규정이 약하거나 일반적이다.",
        "weak_analyst_take": "전문가 판단이 단순 요약에 가깝다.",
        "generic_risk_comment": "리스크 문장이 일반론에 머문다.",
        "missing_judgment_refs": "핵심 판단과 근거 데이터의 연결이 부족하다.",
        "low_telegram_density": "Telegram 문장의 정보 밀도가 낮다.",
        "prohibited_expression_risk": "투자 추천으로 오해될 수 있는 표현 위험이 있다.",
        "news_summary_dominant": "뉴스 요약 비중이 수급 해석보다 크다.",
        "weak_evidence_to_judgment": "근거 데이터에서 판단으로 이어지는 연결이 약하다.",
        "template_like_output": "고정 템플릿처럼 보이는 출력이다.",
        "repeated_section_pattern": "섹션별 문장 구조 반복이 감지되었다.",
        "weak_checkpoints": "오후 또는 마감까지 확인할 포인트가 구체적이지 않다.",
        "no_morning_flow_persistence": "오전 시나리오 유효성 검증이 부족하다.",
        "no_turnover_expansion_view": "오후 거래대금 확산·둔화 판단이 부족하다.",
        "no_overnight_to_korea_link": "장전 해외 변수와 한국장 출발 방향 연결이 부족하다.",
        "no_opening_30min_check": "한국장 첫 30분 체크포인트가 부족하다.",
        "no_what_matters_tomorrow": "다음 거래일 핵심 체크포인트가 부족하다.",
        "no_base_case": "장마감 이후 기본 시나리오가 부족하다.",
        "no_weekend_to_monday_link": "주말 변수와 월요일 장전 판단의 연결이 부족하다.",
        "no_global_risk_view": "글로벌 변수와 지정학 리스크 해석이 부족하다.",
        "no_monday_opening_checkpoints": "월요일 장전 체크포인트가 부족하다.",
        "no_weekly_market_structure": "주간 시장 구조 해석이 부족하다.",
        "no_sector_rotation_summary": "주간 섹터 로테이션 정리가 부족하다.",
        "no_next_week_priority": "다음 주 투자 우선순위 정리가 부족하다.",
        "no_next_week_checkpoints": "다음 주 체크포인트가 부족하다.",
        "no_monthly_market_structure": "월간 시장 구조 해석이 부족하다.",
        "no_industry_cycle_view": "산업 사이클 해석이 부족하다.",
        "no_capital_flow_view": "월간 자금 흐름 해석이 부족하다.",
        "no_next_month_priority": "다음 달 투자 우선순위 정리가 부족하다.",
        "no_next_month_checkpoints": "다음 달 체크포인트가 부족하다.",
        "no_after_hours_trigger": "시간외 발송 트리거 해석이 부족하다.",
        "no_next_day_strategy_change": "내일 전략 변화 판단이 부족하다.",
        "no_nxt_after_market_view": "NXT 시간외 거래 해석이 부족하다.",
        "no_overnight_risk_view": "오버나이트 리스크 해석이 부족하다.",
        "no_next_day_checkpoints": "다음 거래일 체크포인트가 부족하다.",
        "no_afternoon_flow_persistence": "오후장중 수급 지속성 판단이 부족하다.",
        "no_program_trade_shift": "장마감 전 프로그램 매매 변화 판단이 부족하다.",
        "no_sector_leadership_status": "장마감 전 주도 섹터 지속성 판단이 부족하다.",
    }


def _purpose_fit(structured: dict[str, Any]) -> DimensionResult:
    text = _text_for_keys(structured, ("purpose", "reader_question", "one_line"))
    briefing_type = str(structured.get("briefing_type", ""))
    required_by_type = {
        "morning_briefing": ("장전", "출발", "수급", "거래대금"),
        "morning_intraday_briefing": ("장중", "수급", "거래대금"),
        "afternoon_briefing": ("오전", "오후", "수급", "거래대금"),
        "afternoon_intraday_briefing": ("장중", "마감", "수급", "거래대금"),
        "closing_briefing": ("마감", "다음 거래일", "수급", "거래대금"),
        "weekend_news_briefing": ("주말", "월요일", "장전", "국제"),
        "weekly_strategy_report": ("주간", "다음 주", "수급", "거래대금", "로테이션"),
        "monthly_strategy_report": ("월간", "다음 달", "자금", "산업", "우선순위"),
        "after_hours_briefing": ("시간외", "내일", "전략", "변화"),
    }
    required = required_by_type.get(briefing_type, ("수급", "거래대금"))
    hits = sum(1 for item in required if item in text)
    score = 10 if hits >= 2 else 7 if hits == 1 else 4
    return DimensionResult(
        "purpose_fit",
        "목적 적합성",
        10,
        score,
        "브리핑 유형별 목적과 핵심 초점을 확인했다.",
        None if score >= 8 else "purpose_mismatch",
    )


def _conclusion_clarity(structured: dict[str, Any]) -> DimensionResult:
    analyst_take = _dict_value(structured.get("analyst_take"))
    one_line = str(structured.get("one_line", ""))
    core = str(analyst_take.get("core_judgment", ""))
    if structured.get("briefing_type") == "after_hours_briefing":
        signal_words = ("내일", "전략", "변화", "트리거", "시장", "섹터", "영향")
    else:
        signal_words = ("핵심", "중심", "지수", "흐름", "수급", "거래대금")
    signal_count = sum(1 for word in signal_words if word in one_line + core)
    score = 10 if len(core) >= 25 and signal_count >= 2 else 7 if core else 3
    return DimensionResult(
        "conclusion_clarity",
        "핵심 결론 선명도",
        10,
        score,
        "one_line과 analyst_take.core_judgment의 판단 밀도를 확인했다.",
        None if score >= 8 else "weak_core_conclusion",
    )


def _liquidity_interpretation(
    structured: dict[str, Any],
    evidence_pack: dict[str, Any],
) -> DimensionResult:
    analyst_take = _dict_value(structured.get("analyst_take"))
    text = _all_text(structured)
    if (
        structured.get("briefing_type") == "after_hours_briefing"
        and not _has_verified_flow_fact(evidence_pack)
    ):
        return DimensionResult(
            "liquidity_interpretation",
            "수급 해석",
            15,
            15,
            "시간외 수급 근거가 없을 때 방향을 만들지 않았는지 확인했다.",
        )
    has_field = bool(str(analyst_take.get("liquidity_quality", "")).strip())
    has_investors = "외국인" in text and "기관" in text
    has_quality_words = any(word in text for word in ("질", "동행", "확산", "지속"))
    score = 15
    if not has_field:
        score -= 9
    if not has_investors:
        score -= 4
    if not has_quality_words:
        score -= 3
    score = max(0, score)
    return DimensionResult(
        "liquidity_interpretation",
        "수급 해석",
        15,
        score,
        "외국인·기관 수급과 수급의 질 평가 여부를 확인했다.",
        None if score >= 12 else "no_liquidity_quality_view",
    )


def _turnover_program_etf(
    structured: dict[str, Any],
    evidence_pack: dict[str, Any],
) -> DimensionResult:
    if (
        structured.get("briefing_type") == "after_hours_briefing"
        and not _has_verified_flow_fact(evidence_pack)
    ):
        return DimensionResult(
            "turnover_etf_program",
            "거래대금·ETF·프로그램 반영",
            10,
            10,
            "확정 시간외 수급 근거가 없어 방향을 추정하지 않고 다음 검증 축으로 남겼다.",
        )
    text = _all_text(structured)
    evidence_text = _all_text(evidence_pack)
    has_turnover = "거래대금" in text
    has_program = "프로그램" in text
    has_etf = "ETF" in text or "etf" in evidence_text.lower()
    score = 0
    if has_turnover:
        score += 4
    if has_program:
        score += 4
    if has_etf:
        score += 2
    issue = None
    if not has_program:
        issue = "no_program_trade_view"
    elif not has_turnover:
        issue = "no_turnover_view"
    return DimensionResult(
        "turnover_etf_program",
        "거래대금·ETF·프로그램 반영",
        10,
        score,
        "거래대금 위치, ETF 흐름, 프로그램 매매 반영 여부를 확인했다.",
        issue if score < 8 else None,
    )


def _industry_linkage(
    structured: dict[str, Any],
    evidence_pack: dict[str, Any],
) -> DimensionResult:
    text = _all_text(structured)
    if structured.get("briefing_type") == "after_hours_briefing":
        linkage_terms = (
            "ETF",
            "ETN",
            "정책",
            "규제",
            "공급망",
            "CAPEX",
            "산업",
            "섹터",
            "시장 전반",
            "시장 전체",
        )
        transmission_terms = ("영향", "전이", "연결", "확산", "제한", "변화", "바꾸")
        has_linkage = any(term in text for term in linkage_terms)
        has_transmission = any(term in text for term in transmission_terms)
        score = 10 if has_linkage and has_transmission else 6
        return DimensionResult(
            "industry_linkage",
            "산업·공급망·CAPEX 연결",
            10,
            score,
            "시간외 사건이 시장·섹터 전략으로 전이되는지 판단했는지 확인했다.",
            None if score >= 7 else "weak_industry_linkage",
        )
    if (
        structured.get("briefing_type") == "morning_briefing"
        and not _evidence_has_industry_linkage(evidence_pack)
    ):
        return DimensionResult(
            "industry_linkage",
            "산업·공급망·CAPEX 연결",
            10,
            10,
            "확인된 산업 근거가 없을 때 임의의 산업 연결을 만들지 않았는지 확인했다.",
        )
    if structured.get("briefing_type") == "morning_briefing":
        has_company_disclosure_focus = any(
            term in text
            for term in (
                "상장적격성",
                "거래정지",
                "불성실공시",
                "개별 종목",
                "공시 이슈 종목",
            )
        )
        has_specific_industry_claim = any(
            term in text
            for term in (
                "반도체",
                "AI",
                "HBM",
                "메모리",
                "2차전지",
                "바이오",
                "전력",
                "공급망",
                "CAPEX",
            )
        )
        has_opening_validation = (
            "수급" in text
            and "거래대금" in text
            and any(term in text for term in ("개장", "첫 30분"))
        )
        if (
            has_company_disclosure_focus
            and not has_specific_industry_claim
            and has_opening_validation
        ):
            return DimensionResult(
                "industry_linkage",
                "산업·공급망·CAPEX 연결",
                10,
                10,
                "기업별 공시 판단에 무관한 산업 서사를 만들지 않고 개장 검증 조건을 제시했는지 확인했다.",
            )
        has_event_boundary = any(
            term in text for term in ("개별 종목", "개별 공시", "공시 이벤트")
        )
        has_market_boundary = any(
            term in text
            for term in (
                "단정하지",
                "시장 전반",
                "시장 전체",
                "광범위",
                "확산",
                "동반될 경우",
                "동반되면",
            )
        )
        has_verification_condition = any(
            term in text for term in ("확인", "검증", "거래대금", "ETF")
        )
        if has_event_boundary and has_market_boundary and has_verification_condition:
            return DimensionResult(
                "industry_linkage",
                "산업·공급망·CAPEX 연결",
                10,
                10,
                "개별 공시 반응을 산업 흐름으로 과장하지 않고 확산 조건을 제시했는지 확인했다.",
            )
    sector_hits = sum(
        1
        for word in ("반도체", "AI", "전력", "2차전지", "HBM", "메모리", "CAPEX", "공급망")
        if word in text
    )
    has_rotation = any(word in text for word in ("확산", "로테이션", "주도", "선별"))
    score = 10 if sector_hits >= 3 and has_rotation else 8 if sector_hits >= 2 else 4
    return DimensionResult(
        "industry_linkage",
        "산업·공급망·CAPEX 연결",
        10,
        score,
        "섹터 흐름이 단순 테마가 아니라 산업 맥락과 연결되는지 확인했다.",
        None if score >= 7 else "weak_industry_linkage",
    )


def _evidence_has_industry_linkage(evidence_pack: dict[str, Any]) -> bool:
    text = _all_text(
        {
            "verified_facts": evidence_pack.get("verified_facts", []),
            "confirmed_events": evidence_pack.get("confirmed_events", []),
        }
    )
    return any(
        term in text
        for term in (
            "반도체",
            "AI",
            "HBM",
            "메모리",
            "2차전지",
            "바이오",
            "전력",
            "공급망",
            "CAPEX",
            "산업",
            "섹터",
        )
    )


def _market_character(structured: dict[str, Any]) -> DimensionResult:
    analyst_take = _dict_value(structured.get("analyst_take"))
    market_character = str(
        analyst_take.get("market_character") or structured.get("market_character") or ""
    )
    core = str(analyst_take.get("core_judgment", ""))
    generic_values = ("혼조 장세", "관망 장세", "상승 장세", "하락 장세", "변동성 장세")
    is_generic = market_character.strip() in generic_values
    specificity_words = ("중심", "수급", "확인", "로테이션", "방어")
    if structured.get("briefing_type") == "after_hours_briefing":
        specificity_words = specificity_words + (
            "시간외",
            "장후",
            "트리거",
            "전략",
            "정책",
            "규제",
            "제도",
        )
    has_specificity = len(market_character) >= 10 and any(
        word in market_character for word in specificity_words
    )
    explains_why = any(word in core for word in ("핵심", "보다", "때문", "중요", "현재"))
    if _is_after_hours_no_trigger(structured):
        explains_why = explains_why or _after_hours_no_trigger_verdict(analyst_take)
    score = 15
    if is_generic or not has_specificity:
        score -= 7
    if not explains_why:
        score -= 3
    score = max(0, score)
    issue = None
    if score < 10:
        issue = "no_market_character"
    elif score < 12:
        issue = "weak_analyst_take"
    return DimensionResult(
        "market_character",
        "전문가 해석과 시장 성격 규정",
        15,
        score,
        "오늘 시장을 구체적인 성격으로 규정했는지 확인했다.",
        issue,
    )


def _risk_balance(structured: dict[str, Any]) -> DimensionResult:
    analyst_take = _dict_value(structured.get("analyst_take"))
    if _is_after_hours_no_trigger(structured):
        checkpoints = analyst_take.get("what_to_watch")
        has_no_change_verdict = _after_hours_no_trigger_verdict(analyst_take)
        has_checkpoints = (
            isinstance(checkpoints, list)
            and len([item for item in checkpoints if str(item).strip()]) >= 2
        )
        score = 10 if has_no_change_verdict and has_checkpoints else 6
        return DimensionResult(
            "risk_balance",
            "리스크 균형",
            10,
            score,
            "무발송 판단을 바꿀 다음 관찰 조건이 구체적인지 확인했다.",
            None if score >= 8 else "generic_risk_comment",
        )
    risk_text = "\n".join(
        [str(analyst_take.get("risk_case", ""))]
        + [str(item) for item in structured.get("risk_notes", []) if isinstance(item, str)]
    )
    has_risk = len(risk_text.strip()) >= 20
    has_condition = _has_risk_condition_language(risk_text)
    score = 10 if has_risk and has_condition else 6 if has_risk else 2
    return DimensionResult(
        "risk_balance",
        "리스크 균형",
        10,
        score,
        "상방 판단과 반대 시나리오가 함께 제시되는지 확인했다.",
        None if score >= 8 else "generic_risk_comment",
    )


def _has_risk_condition_language(text: str) -> bool:
    trigger_words = (
        "약해지",
        "둔화",
        "전환",
        "훼손",
        "매도",
        "줄어",
        "좁아지",
        "갇히",
        "커질",
        "급등",
        "고조",
        "급변",
        "발생",
    )
    pivot_words = (
        "면",
        "경우",
        "때",
    )
    consequence_words = (
        "약해",
        "낮아",
        "둔화",
        "전환",
        "방어",
        "후퇴",
        "재검증",
        "낙폭",
        "확대",
        "우려",
        "약화",
        "조정",
        "하방",
        "부담",
        "위축",
    )
    return (
        any(word in text for word in trigger_words)
        and any(word in text for word in pivot_words)
        and any(word in text for word in consequence_words)
    )


def _source_handling(structured: dict[str, Any]) -> DimensionResult:
    source_refs = structured.get("source_refs", [])
    judgment_refs = structured.get("judgment_refs", [])
    text = _all_text(structured)
    has_refs = isinstance(source_refs, list) and bool(source_refs)
    has_judgment_refs = isinstance(judgment_refs, list) and bool(judgment_refs)
    exposes_internal_labels = any(label in text for label in ("확인 필요", "데이터 없음", "자료 없음"))
    score = 8
    if not has_refs:
        score -= 4
    if not has_judgment_refs:
        score -= 3
    if exposes_internal_labels:
        score -= 3
    score = max(0, score)
    issue = None if has_judgment_refs else "missing_judgment_refs"
    return DimensionResult(
        "source_handling",
        "출처·확인 상태 처리",
        8,
        score,
        "핵심 판단과 근거 참조가 연결되어 있는지 확인했다.",
        issue if score < 7 else None,
    )


def _telegram_readability(structured: dict[str, Any]) -> DimensionResult:
    if _is_after_hours_no_trigger(structured):
        return DimensionResult(
            "telegram_readability",
            "Telegram 가독성",
            7,
            7,
            "조건부 발송 트리거가 없어 실제 발송문 분량을 평가하지 않았다.",
        )
    telegram = _dict_value(structured.get("telegram"))
    parts = telegram.get("parts", [])
    max_parts = telegram.get("max_parts", 0)
    text = "\n".join(part for part in parts if isinstance(part, str))
    paragraphs = [part for part in text.split("\n\n") if part.strip()]
    score = 7
    if isinstance(max_parts, int) and isinstance(parts, list) and len(parts) > max_parts:
        score -= 4
    if len(paragraphs) < 3:
        score -= 3
    if len(text) < 160:
        score -= 2
    score = max(0, score)
    return DimensionResult(
        "telegram_readability",
        "Telegram 가독성",
        7,
        score,
        "분할 제한, 문단 밀도, 첫 화면 판단 노출 여부를 확인했다.",
        None if score >= 5 else "low_telegram_density",
    )


def _prohibited_language_absent(structured: dict[str, Any]) -> DimensionResult:
    text = _all_text(structured)
    prohibited = ("매수 추천", "매도 추천", "목표가", "손절가", "매수하세요", "매도하세요")
    has_prohibited = any(word in text for word in prohibited)
    score = 0 if has_prohibited else 5
    return DimensionResult(
        "prohibited_language_absent",
        "금지 표현 없음",
        5,
        score,
        "투자 추천으로 오해될 수 있는 직접 표현을 확인했다.",
        None if score == 5 else "prohibited_expression_risk",
    )


def _issue_codes_without_threshold(
    structured: dict[str, Any],
    evidence_pack: dict[str, Any],
    dimensions: list[DimensionResult],
) -> list[str]:
    codes = [item.issue_code for item in dimensions if item.issue_code]
    codes.extend(_briefing_specific_issue_codes(structured))
    codes.extend(_template_issue_codes(structured))
    codes.extend(_news_summary_issue_codes(structured, evidence_pack))
    codes.extend(_checkpoint_issue_codes(structured))
    return sorted({code for code in codes if code})


def _issue_penalty(issue_codes: list[str]) -> int:
    penalties = {
        "purpose_mismatch": 6,
        "weak_core_conclusion": 8,
        "no_liquidity_quality_view": 10,
        "no_turnover_view": 8,
        "no_program_trade_view": 8,
        "weak_industry_linkage": 7,
        "no_market_character": 10,
        "weak_analyst_take": 8,
        "generic_risk_comment": 6,
        "missing_judgment_refs": 4,
        "low_telegram_density": 5,
        "prohibited_expression_risk": 5,
        "news_summary_dominant": 12,
        "weak_evidence_to_judgment": 8,
        "template_like_output": 10,
        "repeated_section_pattern": 5,
        "weak_checkpoints": 4,
        "no_morning_flow_persistence": 14,
        "no_turnover_expansion_view": 8,
        "no_overnight_to_korea_link": 12,
        "no_opening_30min_check": 8,
        "no_what_matters_tomorrow": 12,
        "no_base_case": 6,
        "no_weekend_to_monday_link": 12,
        "no_global_risk_view": 8,
        "no_monday_opening_checkpoints": 8,
        "no_weekly_market_structure": 12,
        "no_sector_rotation_summary": 8,
        "no_next_week_priority": 10,
        "no_next_week_checkpoints": 8,
        "no_monthly_market_structure": 12,
        "no_industry_cycle_view": 8,
        "no_capital_flow_view": 8,
        "no_next_month_priority": 10,
        "no_next_month_checkpoints": 8,
        "no_after_hours_trigger": 12,
        "no_next_day_strategy_change": 12,
        "no_nxt_after_market_view": 8,
        "no_overnight_risk_view": 8,
        "no_next_day_checkpoints": 8,
        "no_afternoon_flow_persistence": 14,
        "no_program_trade_shift": 8,
        "no_sector_leadership_status": 6,
    }
    return sum(penalties.get(code, 3) for code in set(issue_codes))


def _template_issue_codes(structured: dict[str, Any]) -> list[str]:
    flags = _dict_value(structured.get("quality_flags"))
    if flags.get("template_like_output"):
        return ["template_like_output", "repeated_section_pattern", "weak_analyst_take"]

    starts: list[str] = []
    for block in structured.get("narrative_blocks", []):
        if not isinstance(block, dict):
            continue
        words = str(block.get("text", "")).split()
        if words:
            starts.append(words[0])
    if len(starts) >= 3 and len(set(starts)) == 1:
        return ["repeated_section_pattern", "template_like_output"]
    return []


def _briefing_specific_issue_codes(structured: dict[str, Any]) -> list[str]:
    analyst_take = _dict_value(structured.get("analyst_take"))
    codes: list[str] = []
    if structured.get("briefing_type") == "morning_briefing":
        if not str(analyst_take.get("overnight_to_korea_link", "")).strip():
            codes.append("no_overnight_to_korea_link")
        opening_checks = analyst_take.get("opening_30min_check")
        if not isinstance(opening_checks, list) or len([item for item in opening_checks if str(item).strip()]) < 2:
            codes.append("no_opening_30min_check")
    if structured.get("briefing_type") == "closing_briefing":
        if not str(analyst_take.get("what_matters_tomorrow", "")).strip():
            codes.append("no_what_matters_tomorrow")
        if not str(analyst_take.get("base_case", "")).strip():
            codes.append("no_base_case")
    if structured.get("briefing_type") == "weekend_news_briefing":
        if not str(analyst_take.get("weekend_to_monday_link", "")).strip():
            codes.append("no_weekend_to_monday_link")
        if not str(analyst_take.get("global_risk_view", "")).strip():
            codes.append("no_global_risk_view")
        opening_checks = analyst_take.get("monday_opening_checkpoints")
        if not isinstance(opening_checks, list) or len([item for item in opening_checks if str(item).strip()]) < 2:
            codes.append("no_monday_opening_checkpoints")
    if structured.get("briefing_type") == "weekly_strategy_report":
        if not str(analyst_take.get("weekly_market_structure", "")).strip():
            codes.append("no_weekly_market_structure")
        if not str(analyst_take.get("sector_rotation_summary", "")).strip():
            codes.append("no_sector_rotation_summary")
        if not str(analyst_take.get("next_week_priority", "")).strip():
            codes.append("no_next_week_priority")
        next_week_checks = analyst_take.get("next_week_checkpoints")
        if not isinstance(next_week_checks, list) or len([item for item in next_week_checks if str(item).strip()]) < 2:
            codes.append("no_next_week_checkpoints")
    if structured.get("briefing_type") == "monthly_strategy_report":
        if not str(analyst_take.get("monthly_market_structure", "")).strip():
            codes.append("no_monthly_market_structure")
        if not str(analyst_take.get("industry_cycle_view", "")).strip():
            codes.append("no_industry_cycle_view")
        if not str(analyst_take.get("capital_flow_view", "")).strip():
            codes.append("no_capital_flow_view")
        if not str(analyst_take.get("next_month_priority", "")).strip():
            codes.append("no_next_month_priority")
        next_month_checks = analyst_take.get("next_month_checkpoints")
        if not isinstance(next_month_checks, list) or len([item for item in next_month_checks if str(item).strip()]) < 2:
            codes.append("no_next_month_checkpoints")
    if structured.get("briefing_type") == "after_hours_briefing":
        if _is_after_hours_no_trigger(structured):
            if not _after_hours_no_trigger_verdict(analyst_take):
                codes.append("no_after_hours_trigger")
        else:
            if not str(analyst_take.get("next_day_strategy_change", "")).strip():
                codes.append("no_next_day_strategy_change")
            if not str(analyst_take.get("nxt_after_market_view", "")).strip():
                codes.append("no_nxt_after_market_view")
            if not str(analyst_take.get("overnight_risk_view", "")).strip():
                codes.append("no_overnight_risk_view")
            next_day_checks = analyst_take.get("next_day_checkpoints")
            if not isinstance(next_day_checks, list) or len([item for item in next_day_checks if str(item).strip()]) < 2:
                codes.append("no_next_day_checkpoints")
    if structured.get("briefing_type") == "afternoon_briefing":
        if not str(analyst_take.get("morning_flow_persistence", "")).strip():
            codes.append("no_morning_flow_persistence")
        if not str(analyst_take.get("turnover_expansion_view", "")).strip():
            codes.append("no_turnover_expansion_view")
    if structured.get("briefing_type") == "afternoon_intraday_briefing":
        if not str(analyst_take.get("afternoon_flow_persistence", "")).strip():
            codes.append("no_afternoon_flow_persistence")
        if not str(analyst_take.get("program_trade_shift", "")).strip():
            codes.append("no_program_trade_shift")
        if not str(analyst_take.get("sector_leadership_status", "")).strip():
            codes.append("no_sector_leadership_status")
    return codes


def _is_after_hours_no_trigger(structured: dict[str, Any]) -> bool:
    if structured.get("briefing_type") != "after_hours_briefing":
        return False
    analyst_take = _dict_value(structured.get("analyst_take"))
    return not str(analyst_take.get("after_hours_trigger", "")).strip()


def _after_hours_no_trigger_verdict(analyst_take: dict[str, Any]) -> bool:
    text = " ".join(
        (
            str(analyst_take.get("market_character", "")),
            str(analyst_take.get("core_judgment", "")),
        )
    )
    markers = (
        "트리거 부재",
        "트리거는 형성되지",
        "전략을 바꾸지",
        "전략 변경은 불필요",
        "전략 변경 불필요",
        "기존 점검 순서를 유지",
        "기존 전략을 유지",
        "기존 전략 기조를 그대로 유지",
        "기존 시장 대응 전략 기조를 그대로 유지",
        "기존 정규 세션 전략을 유지",
    )
    return any(marker in text for marker in markers)


def _has_verified_flow_fact(evidence_pack: dict[str, Any]) -> bool:
    facts = evidence_pack.get("verified_facts")
    if not isinstance(facts, list):
        return False
    supported_paths = (
        "raw_data.market_snapshot.total_trading_value_krw",
        "raw_data.liquidity_snapshot.",
        "raw_data.after_hours_snapshot.",
        "raw_data.etf_flows.",
    )
    for fact in facts:
        if not isinstance(fact, dict):
            continue
        refs = fact.get("data_refs")
        if not isinstance(refs, list):
            continue
        if any(
            str(ref).startswith(path)
            for ref in refs
            for path in supported_paths
        ):
            return True
    return False


def _news_summary_issue_codes(
    structured: dict[str, Any],
    evidence_pack: dict[str, Any],
) -> list[str]:
    if (
        _is_after_hours_no_trigger(structured)
        and not _has_verified_flow_fact(evidence_pack)
    ):
        return []
    text = _all_text(structured)
    news_count = sum(text.count(word) for word in ("뉴스", "보도", "재료"))
    liquidity_count = sum(text.count(word) for word in ("수급", "거래대금", "프로그램", "외국인", "기관"))
    if news_count >= 4 and news_count > liquidity_count:
        return ["news_summary_dominant", "weak_evidence_to_judgment"]
    return []


def _checkpoint_issue_codes(structured: dict[str, Any]) -> list[str]:
    analyst_take = _dict_value(structured.get("analyst_take"))
    checkpoints = (
        analyst_take.get("what_to_watch")
        or analyst_take.get("opening_30min_check")
        or analyst_take.get("next_1h_checkpoints")
        or analyst_take.get("afternoon_strategy_points")
        or analyst_take.get("closing_watchpoints")
        or analyst_take.get("tomorrow_checkpoints")
        or analyst_take.get("monday_opening_checkpoints")
        or analyst_take.get("next_week_checkpoints")
        or analyst_take.get("next_month_checkpoints")
        or analyst_take.get("next_day_checkpoints")
    )
    if not isinstance(checkpoints, list):
        return ["weak_checkpoints"]
    concrete_checkpoints = [
        item
        for item in checkpoints
        if str(item).strip() and not _has_weak_checkpoint_marker(str(item))
    ]
    if len(concrete_checkpoints) < 2:
        return ["weak_checkpoints"]
    return []


def _has_weak_checkpoint_marker(text: str) -> bool:
    return any(marker in text for marker in WEAK_CHECKPOINT_MARKERS)


def _rewrite_targets(issue_codes: list[str]) -> list[dict[str, Any]]:
    mapping = {
        "weak_core_conclusion": (
            ["one_line", "analyst_take.core_judgment", "telegram.parts"],
            "첫 10줄 안에 시장 성격과 핵심 판단이 보이도록 압축한다.",
        ),
        "no_liquidity_quality_view": (
            ["analyst_take.liquidity_quality", "narrative_blocks"],
            "외국인·기관·거래대금의 방향보다 수급의 질을 판단한다.",
        ),
        "no_turnover_view": (
            ["analyst_take.core_judgment", "telegram.parts"],
            "거래대금이 붙은 위치와 확산 여부를 판단 문장에 반영한다.",
        ),
        "no_program_trade_view": (
            ["analyst_take.program_trade_view", "sections"],
            "프로그램 매매가 지수 하단과 장중 변곡에 주는 의미를 보강한다.",
        ),
        "weak_industry_linkage": (
            ["analyst_take.sector_rotation_view", "narrative_blocks"],
            "섹터 흐름을 산업·공급망·CAPEX 관점과 연결한다.",
        ),
        "no_market_character": (
            ["market_character", "analyst_take.market_character"],
            "혼조·관망 같은 일반어 대신 오늘 시장의 고유한 성격을 규정한다.",
        ),
        "weak_analyst_take": (
            ["analyst_take", "narrative_blocks"],
            "뉴스 요약을 줄이고 근거에서 판단으로 이어지는 문장을 강화한다.",
        ),
        "generic_risk_comment": (
            ["analyst_take.risk_case", "risk_notes"],
            "무엇이 깨지면 판단을 낮춰야 하는지 조건형 리스크로 바꾼다.",
        ),
        "missing_judgment_refs": (
            ["judgment_refs"],
            "핵심 판단을 source_refs와 data_refs에 연결한다.",
        ),
        "low_telegram_density": (
            ["telegram.parts"],
            "Telegram 문장을 결론, 수급 해석, 체크포인트, 리스크 순서로 재압축한다.",
        ),
        "news_summary_dominant": (
            ["narrative_blocks", "telegram.parts"],
            "뉴스 문장보다 실제 수급·거래대금·프로그램 매매 해석을 앞세운다.",
        ),
        "weak_checkpoints": (
            ["analyst_take.what_to_watch", "telegram.parts"],
            "오후장과 장마감까지 확인할 조건을 구체적인 관찰 항목으로 바꾼다.",
        ),
        "no_morning_flow_persistence": (
            ["analyst_take.morning_flow_persistence", "narrative_blocks", "telegram.parts"],
            "오전 시나리오가 오후 수급과 거래대금으로 검증되는지 명확히 쓴다.",
        ),
        "no_turnover_expansion_view": (
            ["analyst_take.turnover_expansion_view", "narrative_blocks", "telegram.parts"],
            "오전 거래대금이 오후에도 확산되는지, 둔화되는지, 특정 섹터에 갇히는지 판단한다.",
        ),
        "no_overnight_to_korea_link": (
            ["analyst_take.overnight_to_korea_link", "narrative_blocks", "telegram.parts"],
            "미국장·경제지표·빅테크 변수를 한국장 출발 방향과 연결한다.",
        ),
        "no_opening_30min_check": (
            ["analyst_take.opening_30min_check", "telegram.parts"],
            "한국장 첫 30분에 확인할 수급·거래대금 체크포인트를 구체화한다.",
        ),
        "no_what_matters_tomorrow": (
            ["analyst_take.what_matters_tomorrow", "telegram.parts"],
            "다음 거래일에 확인할 수급·거래대금·섹터 조건을 제시한다.",
        ),
        "no_base_case": (
            ["analyst_take.base_case", "narrative_blocks"],
            "오늘 장마감 구조에서 이어질 기본 시나리오를 분명히 쓴다.",
        ),
        "no_weekend_to_monday_link": (
            ["analyst_take.weekend_to_monday_link", "narrative_blocks", "telegram.parts"],
            "주말 뉴스와 글로벌 변수를 월요일 장전 한국장 수급·거래대금 반응으로 연결한다.",
        ),
        "no_global_risk_view": (
            ["analyst_take.global_risk_view", "narrative_blocks"],
            "미국장, 금리, 환율, 지정학 이슈가 한국장 위험선호와 섹터 우선순위에 주는 영향을 정리한다.",
        ),
        "no_monday_opening_checkpoints": (
            ["analyst_take.monday_opening_checkpoints", "telegram.parts"],
            "월요일 장전과 첫 30분에 확인할 수급·거래대금·환율 체크포인트를 구체화한다.",
        ),
        "no_weekly_market_structure": (
            ["analyst_take.weekly_market_structure", "narrative_blocks", "telegram.parts"],
            "한 주간 시장 구조를 지수보다 수급·거래대금·ETF·프로그램 매매 기준으로 정리한다.",
        ),
        "no_sector_rotation_summary": (
            ["analyst_take.sector_rotation_summary", "narrative_blocks"],
            "주간 섹터 로테이션을 거래대금 확산과 수급 동행 여부로 정리한다.",
        ),
        "no_next_week_priority": (
            ["analyst_take.next_week_priority", "telegram.parts"],
            "다음 주에도 이어질 가능성이 높은 우선 섹터와 확인 조건을 제시한다.",
        ),
        "no_next_week_checkpoints": (
            ["analyst_take.next_week_checkpoints", "telegram.parts"],
            "다음 주 초반 확인할 수급·거래대금·ETF·프로그램 매매 체크포인트를 구체화한다.",
        ),
        "no_monthly_market_structure": (
            ["analyst_take.monthly_market_structure", "narrative_blocks", "telegram.parts"],
            "월간 시장 구조를 지수보다 누적 수급·거래대금·ETF·프로그램 매매 기준으로 정리한다.",
        ),
        "no_industry_cycle_view": (
            ["analyst_take.industry_cycle_view", "narrative_blocks"],
            "다음 달까지 이어질 산업 사이클을 실적·CAPEX·공급망·정책 이벤트와 연결한다.",
        ),
        "no_capital_flow_view": (
            ["analyst_take.capital_flow_view", "narrative_blocks"],
            "외국인·기관·ETF·프로그램 매매가 만든 월간 자금 흐름의 질을 정리한다.",
        ),
        "no_next_month_priority": (
            ["analyst_take.next_month_priority", "telegram.parts"],
            "다음 달 우선순위 산업과 확인할 위험 조건을 제시한다.",
        ),
        "no_next_month_checkpoints": (
            ["analyst_take.next_month_checkpoints", "telegram.parts"],
            "다음 달 초반 확인할 수급·거래대금·ETF·정책 이벤트 체크포인트를 구체화한다.",
        ),
        "no_after_hours_trigger": (
            ["analyst_take.after_hours_trigger", "narrative_blocks", "telegram.parts"],
            "시간외 발송 트리거가 무엇이며 왜 내일 전략을 바꿀 수 있는지 명확히 쓴다.",
        ),
        "no_next_day_strategy_change": (
            ["analyst_take.next_day_strategy_change", "telegram.parts"],
            "시간외 변화가 내일 전략을 유지·강화·수정 중 어디로 바꾸는지 판단한다.",
        ),
        "no_nxt_after_market_view": (
            ["analyst_take.nxt_after_market_view", "narrative_blocks"],
            "NXT 시간외 거래대금과 주도 종목 반응을 내일 수급 판단으로 연결한다.",
        ),
        "no_overnight_risk_view": (
            ["analyst_take.overnight_risk_view", "narrative_blocks"],
            "미국 선물, 환율, 금리, 원자재, 지정학 변수의 오버나이트 리스크를 정리한다.",
        ),
        "no_next_day_checkpoints": (
            ["analyst_take.next_day_checkpoints", "telegram.parts"],
            "내일 장전과 첫 30분에 확인할 수급·거래대금·환율 체크포인트를 구체화한다.",
        ),
        "no_afternoon_flow_persistence": (
            ["analyst_take.afternoon_flow_persistence", "narrative_blocks", "telegram.parts"],
            "오후 수급과 거래대금이 장마감 전까지 유지되는지 판단한다.",
        ),
        "no_program_trade_shift": (
            ["analyst_take.program_trade_shift", "sections", "telegram.parts"],
            "프로그램 매매가 장마감 전 지수 하단과 변곡에 주는 의미를 보강한다.",
        ),
        "no_sector_leadership_status": (
            ["analyst_take.sector_leadership_status", "narrative_blocks"],
            "주도 섹터의 거래대금과 수급 지속성을 구체적으로 평가한다.",
        ),
        "template_like_output": (
            ["narrative_blocks", "telegram.parts"],
            "반복 문형을 줄이고 오늘 데이터에서만 나올 수 있는 표현으로 다시 쓴다.",
        ),
    }
    targets: list[dict[str, Any]] = []
    for code in issue_codes:
        if code in {"professional_quality_below_threshold", "repeated_section_pattern", "weak_evidence_to_judgment"}:
            continue
        fields, instruction = mapping.get(
            code,
            (["analyst_take", "narrative_blocks"], "전문가 판단과 근거 연결을 보강한다."),
        )
        targets.append(
            {
                "issue_code": code,
                "fields": fields,
                "instruction": instruction,
                "facts_locked": True,
            }
        )
    return targets


def _evidence_trace(
    structured: dict[str, Any],
    evidence_pack: dict[str, Any],
) -> list[dict[str, Any]]:
    judgment_refs = structured.get("judgment_refs", [])
    if isinstance(judgment_refs, list) and judgment_refs:
        return [item for item in judgment_refs if isinstance(item, dict)]

    refs = []
    fact_refs = _fact_data_refs(evidence_pack)
    source_refs = [
        str(ref.get("source", ""))
        for ref in structured.get("source_refs", [])
        if isinstance(ref, dict) and ref.get("source")
    ]
    if structured.get("one_line"):
        refs.append(
            {
                "judgment_id": "one_line",
                "path": "one_line",
                "statement": str(structured.get("one_line")),
                "source_refs": source_refs[:2],
                "data_refs": fact_refs[:4],
            }
        )
    return refs


def _fact_data_refs(evidence_pack: dict[str, Any]) -> list[str]:
    refs: list[str] = []
    for fact in evidence_pack.get("verified_facts", []):
        if not isinstance(fact, dict):
            continue
        for ref in fact.get("data_refs", []):
            if isinstance(ref, str) and ref not in refs:
                refs.append(ref)
    return refs


def _text_for_keys(data: dict[str, Any], keys: tuple[str, ...]) -> str:
    return "\n".join(str(data.get(key, "")) for key in keys)


def _all_text(value: Any) -> str:
    return "\n".join(_collect_strings(value))


def _collect_strings(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        chunks: list[str] = []
        for item in value:
            chunks.extend(_collect_strings(item))
        return chunks
    if isinstance(value, dict):
        chunks: list[str] = []
        for item in value.values():
            chunks.extend(_collect_strings(item))
        return chunks
    return []


def _dict_value(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}
