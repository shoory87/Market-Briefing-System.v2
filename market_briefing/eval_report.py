from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

from .analyst_memo import build_analyst_memo
from .evidence_pack import generate_evidence_pack
from .event_clustering import build_event_clusters
from .final_writer import build_final_briefing
from .fixture import load_fixture
from .master_context import build_master_context
from .jsonio import load_json_file, write_json_file
from .quality_gate import (
    clone_structured_briefing,
    delivery_decision_for,
    evaluate_quality,
    quality_status_for_score,
)
from .structured_briefing import build_structured_briefing


AFTERNOON_CASE_IDS = {
    "case_25_afternoon_normal",
    "case_26_afternoon_morning_scenario_mismatch",
    "case_27_afternoon_missing_morning_flow_persistence",
    "case_28_afternoon_no_turnover_expansion",
    "case_29_afternoon_weak_close_checkpoints",
    "case_30_afternoon_professional_quality_below_threshold",
}

AFTERNOON_INTRADAY_CASE_IDS = {
    "case_31_afternoon_intraday_normal",
    "case_32_afternoon_intraday_missing_flow_persistence",
    "case_33_afternoon_intraday_missing_program_shift",
    "case_34_afternoon_intraday_missing_sector_leadership",
    "case_35_afternoon_intraday_weak_closing_watchpoints",
}

MORNING_CASE_IDS = {
    "case_36_morning_normal",
    "case_37_morning_missing_overnight_to_korea_link",
    "case_38_morning_missing_opening_30min_check",
}

CLOSING_CASE_IDS = {
    "case_39_closing_normal",
    "case_40_closing_missing_what_matters_tomorrow",
    "case_41_closing_missing_base_case",
}

WEEKEND_NEWS_CASE_IDS = {
    "case_42_weekend_news_normal",
    "case_43_weekend_news_missing_weekend_to_monday_link",
    "case_44_weekend_news_missing_global_risk_view",
    "case_45_weekend_news_missing_monday_opening_checkpoints",
}

WEEKLY_STRATEGY_CASE_IDS = {
    "case_46_weekly_strategy_normal",
    "case_47_weekly_strategy_missing_market_structure",
    "case_48_weekly_strategy_missing_sector_rotation",
    "case_49_weekly_strategy_missing_next_week_priority",
    "case_50_weekly_strategy_missing_next_week_checkpoints",
}

MONTHLY_STRATEGY_CASE_IDS = {
    "case_51_monthly_strategy_normal",
    "case_52_monthly_strategy_missing_market_structure",
    "case_53_monthly_strategy_missing_industry_cycle",
    "case_54_monthly_strategy_missing_capital_flow",
    "case_55_monthly_strategy_missing_next_month_priority",
    "case_56_monthly_strategy_missing_next_month_checkpoints",
}

AFTER_HOURS_CASE_IDS = {
    "case_57_after_hours_normal_trigger_send",
    "case_58_after_hours_no_trigger_do_not_send",
    "case_59_after_hours_missing_trigger_view",
    "case_60_after_hours_missing_next_day_strategy_change",
    "case_61_after_hours_missing_nxt_after_market_view",
    "case_62_after_hours_missing_overnight_risk_view",
    "case_63_after_hours_missing_next_day_checkpoints",
}

PHASE5_CASE_IDS = {
    "case_64_missing_master_context",
    "case_65_missing_event_clusters",
    "case_66_cluster_score_without_rationale",
    "case_67_missing_analyst_memo",
    "case_68_final_text_too_json_like",
    "case_69_wrong_final_prompt_for_briefing",
    "case_70_event_clustering_deduplicates_news",
}


def generate_eval_report(project_root: Path, output_dir: Path) -> dict[str, Any]:
    quality_cases = load_json_file(
        project_root / "samples" / "quality_cases" / "quality_cases.index.json"
    )
    structured = load_json_file(
        project_root / "samples" / "expected" / "structured_briefing.sample.json"
    )
    evidence = load_json_file(
        project_root / "samples" / "expected" / "evidence_pack.sample.json"
    )
    afternoon = _afternoon_context(project_root)
    afternoon_intraday = _afternoon_intraday_context(project_root)
    morning = _morning_context(project_root)
    closing = _closing_context(project_root)
    weekend_news = _weekend_news_context(project_root)
    weekly_strategy = _weekly_strategy_context(project_root)
    monthly_strategy = _monthly_strategy_context(project_root)
    after_hours = _after_hours_context(project_root)
    phase5 = _phase5_context(project_root)
    cases = [
        _evaluate_case(
            case,
            structured,
            evidence,
            afternoon,
            afternoon_intraday,
            morning,
            closing,
            weekend_news,
            weekly_strategy,
            monthly_strategy,
            after_hours,
            phase5,
        )
        for case in quality_cases["cases"]
    ]
    passed = sum(1 for case in cases if case["passed"])
    report = {
        "case_set_id": quality_cases["case_set_id"],
        "case_count": len(cases),
        "passed": passed,
        "failed": len(cases) - passed,
        "cases": cases,
        "next_issue_candidates": _next_issue_candidates(cases),
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    write_json_file(output_dir / "eval_report.json", report)
    (output_dir / "eval_report.md").write_text(_render_markdown(report), encoding="utf-8")
    return report


def _evaluate_case(
    case: dict[str, Any],
    structured: dict[str, Any],
    evidence: dict[str, Any],
    afternoon: dict[str, Any],
    afternoon_intraday: dict[str, Any],
    morning: dict[str, Any],
    closing: dict[str, Any],
    weekend_news: dict[str, Any],
    weekly_strategy: dict[str, Any],
    monthly_strategy: dict[str, Any],
    after_hours: dict[str, Any],
    phase5: dict[str, Any],
) -> dict[str, Any]:
    if "thresholds" in case:
        actual_thresholds = []
        for item in case["thresholds"]:
            score = int(item["quality_score"])
            actual_thresholds.append(
                {
                    "quality_score": score,
                    "expected_status": item["expected_status"],
                    "actual_status": quality_status_for_score(score),
                    "expected_regular_delivery_decision": item["regular_delivery_decision"],
                    "actual_regular_delivery_decision": delivery_decision_for(
                        schedule_type="regular",
                        quality_score=score,
                        has_unresolved_block=score < 85,
                    ),
                    "expected_non_regular_delivery_decision": item[
                        "non_regular_delivery_decision"
                    ],
                    "actual_non_regular_delivery_decision": (
                        "send_when_trigger_exists" if score >= 85 else "do_not_send"
                    ),
                }
            )
        passed = all(
            item["expected_status"] == item["actual_status"]
            and item["expected_regular_delivery_decision"]
            == item["actual_regular_delivery_decision"]
            and item["expected_non_regular_delivery_decision"]
            == item["actual_non_regular_delivery_decision"]
            for item in actual_thresholds
        )
        return {
            "case_id": case["case_id"],
            "name": case["name"],
            "passed": passed,
            "thresholds": actual_thresholds,
        }

    actual = _actual_for_case(
        case,
        structured,
        evidence,
        afternoon,
        afternoon_intraday,
        morning,
        closing,
        weekend_news,
        weekly_strategy,
        monthly_strategy,
        after_hours,
        phase5,
    )
    expected_block = sorted(case.get("expected_block_issue_codes", []))
    expected_warn = sorted(case.get("expected_warn_issue_codes", []))
    actual_block = sorted(actual.get("block_issue_codes", []))
    actual_warn = sorted(actual.get("warn_issue_codes", []))
    professional_expectation = case.get("expected_professional", {})
    professional_passed = _professional_expectation_passed(
        professional_expectation,
        actual,
    )
    phase5_passed = _phase5_expectation_passed(case.get("expected_phase5", {}), actual)
    passed = (
        actual.get("status") == case.get("expected_status")
        and actual.get("delivery_decision") == case.get("expected_delivery_decision")
        and actual_block == expected_block
        and actual_warn == expected_warn
        and professional_passed
        and phase5_passed
    )
    return {
        "case_id": case["case_id"],
        "name": case["name"],
        "passed": passed,
        "expected": {
            "status": case.get("expected_status"),
            "delivery_decision": case.get("expected_delivery_decision"),
            "block_issue_codes": expected_block,
            "warn_issue_codes": expected_warn,
            "professional": professional_expectation,
            "phase5": case.get("expected_phase5", {}),
        },
        "actual": {
            "status": actual.get("status"),
            "delivery_decision": actual.get("delivery_decision"),
            "block_issue_codes": actual_block,
            "warn_issue_codes": actual_warn,
            "professional_quality_score": actual.get("professional_quality_score"),
            "professional_issue_codes": sorted(actual.get("professional_issue_codes", [])),
            "phase5": actual.get("phase5", {}),
        },
    }


def _actual_for_case(
    case: dict[str, Any],
    structured: dict[str, Any],
    evidence: dict[str, Any],
    afternoon: dict[str, Any],
    afternoon_intraday: dict[str, Any],
    morning: dict[str, Any],
    closing: dict[str, Any],
    weekend_news: dict[str, Any],
    weekly_strategy: dict[str, Any],
    monthly_strategy: dict[str, Any],
    after_hours: dict[str, Any],
    phase5: dict[str, Any],
) -> dict[str, Any]:
    case_id = case["case_id"]
    if case_id == "case_12_after_hours_trigger_send":
        return {
            "status": quality_status_for_score(int(case["quality_score"])),
            "delivery_decision": delivery_decision_for(
                schedule_type="non_regular",
                quality_score=int(case["quality_score"]),
                has_unresolved_block=False,
                conditional_trigger=case["conditional_trigger"],
            ),
            "block_issue_codes": [],
            "warn_issue_codes": [],
        }
    if case_id == "case_13_after_hours_no_trigger_do_not_send":
        return {
            "status": quality_status_for_score(int(case["quality_score"])),
            "delivery_decision": delivery_decision_for(
                schedule_type="non_regular",
                quality_score=int(case["quality_score"]),
                has_unresolved_block=False,
                conditional_trigger=case["conditional_trigger"],
            ),
            "block_issue_codes": [],
            "warn_issue_codes": [],
        }

    base_structured = structured
    base_evidence = evidence
    if case_id in AFTERNOON_CASE_IDS:
        base_structured = afternoon["structured"]
        base_evidence = afternoon["evidence"]
    if case_id in AFTERNOON_INTRADAY_CASE_IDS:
        base_structured = afternoon_intraday["structured"]
        base_evidence = afternoon_intraday["evidence"]
    if case_id in MORNING_CASE_IDS:
        base_structured = morning["structured"]
        base_evidence = morning["evidence"]
    if case_id in CLOSING_CASE_IDS:
        base_structured = closing["structured"]
        base_evidence = closing["evidence"]
    if case_id in WEEKEND_NEWS_CASE_IDS:
        base_structured = weekend_news["structured"]
        base_evidence = weekend_news["evidence"]
    if case_id in WEEKLY_STRATEGY_CASE_IDS:
        base_structured = weekly_strategy["structured"]
        base_evidence = weekly_strategy["evidence"]
    if case_id in MONTHLY_STRATEGY_CASE_IDS:
        base_structured = monthly_strategy["structured"]
        base_evidence = monthly_strategy["evidence"]
    if case_id in AFTER_HOURS_CASE_IDS:
        base_structured = after_hours["structured"]
        base_evidence = after_hours["evidence"]
    if case_id in PHASE5_CASE_IDS:
        return _phase5_actual_for_case(case_id, phase5)

    mutated = _mutate_structured_for_case(case_id, base_structured)
    review = evaluate_quality(mutated, base_evidence)
    return {
        "status": review["status"],
        "delivery_decision": review["delivery_decision"],
        "block_issue_codes": [issue["code"] for issue in review["block_issues"]],
        "warn_issue_codes": [issue["code"] for issue in review["warn_issues"]],
        "professional_quality_score": review["professional_quality"]["score"],
        "professional_issue_codes": review["professional_quality"]["issue_codes"],
    }


def _mutate_structured_for_case(case_id: str, structured: dict[str, Any]) -> dict[str, Any]:
    data = clone_structured_briefing(structured)
    if case_id == "case_01_normal":
        return data
    if data.get("source_refs"):
        data["source_refs"][0]["source_tier"] = "A"
    if case_id == "case_02_missing_source_refs":
        data["source_refs"] = []
    elif case_id == "case_03_missing_analyst_take":
        data.pop("analyst_take", None)
    elif case_id == "case_04_unsupported_numbers":
        data["telegram"]["parts"][0] += "\n추가로 9999억원 유입이 확인됩니다."
    elif case_id == "case_05_buy_sell_or_price_target":
        data["telegram"]["parts"][0] += "\n매수 추천과 목표가 표현은 금지됩니다."
    elif case_id == "case_06_telegram_max_parts_exceeded":
        data["telegram"]["parts"].extend(["part 2", "part 3"])
    elif case_id == "case_07_unverified_assertion":
        data["telegram"]["parts"][0] += "\n전력기기 수주 확대 가능성 보도는 공식화된 사실입니다."
    elif case_id == "case_08_raw_needs_confirmation_label":
        data["telegram"]["parts"][0] += "\n확인 필요"
        data["quality_flags"]["has_raw_needs_confirmation_label"] = True
    elif case_id == "case_09_raw_data_gap_label":
        data["telegram"]["parts"][0] += "\n데이터 없음"
    elif case_id == "case_10_template_like_output":
        data["source_refs"][0]["source_tier"] = "A"
        data["quality_flags"]["template_like_output"] = True
    elif case_id == "case_11_regular_block_repair_then_send":
        data["source_refs"] = []
        data["telegram"]["parts"][0] += "\n추가로 9999억원 유입이 확인됩니다."
    elif case_id == "case_15_professional_quality_pass":
        return data
    elif case_id == "case_16_weak_market_character":
        data["market_character"] = "혼조 장세"
        data["one_line"] = "시장은 혼조입니다."
        data["analyst_take"]["market_character"] = "혼조 장세"
        data["analyst_take"]["core_judgment"] = "시장은 혼조입니다."
    elif case_id == "case_17_no_liquidity_quality":
        data["analyst_take"].pop("liquidity_quality", None)
        data["sections"][0]["analyst_comment"] = "장중 흐름을 확인합니다."
    elif case_id == "case_18_no_program_trade_view":
        data["analyst_take"].pop("program_trade_view", None)
        data["one_line"] = "지수 상승률보다 반도체 대형주에 붙은 외국인 수급이 오전 흐름의 핵심이다."
        data["analyst_take"]["core_judgment"] = "지수 상승률보다 반도체 대형주에 붙은 외국인 수급이 오전 흐름의 핵심이다."
        data["analyst_take"]["risk_case"] = "거래대금이 대형주에만 갇히면 장중 탄력은 둔화될 수 있다."
        data["analyst_take"]["next_1h_checkpoints"] = [
            item
            for item in data["analyst_take"].get("next_1h_checkpoints", [])
            if "프로그램" not in str(item)
        ]
        data["risk_notes"] = ["거래대금이 대형주에만 갇히면 장중 탄력은 둔화될 수 있다."]
        data["summary_bullets"] = [
            item
            for item in data.get("summary_bullets", [])
            if "프로그램" not in str(item)
        ]
        data["judgment_refs"] = [
            item
            for item in data.get("judgment_refs", [])
            if item.get("judgment_id") != "program_trade_view"
        ]
        for item in data["judgment_refs"]:
            if item.get("judgment_id") == "market_character":
                item["rationale"] = "시장 성격은 거래대금과 외국인·기관 수급의 방향을 함께 묶어 판단한다."
            if item.get("judgment_id") == "risk_case":
                item["statement"] = "거래대금이 대형주에만 갇히면 장중 탄력은 둔화될 수 있다."
        data["sections"] = [
            section
            for section in data["sections"]
            if section.get("section_id") != "program_trade"
        ]
        data["telegram"]["parts"][0] = data["telegram"]["parts"][0].replace(
            "프로그램 매매가 KOSPI 하단을 지지하고 있어 장 초반 흐름은 방어적 상승에 가깝다.\n\n",
            "",
        )
        data["telegram"]["parts"][0] = data["telegram"]["parts"][0].replace(
            "프로그램 매수가 약해지고 거래대금이 대형주에만 갇히면 장중 탄력은 둔화될 수 있다.",
            "거래대금이 대형주에만 갇히면 장중 탄력은 둔화될 수 있다.",
        )
        data["telegram"]["parts"][0] = data["telegram"]["parts"][0].replace(
            ", 프로그램 순매수가 11시 이후에도 유지되는지",
            "",
        )
    elif case_id == "case_19_news_summary_dominant":
        data["market_character"] = "반도체 뉴스 중심 수급 확인 장세"
        data["one_line"] = "뉴스 보도와 재료 뉴스가 시장 관심을 만들고 있습니다."
        data["analyst_take"] = {
            "market_character": "반도체 뉴스 중심 수급 확인 장세",
            "core_judgment": "뉴스 보도와 재료 뉴스가 시장 관심을 만들고 있습니다.",
            "risk_case": "뉴스 흐름을 계속 확인합니다.",
            "what_to_watch": ["주요 뉴스 보도"],
            "confidence": "medium",
        }
        data["narrative_blocks"] = [
            {
                "block_id": "news_summary",
                "role": "summary",
                "title": "뉴스 요약",
                "text": "뉴스 보도와 재료 뉴스가 이어지고 있습니다. 뉴스 흐름은 긍정적이고 보도 재료가 시장 관심을 만들고 있습니다.",
            }
        ]
        data["telegram"]["parts"][0] = (
            "[오전장중] 뉴스 보도와 재료 뉴스가 많습니다.\n\n"
            "뉴스가 긍정적이고 보도 재료가 이어집니다.\n\n"
            "뉴스 흐름을 계속 봅니다."
        )
        data["summary_bullets"] = ["뉴스 보도와 재료 뉴스가 시장 관심을 만들고 있습니다."]
        data["sections"] = []
        data["risk_notes"] = ["뉴스 흐름을 계속 확인합니다."]
        data["judgment_refs"] = [
            {
                "judgment_id": "news_summary",
                "path": "narrative_blocks[0].text",
                "statement": "뉴스 보도와 재료 뉴스가 시장 관심을 만들고 있습니다.",
                "source_refs": ["fixtures/intraday_sample_input.json"],
                "data_refs": [],
                "rationale": "뉴스 중심 샘플의 판단 근거를 의도적으로 약하게 둔다.",
            }
        ]
    elif case_id == "case_20_generic_risk_comment":
        data["analyst_take"]["risk_case"] = "리스크를 확인합니다."
        data["risk_notes"] = ["리스크를 확인합니다."]
    elif case_id == "case_21_weak_checkpoints":
        data["analyst_take"].pop("next_1h_checkpoints", None)
        data["analyst_take"]["what_to_watch"] = ["시장 흐름"]
    elif case_id == "case_22_missing_judgment_refs":
        data["judgment_refs"] = []
    elif case_id == "case_23_template_repetition_phrase":
        data["quality_flags"]["template_like_output"] = True
        data["narrative_blocks"] = [
            {
                "block_id": "b1",
                "role": "analysis",
                "title": "반복 1",
                "text": "현재 시장은 확인이 필요합니다. 현재 시장은 확인이 필요합니다.",
            },
            {
                "block_id": "b2",
                "role": "analysis",
                "title": "반복 2",
                "text": "현재 시장은 확인이 필요합니다. 현재 시장은 확인이 필요합니다.",
            },
        ]
    elif case_id == "case_24_low_density_telegram":
        data["telegram"]["parts"] = ["[오전장중] 시장을 봅니다."]
    elif case_id == "case_25_afternoon_normal":
        return data
    elif case_id == "case_26_afternoon_morning_scenario_mismatch":
        data["analyst_take"]["morning_flow_persistence"] = (
            "오전 반도체 중심 시나리오는 오후 수급과 거래대금이 약해지며 유효성이 낮아졌다."
        )
        data["analyst_take"]["core_judgment"] = (
            "오후 핵심 판단은 오전 반도체 중심 수급과 거래대금이 약해지며 오전 시나리오가 흔들렸고, 장마감 전 방어력이 약해졌다는 점이다."
        )
        data["analyst_take"]["risk_case"] = (
            "외국인 순매수가 더 약해지고 프로그램 매매가 순매도로 돌아서면 장마감 전 지수 하단이 흔들릴 수 있다."
        )
        data["one_line"] = data["analyst_take"]["core_judgment"]
        data["market_character"] = "오전 시나리오가 약해진 오후 수급 재검증 장세"
        data["analyst_take"]["market_character"] = data["market_character"]
        data["telegram"]["parts"][0] = (
            "[오후] 현재 시장은 오전 시나리오가 약해진 오후 수급 재검증 장세입니다.\n\n"
            "오후 핵심 판단은 오전 반도체 중심 수급과 거래대금이 약해지며 오전 시나리오가 흔들렸다는 점입니다. "
            "장마감 전에는 외국인 순매수 유지와 프로그램 매매 방향 전환 여부가 중요합니다.\n\n"
            "체크포인트는 반도체 거래대금 재확대 여부, 외국인 KOSPI 순매수 유지 여부, 프로그램 매매 전환 여부입니다.\n\n"
            "외국인 순매수가 더 약해지고 프로그램 매매가 순매도로 돌아서면 장마감 전 지수 하단이 흔들릴 수 있습니다."
        )
    elif case_id == "case_27_afternoon_missing_morning_flow_persistence":
        data["analyst_take"].pop("morning_flow_persistence", None)
        data["judgment_refs"] = [
            item
            for item in data.get("judgment_refs", [])
            if item.get("judgment_id") != "morning_flow_persistence"
        ]
    elif case_id == "case_28_afternoon_no_turnover_expansion":
        data["analyst_take"].pop("turnover_expansion_view", None)
        data["analyst_take"]["core_judgment"] = "오후 핵심 판단은 오전 반도체 중심 수급이 아직 유지된다는 점이다."
        data["one_line"] = data["analyst_take"]["core_judgment"]
        data["narrative_blocks"][0]["text"] = (
            "오후 브리핑의 핵심은 오전에 세운 반도체 주도 시나리오가 유지되는지 확인하는 것이다. "
            "현재는 외국인 순매수가 이어지며 오전 판단을 일부 지지한다."
        )
        data["telegram"]["parts"][0] = data["telegram"]["parts"][0].replace("거래대금", "수급")
    elif case_id == "case_29_afternoon_weak_close_checkpoints":
        data["analyst_take"].pop("what_to_watch", None)
        data["analyst_take"]["afternoon_strategy_points"] = ["시장 흐름"]
    elif case_id == "case_30_afternoon_professional_quality_below_threshold":
        data["market_character"] = "혼조 장세"
        data["one_line"] = "오후 시장은 혼조입니다."
        data["analyst_take"] = {
            "market_character": "혼조 장세",
            "core_judgment": "오후 시장은 혼조입니다.",
            "risk_case": "리스크를 확인합니다.",
            "confidence": "medium",
        }
        data["narrative_blocks"] = [
            {
                "block_id": "generic",
                "role": "summary",
                "title": "오후 요약",
                "text": "오후 시장은 혼조입니다. 뉴스와 재료를 확인합니다.",
            }
        ]
        data["summary_bullets"] = ["오후 시장은 혼조입니다."]
        data["sections"] = []
        data["risk_notes"] = ["리스크를 확인합니다."]
        data["judgment_refs"] = []
        data["telegram"]["parts"] = ["[오후] 오후 시장은 혼조입니다."]
    elif case_id == "case_31_afternoon_intraday_normal":
        return data
    elif case_id == "case_32_afternoon_intraday_missing_flow_persistence":
        data["analyst_take"].pop("afternoon_flow_persistence", None)
        data["judgment_refs"] = [
            item
            for item in data.get("judgment_refs", [])
            if item.get("judgment_id") != "afternoon_flow_persistence"
        ]
    elif case_id == "case_33_afternoon_intraday_missing_program_shift":
        data["analyst_take"].pop("program_trade_shift", None)
        data["judgment_refs"] = [
            item
            for item in data.get("judgment_refs", [])
            if item.get("judgment_id") != "program_trade_shift"
        ]
    elif case_id == "case_34_afternoon_intraday_missing_sector_leadership":
        data["analyst_take"].pop("sector_leadership_status", None)
        data["judgment_refs"] = [
            item
            for item in data.get("judgment_refs", [])
            if item.get("judgment_id") != "sector_leadership_status"
        ]
    elif case_id == "case_35_afternoon_intraday_weak_closing_watchpoints":
        data["analyst_take"].pop("closing_watchpoints", None)
    elif case_id == "case_36_morning_normal":
        return data
    elif case_id == "case_37_morning_missing_overnight_to_korea_link":
        data["analyst_take"].pop("overnight_to_korea_link", None)
        data["judgment_refs"] = [
            item
            for item in data.get("judgment_refs", [])
            if item.get("judgment_id") != "overnight_to_korea_link"
        ]
    elif case_id == "case_38_morning_missing_opening_30min_check":
        data["analyst_take"].pop("opening_30min_check", None)
    elif case_id == "case_39_closing_normal":
        return data
    elif case_id == "case_40_closing_missing_what_matters_tomorrow":
        data["analyst_take"].pop("what_matters_tomorrow", None)
        data["judgment_refs"] = [
            item
            for item in data.get("judgment_refs", [])
            if item.get("judgment_id") != "what_matters_tomorrow"
        ]
    elif case_id == "case_41_closing_missing_base_case":
        data["analyst_take"].pop("base_case", None)
        data["judgment_refs"] = [
            item
            for item in data.get("judgment_refs", [])
            if item.get("judgment_id") != "base_case"
        ]
    elif case_id == "case_42_weekend_news_normal":
        return data
    elif case_id == "case_43_weekend_news_missing_weekend_to_monday_link":
        data["analyst_take"].pop("weekend_to_monday_link", None)
        data["judgment_refs"] = [
            item
            for item in data.get("judgment_refs", [])
            if item.get("judgment_id") != "weekend_to_monday_link"
        ]
    elif case_id == "case_44_weekend_news_missing_global_risk_view":
        data["analyst_take"].pop("global_risk_view", None)
        data["judgment_refs"] = [
            item
            for item in data.get("judgment_refs", [])
            if item.get("judgment_id") != "global_risk_view"
        ]
    elif case_id == "case_45_weekend_news_missing_monday_opening_checkpoints":
        data["analyst_take"].pop("monday_opening_checkpoints", None)
    elif case_id == "case_46_weekly_strategy_normal":
        return data
    elif case_id == "case_47_weekly_strategy_missing_market_structure":
        data["analyst_take"].pop("weekly_market_structure", None)
        data["judgment_refs"] = [
            item
            for item in data.get("judgment_refs", [])
            if item.get("judgment_id") != "weekly_market_structure"
        ]
    elif case_id == "case_48_weekly_strategy_missing_sector_rotation":
        data["analyst_take"].pop("sector_rotation_summary", None)
        data["judgment_refs"] = [
            item
            for item in data.get("judgment_refs", [])
            if item.get("judgment_id") != "sector_rotation_summary"
        ]
    elif case_id == "case_49_weekly_strategy_missing_next_week_priority":
        data["analyst_take"].pop("next_week_priority", None)
        data["judgment_refs"] = [
            item
            for item in data.get("judgment_refs", [])
            if item.get("judgment_id") != "next_week_priority"
        ]
    elif case_id == "case_50_weekly_strategy_missing_next_week_checkpoints":
        data["analyst_take"].pop("next_week_checkpoints", None)
    elif case_id == "case_51_monthly_strategy_normal":
        return data
    elif case_id == "case_52_monthly_strategy_missing_market_structure":
        data["analyst_take"].pop("monthly_market_structure", None)
        data["judgment_refs"] = [
            item
            for item in data.get("judgment_refs", [])
            if item.get("judgment_id") != "monthly_market_structure"
        ]
    elif case_id == "case_53_monthly_strategy_missing_industry_cycle":
        data["analyst_take"].pop("industry_cycle_view", None)
        data["judgment_refs"] = [
            item
            for item in data.get("judgment_refs", [])
            if item.get("judgment_id") != "industry_cycle_view"
        ]
    elif case_id == "case_54_monthly_strategy_missing_capital_flow":
        data["analyst_take"].pop("capital_flow_view", None)
        data["judgment_refs"] = [
            item
            for item in data.get("judgment_refs", [])
            if item.get("judgment_id") != "capital_flow_view"
        ]
    elif case_id == "case_55_monthly_strategy_missing_next_month_priority":
        data["analyst_take"].pop("next_month_priority", None)
        data["judgment_refs"] = [
            item
            for item in data.get("judgment_refs", [])
            if item.get("judgment_id") != "next_month_priority"
        ]
    elif case_id == "case_56_monthly_strategy_missing_next_month_checkpoints":
        data["analyst_take"].pop("next_month_checkpoints", None)
    elif case_id == "case_57_after_hours_normal_trigger_send":
        return data
    elif case_id == "case_58_after_hours_no_trigger_do_not_send":
        data["delivery_policy"]["conditional_trigger"] = None
    elif case_id == "case_59_after_hours_missing_trigger_view":
        data["analyst_take"].pop("after_hours_trigger", None)
        data["judgment_refs"] = [
            item
            for item in data.get("judgment_refs", [])
            if item.get("judgment_id") != "after_hours_trigger"
        ]
    elif case_id == "case_60_after_hours_missing_next_day_strategy_change":
        data["analyst_take"].pop("next_day_strategy_change", None)
        data["judgment_refs"] = [
            item
            for item in data.get("judgment_refs", [])
            if item.get("judgment_id") != "next_day_strategy_change"
        ]
    elif case_id == "case_61_after_hours_missing_nxt_after_market_view":
        data["analyst_take"].pop("nxt_after_market_view", None)
        data["judgment_refs"] = [
            item
            for item in data.get("judgment_refs", [])
            if item.get("judgment_id") != "nxt_after_market_view"
        ]
    elif case_id == "case_62_after_hours_missing_overnight_risk_view":
        data["analyst_take"].pop("overnight_risk_view", None)
        data["judgment_refs"] = [
            item
            for item in data.get("judgment_refs", [])
            if item.get("judgment_id") != "overnight_risk_view"
        ]
    elif case_id == "case_63_after_hours_missing_next_day_checkpoints":
        data["analyst_take"].pop("next_day_checkpoints", None)
    return data


def _afternoon_context(project_root: Path) -> dict[str, Any]:
    fixture = load_fixture(project_root / "fixtures" / "afternoon_sample_input.json")
    evidence = generate_evidence_pack(fixture)
    structured = build_structured_briefing(
        fixture,
        evidence,
        fixture.data["expected_analysis_output"],
    )
    return {"evidence": evidence, "structured": structured}


def _afternoon_intraday_context(project_root: Path) -> dict[str, Any]:
    fixture = load_fixture(project_root / "fixtures" / "afternoon_intraday_sample_input.json")
    evidence = generate_evidence_pack(fixture)
    structured = build_structured_briefing(
        fixture,
        evidence,
        fixture.data["expected_analysis_output"],
    )
    return {"evidence": evidence, "structured": structured}


def _morning_context(project_root: Path) -> dict[str, Any]:
    fixture = load_fixture(project_root / "fixtures" / "morning_sample_input.json")
    evidence = generate_evidence_pack(fixture)
    structured = build_structured_briefing(
        fixture,
        evidence,
        fixture.data["expected_analysis_output"],
    )
    return {"evidence": evidence, "structured": structured}


def _closing_context(project_root: Path) -> dict[str, Any]:
    fixture = load_fixture(project_root / "fixtures" / "closing_sample_input.json")
    evidence = generate_evidence_pack(fixture)
    structured = build_structured_briefing(
        fixture,
        evidence,
        fixture.data["expected_analysis_output"],
    )
    return {"evidence": evidence, "structured": structured}


def _weekend_news_context(project_root: Path) -> dict[str, Any]:
    fixture = load_fixture(project_root / "fixtures" / "weekend_news_sample_input.json")
    evidence = generate_evidence_pack(fixture)
    structured = build_structured_briefing(
        fixture,
        evidence,
        fixture.data["expected_analysis_output"],
    )
    return {"evidence": evidence, "structured": structured}


def _weekly_strategy_context(project_root: Path) -> dict[str, Any]:
    fixture = load_fixture(project_root / "fixtures" / "weekly_strategy_sample_input.json")
    evidence = generate_evidence_pack(fixture)
    structured = build_structured_briefing(
        fixture,
        evidence,
        fixture.data["expected_analysis_output"],
    )
    return {"evidence": evidence, "structured": structured}


def _monthly_strategy_context(project_root: Path) -> dict[str, Any]:
    fixture = load_fixture(project_root / "fixtures" / "monthly_strategy_sample_input.json")
    evidence = generate_evidence_pack(fixture)
    structured = build_structured_briefing(
        fixture,
        evidence,
        fixture.data["expected_analysis_output"],
    )
    return {"evidence": evidence, "structured": structured}


def _after_hours_context(project_root: Path) -> dict[str, Any]:
    fixture = load_fixture(project_root / "fixtures" / "after_hours_sample_input.json")
    evidence = generate_evidence_pack(fixture)
    structured = build_structured_briefing(
        fixture,
        evidence,
        fixture.data["expected_analysis_output"],
    )
    return {"evidence": evidence, "structured": structured}


def _phase5_context(project_root: Path) -> dict[str, Any]:
    fixture = load_fixture(project_root / "fixtures" / "intraday_sample_input.json")
    evidence = generate_evidence_pack(fixture)
    master_context = build_master_context(project_root=project_root, fixture=fixture)
    event_clusters = build_event_clusters(fixture=fixture, evidence_pack=evidence)
    structured = build_structured_briefing(
        fixture,
        evidence,
        load_json_file(project_root / "samples" / "expected" / "analysis_output.sample.json"),
    )
    analyst_memo = build_analyst_memo(
        master_context=master_context,
        evidence_pack=evidence,
        event_clusters=event_clusters,
        structured_briefing=structured,
    )
    final_briefing = build_final_briefing(
        master_context=master_context,
        event_clusters=event_clusters,
        analyst_memo=analyst_memo,
        structured_briefing=structured,
    )
    duplicate_fixture_data = copy.deepcopy(fixture.data)
    duplicate_event = copy.deepcopy(duplicate_fixture_data["raw_data"]["events"][0])
    duplicate_event["event_id"] = "event_001_dup"
    duplicate_event["source"] = "fixture_duplicate_feed"
    duplicate_fixture_data["raw_data"]["events"].append(duplicate_event)
    duplicate_fixture = fixture.__class__(path=fixture.path, data=duplicate_fixture_data)
    duplicate_evidence = generate_evidence_pack(duplicate_fixture)
    duplicate_clusters = build_event_clusters(
        fixture=duplicate_fixture,
        evidence_pack=duplicate_evidence,
    )
    return {
        "evidence": evidence,
        "master_context": master_context,
        "event_clusters": event_clusters,
        "structured": structured,
        "analyst_memo": analyst_memo,
        "final_briefing": final_briefing,
        "duplicate_clusters": duplicate_clusters,
    }


def _phase5_actual_for_case(case_id: str, phase5: dict[str, Any]) -> dict[str, Any]:
    master_context = phase5["master_context"]
    event_clusters = phase5["event_clusters"]
    analyst_memo = phase5["analyst_memo"]
    final_briefing = phase5["final_briefing"]
    if case_id == "case_64_missing_master_context":
        master_context = None
    elif case_id == "case_65_missing_event_clusters":
        event_clusters = None
    elif case_id == "case_66_cluster_score_without_rationale":
        event_clusters = copy.deepcopy(event_clusters)
        event_clusters["clusters"][0]["impact_rationale"] = ""
    elif case_id == "case_67_missing_analyst_memo":
        analyst_memo = None
    elif case_id == "case_68_final_text_too_json_like":
        final_briefing = copy.deepcopy(final_briefing)
        final_briefing["parts"] = [
            "시장 성격: 반도체 중심\n핵심 판단: 수급 확인\n리스크: 조건 확인"
        ]
    elif case_id == "case_69_wrong_final_prompt_for_briefing":
        final_briefing = copy.deepcopy(final_briefing)
        final_briefing["prompt_profile"] = "final_writer.wrong_profile.v1"
    elif case_id == "case_70_event_clustering_deduplicates_news":
        review = evaluate_quality(
            phase5["structured"],
            phase5["evidence"],
            master_context=master_context,
            event_clusters=event_clusters,
            analyst_memo=analyst_memo,
            final_briefing=final_briefing,
            require_phase5_artifacts=True,
        )
        duplicate = phase5["duplicate_clusters"]["dedupe_summary"]
        return {
            "status": review["status"],
            "delivery_decision": review["delivery_decision"],
            "block_issue_codes": [issue["code"] for issue in review["block_issues"]],
            "warn_issue_codes": [issue["code"] for issue in review["warn_issues"]],
            "professional_quality_score": review["professional_quality"]["score"],
            "professional_issue_codes": review["professional_quality"]["issue_codes"],
            "phase5": {"dedupe_summary": duplicate},
        }

    review = evaluate_quality(
        phase5["structured"],
        phase5["evidence"],
        master_context=master_context,
        event_clusters=event_clusters,
        analyst_memo=analyst_memo,
        final_briefing=final_briefing,
        require_phase5_artifacts=True,
    )
    return {
        "status": review["status"],
        "delivery_decision": review["delivery_decision"],
        "block_issue_codes": [issue["code"] for issue in review["block_issues"]],
        "warn_issue_codes": [issue["code"] for issue in review["warn_issues"]],
        "professional_quality_score": review["professional_quality"]["score"],
        "professional_issue_codes": review["professional_quality"]["issue_codes"],
        "phase5": {},
    }


def _professional_expectation_passed(
    expectation: dict[str, Any],
    actual: dict[str, Any],
) -> bool:
    if not expectation:
        return True
    score = actual.get("professional_quality_score")
    if not isinstance(score, int):
        return False
    min_score = expectation.get("score_min")
    max_score = expectation.get("score_max")
    if isinstance(min_score, int) and score < min_score:
        return False
    if isinstance(max_score, int) and score > max_score:
        return False
    expected_codes = sorted(expectation.get("issue_codes", []))
    actual_codes = sorted(actual.get("professional_issue_codes", []))
    return actual_codes == expected_codes


def _phase5_expectation_passed(
    expectation: dict[str, Any],
    actual: dict[str, Any],
) -> bool:
    if not expectation:
        return True
    actual_phase5 = actual.get("phase5", {})
    expected_dedupe = expectation.get("dedupe_summary")
    if isinstance(expected_dedupe, dict):
        actual_dedupe = actual_phase5.get("dedupe_summary", {})
        for key, expected_value in expected_dedupe.items():
            if actual_dedupe.get(key) != expected_value:
                return False
    return True


def _next_issue_candidates(cases: list[dict[str, Any]]) -> list[str]:
    failed = [case["case_id"] for case in cases if not case["passed"]]
    if not failed:
        return []
    return [f"Investigate eval mismatch: {case_id}" for case_id in failed]


def _render_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Eval Report",
        "",
        f"- case_set_id: {report['case_set_id']}",
        f"- passed: {report['passed']}/{report['case_count']}",
        f"- failed: {report['failed']}",
        "",
        "| case_id | result |",
        "|---|---|",
    ]
    for case in report["cases"]:
        lines.append(f"| {case['case_id']} | {'PASS' if case['passed'] else 'FAIL'} |")
    if report["next_issue_candidates"]:
        lines.extend(["", "## Next Issue Candidates", ""])
        lines.extend(f"- {item}" for item in report["next_issue_candidates"])
    return "\n".join(lines) + "\n"
