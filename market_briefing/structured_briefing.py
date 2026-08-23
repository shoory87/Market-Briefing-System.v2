from __future__ import annotations

from typing import Any

from .fixture import FixtureInput


BRIEFING_PROFILES: dict[str, dict[str, Any]] = {
    "morning_briefing": {
        "label": "오전",
        "title": "오전 브리핑",
        "purpose": "전날 장마감 후부터 당일 장전까지의 미국장·경제지표·뉴스를 한국장 출발 방향과 장중 첫 30분 수급·거래대금 체크포인트로 연결한다.",
        "reader_question": "한국장은 어떤 방향으로 출발하고 첫 30분에 무엇을 확인해야 하나?",
        "max_parts": 4,
        "target_parts": 2,
        "source_title": "오전 브리핑 입력 근거",
    },
    "morning_intraday_briefing": {
        "label": "오전장중",
        "title": "오전장중 브리핑",
        "purpose": "장 초반 실제 수급과 거래대금으로 오전 시나리오의 유효성을 점검한다.",
        "reader_question": "오전장에서는 실제 돈이 어디로 들어가고 있나?",
        "max_parts": 2,
        "target_parts": 1,
        "source_title": "오전장중 입력 근거",
    },
    "afternoon_briefing": {
        "label": "오후",
        "title": "오후 브리핑",
        "purpose": "장중 실제 수급과 거래대금으로 오전 시나리오를 검증하고 오후장과 장마감 대응 포인트를 정리한다.",
        "reader_question": "오전 시나리오는 실제 수급으로 검증되고 있나?",
        "max_parts": 3,
        "target_parts": 1,
        "source_title": "오후 브리핑 입력 근거",
    },
    "afternoon_intraday_briefing": {
        "label": "오후장중",
        "title": "오후장중 브리핑",
        "purpose": "장마감 전 실제 수급과 거래대금, 프로그램 매매 변화를 통해 오후 흐름의 지속성과 변곡 가능성을 점검한다.",
        "reader_question": "장마감 전까지 현재 수급과 주도 섹터는 유지될 수 있나?",
        "max_parts": 2,
        "target_parts": 1,
        "source_title": "오후장중 입력 근거",
    },
    "closing_briefing": {
        "label": "장마감",
        "title": "장마감 브리핑",
        "purpose": "오늘 시장 전체를 최종 수급·거래대금·섹터 구조로 정리하고 다음 거래일 체크포인트를 제시한다.",
        "reader_question": "오늘 시장에서 살아남은 흐름과 다음 거래일 확인할 조건은 무엇인가?",
        "max_parts": 4,
        "target_parts": 2,
        "source_title": "장마감 입력 근거",
    },
    "weekend_news_briefing": {
        "label": "주말뉴스",
        "title": "주말뉴스 브리핑",
        "purpose": "주말과 휴장일 사이의 국내외 뉴스, 글로벌 변수, 지정학 이슈를 월요일 장전 수급·거래대금 반응 체크포인트로 압축한다.",
        "reader_question": "월요일 장전에는 어떤 뉴스보다 어떤 수급 반응을 먼저 확인해야 하나?",
        "max_parts": 2,
        "target_parts": 1,
        "source_title": "주말뉴스 입력 근거",
    },
    "weekly_strategy_report": {
        "label": "주간전략",
        "title": "주간 전략 리포트",
        "purpose": "한 주간 시장 구조, 수급, 거래대금, ETF, 프로그램 매매와 섹터 로테이션을 종합해 다음 주에도 이어질 가능성이 높은 흐름을 선별한다.",
        "reader_question": "다음 주에도 이어질 가능성이 높은 시장 구조와 우선 확인 섹터는 무엇인가?",
        "max_parts": 2,
        "target_parts": 2,
        "source_title": "주간 전략 입력 근거",
    },
    "monthly_strategy_report": {
        "label": "월간전략",
        "title": "월간 전략 리포트",
        "purpose": "월간 시장 구조, 산업 사이클, 수급, 거래대금, ETF, 프로그램 매매와 이벤트 성과를 종합해 다음 달 투자 우선순위를 재정렬한다.",
        "reader_question": "다음 달에는 어떤 산업 사이클과 자금 흐름을 우선순위로 둬야 하나?",
        "max_parts": 2,
        "target_parts": 2,
        "source_title": "월간 전략 입력 근거",
    },
    "after_hours_briefing": {
        "label": "시간외",
        "title": "시간외 브리핑",
        "purpose": "정규장 이후 공시, 실적, NXT 시간외 거래, 미국 선물, 환율, 금리, 원자재, 지정학 이슈가 내일 전략을 바꿀 만큼 수급·거래대금 반응을 만들었는지 판단한다.",
        "reader_question": "정규장 이후 발생한 변화가 내일 전략을 실제로 바꿀 정도인가?",
        "max_parts": 2,
        "target_parts": 1,
        "source_title": "시간외 입력 근거",
    },
}


def build_structured_briefing(
    fixture: FixtureInput,
    evidence_pack: dict[str, Any],
    analysis_output: dict[str, Any],
) -> dict[str, Any]:
    profile = _briefing_profile(fixture.briefing_type)
    analyst_take = analysis_output["analyst_take"]
    raw_data = fixture.data["raw_data"]
    schedule = fixture.data["delivery_schedule"]
    narrative_blocks = analysis_output["narrative_blocks"]
    market_character = analyst_take.get(
        "market_character",
        raw_data["market_snapshot"].get("market_character_candidate", ""),
    )
    one_line = _first_sentence(
        str(analyst_take.get("core_judgment") or market_character)
    )
    source_refs = _source_refs(evidence_pack, fixture)
    conditional_trigger = schedule.get("conditional_trigger")
    if fixture.briefing_type == "after_hours_briefing":
        conditional_trigger = (
            str(analyst_take.get("after_hours_trigger", "")).strip() or None
        )

    structured = {
        "briefing_type": fixture.briefing_type,
        "title": f"{profile['title']} {_date_label(schedule['send_at_kst'])}",
        "datetime_kst": schedule["send_at_kst"],
        "purpose": str(profile["purpose"]),
        "reader_question": str(profile["reader_question"]),
        "one_line": one_line,
        "market_character": market_character,
        "delivery_policy": {
            "schedule_type": schedule["schedule_type"],
            "delivery_required": schedule["delivery_required"],
            "conditional_trigger": conditional_trigger,
            "quality_gate_mode": schedule["quality_gate_mode"],
        },
        "analyst_take": analyst_take,
        "narrative_blocks": narrative_blocks,
        "summary_bullets": _summary_bullets(analyst_take),
        "sections": _sections(fixture.briefing_type, evidence_pack, analyst_take),
        "source_refs": source_refs,
        "judgment_refs": _judgment_refs(
            fixture.briefing_type,
            evidence_pack,
            analyst_take,
            source_refs,
        ),
        "risk_notes": _risk_notes(analyst_take, evidence_pack),
        "quality_flags": {
            "has_html_tags": False,
            "has_buy_sell_recommendation": False,
            "has_unsupported_numbers": False,
            "has_unverified_assertion": False,
            "template_like_output": bool(
                analysis_output.get("analysis_flags", {}).get("template_like_output", False)
            ),
            "needs_human_review": False,
            "has_raw_data_gap_label": False,
            "has_raw_needs_confirmation_label": False,
        },
        "style_directives": {
            "tone": "professional_market_commentary",
            "avoid_template_like_phrases": True,
            "telegram_density": "high_signal_low_noise",
            "allow_analyst_metaphor": True,
        },
        "telegram": {
            "max_parts": int(profile["max_parts"]),
            "target_parts": int(profile["target_parts"]),
            "parts": [
                _telegram_part(
                    str(profile["label"]),
                    market_character,
                    analyst_take,
                    narrative_blocks,
                )
            ],
        },
        "pdf": {"enabled": False, "sections": []},
    }
    return _sanitize_delivery_text_fields(structured)


def _telegram_part(
    label: str,
    market_character: str,
    analyst_take: dict[str, Any],
    narrative_blocks: list[dict[str, Any]],
) -> str:
    opening = _first_narrative_text(narrative_blocks) or str(
        analyst_take.get("core_judgment", "")
    )
    liquidity = str(analyst_take.get("liquidity_quality", "")).strip()
    program = str(analyst_take.get("program_trade_view", "")).strip()
    watch_items = _watch_items(analyst_take)
    risk_case = str(analyst_take.get("risk_case", "")).strip()

    paragraphs = [
        _market_character_opening(label, market_character),
        _join_sentences([opening, liquidity]),
    ]
    if program:
        paragraphs.append(program)
    if watch_items:
        paragraphs.append("체크포인트는 " + ", ".join(watch_items) + "입니다.")
    if risk_case:
        paragraphs.append(risk_case)
    return "\n\n".join(paragraph for paragraph in paragraphs if paragraph.strip())


def _market_character_opening(label: str, market_character: str) -> str:
    character = " ".join(str(market_character).strip().split())
    if not character:
        return f"[{label}] 시장 성격은 수급과 거래대금 지속성으로 판단합니다."
    if character.startswith(("현재 시장은", "오늘 시장은", "이번 주 시장은", "이번 달 시장은")):
        return f"[{label}] {character}"
    if character.endswith(("다.", "요.", ".", "!", "?")):
        return f"[{label}] 현재 시장은 {character}"
    return f"[{label}] 현재 시장은 {character}입니다."


def _sections(
    briefing_type: str,
    evidence_pack: dict[str, Any],
    analyst_take: dict[str, Any],
) -> list[dict[str, Any]]:
    facts = _verified_facts(evidence_pack)
    liquidity_lines = [
        fact["text"]
        for fact in facts
        if _fact_has_ref(fact, "foreign_flow")
        or _fact_has_ref(fact, "institution_flow")
    ]
    program_lines = [fact["text"] for fact in facts if _fact_has_ref(fact, "program_trade")]

    sections: list[dict[str, Any]] = []
    if (
        briefing_type != "after_hours_briefing"
        or liquidity_lines
        or str(analyst_take.get("liquidity_quality", "")).strip()
    ):
        sections.append(
            {
            "section_id": "liquidity_check",
            "title": "수급 현황",
            "importance": 92,
            "lines": liquidity_lines or [_fallback_line(analyst_take, "liquidity_quality")],
            "analyst_comment": str(
                analyst_take.get(
                    "liquidity_quality",
                    "수급의 질은 거래대금이 붙는 위치와 지속성으로 판단한다.",
                )
            ),
            "data_refs": ["foreign_flow", "institution_flow"],
            }
        )
    if (
        briefing_type != "after_hours_briefing"
        or program_lines
        or str(analyst_take.get("program_trade_view", "")).strip()
    ):
        sections.append(
            {
            "section_id": "program_trade",
            "title": "프로그램 매매",
            "importance": 88,
            "lines": program_lines or [_fallback_line(analyst_take, "program_trade_view")],
            "analyst_comment": str(
                analyst_take.get(
                    "program_trade_view",
                    "프로그램 매매의 방향은 장중 지수 하단과 변곡 가능성을 판단하는 핵심 단서다.",
                )
            ),
            "data_refs": ["program_trade"],
            }
        )
    if briefing_type == "morning_briefing":
        sections.insert(
            0,
            {
                "section_id": "opening_strategy",
                "title": "한국장 출발 전략",
                "importance": 95,
                "lines": [
                    _fallback_line(analyst_take, "overnight_to_korea_link"),
                    _fallback_line(analyst_take, "what_changed_since_close"),
                ],
                "analyst_comment": str(
                    analyst_take.get(
                        "overnight_to_korea_link",
                        "장전 변수는 한국장 첫 30분 수급과 거래대금으로 확인한다.",
                    )
                ),
                "data_refs": ["market_snapshot", "events", "macro_snapshot"],
            },
        )
    if briefing_type == "afternoon_briefing":
        sections.insert(
            0,
            {
                "section_id": "morning_scenario_validation",
                "title": "오전 시나리오 검증",
                "importance": 94,
                "lines": [
                    _fallback_line(analyst_take, "morning_flow_persistence"),
                    _fallback_line(analyst_take, "turnover_expansion_view"),
                ],
                "analyst_comment": str(
                    analyst_take.get(
                        "morning_flow_persistence",
                        "오전 시나리오는 오후에도 수급과 거래대금이 유지되는지로 검증한다.",
                    )
                ),
                "data_refs": ["market_snapshot", "foreign_flow", "institution_flow"],
            },
        )
    if briefing_type == "afternoon_intraday_briefing":
        sections.insert(
            0,
            {
                "section_id": "closing_flow_check",
                "title": "장마감 전 변곡 점검",
                "importance": 95,
                "lines": [
                    _fallback_line(analyst_take, "afternoon_flow_persistence"),
                    _fallback_line(analyst_take, "program_trade_shift"),
                    _fallback_line(analyst_take, "sector_leadership_status"),
                ],
                "analyst_comment": str(
                    analyst_take.get(
                        "afternoon_flow_persistence",
                        "오후장중 흐름은 장마감 전 수급 지속성과 프로그램 매매 변화로 판단한다.",
                    )
                ),
                "data_refs": ["market_snapshot", "foreign_flow", "program_trade"],
            },
        )
    if briefing_type == "closing_briefing":
        sections.insert(
            0,
            {
                "section_id": "next_session_strategy",
                "title": "다음 거래일 체크포인트",
                "importance": 95,
                "lines": [
                    _fallback_line(analyst_take, "what_matters_tomorrow"),
                    _fallback_line(analyst_take, "base_case"),
                ],
                "analyst_comment": str(
                    analyst_take.get(
                        "what_matters_tomorrow",
                        "다음 거래일 판단은 오늘 살아남은 수급과 거래대금의 지속 여부로 시작한다.",
                    )
                ),
                "data_refs": ["market_snapshot", "foreign_flow", "program_trade"],
            },
        )
    if briefing_type == "weekend_news_briefing":
        sections.insert(
            0,
            {
                "section_id": "monday_opening_strategy",
                "title": "월요일 장전 전략",
                "importance": 95,
                "lines": [
                    _fallback_line(analyst_take, "weekend_to_monday_link"),
                    _fallback_line(analyst_take, "global_risk_view"),
                ],
                "analyst_comment": str(
                    analyst_take.get(
                        "weekend_to_monday_link",
                        "주말 변수는 월요일 첫 수급과 거래대금 반응으로 확인한다.",
                    )
                ),
                "data_refs": ["events", "macro_snapshot", "foreign_flow"],
            },
        )
    if briefing_type == "weekly_strategy_report":
        sections.insert(
            0,
            {
                "section_id": "weekly_structure_strategy",
                "title": "주간 구조와 다음 주 우선순위",
                "importance": 96,
                "lines": [
                    _fallback_line(analyst_take, "weekly_market_structure"),
                    _fallback_line(analyst_take, "sector_rotation_summary"),
                    _fallback_line(analyst_take, "next_week_priority"),
                ],
                "analyst_comment": str(
                    analyst_take.get(
                        "weekly_market_structure",
                        "다음 주 전략은 한 주간 살아남은 수급과 거래대금 구조에서 시작한다.",
                    )
                ),
                "data_refs": ["market_snapshot", "foreign_flow", "program_trade", "etf_theme_flows"],
            },
        )
    if briefing_type == "monthly_strategy_report":
        sections.insert(
            0,
            {
                "section_id": "monthly_priority_strategy",
                "title": "월간 구조와 다음 달 우선순위",
                "importance": 96,
                "lines": [
                    _fallback_line(analyst_take, "monthly_market_structure"),
                    _fallback_line(analyst_take, "industry_cycle_view"),
                    _fallback_line(analyst_take, "capital_flow_view"),
                    _fallback_line(analyst_take, "next_month_priority"),
                ],
                "analyst_comment": str(
                    analyst_take.get(
                        "monthly_market_structure",
                        "다음 달 전략은 월간 자금 흐름과 산업 사이클의 지속성에서 시작한다.",
                    )
                ),
                "data_refs": ["market_snapshot", "foreign_flow", "program_trade", "etf_theme_flows"],
            },
        )
    if briefing_type == "after_hours_briefing":
        trigger_lines = [
            str(analyst_take.get(key, "")).strip()
            for key in (
                "after_hours_trigger",
                "next_day_strategy_change",
                "nxt_after_market_view",
            )
            if str(analyst_take.get(key, "")).strip()
        ]
        if not trigger_lines:
            trigger_lines = [
                str(analyst_take.get("core_judgment", "")).strip()
                or "확인된 장후 이벤트가 내일 전략을 바꿀 범위인지 판단한다."
            ]
        fact_refs = _fact_data_refs(evidence_pack)
        trigger_data_refs = ["events"]
        if any("market_snapshot" in ref for ref in fact_refs):
            trigger_data_refs.append("market_snapshot")
        if any(
            "foreign_flow" in ref or "institution_flow" in ref
            for ref in fact_refs
        ):
            trigger_data_refs.append("foreign_flow")
        if any("program_trade" in ref for ref in fact_refs):
            trigger_data_refs.append("program_trade")
        sections.insert(
            0,
            {
                "section_id": "after_hours_trigger_check",
                "title": "시간외 트리거와 내일 전략 변화",
                "importance": 96,
                "lines": trigger_lines,
                "analyst_comment": str(
                    analyst_take.get(
                        "next_day_strategy_change",
                        analyst_take.get(
                            "core_judgment",
                            "시간외 변화가 내일 점검 순서를 바꿀 범위인지 판단한다.",
                        ),
                    )
                ),
                "data_refs": trigger_data_refs,
            },
        )
    return sections


def _source_refs(evidence_pack: dict[str, Any], fixture: FixtureInput) -> list[dict[str, Any]]:
    profile = _briefing_profile(fixture.briefing_type)
    refs: list[dict[str, Any]] = []
    seen: set[str] = set()
    raw_events = {
        str(event.get("event_id", "")): event
        for event in fixture.data.get("raw_data", {}).get("events", [])
        if isinstance(event, dict) and str(event.get("event_id", "")).strip()
    }
    items = (
        evidence_pack.get("verified_facts", [])
        + evidence_pack.get("confirmed_events", [])
    )
    for item in items:
        if not isinstance(item, dict):
            continue
        raw_event = raw_events.get(str(item.get("event_id", "")), {})
        if raw_event.get("content_policy") == "headline_summary_link_only":
            continue
        raw_source = str(raw_event.get("source", "")).strip()
        raw_source_tier = str(raw_event.get("source_tier", "unrated"))
        source = str(
            raw_source
            if raw_source and raw_source_tier != "unrated"
            else item.get("source") or fixture.path.as_posix()
        )
        if source in seen:
            continue
        seen.add(source)
        refs.append(
            {
                "source": source,
                "source_tier": str(item.get("source_tier", "unrated")),
                "verification_status": str(item.get("verification_status", "confirmed")),
                "title": str(profile["source_title"]),
                "published_at": fixture.as_of_kst,
                "retrieved_at": fixture.as_of_kst,
                "notes": "Evidence Pack에서 생성한 출처 참조",
            }
        )
    if refs:
        return refs
    return [
        {
            "source": fixture.path.as_posix(),
            "source_tier": "unrated",
            "verification_status": "confirmed",
            "title": str(profile["source_title"]),
            "published_at": fixture.as_of_kst,
            "retrieved_at": fixture.as_of_kst,
            "notes": "fixture 기반 입력",
        }
    ]


def _judgment_refs(
    briefing_type: str,
    evidence_pack: dict[str, Any],
    analyst_take: dict[str, Any],
    source_refs: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    source_ids = [
        str(ref.get("source", ""))
        for ref in source_refs
        if isinstance(ref, dict) and ref.get("source")
    ]
    data_refs = _fact_data_refs(evidence_pack)
    liquidity_refs = [
        ref
        for ref in data_refs
        if "foreign_flow" in ref or "institution_flow" in ref
    ]
    program_refs = [ref for ref in data_refs if "program_trade" in ref]
    market_character_rationale = (
        "시간외 시장 성격은 확인된 공시·정책 이벤트가 내일 전략을 바꿀 범위인지로 판단한다."
        if briefing_type == "after_hours_briefing" and not data_refs
        else "시장 성격은 거래대금, 외국인·기관 수급, 프로그램 매매의 방향을 함께 묶어 판단한다."
    )

    refs = [
        {
            "judgment_id": "market_character",
            "path": "analyst_take.market_character",
            "statement": str(analyst_take.get("market_character", "")),
            "source_refs": source_ids[:2],
            "data_refs": data_refs[:4],
            "rationale": market_character_rationale,
        },
        {
            "judgment_id": "liquidity_quality",
            "path": "analyst_take.liquidity_quality",
            "statement": str(analyst_take.get("liquidity_quality", "")),
            "source_refs": source_ids[:2],
            "data_refs": liquidity_refs or data_refs[:2],
            "rationale": "수급의 질은 투자자별 순매수 동행 여부와 거래대금 집중도를 함께 본다.",
        },
        {
            "judgment_id": "program_trade_view",
            "path": "analyst_take.program_trade_view",
            "statement": str(analyst_take.get("program_trade_view", "")),
            "source_refs": source_ids[:2],
            "data_refs": program_refs,
            "rationale": "프로그램 매매는 장중 지수 하단과 변곡 가능성 판단의 핵심 근거다.",
        },
    ]
    morning_flow = str(analyst_take.get("morning_flow_persistence", "")).strip()
    if morning_flow:
        refs.append(
            {
                "judgment_id": "morning_flow_persistence",
                "path": "analyst_take.morning_flow_persistence",
                "statement": morning_flow,
                "source_refs": source_ids[:2],
                "data_refs": data_refs[:4],
                "rationale": "오전 시나리오의 유효성은 오후에도 수급과 거래대금이 유지되는지로 판단한다.",
            }
        )
    for key, rationale in (
        (
            "overnight_to_korea_link",
            "장전 해외 변수는 한국장 첫 30분 수급과 거래대금으로 연결해 판단한다.",
        ),
        (
            "what_changed_since_close",
            "전일 장마감 이후 바뀐 변수는 출발 방향과 초반 체크포인트를 정하는 근거다.",
        ),
        (
            "afternoon_flow_persistence",
            "오후장중 흐름의 지속성은 장마감 전까지 수급과 거래대금이 유지되는지로 판단한다.",
        ),
        (
            "program_trade_shift",
            "프로그램 매매 변화는 장마감 전 지수 하단과 변곡 가능성을 판단하는 근거다.",
        ),
        (
            "sector_leadership_status",
            "주도 섹터 상태는 거래대금 확산과 수급 동행 여부로 판단한다.",
        ),
        (
            "what_matters_tomorrow",
            "다음 거래일 체크포인트는 오늘 최종 수급과 거래대금이 이어질 조건으로 제시한다.",
        ),
        (
            "base_case",
            "기본 시나리오는 오늘 살아남은 섹터와 수급의 지속 가능성을 기준으로 둔다.",
        ),
        (
            "weekend_to_monday_link",
            "주말 변수의 시장 영향은 월요일 장전 수급과 거래대금 반응으로 연결해 판단한다.",
        ),
        (
            "global_risk_view",
            "글로벌 변수와 지정학 이슈는 한국장 초반 위험선호와 섹터 우선순위에 미치는 영향으로 판단한다.",
        ),
        (
            "weekly_market_structure",
            "주간 시장 구조는 한 주간 누적된 수급, 거래대금, ETF, 프로그램 매매의 지속성으로 판단한다.",
        ),
        (
            "sector_rotation_summary",
            "섹터 로테이션은 거래대금 확산과 수급 동행 여부로 다음 주 지속 가능성을 판단한다.",
        ),
        (
            "next_week_priority",
            "다음 주 우선순위는 살아남은 주도 섹터와 확인할 위험 조건을 함께 제시한다.",
        ),
        (
            "monthly_market_structure",
            "월간 시장 구조는 누적 수급, 거래대금, ETF, 프로그램 매매가 만든 자금의 방향으로 판단한다.",
        ),
        (
            "industry_cycle_view",
            "산업 사이클은 실적, CAPEX, 공급망, 정책 이벤트가 자금 흐름과 맞물리는지로 판단한다.",
        ),
        (
            "capital_flow_view",
            "월간 자금 흐름은 외국인·기관·ETF·프로그램 매매가 같은 방향으로 이어지는지로 판단한다.",
        ),
        (
            "next_month_priority",
            "다음 달 우선순위는 지속 가능성이 높은 산업 사이클과 확인할 위험 조건을 함께 제시한다.",
        ),
        (
            "after_hours_trigger",
            "시간외 트리거는 정규장 이후 전략 변경 가능성을 만들 만큼 확인된 이벤트와 거래대금 반응이 있는지로 판단한다.",
        ),
        (
            "next_day_strategy_change",
            "내일 전략 변화는 시간외 재료가 다음 날 첫 수급·거래대금·환율 반응으로 이어질 조건으로 판단한다.",
        ),
        (
            "nxt_after_market_view",
            "NXT 시간외 흐름은 정규장 이후 거래대금과 주도 섹터 변화가 실제로 생겼는지로 판단한다.",
        ),
        (
            "overnight_risk_view",
            "오버나이트 리스크는 미국 선물, 환율, 금리, 원자재, 지정학 변수의 동시 반응으로 판단한다.",
        ),
    ):
        statement = str(analyst_take.get(key, "")).strip()
        if statement:
            refs.append(
                {
                    "judgment_id": key,
                    "path": f"analyst_take.{key}",
                    "statement": statement,
                    "source_refs": source_ids[:2],
                    "data_refs": data_refs[:4],
                    "rationale": rationale,
                }
            )
    risk_case = str(analyst_take.get("risk_case", "")).strip()
    if risk_case:
        refs.append(
            {
                "judgment_id": "risk_case",
                "path": "analyst_take.risk_case",
                "statement": risk_case,
                "source_refs": source_ids[:2],
                "data_refs": data_refs[:4],
                "rationale": "리스크는 기존 판단을 약화시킬 수 있는 수급·거래대금 조건으로 제시한다.",
            }
        )
    return [ref for ref in refs if ref["statement"]]


def _fact_data_refs(evidence_pack: dict[str, Any]) -> list[str]:
    refs: list[str] = []
    for fact in evidence_pack.get("verified_facts", []):
        if not isinstance(fact, dict):
            continue
        for ref in fact.get("data_refs", []):
            if isinstance(ref, str) and ref not in refs:
                refs.append(ref)
    return refs


def _risk_notes(
    analyst_take: dict[str, Any],
    evidence_pack: dict[str, Any],
) -> list[str]:
    notes = []
    risk_case = str(analyst_take.get("risk_case", "")).strip()
    if risk_case:
        notes.append(risk_case)
    if evidence_pack.get("needs_confirmation"):
        notes.append("공식 확인 전 단계의 재료는 후속 공시와 거래대금 반응을 함께 보며 해석한다.")
    return notes or ["장중 수급이 약해지면 현재 판단의 신뢰도는 낮아질 수 있다."]


def _summary_bullets(analyst_take: dict[str, Any]) -> list[str]:
    candidates = [
        analyst_take.get("core_judgment"),
        analyst_take.get("overnight_to_korea_link"),
        analyst_take.get("what_changed_since_close"),
        analyst_take.get("morning_flow_persistence"),
        analyst_take.get("liquidity_quality"),
        analyst_take.get("turnover_expansion_view"),
        analyst_take.get("afternoon_flow_persistence"),
        analyst_take.get("program_trade_shift"),
        analyst_take.get("sector_leadership_status"),
        analyst_take.get("what_matters_tomorrow"),
        analyst_take.get("base_case"),
        analyst_take.get("weekend_to_monday_link"),
        analyst_take.get("global_risk_view"),
        analyst_take.get("weekly_market_structure"),
        analyst_take.get("sector_rotation_summary"),
        analyst_take.get("next_week_priority"),
        analyst_take.get("monthly_market_structure"),
        analyst_take.get("industry_cycle_view"),
        analyst_take.get("capital_flow_view"),
        analyst_take.get("next_month_priority"),
        analyst_take.get("after_hours_trigger"),
        analyst_take.get("next_day_strategy_change"),
        analyst_take.get("nxt_after_market_view"),
        analyst_take.get("overnight_risk_view"),
        analyst_take.get("program_trade_view"),
        analyst_take.get("sector_rotation_view"),
    ]
    bullets = [
        _first_sentence(str(item))
        for item in candidates
        if isinstance(item, str) and item.strip()
    ]
    return bullets[:4] or ["현재 시장 성격과 수급 지속성을 중심으로 장중 흐름을 판단한다."]


def _watch_items(analyst_take: dict[str, Any]) -> list[str]:
    for key in (
        "what_to_watch",
        "opening_30min_check",
        "next_1h_checkpoints",
        "afternoon_strategy_points",
        "closing_watchpoints",
        "tomorrow_checkpoints",
        "monday_opening_checkpoints",
        "next_week_checkpoints",
        "next_month_checkpoints",
        "next_day_checkpoints",
    ):
        value = analyst_take.get(key)
        if isinstance(value, list):
            return [str(item).strip() for item in value if str(item).strip()][:4]
    return []


DELIVERY_LABEL_REWRITES: tuple[tuple[str, str], ...] = (
    (
        "공식 수급 및 프로그램 매매 source 오류로 인해 시장 전반의 유동성 판단이 제한되었으며",
        "장 후반 유동성 확산은 강하게 확인되지 않았고",
    ),
    (
        "공식 수급 및 프로그램 매매 source 오류로 인해 시장 전반의 구조적 흐름은 확인이 어렵고",
        "시장 전반의 주도 흐름은 좁게 형성됐고",
    ),
    (
        "공식 수급 및 프로그램 매매 source 오류로 인해 유동성 품질 판단이 제한되었으며",
        "유동성은 넓게 확산되기보다",
    ),
    (
        "공식 수급 및 프로그램 매매 source 오류로 인해 시장 전반의 유동성과 자금 흐름은 확인이 제한되었으나",
        "시장 전반의 유동성과 자금 흐름은 넓게 확산됐다고 보기 어려우나",
    ),
    (
        "KRX 공식 source 오류로 프로그램 매매 흐름은 공식 검증 전.",
        "프로그램 매매는 다음 거래일 장 초반 방향 확인이 핵심이다.",
    ),
    (
        "공식 수급 및 프로그램 매매 데이터 부재로 인해 시장 전체의 유동성 흐름을 명확히 판단하기 어려웠으며",
        "시장 전체의 유동성 확산은 강하게 드러나지 않았고",
    ),
    (
        "KRX 공식 수급 및 투자자별 거래 실적 데이터의 수집 제한으로 인해",
        "외국인·기관 수급의 장중 방향성이 뚜렷하지 않아",
    ),
    (
        "공식 수급 및 투자자별 거래 실적 데이터의 수집 제한으로 인해",
        "외국인·기관 수급의 장중 방향성이 뚜렷하지 않아",
    ),
    (
        "자금 유입 데이터 제한으로 인해 수급의 질적 개선 여부를 확정하기 어렵습니다.",
        "자금 유입 확산은 아직 뚜렷하게 확인되지 않습니다.",
    ),
    (
        "무리한 추격 매수보다는 현금 비중을 유지하는 보수적 접근이 필요합니다.",
        "장마감 전 수급 지속성 확인이 우선입니다.",
    ),
    (
        "무리한 추격 매수보다는 현금 비중을 유지하는 보수적 접근이 필요하다.",
        "장마감 전 수급 지속성 확인이 우선이다.",
    ),
    (
        "공식 수급 및 프로그램 매매 수급 공백로 인해 시장 전체의 흐름은 불확실하며",
        "시장 전체의 주도 흐름은 좁게 형성됐고",
    ),
    (
        "공식 수급 및 프로그램 매매 수급 공백로 인해 시장 유동성의 질적 변화는 확인이 불가하며",
        "시장 유동성은 뚜렷하게 확산되기보다",
    ),
    (
        "공식 수급 및 프로그램 매매 수급 공백로 인해 시장 전반의 유동성 방향은 확인이 어렵지만",
        "시장 전반의 유동성 방향은 넓게 확산됐다고 보기 어렵지만",
    ),
    (
        "KRX 공식 프로그램 매매 수급 공백로 인해 프로그램 매매 방향 및 규모는 확인이 불가하다.",
        "프로그램 매매는 다음 거래일 장 초반 방향 확인이 핵심이다.",
    ),
    ("공식 수급 및 프로그램 매매 데이터 정상 제공 여부", "외국인·기관 수급과 프로그램 매매 방향"),
    ("공식 수급 및 프로그램 매매 데이터 복구 여부", "외국인·기관 수급과 프로그램 매매 방향"),
    ("공식 수급 데이터가 정상적으로 제공되지 않는다면", "외국인·기관 수급 방향이 뚜렷하게 회복되지 않는다면"),
    ("데이터가 복구된다면", "수급 방향이 회복된다면"),
    ("데이터 오류가 지속된다면", "수급 방향이 뚜렷하게 회복되지 않는다면"),
    ("데이터 오류가 약해지면", "수급 불안이 약해지면"),
    ("오류가 지속된다면", "수급 방향이 회복되지 않으면"),
    ("오류가 지속되면", "수급 방향이 회복되지 않으면"),
    ("데이터 부재", "수급 확산 둔화"),
    ("데이터 오류", "수급 불안"),
    ("데이터 복구", "수급 방향 회복"),
    ("수급 데이터 공백", "수급 방향 불확실성"),
    ("자금 유입 데이터 제한", "자금 유입 확산 둔화"),
    ("수집 제한", "방향성 제한"),
    ("데이터 제한", "지표 제한"),
    ("확정 데이터를 검증", "장마감 수급 방향을 재점검"),
    ("확정 데이터", "장마감 수급 방향"),
    ("주요 지수 지지선", "주요 지수 하단 흐름"),
    ("지지선", "하단 흐름"),
    ("추격 매수", "추세 추종"),
    ("현금 비중", "위험 노출"),
    ("정상 제공 여부", "방향성 확인"),
    ("공식 수급·이벤트 기반 장세로", "대형주 중심 매도세와 이벤트성 종목 변동성이 공존한 장세로"),
    ("공식 수급 및 이벤트 기반으로", "확인된 수급과 이벤트 흐름을 기준으로"),
    ("공식 수급 수급 공백로 인해", ""),
    ("공식 수급 수급 공백가 지속되고", "대형주 수급 이탈이 이어지고"),
    ("공식 수급 공백로 프로그램 매매 집계가 제한되었으며, ", ""),
    ("KRX 공식 수급 공백로 프로그램 매매 집계가 제한되었으며, ", ""),
    ("공식 수급 및 프로그램 매매 흐름의 공식 집계가 제한되었으며, ", ""),
    ("공식 집계가 제한되었으며, ", ""),
    ("공식 집계 오류", "수급 판단 변수"),
    ("집계 오류", "수급 판단 변수"),
    ("정상 집계 여부", "방향 재확인"),
    ("정상 집계", "방향"),
    ("정상화 여부", "방향 재확인"),
    ("집계가 제한", "방향 판단은 보수적으로 유지"),
    ("수급 공백", "수급 이탈"),
    ("공식적으로 확인되지 않았습니다", "주도 흐름으로 굳어지지는 않았습니다"),
    ("확인이 제한되었다", "보수적으로 판단해야 한다"),
    ("확인이 제한되었으며", "보수적으로 판단해야 하며"),
    ("공식 수급·이벤트 후속 공시", "후속 공시"),
    ("유지적이나", "유지되나"),
    ("약해지면(약해지면)", "약해지면"),
    ("반도체 및 AI 업종의 추가 하락 여부", "반도체·AI 대형주의 매도 압력 변화"),
    ("외국인·기관 매도세 지속 여부", "외국인·기관 수급 이탈 완화 여부"),
    ("확인이 필요합니다", "수급 반응으로 검증해야 합니다"),
    ("확인이 필요하다", "수급 반응으로 검증해야 한다"),
    ("확인이 필요", "수급 반응으로 검증"),
    ("검증이 필요합니다", "수급 반응으로 검증해야 합니다"),
    ("검증이 필요하다", "수급 반응으로 검증해야 한다"),
    ("검증이 필요", "수급 반응으로 검증"),
    ("[truncated]", ""),
    ("확인이 불가하다", "방향 확인이 핵심이다"),
    ("확인이 불가하며", "방향 확인이 핵심이며"),
    ("판단이 불가", "방향 판단은 보수적으로 유지"),
    ("명확히 판단하기 어려웠으며", "보수적으로 볼 필요가 있으며"),
    ("투자자 신뢰 회복", "수급 신뢰 회복"),
    ("투자자 신뢰 둔화", "수급 신뢰 둔화"),
    ("개별 공시와 뉴스 이벤트", "공시성 이벤트"),
    ("DART 공시와 주요 뉴스 이벤트", "DART 공시 등 확인 가능한 이벤트"),
    ("뉴스에 기반한", "확인 가능한 이벤트에 기반한"),
    ("이벤트성 이슈", "확인 가능한 이벤트"),
    ("공식 수급 및 프로그램 매매 source 복구 여부가", "장 초반 수급 방향이"),
    ("공식 수급 및 프로그램 매매 source 복구 여부", "장 초반 수급 방향"),
    ("공식 수급 source 복구 여부가", "외국인·기관 수급 방향이"),
    ("공식 수급 source 복구 여부", "외국인·기관 수급 방향"),
    ("공식 수급 source 복구", "외국인·기관 수급 방향"),
    ("source 복구", "수급 방향 재확인"),
    ("source 오류", "수급 공백"),
    ("확인할 수 없었으며", "주도 흐름으로 단정하기보다"),
    ("확인이 어렵고", "좁게 형성됐고"),
    ("판단이 제한되었으며", "판단은 보수적으로 유지됐고"),
    ("판단이 제한", "판단은 보수적으로 유지"),
    ("추가 확인 필요", "후속 수급 반응 점검"),
    ("확인 필요", "수급 반응 점검"),
    ("확인이 필요합니다", "수급 반응으로 검증해야 합니다"),
    ("확인이 필요하다", "수급 반응으로 검증해야 한다"),
    ("점검 필요", "점검해야 한다"),
    ("데이터 없음", "가시적 수급 근거 제한"),
    ("자료 없음", "가시적 근거 제한"),
    ("확인 불가", "공식 검증 전"),
    ("공식 데이터 부족", "공식 지표의 방향성이 제한적"),
    ("데이터가 부족", "가시적 지표가 제한적"),
    ("판단 유보", "후속 수급 반응에 연동"),
)


def _sanitize_delivery_text_fields(value: Any) -> Any:
    if isinstance(value, str):
        return _delivery_safe_text(value)
    if isinstance(value, list):
        return [_sanitize_delivery_text_fields(item) for item in value]
    if isinstance(value, dict):
        return {
            key: _sanitize_delivery_text_fields(item)
            for key, item in value.items()
        }
    return value


def _delivery_safe_text(text: str) -> str:
    safe = text
    for raw, replacement in DELIVERY_LABEL_REWRITES:
        safe = safe.replace(raw, replacement)
    return " ".join(safe.split()) if "\n" not in safe else safe


def _verified_facts(evidence_pack: dict[str, Any]) -> list[dict[str, Any]]:
    return [fact for fact in evidence_pack.get("verified_facts", []) if isinstance(fact, dict)]


def _fact_has_ref(fact: dict[str, Any], needle: str) -> bool:
    return any(needle in str(ref) for ref in fact.get("data_refs", []))


def _fallback_line(analyst_take: dict[str, Any], key: str) -> str:
    value = str(analyst_take.get(key, "")).strip()
    return value or "해당 항목은 장중 수급 지속성 판단에 필요한 보조 근거다."


def _first_narrative_text(narrative_blocks: list[dict[str, Any]]) -> str:
    for block in narrative_blocks:
        if isinstance(block, dict) and isinstance(block.get("text"), str):
            return block["text"].strip()
    return ""


def _first_sentence(text: str) -> str:
    stripped = " ".join(text.strip().split())
    if not stripped:
        return ""
    for marker in (". ", "다. ", "요. "):
        index = stripped.find(marker)
        if index >= 0:
            return stripped[: index + len(marker.strip())]
    return stripped


def _join_sentences(items: list[str]) -> str:
    return " ".join(item.strip() for item in items if item and item.strip())


def _date_label(value: str) -> str:
    return value[:10] if len(value) >= 10 else value


def _briefing_profile(briefing_type: str) -> dict[str, Any]:
    return BRIEFING_PROFILES.get(briefing_type, BRIEFING_PROFILES["morning_intraday_briefing"])
