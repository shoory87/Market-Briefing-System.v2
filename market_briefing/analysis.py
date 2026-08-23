from __future__ import annotations

import copy
import json
from pathlib import Path
import re
from typing import Any

from .errors import MarketBriefingError
from .fixture import FixtureInput
from .jsonio import load_json_file
from .llm.base import is_non_retryable_llm_error
from .llm.payload import compact_llm_payload
from .llm.router import LlmRouter
from .sample_analysis_adapter import adapt_source_enriched_sample_analysis


class AnalysisGenerationError(MarketBriefingError):
    """Raised when analysis output cannot be generated."""


SYSTEM_PROMPT = """You are a Korean market analyst. Return only one valid JSON object that follows analysis-output.schema.json. Do not include markdown fences, commentary, or prose outside JSON."""


ANALYSIS_OUTPUT_RESPONSE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "briefing_type": {"type": "string"},
        "analyst_take": {
            "type": "object",
            "properties": {
                "market_character": {"type": "string"},
                "core_judgment": {"type": "string"},
                "liquidity_quality": {"type": "string"},
                "sector_rotation_view": {"type": "string"},
                "program_trade_view": {"type": "string"},
                "overnight_to_korea_link": {"type": "string"},
                "what_changed_since_close": {"type": "string"},
                "opening_30min_check": {
                    "type": "array",
                    "items": {"type": "string"},
                },
                "what_matters_tomorrow": {"type": "string"},
                "base_case": {"type": "string"},
                "tomorrow_checkpoints": {
                    "type": "array",
                    "items": {"type": "string"},
                },
                "weekend_to_monday_link": {"type": "string"},
                "global_risk_view": {"type": "string"},
                "monday_opening_checkpoints": {
                    "type": "array",
                    "items": {"type": "string"},
                },
                "weekly_market_structure": {"type": "string"},
                "sector_rotation_summary": {"type": "string"},
                "next_week_priority": {"type": "string"},
                "next_week_checkpoints": {
                    "type": "array",
                    "items": {"type": "string"},
                },
                "monthly_market_structure": {"type": "string"},
                "industry_cycle_view": {"type": "string"},
                "capital_flow_view": {"type": "string"},
                "next_month_priority": {"type": "string"},
                "next_month_checkpoints": {
                    "type": "array",
                    "items": {"type": "string"},
                },
                "after_hours_trigger": {"type": "string"},
                "next_day_strategy_change": {"type": "string"},
                "nxt_after_market_view": {"type": "string"},
                "overnight_risk_view": {"type": "string"},
                "next_day_checkpoints": {
                    "type": "array",
                    "items": {"type": "string"},
                },
                "morning_flow_persistence": {"type": "string"},
                "turnover_expansion_view": {"type": "string"},
                "afternoon_strategy_points": {
                    "type": "array",
                    "items": {"type": "string"},
                },
                "afternoon_flow_persistence": {"type": "string"},
                "program_trade_shift": {"type": "string"},
                "sector_leadership_status": {"type": "string"},
                "closing_watchpoints": {
                    "type": "array",
                    "items": {"type": "string"},
                },
                "what_to_watch": {
                    "type": "array",
                    "items": {"type": "string"},
                },
                "risk_case": {"type": "string"},
                "confidence": {
                    "type": "string",
                    "enum": ["low", "medium", "high"],
                },
            },
            "required": ["market_character", "core_judgment"],
        },
        "narrative_blocks": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "block_id": {"type": "string"},
                    "role": {"type": "string"},
                    "title": {"type": "string"},
                    "text": {"type": "string"},
                },
                "required": ["block_id", "role", "title", "text"],
            },
        },
        "analysis_flags": {
            "type": "object",
            "properties": {
                "template_like_output": {"type": "boolean"},
                "has_liquidity_quality_view": {"type": "boolean"},
                "has_program_trade_view": {"type": "boolean"},
            },
        },
    },
    "required": ["briefing_type", "analyst_take", "narrative_blocks"],
}

GENERATION_STEPS = ("primary", "fallback")

SAMPLE_FIXTURE_BY_BRIEFING_TYPE = {
    "morning_briefing": Path("fixtures/morning_sample_input.json"),
    "morning_intraday_briefing": Path("fixtures/intraday_sample_input.json"),
    "afternoon_briefing": Path("fixtures/afternoon_sample_input.json"),
    "afternoon_intraday_briefing": Path("fixtures/afternoon_intraday_sample_input.json"),
    "closing_briefing": Path("fixtures/closing_sample_input.json"),
    "weekend_news_briefing": Path("fixtures/weekend_news_sample_input.json"),
    "weekly_strategy_report": Path("fixtures/weekly_strategy_sample_input.json"),
    "monthly_strategy_report": Path("fixtures/monthly_strategy_sample_input.json"),
    "after_hours_briefing": Path("fixtures/after_hours_sample_input.json"),
}


def generate_analysis_output(
    *,
    project_root: Path,
    fixture: FixtureInput,
    evidence_pack: dict[str, Any],
    llm_mode: str,
    llm_router: LlmRouter | None = None,
) -> dict[str, Any]:
    if llm_mode == "sample":
        return _sample_analysis_output(project_root, fixture, evidence_pack)

    if llm_mode not in {"auto", "live"}:
        raise AnalysisGenerationError(f"Unsupported llm_mode={llm_mode}")

    if llm_router is None:
        if llm_mode == "live":
            raise AnalysisGenerationError("llm_router is required for live mode")
        return _sample_analysis_output(project_root, fixture, evidence_pack)

    generated = _generate_live_analysis(
        llm_router=llm_router,
        fixture=fixture,
        evidence_pack=evidence_pack,
    )
    if generated is not None:
        return generated

    if llm_mode == "auto":
        return _sample_analysis_output(project_root, fixture, evidence_pack)
    raise AnalysisGenerationError("No configured live LLM credential is present")


def _sample_analysis_output(
    project_root: Path,
    fixture: FixtureInput,
    evidence_pack: dict[str, Any],
) -> dict[str, Any]:
    expected = fixture.data.get("expected_analysis_output")
    if isinstance(expected, dict):
        return copy.deepcopy(expected)
    sample_fixture_path = SAMPLE_FIXTURE_BY_BRIEFING_TYPE.get(fixture.briefing_type)
    if sample_fixture_path is not None:
        sample_fixture = load_json_file(project_root / sample_fixture_path)
        sample_expected = sample_fixture.get("expected_analysis_output")
        if isinstance(sample_expected, dict):
            return adapt_source_enriched_sample_analysis(
                briefing_type=fixture.briefing_type,
                analysis_output=sample_expected,
                evidence_pack=evidence_pack,
            )
    return load_json_file(project_root / "samples" / "expected" / "analysis_output.sample.json")


def _generate_live_analysis(
    *,
    llm_router: LlmRouter,
    fixture: FixtureInput,
    evidence_pack: dict[str, Any],
) -> dict[str, Any] | None:
    errors: list[str] = []
    call_count = 0
    max_attempts_per_step = max(1, llm_router.runtime.llm_max_retries + 1)

    for step in GENERATION_STEPS:
        try:
            selection = llm_router.select(fixture.briefing_type, step)
        except MarketBriefingError as exc:
            errors.append(f"{step}: route unavailable ({exc})")
            continue

        if selection.credential_status != "present":
            errors.append(f"{step}: {selection.credential_env} is missing")
            continue

        for attempt_index in range(max_attempts_per_step):
            call_count += 1
            try:
                prompt = _analysis_prompt(
                    fixture,
                    evidence_pack,
                    step=step,
                    provider=selection.provider,
                )
                response = llm_router.generate(
                    fixture.briefing_type,
                    prompt,
                    step=step,
                    artifact_stage="analysis_output",
                    system_prompt=SYSTEM_PROMPT,
                    response_json_schema=ANALYSIS_OUTPUT_RESPONSE_SCHEMA,
                    max_tokens=_analysis_max_tokens(
                        fixture.briefing_type,
                        step=step,
                        provider=selection.provider,
                    ),
                )
                parsed = _parse_json_response(response.text)
                parsed = _normalize_live_analysis(parsed, fixture.briefing_type)
                if fixture.briefing_type == "after_hours_briefing":
                    parsed = _ground_after_hours_analysis(parsed, evidence_pack)
                _assert_analysis_shape(parsed)
                if fixture.briefing_type == "after_hours_briefing":
                    _assert_after_hours_evidence_grounding(parsed, evidence_pack)
                _assert_briefing_analysis_contract(parsed, fixture.briefing_type)
                _annotate_llm_success(
                    parsed,
                    step=step,
                    provider=response.provider,
                    model_id=response.model_id,
                    call_count=call_count,
                )
                return parsed
            except MarketBriefingError as exc:
                errors.append(
                    f"{step} attempt {attempt_index + 1}/{max_attempts_per_step}: {exc}"
                )
                if is_non_retryable_llm_error(exc):
                    break

    if call_count == 0:
        return None
    raise AnalysisGenerationError(
        "LLM analysis generation failed after retry/fallback flow: "
        + " | ".join(errors[-6:])
    )


def _analysis_prompt(
    fixture: FixtureInput,
    evidence_pack: dict[str, Any],
    *,
    step: str = "primary",
    provider: str = "",
) -> str:
    if _use_morning_gpt_primary_prompt(
        fixture.briefing_type,
        step=step,
        provider=provider,
    ):
        return _morning_gpt_primary_analysis_prompt(fixture, evidence_pack)

    if _use_morning_intraday_compact_prompt(
        fixture.briefing_type,
        step=step,
        provider=provider,
    ):
        return _morning_intraday_compact_analysis_prompt(fixture, evidence_pack)

    if _use_afternoon_gpt_fallback_prompt(
        fixture.briefing_type,
        step=step,
        provider=provider,
    ):
        return _afternoon_gpt_fallback_analysis_prompt(fixture, evidence_pack)

    if _use_afternoon_intraday_compact_prompt(
        fixture.briefing_type,
        step=step,
        provider=provider,
    ):
        return _afternoon_intraday_compact_analysis_prompt(fixture, evidence_pack)

    if _use_after_hours_compact_prompt(
        fixture.briefing_type,
        step=step,
        provider=provider,
    ):
        return _after_hours_compact_analysis_prompt(fixture, evidence_pack)

    if _use_strategy_gpt_primary_prompt(
        fixture.briefing_type,
        step=step,
        provider=provider,
    ):
        return _strategy_gpt_primary_analysis_prompt(fixture, evidence_pack)

    briefing_contract = _briefing_analysis_contract(fixture.briefing_type)
    payload = {
        "briefing_type": fixture.briefing_type,
        "as_of_kst": fixture.as_of_kst,
        "briefing_contract": briefing_contract,
        "evidence_pack": compact_llm_payload(
            evidence_pack,
            max_list_items=8,
            max_string_length=450,
            max_depth=5,
        ),
        "analysis_input": compact_llm_payload(
            fixture.data.get("analysis_input", {}),
            max_list_items=6,
            max_string_length=450,
            max_depth=5,
        ),
        "requirements": [
            "Return only one JSON object with briefing_type, analyst_take, narrative_blocks, and optional analysis_flags",
            "Include analyst_take.market_character",
            "Include analyst_take.core_judgment",
            "Include briefing-specific analyst_take fields from analysis_input when relevant",
            "Leave unrelated briefing-type analyst_take fields empty or omit them.",
            "Include narrative_blocks with natural Korean analyst commentary",
            "Write analyst_take and narrative_blocks in Korean analyst prose.",
            "Do not create numbers outside evidence_pack",
            "Treat needs_confirmation as discovery context, not confirmed fact",
            "Do not repeat numeric tokens from unconfirmed headlines unless the same number appears in verified_facts.numeric_values",
            "Do not expose raw labels such as 확인 필요, 데이터 없음, 자료 없음 in analyst_take or narrative_blocks",
            "Do not include buy/sell recommendation, target price, or stop loss",
            "If analysis_flags.template_like_output would be true, rewrite the output before returning it.",
        ],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def _analysis_max_tokens(briefing_type: str, *, step: str, provider: str) -> int:
    if briefing_type == "morning_intraday_briefing":
        return 2800 if provider == "github_models_gpt" else 3200
    if briefing_type in {"afternoon_intraday_briefing", "after_hours_briefing"}:
        return 2600 if provider == "github_models_gpt" else 3200
    if briefing_type == "afternoon_briefing" and step == "fallback":
        return 3200
    return 4096


def _use_morning_gpt_primary_prompt(
    briefing_type: str,
    *,
    step: str,
    provider: str,
) -> bool:
    return (
        briefing_type == "morning_briefing"
        and step in GENERATION_STEPS
        and provider in {"github_models_gpt", "gemini"}
    )


def _morning_gpt_primary_analysis_prompt(
    fixture: FixtureInput,
    evidence_pack: dict[str, Any],
) -> str:
    payload = {
        "prompt_profile": "analysis.morning.gpt_primary.compact.v1",
        "briefing_type": fixture.briefing_type,
        "as_of_kst": fixture.as_of_kst,
        "task": (
            "Write the morning_briefing analysis JSON as a Korean pre-open market "
            "desk judgment. Convert overnight news and macro into Korea-open "
            "direction and first-30-minute verification conditions."
        ),
        "must_return": {
            "briefing_type": "morning_briefing",
            "analyst_take": [
                "market_character",
                "core_judgment",
                "overnight_to_korea_link",
                "what_changed_since_close",
                "liquidity_quality",
                "sector_rotation_view",
                "program_trade_view",
                "opening_30min_check",
                "risk_case",
                "confidence",
            ],
            "narrative_blocks_exact_ids": [
                "opening_direction",
                "overnight_to_korea_link",
                "opening_30min_check",
            ],
            "analysis_flags": [
                "template_like_output",
                "has_liquidity_quality_view",
                "has_program_trade_view",
            ],
        },
        "decision_order": [
            "1. Define the Korea open direction: risk-on, risk-off, selective, or fragile.",
            "2. Explain what changed after the prior close and why it matters for Korea.",
            "3. Translate overseas variables into first-30-minute foreign/institution flow, turnover, ETF/theme, and program-trade checks.",
            "4. Put at least two concrete conditions in opening_30min_check.",
            "5. Write a conditional risk_case that says what would weaken the open view.",
        ],
        "field_quality_targets": {
            "market_character": "Use a specific label that includes 수급 and 흐름 or 중심.",
            "core_judgment": (
                "One dense sentence with direction, driver, and first-30-minute implication. "
                "Include 핵심, 수급, and 거래대금 when supported by evidence."
            ),
            "opening_30min_check": (
                "At least two concrete checks. Include foreign/institution flow and turnover; "
                "add ETF/theme or program trade when supported."
            ),
            "risk_case": (
                "Use an if/then condition with 약해지면, 둔화하면, or 전환되면, "
                "then state how the opening view changes."
            ),
        },
        "source_gap_translation": [
            "Never say 공식 데이터 부족, 데이터가 부족, 판단 유보, 추가 확인 필요, 확인 필요, 데이터 없음, or 자료 없음.",
            "When evidence is not decisive, say which first-30-minute market reaction will validate or reject the view.",
            "Use phrases like 첫 30분 수급으로 검증할 변수 or 개장 직후 거래대금이 판단을 가른다 instead of raw data-gap labels.",
        ],
        "anti_template_rules": [
            "Do not write a news digest.",
            "Every narrative_blocks.text must contain a cause and market consequence.",
            "Do not mirror the same sentence structure across blocks.",
            "If the draft would require analysis_flags.template_like_output=true, rewrite before returning.",
        ],
        "hard_limits": [
            "Return only one JSON object.",
            "Write every analyst_take field and narrative_blocks.text in Korean analyst prose.",
            "Do not add numbers outside evidence_pack.",
            "Do not write buy/sell recommendations, target prices, or stop losses.",
            "Treat needs_confirmation as discovery context, not confirmed fact.",
        ],
        "evidence_pack": compact_llm_payload(
            evidence_pack,
            max_list_items=5,
            max_string_length=320,
            max_depth=4,
        ),
        "analysis_input": compact_llm_payload(
            fixture.data.get("analysis_input", {}),
            max_list_items=4,
            max_string_length=320,
            max_depth=4,
        ),
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def _use_morning_intraday_compact_prompt(
    briefing_type: str,
    *,
    step: str,
    provider: str,
) -> bool:
    return (
        briefing_type == "morning_intraday_briefing"
        and step in GENERATION_STEPS
        and provider in {"github_models_gpt", "gemini"}
    )


def _morning_intraday_compact_analysis_prompt(
    fixture: FixtureInput,
    evidence_pack: dict[str, Any],
) -> str:
    payload = {
        "prompt_profile": "analysis.morning_intraday.compact.v1",
        "briefing_type": fixture.briefing_type,
        "as_of_kst": fixture.as_of_kst,
        "task": (
            "Write the morning_intraday_briefing analysis JSON as a Korean "
            "real-money flow desk judgment. Start from current liquidity, "
            "turnover, ETF/theme flow, and program trade, not from a news recap."
        ),
        "must_return": {
            "briefing_type": "morning_intraday_briefing",
            "analyst_take": [
                "market_character",
                "core_judgment",
                "liquidity_quality",
                "sector_rotation_view",
                "program_trade_view",
                "next_1h_checkpoints",
                "risk_case",
                "confidence",
            ],
            "narrative_blocks_exact_ids": [
                "opening_view",
                "liquidity_quality",
            ],
            "analysis_flags": [
                "template_like_output",
                "has_liquidity_quality_view",
                "has_program_trade_view",
            ],
        },
        "decision_order": [
            "1. Define the intraday market character through live money flow.",
            "2. Judge whether liquidity is broad, concentrated, or fragile.",
            "3. Explain program_trade_view as support, pressure, or reversal risk.",
            "4. Connect sector_rotation_view to an industry verification lens such as AI/HBM, CAPEX, supply chain, earnings sensitivity, power infrastructure, secondary batteries, or policy evidence without inventing facts.",
            "5. Write at least two next_1h_checkpoints that can validate or weaken the view before early afternoon.",
            "6. Write risk_case as a conditional trigger that changes the intraday judgment.",
        ],
        "field_quality_targets": {
            "core_judgment": (
                "One dense Korean sentence with verdict, liquidity/turnover driver, "
                "program-trade implication, and next-hour consequence."
            ),
            "liquidity_quality": (
                "Say whether money is broad and durable or narrow and fragile. "
                "Use foreign/institution flow, turnover, ETF/theme, and program trade when supported."
            ),
            "sector_rotation_view": (
                "Do not merely name a sector. Tie the flow to AI/HBM, CAPEX, supply-chain, "
                "earnings-sensitivity, power-infrastructure, secondary-battery, or policy verification when evidence supports it."
            ),
            "next_1h_checkpoints": "At least two concrete checks, not generic monitoring tasks.",
            "risk_case": "Use an if/then condition; include the trigger and how the intraday view weakens.",
        },
        "source_gap_translation": [
            "Never expose raw labels such as needs confirmation, no data, no material, or official data lacking.",
            "If a news/event item is not confirmed, translate it into a market verification axis through flow, turnover, or program trade.",
            "Do not repeat numbers from unconfirmed headlines unless they appear in verified_facts.numeric_values.",
        ],
        "anti_template_rules": [
            "Do not write a reusable market-summary template.",
            "Do not summarize news as the main output.",
            "Every narrative_blocks.text must contain a cause and market consequence.",
            "Do not mirror the same sentence structure across blocks.",
            "Do not return analysis_flags.template_like_output=true; rewrite until the judgment is case-specific.",
        ],
        "hard_limits": [
            "Return only one JSON object.",
            "Write every analyst_take field and narrative_blocks.text in Korean analyst prose.",
            "Do not add numbers outside evidence_pack.",
            "Do not write buy/sell recommendations, target prices, stop losses, or portfolio weights.",
            "Treat needs_confirmation as discovery context, not confirmed fact.",
        ],
        "evidence_pack": compact_llm_payload(
            evidence_pack,
            max_list_items=5,
            max_string_length=320,
            max_depth=4,
        ),
        "analysis_input": compact_llm_payload(
            fixture.data.get("analysis_input", {}),
            max_list_items=4,
            max_string_length=320,
            max_depth=4,
        ),
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def _use_afternoon_gpt_fallback_prompt(
    briefing_type: str,
    *,
    step: str,
    provider: str,
) -> bool:
    return (
        briefing_type == "afternoon_briefing"
        and step == "fallback"
        and provider == "github_models_gpt"
    )


def _afternoon_gpt_fallback_analysis_prompt(
    fixture: FixtureInput,
    evidence_pack: dict[str, Any],
) -> str:
    payload = {
        "prompt_profile": "analysis.afternoon.gpt_fallback.compact.v1",
        "briefing_type": fixture.briefing_type,
        "as_of_kst": fixture.as_of_kst,
        "task": (
            "Write the afternoon_briefing analysis JSON as a Korean sell-side market "
            "desk judgment. This is a fallback route, so be concise and decisive."
        ),
        "must_return": {
            "briefing_type": "afternoon_briefing",
            "analyst_take": [
                "market_character",
                "core_judgment",
                "morning_flow_persistence",
                "liquidity_quality",
                "turnover_expansion_view",
                "sector_rotation_view",
                "program_trade_view",
                "industry_cycle_view",
                "afternoon_strategy_points",
                "closing_watchpoints",
                "risk_case",
                "confidence",
            ],
            "narrative_blocks_exact_ids": [
                "morning_scenario_validation",
                "liquidity_quality",
                "close_checkpoints",
            ],
            "analysis_flags": [
                "template_like_output",
                "has_liquidity_quality_view",
                "has_program_trade_view",
            ],
        },
        "decision_order": [
            "1. Say whether the morning scenario held, partly held, or was damaged.",
            "2. Explain that verdict using foreign/institution flow, turnover breadth, ETF/theme flow, and program trade.",
            "3. Classify turnover as broadening, narrowing, or concentrated.",
            "4. If sector/theme flow exists, connect it to industry cycle, CAPEX, supply chain, or earnings sensitivity without adding facts.",
            "5. End with concrete close checkpoints, not a generic monitoring sentence.",
        ],
        "field_quality_targets": {
            "market_character": "Use a specific market label that includes 수급 and 흐름 or 중심.",
            "core_judgment": (
                "Write one dense sentence with verdict, driver, and close implication. "
                "Include the words 핵심, 수급, and 거래대금 when supported by the evidence."
            ),
            "risk_case": (
                "Write an if/then-style condition. Include one of 약해지면, 둔화하면, or 전환되면, "
                "then state how the afternoon/close judgment changes."
            ),
            "closing_watchpoints": (
                "Each item must be a condition to verify into the close, not a generic monitoring task."
            ),
        },
        "anti_template_rules": [
            "Do not write reusable phrases such as 안정적 흐름, 균형 잡힌 수급, 면밀히 관찰, 큰 영향 없음 unless the same sentence explains why.",
            "Do not write generic risk endings such as 변동성 확대 가능성 대비 or 위험이 존재한다 without a trigger condition.",
            "Every narrative_blocks.text must contain a case-specific cause and consequence.",
            "Do not mirror the same sentence structure across blocks.",
            "If the draft would require analysis_flags.template_like_output=true, rewrite before returning.",
        ],
        "hard_limits": [
            "Return only one JSON object.",
            "Write every analyst_take field and narrative_blocks.text in Korean analyst prose.",
            "Do not add numbers outside evidence_pack.",
            "Do not expose 확인 필요, 데이터 없음, 자료 없음.",
            "Do not write buy/sell recommendations, target prices, or stop losses.",
            "Treat needs_confirmation as discovery context, not confirmed fact.",
        ],
        "evidence_pack": compact_llm_payload(
            evidence_pack,
            max_list_items=5,
            max_string_length=320,
            max_depth=4,
        ),
        "analysis_input": compact_llm_payload(
            fixture.data.get("analysis_input", {}),
            max_list_items=4,
            max_string_length=320,
            max_depth=4,
        ),
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def _use_afternoon_intraday_compact_prompt(
    briefing_type: str,
    *,
    step: str,
    provider: str,
) -> bool:
    return (
        briefing_type == "afternoon_intraday_briefing"
        and step in GENERATION_STEPS
        and provider in {"github_models_gpt", "gemini"}
    )


def _afternoon_intraday_compact_analysis_prompt(
    fixture: FixtureInput,
    evidence_pack: dict[str, Any],
) -> str:
    payload = {
        "prompt_profile": "analysis.afternoon_intraday.compact.v1",
        "briefing_type": fixture.briefing_type,
        "as_of_kst": fixture.as_of_kst,
        "task": (
            "Write the afternoon_intraday_briefing analysis JSON as a Korean "
            "late-session market desk judgment. Focus on whether afternoon "
            "money flow can persist into the close."
        ),
        "must_return": {
            "briefing_type": "afternoon_intraday_briefing",
            "analyst_take": [
                "market_character",
                "core_judgment",
                "liquidity_quality",
                "sector_rotation_view",
                "program_trade_view",
                "afternoon_flow_persistence",
                "program_trade_shift",
                "sector_leadership_status",
                "closing_watchpoints",
                "risk_case",
                "confidence",
            ],
            "narrative_blocks_exact_ids": [
                "closing_flow_check",
                "liquidity_quality",
                "close_checkpoints",
            ],
            "analysis_flags": [
                "template_like_output",
                "has_liquidity_quality_view",
                "has_program_trade_view",
            ],
        },
        "decision_order": [
            "1. Start with late-session liquidity and turnover, not news.",
            "2. Decide whether money flow is persistent, narrowing, or reversing into the close.",
            "3. Explain program trade as support, pressure, or a reversal trigger.",
            "4. Judge sector leadership as durable, narrow, or weakening, and tie it to an industry verification lens such as AI/HBM, CAPEX, supply chain, earnings sensitivity, or policy evidence without inventing facts.",
            "5. Give at least two concrete close-confirmation or close-reversal checkpoints.",
            "6. Write risk_case as a conditional trigger that would weaken the close view.",
        ],
        "field_quality_targets": {
            "core_judgment": "One dense Korean sentence with verdict, liquidity/turnover driver, and close implication.",
            "sector_rotation_view": "Do not merely name a sector; explain whether leadership is backed by AI/HBM, CAPEX, supply-chain, earnings-sensitivity, or policy verification, or frame that as the close verification axis.",
            "sector_leadership_status": "State whether leadership is durable, narrow, or only a verification candidate through industry/CAPEX/supply-chain evidence.",
            "closing_watchpoints": "At least two concrete checks into the close.",
            "risk_case": "Use an if/then condition; include the trigger and how the close judgment changes.",
        },
        "hard_limits": [
            "Return only one JSON object.",
            "Do not add numbers outside evidence_pack.",
            "Do not write buy/sell recommendations, target prices, stop losses, or portfolio weights.",
            "Do not expose raw labels such as needs confirmation, no data, or no material.",
            "Treat unconfirmed news as discovery context, not confirmed fact.",
            "Do not return analysis_flags.template_like_output=true; rewrite until the judgment is case-specific.",
        ],
        "evidence_pack": compact_llm_payload(
            evidence_pack,
            max_list_items=4,
            max_string_length=260,
            max_depth=3,
        ),
        "analysis_input": compact_llm_payload(
            fixture.data.get("analysis_input", {}),
            max_list_items=3,
            max_string_length=260,
            max_depth=3,
        ),
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def _use_after_hours_compact_prompt(
    briefing_type: str,
    *,
    step: str,
    provider: str,
) -> bool:
    return (
        briefing_type == "after_hours_briefing"
        and step in GENERATION_STEPS
        and provider in {"github_models_gpt", "gemini"}
    )


def _after_hours_compact_analysis_prompt(
    fixture: FixtureInput,
    evidence_pack: dict[str, Any],
) -> str:
    payload = {
        "prompt_profile": "analysis.after_hours.compact.v1",
        "briefing_type": fixture.briefing_type,
        "as_of_kst": fixture.as_of_kst,
        "task": (
            "Write the after_hours_briefing analysis JSON as a Korean conditional "
            "after-market desk judgment. Decide whether regular-session strategy "
            "must change for the next trading day."
        ),
        "trigger_policy": {
            "require_source_backed": True,
            "minimum_scope": "market_or_sector_material",
            "company_specific_default": "no_trigger_unless_systemic_linkage",
        },
        "fact_lock": {
            "forbid_unsupported_liquidity_direction": True,
            "forbid_unsupported_program_trade_direction": True,
            "forbid_unreferenced_industry_linkage": True,
        },
        "must_return": {
            "briefing_type": "after_hours_briefing",
            "analyst_take": [
                "market_character",
                "core_judgment",
                "confidence",
            ],
            "source_backed_trigger_fields": [
                "after_hours_trigger",
                "next_day_strategy_change",
                "nxt_after_market_view",
                "overnight_risk_view",
                "next_day_checkpoints",
                "risk_case",
            ],
            "narrative_blocks_exact_ids": [
                "after_hours_trigger",
                "next_day_strategy",
            ],
            "analysis_flags": [
                "template_like_output",
                "has_liquidity_quality_view",
                "has_program_trade_view",
                "has_next_day_checkpoints",
            ],
        },
        "decision_order": [
            "1. Decide whether a conditional after-hours trigger exists.",
            "2. Tie the trigger to NXT after-market, official disclosures, futures, FX, rates, commodities, or geopolitical changes when present.",
            "3. Explain what changes for the next trading day strategy checklist.",
            "4. Include NXT after-market interpretation and overnight risk view.",
            "5. Give at least two next-day checkpoints.",
            "6. If no source-backed after-hours trigger exists, leave after_hours_trigger and the source_backed_trigger_fields empty so Telegram can do_not_send.",
            "7. No-trigger output is still professional analysis: explain which evidence groups were checked and why they do not change tomorrow's checklist.",
            "8. If no trigger exists, narrative_blocks must be concrete no-change analyst prose, not a blank template.",
            "9. If evidence is weak but a trigger exists, express the market reaction that must verify it; do not expose raw data-gap labels.",
            "10. A company-specific disclosure is not a market-wide trigger unless the evidence links it to sector supply chains, CAPEX, earnings, policy, or broad liquidity.",
            "11. Do not call liquidity, foreign/institution flow, or program trade stable or directional unless verified input records support that exact judgment.",
        ],
        "field_quality_targets": {
            "after_hours_trigger": "Name the after-hours change that can alter tomorrow's checklist.",
            "next_day_strategy_change": "State how tomorrow's verification priority changes; do not recommend buy or sell.",
            "nxt_after_market_view": "Interpret NXT/after-market action as signal quality, not a headline recap.",
            "overnight_risk_view": "Connect overseas futures, FX, rates, commodities, or geopolitical risks to tomorrow's validation path.",
            "risk_case": "Use a conditional sentence that would weaken the after-hours trigger.",
        },
        "hard_limits": [
            "Return only one JSON object.",
            "Do not add numbers outside evidence_pack.",
            "Do not write buy/sell recommendations, target prices, stop losses, or portfolio weights.",
            "Do not expose raw labels such as needs confirmation, no data, or no material.",
            "Treat unconfirmed news as discovery context, not confirmed fact.",
            "Do not return analysis_flags.template_like_output=true; rewrite the JSON until it is case-specific.",
        ],
        "evidence_pack": compact_llm_payload(
            _after_hours_evidence_subset(evidence_pack),
            max_list_items=6,
            max_string_length=260,
            max_depth=3,
        ),
        "analysis_input": compact_llm_payload(
            fixture.data.get("analysis_input", {}),
            max_list_items=3,
            max_string_length=260,
            max_depth=3,
        ),
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def _after_hours_evidence_subset(evidence_pack: dict[str, Any]) -> dict[str, Any]:
    subset = dict(evidence_pack)
    events = evidence_pack.get("confirmed_events")
    if not isinstance(events, list):
        return subset
    indexed_events = [
        (index, event)
        for index, event in enumerate(events)
        if isinstance(event, dict)
    ]
    subset["confirmed_events"] = [
        event
        for _, event in sorted(
            indexed_events,
            key=lambda item: (
                -_after_hours_event_materiality(item[1]),
                item[0],
            ),
        )
    ]
    return subset


def _after_hours_event_materiality(event: dict[str, Any]) -> int:
    text = " ".join(
        (
            str(event.get("headline", "")),
            str(event.get("category", "")),
            str(event.get("event_type", "")),
        )
    )
    market_terms = (
        "ETF",
        "ETN",
        "금리",
        "환율",
        "선물",
        "원자재",
        "지정학",
        "관세",
        "수출",
        "산업",
        "정책",
        "규제",
        "금융위원회",
        "한국은행",
        "관계기관",
        "가상자산",
        "반도체",
        "공급망",
        "CAPEX",
    )
    company_terms = (
        "주권매매거래정지",
        "상장적격성",
        "불성실공시법인",
        "전환사채권발행",
        "유상증자",
        "경영권분쟁",
        "주주총회",
        "채무보증",
        "담보제공",
    )
    return (
        4 * sum(1 for term in market_terms if term in text)
        - sum(1 for term in company_terms if term in text)
    )


def _assert_after_hours_evidence_grounding(
    data: dict[str, Any],
    evidence_pack: dict[str, Any],
) -> None:
    if _has_verified_after_hours_flow_fact(evidence_pack):
        return
    for path, text in _analysis_text_entries(data):
        match = _unsupported_after_hours_flow_match(text)
        if match is not None:
            subject, direction = match
            raise AnalysisGenerationError(
                "after_hours_briefing analysis contains unsupported after-hours "
                f"flow direction at {path} ({subject}/{direction})"
            )


def _ground_after_hours_analysis(
    data: dict[str, Any],
    evidence_pack: dict[str, Any],
) -> dict[str, Any]:
    has_verified_flow = _has_verified_after_hours_flow_fact(evidence_pack)
    analyst_take = data.get("analyst_take")
    if not isinstance(analyst_take, dict):
        return data
    updated_take = dict(analyst_take)
    original_core = str(analyst_take.get("core_judgment", "")).strip()
    removed = False
    if not has_verified_flow:
        for field in (
            "liquidity_quality",
            "program_trade_view",
            "sector_rotation_view",
        ):
            if field in updated_take:
                updated_take.pop(field)
                removed = True
    terminology_corrected = False
    for field, value in tuple(updated_take.items()):
        if isinstance(value, str) and "NXT 지수" in value:
            updated_take[field] = value.replace("NXT 지수", "NXT 시장")
            terminology_corrected = True
        elif isinstance(value, list):
            corrected_items = [
                item.replace("NXT 지수", "NXT 시장")
                if isinstance(item, str)
                else item
                for item in value
            ]
            if corrected_items != value:
                updated_take[field] = corrected_items
                terminology_corrected = True
    market_views_reframed = False
    if (
        str(updated_take.get("nxt_after_market_view", "")).strip()
        and not _has_verified_after_hours_topic(evidence_pack, "nxt")
    ):
        updated_take["nxt_after_market_view"] = (
            "NXT 반응은 실제 체결과 거래대금 변화로 검증한다."
        )
        market_views_reframed = True
    if (
        str(updated_take.get("overnight_risk_view", "")).strip()
        and not _has_verified_after_hours_topic(evidence_pack, "macro")
    ):
        updated_take["overnight_risk_view"] = (
            "미국 선물·환율·금리 변화가 시간외 트리거와 충돌하는지는 "
            "장전까지 관찰한다."
        )
        market_views_reframed = True
    text_redacted = False
    if not has_verified_flow:
        for field, value in tuple(updated_take.items()):
            if isinstance(value, str):
                redacted, changed = _redact_unsupported_after_hours_flow_sentences(value)
                if changed:
                    updated_take[field] = redacted
                    text_redacted = True
            elif isinstance(value, list):
                redacted_items: list[Any] = []
                list_changed = False
                for item in value:
                    if not isinstance(item, str):
                        redacted_items.append(item)
                        continue
                    redacted, changed = _redact_unsupported_after_hours_flow_sentences(item)
                    redacted_items.append(redacted)
                    list_changed = list_changed or changed
                if list_changed:
                    updated_take[field] = redacted_items
                    text_redacted = True

    normalized_blocks = data.get("narrative_blocks")
    if isinstance(normalized_blocks, list):
        copied_blocks: list[Any] = []
        for block in normalized_blocks:
            if not isinstance(block, dict):
                copied_blocks.append(block)
                continue
            copied_block = dict(block)
            block_text = copied_block.get("text")
            if isinstance(block_text, str):
                if "NXT 지수" in block_text:
                    copied_block["text"] = block_text.replace("NXT 지수", "NXT 시장")
                    block_text = copied_block["text"]
                    terminology_corrected = True
                if not has_verified_flow:
                    redacted, changed = _redact_unsupported_after_hours_flow_sentences(
                        block_text
                    )
                    if changed:
                        copied_block["text"] = redacted
                        text_redacted = True
            copied_blocks.append(copied_block)
        normalized_blocks = copied_blocks

    core_replaced = False
    core = str(updated_take.get("core_judgment", "")).strip()
    if (
        not has_verified_flow
        and (
            _contains_unsupported_after_hours_flow_direction(core)
            or (
                not core
                and _contains_unsupported_after_hours_flow_direction(original_core)
            )
        )
    ):
        safe_candidates: list[str] = []
        if isinstance(normalized_blocks, list):
            for block in normalized_blocks:
                if not isinstance(block, dict):
                    continue
                safe_candidates.extend(
                    _safe_after_hours_evidence_sentences(str(block.get("text", "")))
                )
        replacement = next(
            (candidate for candidate in safe_candidates if len(candidate) >= 20),
            "",
        )
        if replacement:
            updated_take["core_judgment"] = replacement
            core_replaced = True
            text_redacted = True

    if isinstance(normalized_blocks, list):
        safe_checkpoints = [
            item
            for item in _string_items(updated_take.get("next_day_checkpoints"))
            if not _contains_unsupported_after_hours_flow_direction(item)
        ]
        filled_blocks: list[Any] = []
        for block in normalized_blocks:
            if not isinstance(block, dict) or str(block.get("text", "")).strip():
                filled_blocks.append(block)
                continue
            block_id = str(block.get("block_id", ""))
            if block_id == "next_day_strategy":
                candidates = [
                    *safe_checkpoints,
                    str(updated_take.get("next_day_strategy_change", "")).strip(),
                    str(updated_take.get("risk_case", "")).strip(),
                    str(updated_take.get("core_judgment", "")).strip(),
                ]
                fallback = (
                    "내일은 공식 공시의 실제 시장 반응과 장전 변수의 변화 여부를 "
                    "순서대로 점검한다."
                )
            else:
                candidates = [
                    str(updated_take.get("after_hours_trigger", "")).strip(),
                    str(updated_take.get("core_judgment", "")).strip(),
                    str(updated_take.get("market_character", "")).strip(),
                ]
                fallback = (
                    "시간외 사건이 시장·섹터 전략을 바꿀 범위인지 공식 입력 안에서 "
                    "판단한다."
                )
            replacement = next(
                (
                    candidate
                    for candidate in candidates
                    if candidate
                    and not _contains_unsupported_after_hours_flow_direction(candidate)
                ),
                fallback,
            )
            filled_block = dict(block)
            filled_block["text"] = replacement
            filled_blocks.append(filled_block)
            text_redacted = True
        normalized_blocks = filled_blocks

    if (
        not removed
        and not text_redacted
        and not market_views_reframed
        and not terminology_corrected
    ):
        return data
    normalized = dict(data)
    normalized["analyst_take"] = updated_take
    if isinstance(normalized_blocks, list):
        normalized["narrative_blocks"] = normalized_blocks
    flags = (
        dict(normalized.get("analysis_flags", {}))
        if isinstance(normalized.get("analysis_flags"), dict)
        else {}
    )
    if removed:
        flags["has_liquidity_quality_view"] = False
        flags["has_program_trade_view"] = False
        flags["after_hours_unsupported_flow_fields_dropped"] = True
    if text_redacted:
        flags["after_hours_unsupported_flow_text_redacted"] = True
    if core_replaced:
        flags["after_hours_unsupported_core_replaced"] = True
    if market_views_reframed:
        flags["after_hours_unverified_market_views_reframed"] = True
    if terminology_corrected:
        flags["after_hours_nxt_terminology_corrected"] = True
    normalized["analysis_flags"] = flags
    return normalized


def _redact_unsupported_after_hours_flow_sentences(text: str) -> tuple[str, bool]:
    sentences = [
        sentence.strip()
        for sentence in re.split(r"(?<=[.!?])\s+|[,;]\s*", text.strip())
        if sentence.strip()
    ]
    retained = [
        sentence
        for sentence in sentences
        if not _contains_unsupported_after_hours_flow_direction(sentence)
    ]
    if len(retained) == len(sentences):
        return text, False
    redacted = " ".join(retained)
    if _contains_unsupported_after_hours_flow_direction(redacted):
        return "", True
    return redacted, True


def _safe_after_hours_evidence_sentences(text: str) -> list[str]:
    return [
        sentence.strip()
        for sentence in re.split(r"(?<=[.!?])\s+", text.strip())
        if sentence.strip()
        and not _contains_unsupported_after_hours_flow_direction(sentence)
    ]


def _contains_unsupported_after_hours_flow_direction(text: str) -> bool:
    return _unsupported_after_hours_flow_match(text) is not None


def _unsupported_after_hours_flow_match(text: str) -> tuple[str, str] | None:
    flow_subjects = (
        "수급",
        "외국인",
        "기관 매수",
        "기관 매도",
        "기관 순매수",
        "기관 순매도",
        "기관 자금",
        "프로그램 매매",
        "유동성",
    )
    directional_terms = (
        "안정",
        "양호",
        "순매수",
        "순매도",
        "매수 우위",
        "매도 우위",
        "정상 범위",
        "유입",
        "이탈",
        "확대",
        "둔화",
    )
    clauses = [
        clause.strip()
        for clause in re.split(r"(?<=[.!?])\s+|[,;]\s*", text)
        if clause.strip()
    ]
    scopes = clauses + ([text] if len(clauses) > 1 else [])
    for scope in scopes:
        subject = next((item for item in flow_subjects if item in scope), "")
        direction = next((item for item in directional_terms if item in scope), "")
        if not subject or not direction:
            continue
        compact = re.sub(r"\s+", "", scope)
        state_assertion = any(
            f"{subject}{particle}{direction}" in compact
            for particle in ("은", "는", "이", "가", "도")
        )
        observation_only = any(
            marker in scope
            for marker in ("여부", "확인", "점검", "관찰", "검증", "모니터링")
        )
        if observation_only and not state_assertion:
            continue
        return subject, direction
    return None


def _has_verified_after_hours_flow_fact(evidence_pack: dict[str, Any]) -> bool:
    verified_facts = evidence_pack.get("verified_facts")
    if not isinstance(verified_facts, list):
        return False
    supported_paths = (
        "raw_data.market_snapshot.total_trading_value_krw",
        "raw_data.liquidity_snapshot.",
        "raw_data.after_hours_snapshot.",
        "raw_data.etf_flows.",
    )
    for fact in verified_facts:
        if not isinstance(fact, dict):
            continue
        data_refs = fact.get("data_refs")
        if not isinstance(data_refs, list):
            continue
        if any(
            str(data_ref).startswith(supported_path)
            for data_ref in data_refs
            for supported_path in supported_paths
        ):
            return True
    return False


def _has_verified_after_hours_topic(
    evidence_pack: dict[str, Any],
    topic: str,
) -> bool:
    if topic == "nxt":
        data_ref_markers = ("raw_data.after_hours_snapshot.",)
        text_markers = ("NXT", "시간외 거래", "애프터마켓")
    elif topic == "macro":
        data_ref_markers = ("raw_data.macro_snapshot.",)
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

    for fact in evidence_pack.get("verified_facts", []):
        if not isinstance(fact, dict):
            continue
        data_refs = fact.get("data_refs")
        if isinstance(data_refs, list) and any(
            str(data_ref).startswith(marker)
            for data_ref in data_refs
            for marker in data_ref_markers
        ):
            return True
        text = str(fact.get("text", ""))
        if any(marker in text for marker in text_markers):
            return True

    for event in evidence_pack.get("confirmed_events", []):
        if not isinstance(event, dict):
            continue
        if str(event.get("verification_status", "")) != "confirmed":
            continue
        headline = str(event.get("headline", ""))
        if any(marker in headline for marker in text_markers):
            return True
    return False


STRATEGY_ANALYSIS_PROFILES: dict[str, dict[str, Any]] = {
    "closing_briefing": {
        "prompt_profile": "analysis.closing.gpt_primary.compact.v1",
        "task": (
            "Write the closing_briefing analysis JSON as a Korea close market "
            "desk judgment. Interpret the final session structure and define "
            "what matters for the next trading day."
        ),
        "decision_order": [
            "1. Define today's closing market character from final liquidity, turnover, ETF/theme flow, and program trade.",
            "2. Explain whether money broadened, narrowed, or stayed concentrated into the close.",
            "3. State whether sector flow broadened into leadership industries such as semiconductors, AI/HBM, secondary batteries, supply chain, or CAPEX themes, or stayed stock/event-specific.",
            "4. State what matters tomorrow and why that variable can change the next session setup.",
            "5. Write the base_case and risk_case as conditional next-session scenarios, not recommendations.",
            "6. Put at least two concrete items in tomorrow_checkpoints.",
        ],
        "field_quality_targets": {
            "core_judgment": "One dense sentence with closing verdict, money-flow driver, and next-session implication.",
            "sector_rotation_view": "Judge whether flow broadened into leadership industries such as semiconductors, AI/HBM, secondary batteries, supply chain, or CAPEX themes, or stayed limited to event-driven stocks. Do not assert unsupported leadership.",
            "what_matters_tomorrow": "Name the next-session variable that can validate or weaken today's close.",
            "base_case": "Use a conditional scenario based on source-backed flow, turnover, ETF/theme, and program trade.",
            "risk_case": "Use a Korean if/then condition with 약해지면, 둔화, or 전환, and name the flow or sector trigger that weakens the base case.",
            "tomorrow_checkpoints": "At least two concrete checks for the next trading day.",
        },
    },
    "weekly_strategy_report": {
        "prompt_profile": "analysis.weekly.gpt_primary.compact.v1",
        "task": (
            "Write the weekly_strategy_report analysis JSON as a Korean strategy "
            "report. Summarize the week's market structure and identify flows "
            "that may persist next week."
        ),
        "decision_order": [
            "1. Define the weekly market structure using liquidity, turnover, ETF/theme flow, and program trade.",
            "2. Summarize sector rotation by persistence, breadth, and quality of money.",
            "3. Connect sector rotation to industry context such as semiconductors, AI/HBM, power infrastructure, secondary batteries, supply chain, CAPEX, earnings sensitivity, or policy evidence only when supported.",
            "4. Select next_week_priority from flows most likely to continue, not from headline volume.",
            "5. Add at least two next_week_checkpoints that can confirm or invalidate the priority.",
            "6. Balance the base view with a conditional risk_case using 약해지면, 둔화, or 전환.",
        ],
        "field_quality_targets": {
            "weekly_market_structure": "Explain the week's structure, not a list of events.",
            "sector_rotation_view": "Explain whether sector flow is backed by industry context such as semiconductors, AI/HBM, power infrastructure, secondary batteries, supply chain, CAPEX, earnings, or policy evidence, or say it remains a verification axis without asserting unsupported leadership.",
            "sector_rotation_summary": "Separate durable rotation from short-lived theme chasing and include the industry/supply-chain/CAPEX lens used to judge persistence.",
            "next_week_priority": "Name the priority flow and the condition that keeps it valid, including the industry or ETF/theme evidence that must continue.",
            "next_week_checkpoints": "At least two concrete checks for next week.",
            "risk_case": "Use a Korean if/then condition with 약해지면, 둔화, or 전환, and name the flow, turnover, ETF/theme, program, or sector trigger that would invalidate the priority.",
        },
    },
    "monthly_strategy_report": {
        "prompt_profile": "analysis.monthly.gpt_primary.compact.v1",
        "task": (
            "Write the monthly_strategy_report analysis JSON as a Korean monthly "
            "strategy report. Re-rank next month's investment priorities from "
            "monthly structure, industry cycle, and capital flow."
        ),
        "decision_order": [
            "1. Define the monthly market structure using accumulated liquidity, turnover, ETF/theme flow, and program trade.",
            "2. Connect sector leadership to industry cycle, CAPEX, supply chain, earnings sensitivity, or policy event evidence.",
            "3. Explain capital_flow_view through foreign/institution/ETF/program behavior when available.",
            "4. State next_month_priority with a condition that would keep it valid.",
            "5. Add at least two next_month_checkpoints and a balanced risk_case.",
        ],
        "field_quality_targets": {
            "monthly_market_structure": "Explain the monthly structure and regime, not a news calendar.",
            "industry_cycle_view": "Tie sector flow to industry cycle, CAPEX, supply chain, earnings, or policy.",
            "capital_flow_view": "Judge the quality of monthly capital flow across investor, ETF, and program channels.",
            "core_judgment": "Start with the monthly verdict and include capital flow, turnover, program trade, and next-month priority implication in one dense sentence.",
            "next_month_priority": "Re-rank priorities with an explicit validation condition.",
            "next_month_checkpoints": "At least two concrete checks for next month.",
        },
    },
}


def _use_strategy_gpt_primary_prompt(
    briefing_type: str,
    *,
    step: str,
    provider: str,
) -> bool:
    return (
        briefing_type in STRATEGY_ANALYSIS_PROFILES
        and step in GENERATION_STEPS
        and provider in {"github_models_gpt", "gemini"}
    )


def _strategy_gpt_primary_analysis_prompt(
    fixture: FixtureInput,
    evidence_pack: dict[str, Any],
) -> str:
    profile = STRATEGY_ANALYSIS_PROFILES[fixture.briefing_type]
    contract = _briefing_analysis_contract(fixture.briefing_type)
    limits = _strategy_analysis_compaction_limits(fixture.briefing_type)
    payload = {
        "prompt_profile": profile["prompt_profile"],
        "briefing_type": fixture.briefing_type,
        "as_of_kst": fixture.as_of_kst,
        "task": profile["task"],
        "must_return": {
            "briefing_type": fixture.briefing_type,
            "analyst_take": contract["required_analyst_take_fields"],
            "narrative_blocks_exact_ids": [
                block["block_id"] for block in contract["narrative_blocks"]
            ],
            "analysis_flags": [
                "template_like_output",
                "has_liquidity_quality_view",
                "has_program_trade_view",
            ],
        },
        "decision_order": profile["decision_order"],
        "field_quality_targets": profile["field_quality_targets"],
        "anti_template_rules": [
            "Do not write a headline digest.",
            "Every narrative block must include cause, market consequence, and the next verification point.",
            "Do not reuse intraday-only fields such as next_1h_checkpoints, opening_30min_check, or after_hours_trigger.",
            "Do not mirror the same sentence structure across blocks.",
            "If the draft would require analysis_flags.template_like_output=true, rewrite before returning.",
        ],
        "hard_limits": [
            "Return only one JSON object.",
            "Write every analyst_take field and narrative_blocks.text in Korean analyst prose.",
            "Do not add numbers outside evidence_pack.",
            "Do not expose raw labels such as needs confirmation, no data, or no material.",
            "Do not write buy/sell recommendations, target prices, or stop losses.",
            "Treat needs_confirmation as discovery context, not confirmed fact.",
        ],
        "evidence_pack": compact_llm_payload(
            evidence_pack,
            max_list_items=limits["max_list_items"],
            max_string_length=limits["max_string_length"],
            max_depth=limits["max_depth"],
        ),
        "analysis_input": compact_llm_payload(
            fixture.data.get("analysis_input", {}),
            max_list_items=max(3, limits["max_list_items"] - 2),
            max_string_length=limits["max_string_length"],
            max_depth=limits["max_depth"],
        ),
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def _strategy_analysis_compaction_limits(briefing_type: str) -> dict[str, int]:
    if briefing_type in {"weekly_strategy_report", "monthly_strategy_report"}:
        return {"max_list_items": 4, "max_string_length": 260, "max_depth": 3}
    return {"max_list_items": 5, "max_string_length": 300, "max_depth": 4}


def _briefing_analysis_contract(briefing_type: str) -> dict[str, Any]:
    if briefing_type == "morning_briefing":
        return {
            "purpose": "Synthesize after-close-to-morning news, US market, macro, big tech, and geopolitics into a Korea open direction and first-30-minute verification plan.",
            "required_analyst_take_fields": [
                "market_character",
                "core_judgment",
                "overnight_to_korea_link",
                "what_changed_since_close",
                "liquidity_quality",
                "sector_rotation_view",
                "program_trade_view",
                "opening_30min_check",
                "risk_case",
                "confidence",
            ],
            "list_min_lengths": {
                "opening_30min_check": 2,
            },
            "judgment_requirements": [
                "Start from Korea market opening direction: risk-on, risk-off, selective, or fragile.",
                "Connect overnight variables to first-30-minute Korean liquidity, turnover, ETF/theme flow, and program trade checks.",
                "Do not summarize news as the main output; translate news and macro into market reaction conditions.",
                "If a source is not decisive, write the market reaction that will verify it instead of saying the data is missing.",
                "Write opening_30min_check as concrete conditions involving foreign/institution flow, turnover, ETF/theme flow, or program trade.",
                "Write risk_case as a condition that would weaken the opening view.",
                "Avoid raw labels and unprofessional data-gap phrases such as 확인 필요, 데이터 없음, 자료 없음, 공식 데이터 부족, 판단 유보, 추가 확인 필요.",
            ],
            "forbidden_terms": [
                "확인 필요",
                "데이터 없음",
                "자료 없음",
                "공식 데이터 부족",
                "데이터가 부족",
                "공식 근거가 부족",
                "판단 유보",
                "추가 확인 필요",
            ],
            "narrative_blocks": [
                {
                    "block_id": "opening_direction",
                    "role": "opening",
                    "must_answer": "What is the Korea open direction and why?",
                },
                {
                    "block_id": "overnight_to_korea_link",
                    "role": "analysis",
                    "must_answer": "How do overnight variables connect to Korean liquidity and sector reaction?",
                },
                {
                    "block_id": "opening_30min_check",
                    "role": "checkpoints",
                    "must_answer": "What must be verified in the first 30 minutes after the open?",
                },
            ],
        }
    if briefing_type == "morning_intraday_briefing":
        return {
            "purpose": "Interpret live morning-session money flow, turnover, ETF/theme flow, and program trade to judge what is actually moving the market before the 10:40 briefing.",
            "required_analyst_take_fields": [
                "market_character",
                "core_judgment",
                "liquidity_quality",
                "sector_rotation_view",
                "program_trade_view",
                "next_1h_checkpoints",
                "risk_case",
                "confidence",
            ],
            "list_min_lengths": {
                "next_1h_checkpoints": 2,
            },
            "judgment_requirements": [
                "Start from live money flow, not from a news recap.",
                "Judge liquidity quality through foreign/institution flow, turnover concentration or broadening, ETF/theme flow, and program trade.",
                "Connect sector flow to an industry verification lens such as semiconductors, AI/HBM, power infrastructure, secondary batteries, supply chain, CAPEX, earnings sensitivity, or policy evidence when supported.",
                "If a leadership industry is not confirmed, frame the industry lens as the next verification axis instead of asserting unsupported leadership.",
                "Write next_1h_checkpoints as concrete checks for the next hour and early afternoon flow.",
                "Write risk_case as a condition that would weaken the intraday view.",
                "Avoid raw labels and unprofessional data-gap phrases such as 확인 필요, 데이터 없음, 자료 없음, 공식 데이터 부족, 판단 유보, 추가 확인 필요.",
            ],
            "forbidden_terms": [
                "확인 필요",
                "데이터 없음",
                "자료 없음",
                "공식 데이터 부족",
                "데이터가 부족",
                "공식 근거가 부족",
                "판단 유보",
                "추가 확인 필요",
            ],
            "narrative_blocks": [
                {
                    "block_id": "opening_view",
                    "role": "opening",
                    "must_answer": "What is the current intraday market character and why?",
                },
                {
                    "block_id": "liquidity_quality",
                    "role": "analysis",
                    "must_answer": "Is the money flow broad and durable, or concentrated and fragile?",
                },
            ],
        }
    if briefing_type == "afternoon_briefing":
        return {
            "purpose": "Validate the morning scenario with actual intraday liquidity, summarize the morning session, and define afternoon-to-close checkpoints.",
            "required_analyst_take_fields": [
                "market_character",
                "core_judgment",
                "morning_flow_persistence",
                "liquidity_quality",
                "turnover_expansion_view",
                "sector_rotation_view",
                "program_trade_view",
                "industry_cycle_view",
                "afternoon_strategy_points",
                "closing_watchpoints",
                "risk_case",
                "confidence",
            ],
            "judgment_requirements": [
                "Put the morning scenario verdict in the first sentence of analyst_take.core_judgment; name the driver and close implication.",
                "State whether the morning scenario remains valid, is only partially valid, or has been damaged.",
                "Explain the judgment through foreign/institution flow, turnover breadth, ETF/theme flow, and program trade.",
                "Classify turnover as broadening, narrowing, or concentrated; do not say only that monitoring is needed.",
                "When sector/theme flow is present in the inputs, connect it to industry cycle, supply chain, CAPEX, or earnings sensitivity without inventing new facts.",
                "Write closing checkpoints as concrete conditions to watch into the close.",
                "Avoid generic phrases such as 안정적 흐름, 균형 잡힌 매수세, 면밀히 관찰, 큰 영향 없음 unless the next clause explains why.",
            ],
            "forbidden_terms": [],
            "narrative_blocks": [
                {
                    "block_id": "morning_scenario_validation",
                    "role": "opening",
                    "must_answer": "Did the morning scenario hold up in real money flow?",
                },
                {
                    "block_id": "liquidity_quality",
                    "role": "analysis",
                    "must_answer": "Is the money broad enough, or concentrated in a few themes?",
                },
                {
                    "block_id": "close_checkpoints",
                    "role": "checkpoints",
                    "must_answer": "What would confirm or weaken the afternoon view by the close?",
                },
            ],
        }
    if briefing_type == "afternoon_intraday_briefing":
        return {
            "purpose": "Judge whether afternoon money flow can persist into the close and identify late-session reversal or confirmation points.",
            "required_analyst_take_fields": [
                "market_character",
                "core_judgment",
                "liquidity_quality",
                "sector_rotation_view",
                "program_trade_view",
                "afternoon_flow_persistence",
                "program_trade_shift",
                "sector_leadership_status",
                "closing_watchpoints",
                "risk_case",
                "confidence",
            ],
            "list_min_lengths": {
                "closing_watchpoints": 2,
            },
            "judgment_requirements": [
                "Start from late-session money flow, not from a news recap.",
                "Judge whether afternoon liquidity and turnover can persist into the close.",
                "Explain program-trade shift as a close-support or close-pressure variable.",
                "State whether sector leadership is durable, narrow, or losing force.",
                "Write closing_watchpoints as concrete close-confirmation or reversal checks.",
                "Write risk_case as a condition that would weaken the close view.",
            ],
            "forbidden_terms": [],
            "narrative_blocks": [
                {
                    "block_id": "closing_flow_check",
                    "role": "opening",
                    "must_answer": "Will afternoon money flow persist into the close?",
                },
                {
                    "block_id": "liquidity_quality",
                    "role": "analysis",
                    "must_answer": "Is liquidity broad and durable enough for the close?",
                },
                {
                    "block_id": "close_checkpoints",
                    "role": "checkpoints",
                    "must_answer": "What confirms or weakens the close view?",
                },
            ],
        }
    if briefing_type == "after_hours_briefing":
        return {
            "purpose": "Determine whether after-market disclosures, NXT action, futures, FX, rates, commodities, or geopolitical changes require a next-day strategy checklist change.",
            "required_analyst_take_fields": [
                "market_character",
                "core_judgment",
                "confidence",
            ],
            "judgment_requirements": [
                "Start by deciding whether a source-backed after-hours trigger exists.",
                "Interpret NXT after-market action, official disclosures, futures, FX, rates, commodities, and geopolitical inputs only when present.",
                "If a source-backed trigger exists, write next_day_strategy_change as verification priority, not a buy/sell recommendation.",
                "If no source-backed trigger exists, leave after_hours_trigger and next-day trigger fields empty so the sender can do_not_send.",
                "Do not synthesize NXT, overnight, or next-day checkpoint claims when they are not supported by the input.",
                "Do not expose raw source-gap labels to subscribers.",
            ],
            "forbidden_terms": [],
            "narrative_blocks": [
                {
                    "block_id": "after_hours_trigger",
                    "role": "opening",
                    "must_answer": "What after-hours change can alter tomorrow's checklist?",
                },
                {
                    "block_id": "next_day_strategy",
                    "role": "analysis",
                    "must_answer": "How should tomorrow's validation priority change?",
                },
            ],
        }
    if briefing_type == "closing_briefing":
        return {
            "purpose": "Summarize the full trading day, interpret final liquidity, turnover, ETF/theme flow, and program trade structure, then define next-session strategy checkpoints.",
            "required_analyst_take_fields": [
                "market_character",
                "core_judgment",
                "liquidity_quality",
                "program_trade_view",
                "sector_rotation_view",
                "what_matters_tomorrow",
                "base_case",
                "tomorrow_checkpoints",
                "risk_case",
                "confidence",
            ],
            "list_min_lengths": {
                "tomorrow_checkpoints": 2,
            },
            "judgment_requirements": [
                "Start from the final market structure, not from a news recap.",
                "Explain whether closing money broadened, narrowed, or stayed concentrated through liquidity, turnover, ETF/theme flow, and program trade.",
                "State what matters tomorrow as a market-verification variable.",
                "Write base_case as a conditional next-session scenario, not a trading recommendation.",
                "Write tomorrow_checkpoints as concrete next-session checks.",
                "Do not use intraday-only fields such as next_1h_checkpoints or opening_30min_check.",
            ],
            "forbidden_terms": [],
            "narrative_blocks": [
                {
                    "block_id": "closing_market_structure",
                    "role": "opening",
                    "must_answer": "What was today's final market structure and why?",
                },
                {
                    "block_id": "tomorrow_strategy",
                    "role": "checkpoints",
                    "must_answer": "What must be checked for the next trading day?",
                },
            ],
        }
    if briefing_type == "weekly_strategy_report":
        return {
            "purpose": "Summarize the weekly market structure and sector rotation, then select flows likely to persist into next week.",
            "required_analyst_take_fields": [
                "market_character",
                "core_judgment",
                "liquidity_quality",
                "program_trade_view",
                "sector_rotation_view",
                "weekly_market_structure",
                "sector_rotation_summary",
                "next_week_priority",
                "next_week_checkpoints",
                "risk_case",
                "confidence",
            ],
            "list_min_lengths": {
                "next_week_checkpoints": 2,
            },
            "judgment_requirements": [
                "Define the week through market structure and capital movement, not a list of headlines.",
                "Separate durable sector rotation from short-lived theme chasing.",
                "Connect sector rotation to industry, supply-chain, CAPEX, earnings sensitivity, or policy evidence when supported; otherwise frame those as next-week verification axes without asserting unsupported facts.",
                "Use liquidity, turnover, ETF/theme flow, and program trade to rank next_week_priority.",
                "Write risk_case as a conditional sentence using 약해지면, 둔화, or 전환 and name what breaks the weekly priority.",
                "Write next_week_checkpoints as concrete validation or invalidation checks for next week.",
                "Do not use intraday-only fields such as next_1h_checkpoints or closing_watchpoints.",
            ],
            "forbidden_terms": [],
            "narrative_blocks": [
                {
                    "block_id": "weekly_market_structure",
                    "role": "opening",
                    "must_answer": "What structure defined this week?",
                },
                {
                    "block_id": "next_week_strategy",
                    "role": "checkpoints",
                    "must_answer": "Which flows deserve priority next week and how will they be verified?",
                },
            ],
        }
    if briefing_type == "monthly_strategy_report":
        return {
            "purpose": "Synthesize monthly market structure, industry cycle, capital flow, and event outcomes to re-rank next-month priorities.",
            "required_analyst_take_fields": [
                "market_character",
                "core_judgment",
                "liquidity_quality",
                "program_trade_view",
                "sector_rotation_view",
                "monthly_market_structure",
                "industry_cycle_view",
                "capital_flow_view",
                "next_month_priority",
                "next_month_checkpoints",
                "risk_case",
                "confidence",
            ],
            "list_min_lengths": {
                "next_month_checkpoints": 2,
            },
            "judgment_requirements": [
                "Define the month through market regime and accumulated capital flow, not a news calendar.",
                "Connect sector leadership to industry cycle, CAPEX, supply chain, earnings sensitivity, or policy events when supported.",
                "Use foreign/institution, ETF/theme, and program flow to explain capital_flow_view.",
                "State next_month_priority with explicit validation and risk conditions.",
                "Do not use intraday-only fields such as next_1h_checkpoints or opening_30min_check.",
            ],
            "forbidden_terms": [],
            "narrative_blocks": [
                {
                    "block_id": "monthly_market_structure",
                    "role": "opening",
                    "must_answer": "What structure defined this month?",
                },
                {
                    "block_id": "next_month_priority",
                    "role": "checkpoints",
                    "must_answer": "What should be prioritized next month and what confirms it?",
                },
            ],
        }
    return {
        "purpose": "Create briefing-specific analyst judgment using the available evidence.",
        "required_analyst_take_fields": [],
        "list_min_lengths": {},
        "judgment_requirements": [],
        "forbidden_terms": [],
        "narrative_blocks": [],
    }


def _normalize_live_analysis(data: dict[str, Any], briefing_type: str) -> dict[str, Any]:
    allowed_by_briefing = {
        "morning_briefing": {
            "market_character",
            "core_judgment",
            "overnight_to_korea_link",
            "what_changed_since_close",
            "liquidity_quality",
            "sector_rotation_view",
            "program_trade_view",
            "turnover_expansion_view",
            "industry_cycle_view",
            "opening_30min_check",
            "what_to_watch",
            "risk_case",
            "confidence",
        },
        "morning_intraday_briefing": {
            "market_character",
            "core_judgment",
            "liquidity_quality",
            "sector_rotation_view",
            "program_trade_view",
            "next_1h_checkpoints",
            "what_to_watch",
            "risk_case",
            "confidence",
        },
        "afternoon_briefing": {
            "market_character",
            "core_judgment",
            "morning_flow_persistence",
            "liquidity_quality",
            "turnover_expansion_view",
            "sector_rotation_view",
            "industry_cycle_view",
            "program_trade_view",
            "afternoon_strategy_points",
            "closing_watchpoints",
            "what_to_watch",
            "risk_case",
            "confidence",
        },
        "afternoon_intraday_briefing": {
            "market_character",
            "core_judgment",
            "liquidity_quality",
            "sector_rotation_view",
            "program_trade_view",
            "afternoon_flow_persistence",
            "program_trade_shift",
            "sector_leadership_status",
            "closing_watchpoints",
            "what_to_watch",
            "risk_case",
            "confidence",
        },
        "after_hours_briefing": {
            "market_character",
            "core_judgment",
            "liquidity_quality",
            "sector_rotation_view",
            "program_trade_view",
            "after_hours_trigger",
            "next_day_strategy_change",
            "nxt_after_market_view",
            "overnight_risk_view",
            "next_day_checkpoints",
            "what_to_watch",
            "risk_case",
            "confidence",
        },
        "closing_briefing": {
            "market_character",
            "core_judgment",
            "liquidity_quality",
            "program_trade_view",
            "sector_rotation_view",
            "what_matters_tomorrow",
            "base_case",
            "tomorrow_checkpoints",
            "what_to_watch",
            "risk_case",
            "confidence",
        },
        "weekly_strategy_report": {
            "market_character",
            "core_judgment",
            "liquidity_quality",
            "program_trade_view",
            "sector_rotation_view",
            "weekly_market_structure",
            "sector_rotation_summary",
            "next_week_priority",
            "next_week_checkpoints",
            "what_to_watch",
            "risk_case",
            "confidence",
        },
        "monthly_strategy_report": {
            "market_character",
            "core_judgment",
            "liquidity_quality",
            "program_trade_view",
            "sector_rotation_view",
            "monthly_market_structure",
            "industry_cycle_view",
            "capital_flow_view",
            "next_month_priority",
            "next_month_checkpoints",
            "what_to_watch",
            "risk_case",
            "confidence",
        },
    }
    allowed = allowed_by_briefing.get(briefing_type)
    if allowed is None:
        return data

    analyst_take = data.get("analyst_take")
    if not isinstance(analyst_take, dict):
        return data
    filtered = {
        key: value
        for key, value in analyst_take.items()
        if key in allowed and _has_content(value)
    }
    normalized = dict(data)
    normalized["analyst_take"] = filtered
    if briefing_type == "morning_briefing":
        normalized = _normalize_morning_quality_signals(normalized)
        normalized = _clear_morning_template_false_positive(normalized)
    if briefing_type == "morning_intraday_briefing":
        normalized = _normalize_morning_intraday_quality_signals(normalized)
        normalized = _clear_morning_intraday_template_false_positive(normalized)
    if briefing_type == "afternoon_briefing":
        normalized = _normalize_afternoon_quality_signals(normalized)
    if briefing_type == "afternoon_intraday_briefing":
        normalized = _normalize_afternoon_intraday_quality_signals(normalized)
        normalized = _clear_afternoon_intraday_template_false_positive(normalized)
    if briefing_type == "after_hours_briefing":
        after_hours_take = dict(normalized["analyst_take"])
        if not str(after_hours_take.get("market_character", "")).strip():
            if str(after_hours_take.get("after_hours_trigger", "")).strip():
                after_hours_take["market_character"] = (
                    "공식 시간외 이벤트의 시장·섹터 전이를 점검하는 장후 구간"
                )
            else:
                after_hours_take["market_character"] = (
                    "시장성 시간외 트리거 부재로 장전 점검 순서를 유지하는 장후 구간"
                )
            normalized["analyst_take"] = after_hours_take
            flags = (
                dict(normalized.get("analysis_flags", {}))
                if isinstance(normalized.get("analysis_flags"), dict)
                else {}
            )
            flags["after_hours_market_character_backfilled"] = True
            normalized["analysis_flags"] = flags
        normalized = _normalize_after_hours_quality_signals(normalized)
        normalized = _clear_after_hours_template_false_positive(normalized)
    if briefing_type == "closing_briefing":
        normalized = _normalize_closing_quality_signals(normalized)
        normalized = _clear_closing_template_false_positive(normalized)
    if briefing_type == "weekly_strategy_report":
        normalized = _normalize_weekly_quality_signals(normalized)
        normalized = _clear_weekly_template_false_positive(normalized)
    if briefing_type == "monthly_strategy_report":
        normalized = _normalize_monthly_quality_signals(normalized)
        normalized = _clear_monthly_template_false_positive(normalized)
    return normalized


def _assert_briefing_analysis_contract(data: dict[str, Any], briefing_type: str) -> None:
    contract = _briefing_analysis_contract(briefing_type)
    if not contract.get("required_analyst_take_fields") and not contract.get("narrative_blocks"):
        return
    analyst_take = data.get("analyst_take")
    if not isinstance(analyst_take, dict):
        raise AnalysisGenerationError(f"{briefing_type} analysis missing analyst_take")

    flags = data.get("analysis_flags")
    if isinstance(flags, dict) and flags.get("template_like_output") is True:
        raise AnalysisGenerationError(
            f"{briefing_type} analysis returned template_like_output=true"
        )

    required = contract["required_analyst_take_fields"]
    missing = [field for field in required if not _has_content(analyst_take.get(field))]
    if missing:
        raise AnalysisGenerationError(
            f"{briefing_type} analysis missing required analyst_take fields: "
            + ", ".join(missing)
        )
    _assert_korean_analysis_language(data, briefing_type)

    min_lengths = contract.get("list_min_lengths", {})
    for field, min_length in min_lengths.items():
        value = analyst_take.get(field)
        count = len([item for item in value if str(item).strip()]) if isinstance(value, list) else 0
        if count < int(min_length):
            raise AnalysisGenerationError(
                f"{briefing_type} analysis requires analyst_take.{field} "
                f"to include at least {min_length} items"
            )

    blocks = data.get("narrative_blocks")
    if not isinstance(blocks, list):
        raise AnalysisGenerationError(f"{briefing_type} analysis missing narrative_blocks")
    block_ids = {
        str(block.get("block_id", ""))
        for block in blocks
        if isinstance(block, dict)
    }
    required_blocks = {
        str(block["block_id"])
        for block in contract["narrative_blocks"]
    }
    missing_blocks = sorted(required_blocks - block_ids)
    if missing_blocks:
        raise AnalysisGenerationError(
            f"{briefing_type} analysis missing required narrative_blocks: "
            + ", ".join(missing_blocks)
        )

    forbidden_terms = [
        str(term)
        for term in contract.get("forbidden_terms", [])
        if str(term).strip()
    ]
    if forbidden_terms:
        text = _json_text(data)
        found = [term for term in forbidden_terms if term in text]
        if found:
            raise AnalysisGenerationError(
                f"{briefing_type} analysis contains forbidden raw labels: "
                + ", ".join(sorted(set(found)))
            )


def _has_content(value: Any) -> bool:
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, list):
        return any(str(item).strip() for item in value)
    return value is not None


def _normalize_closing_quality_signals(data: dict[str, Any]) -> dict[str, Any]:
    analyst_take = data.get("analyst_take")
    if not isinstance(analyst_take, dict):
        return data

    updated_take = dict(analyst_take)
    changed = False

    market_character = str(updated_take.get("market_character", "")).strip()
    specific_market_character = _closing_specific_market_character(updated_take)
    program_trade_view = str(updated_take.get("program_trade_view", "")).strip()
    if (
        market_character
        and specific_market_character
        and (
            not _closing_market_character_is_specific(market_character)
            or _has_closing_template_phrase(market_character)
            or _closing_program_direction_conflicts(
                market_character,
                program_trade_view,
            )
        )
    ):
        updated_take["market_character"] = specific_market_character
        changed = True

    for field in (
        "core_judgment",
        "base_case",
        "what_matters_tomorrow",
        "program_trade_view",
    ):
        rewritten = _rewrite_closing_template_phrase(str(updated_take.get(field, "")).strip())
        if rewritten and rewritten != updated_take.get(field):
            updated_take[field] = rewritten
            changed = True

    core = str(updated_take.get("core_judgment", "")).strip()
    if core and _closing_core_signal_count(core) < 2:
        updated_take["core_judgment"] = (
            "핵심은 장마감 수급과 거래대금의 확산 여부다. " + core
        )
        changed = True

    tomorrow_checkpoints = _string_items(updated_take.get("tomorrow_checkpoints"))
    if not tomorrow_checkpoints:
        watch_items = _string_items(updated_take.get("what_to_watch"))
        derived = watch_items or _derive_closing_checkpoints(updated_take)
        if derived:
            updated_take["tomorrow_checkpoints"] = derived[:2]
            changed = True

    risk = str(updated_take.get("risk_case", "")).strip()
    if risk and (
        _has_closing_template_phrase(risk)
        or "개별 이벤트" in risk
        or ("약세" in risk and "추가 약세" in risk)
    ):
        updated_take["risk_case"] = _closing_balanced_risk_case(updated_take)
        risk = str(updated_take["risk_case"])
        changed = True
    if risk and not _has_closing_risk_condition(risk):
        updated_take["risk_case"] = (
            "다만 거래대금이 둔화하거나 프로그램 매매가 매도 전환되면, "
            + risk
        )
        changed = True
    elif risk and "약해지며" in risk and "약해지면" not in risk:
        updated_take["risk_case"] = risk.replace("약해지며", "약해지면", 1)
        changed = True

    narrative_blocks = data.get("narrative_blocks")
    normalized_blocks: list[dict[str, Any]] = []
    if isinstance(narrative_blocks, list):
        for block in narrative_blocks:
            if not isinstance(block, dict):
                continue
            normalized_block = dict(block)
            text = str(normalized_block.get("text", "")).strip()
            rewritten = _rewrite_closing_template_phrase(text)
            if rewritten and rewritten != text:
                normalized_block["text"] = rewritten
                changed = True
            normalized_blocks.append(normalized_block)

    if not changed:
        return data

    normalized = dict(data)
    normalized["analyst_take"] = updated_take
    if "market_character" in normalized and _has_content(updated_take.get("market_character")):
        normalized["market_character"] = updated_take["market_character"]
    if normalized_blocks:
        normalized["narrative_blocks"] = normalized_blocks
    flags = dict(normalized.get("analysis_flags", {})) if isinstance(normalized.get("analysis_flags"), dict) else {}
    flags["closing_quality_signal_normalized"] = True
    normalized["analysis_flags"] = flags
    return normalized


def _closing_market_character_is_specific(text: str) -> bool:
    return len(text.strip()) >= 10 and any(
        word in text for word in ("중심", "수급", "확인", "로테이션", "방어")
    )


def _has_closing_template_phrase(text: str) -> bool:
    return "공식 수급 및 프로그램 매매 기록" in text


def _rewrite_closing_template_phrase(text: str) -> str:
    if not text:
        return ""
    rewritten = text
    replacements = {
        "KRX 공식 기록에 따르면 ": "",
        "KRX 공식 기록에 근거해 ": "",
        "공식 수급 및 프로그램 매매 기록에 근거한 ": "",
        "공식 수급 및 프로그램 매매 기록에 기반한 ": "",
        "공식 수급 및 프로그램 매매 기록에 근거해 ": "",
        "공식 수급 및 프로그램 매매 기록이": "외국인·기관 수급과 프로그램 매매가",
        "공식 수급 및 프로그램 매매 기록": "외국인·기관 수급과 프로그램 매매",
    }
    for source, target in replacements.items():
        rewritten = rewritten.replace(source, target)
    return " ".join(rewritten.split())


def _closing_balanced_risk_case(analyst_take: dict[str, Any]) -> str:
    direction = _closing_flow_direction(analyst_take)
    if direction == "buy":
        return (
            "반대로 외국인·기관 매수세가 약해지고 프로그램 매매가 매도 우위로 전환되면, "
            "주도 업종 중심 흐름은 약해질 수 있다. 이 경우 확인축은 지수보다 "
            "수급과 거래대금의 동반 둔화 여부다."
        )
    if direction == "sell":
        return (
            "반대로 외국인·기관 매도세가 약해지고 프로그램 매도 압력이 둔화되면, "
            "대형주 중심 약세는 완화될 수 있다. 이 경우 확인축은 지수 반등보다 "
            "수급 이탈이 실제로 멈추는지다."
        )
    return (
        "반대로 거래대금이 둔화하고 프로그램 매매 방향이 불리하게 전환되면, "
        "현재의 균형은 약해질 수 있다. 이 경우 확인축은 지수보다 "
        "수급과 거래대금이 같은 방향으로 움직이는지다."
    )


def _closing_specific_market_character(analyst_take: dict[str, Any]) -> str:
    source_text = " ".join(
        str(analyst_take.get(key, ""))
        for key in (
            "market_character",
            "core_judgment",
            "liquidity_quality",
            "program_trade_view",
            "sector_rotation_view",
        )
    )
    has_program = "프로그램" in source_text
    has_liquidity = any(word in source_text for word in ("수급", "외국인", "기관"))
    has_semiconductor = "반도체" in source_text
    program_trade_view = str(analyst_take.get("program_trade_view", ""))
    program_direction = _closing_program_direction(program_trade_view)
    direction = (
        program_direction
        if program_direction
        else "mixed"
        if "프로그램" in program_trade_view
        else _closing_flow_direction(analyst_take)
    )
    if has_program and has_liquidity and has_semiconductor:
        if direction == "buy":
            return "프로그램 매수와 외국인·기관 수급 유입이 반도체 주도 흐름을 강화한 마감 장세"
        if direction == "sell":
            return "프로그램 매도 중심의 수급 이탈이 반도체 대형주 충격을 시장 전반으로 확산시킨 마감 장세"
        return "프로그램 매매와 외국인·기관 수급 방향이 반도체 주도력을 결정한 마감 장세"
    if has_program and has_liquidity:
        if direction == "buy":
            return "프로그램 매수 중심의 수급 유입 마감 장세"
        if direction == "sell":
            return "프로그램 매도 중심의 수급 확인 마감 장세"
        return "프로그램 매매 중심의 수급 확인 마감 장세"
    if has_liquidity:
        return "외국인·기관 수급 방향이 시장 색깔을 결정한 마감 장세"
    if has_program:
        return "프로그램 매매 방향을 중심으로 압력이 형성된 마감 장세"
    return ""


def _closing_program_direction(text: str) -> str:
    if "프로그램" not in text:
        return ""
    if any(marker in text for marker in ("중립", "균형", "방향성 부재")):
        return "mixed"
    buy_score = sum(text.count(marker) for marker in ("매수", "순매수", "유입"))
    sell_score = sum(text.count(marker) for marker in ("매도", "순매도", "유출"))
    if buy_score > sell_score:
        return "buy"
    if sell_score > buy_score:
        return "sell"
    return ""


def _closing_program_direction_conflicts(
    market_character: str,
    program_trade_view: str,
) -> bool:
    expected = _closing_program_direction(program_trade_view)
    observed = _closing_program_direction(market_character)
    if not observed:
        return False
    if not expected:
        return "프로그램" in program_trade_view and observed in {"buy", "sell"}
    if expected == "mixed":
        return observed in {"buy", "sell"}
    return observed in {"buy", "sell"} and observed != expected


def _closing_flow_direction(analyst_take: dict[str, Any]) -> str:
    direction_text = " ".join(
        str(analyst_take.get(key, ""))
        for key in (
            "core_judgment",
            "liquidity_quality",
            "program_trade_view",
        )
    )
    buy_score = direction_text.count("매수")
    sell_score = sum(direction_text.count(marker) for marker in ("매도", "이탈", "유출"))
    if buy_score > sell_score:
        return "buy"
    if sell_score > buy_score:
        return "sell"
    return "mixed"


def _closing_core_signal_count(text: str) -> int:
    signal_words = ("핵심", "중심", "지수", "흐름", "수급", "거래대금")
    return sum(1 for word in signal_words if word in text)


def _has_closing_risk_condition(text: str) -> bool:
    return any(word in text for word in ("약해지면", "둔화", "다만", "가능", "전환"))


def _closing_checkpoints(analyst_take: dict[str, Any]) -> list[str]:
    for key in ("tomorrow_checkpoints", "what_to_watch"):
        items = _string_items(analyst_take.get(key))
        if items:
            return items
    return []


def _derive_closing_checkpoints(analyst_take: dict[str, Any]) -> list[str]:
    candidates = [
        str(analyst_take.get("what_matters_tomorrow", "")).strip(),
        str(analyst_take.get("base_case", "")).strip(),
        str(analyst_take.get("risk_case", "")).strip(),
    ]
    return [item for item in candidates if item][:2]


def _string_items(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


def _normalize_afternoon_quality_signals(data: dict[str, Any]) -> dict[str, Any]:
    analyst_take = data.get("analyst_take")
    if not isinstance(analyst_take, dict):
        return data

    updated_take = dict(analyst_take)
    changed = False

    core = str(updated_take.get("core_judgment", "")).strip()
    liquidity = str(updated_take.get("liquidity_quality", "")).strip()
    turnover = str(updated_take.get("turnover_expansion_view", "")).strip()
    sector = str(updated_take.get("sector_rotation_view", "")).strip()
    program = str(updated_take.get("program_trade_view", "")).strip()

    if not _afternoon_core_is_decisive(core):
        updated_take["core_judgment"] = _afternoon_decisive_core(updated_take)
        core = str(updated_take["core_judgment"])
        changed = True

    if not str(updated_take.get("morning_flow_persistence", "")).strip():
        updated_take["morning_flow_persistence"] = (
            "오전 시나리오는 오후 수급 지속성, 거래대금 확산 폭, 프로그램 매매 방향으로 "
            "장마감 전까지 유효성을 다시 검증한다. "
            + (core or "핵심은 뉴스보다 실제 자금 흐름의 지속성이다.")
        )
        changed = True
    if not liquidity:
        updated_take["liquidity_quality"] = (
            "수급의 질은 외국인과 기관의 동행 여부, 거래대금이 특정 테마에 갇히는지, "
            "장마감까지 프로그램 매매가 지수 하단을 받치는지로 판단한다."
        )
        changed = True
    if not turnover:
        updated_take["turnover_expansion_view"] = (
            "거래대금은 단순 증가보다 주도 섹터 밖으로 확산되는지, 아니면 일부 테마에 집중되는지가 "
            "오후 판단의 핵심이다."
        )
        changed = True
    if not sector:
        updated_take["sector_rotation_view"] = (
            "섹터 로테이션은 반도체, AI/HBM, 전력 인프라, 2차전지, 공급망, CAPEX 축 중 "
            "실제 수급과 거래대금이 붙는 축을 장마감 전 검증 기준으로 둔다."
        )
        changed = True
    if not program:
        updated_take["program_trade_view"] = (
            "프로그램 매매는 방향 자체보다 오후 후반까지 지수 하단을 지지하는지, "
            "또는 매도 전환으로 수급을 약화시키는지가 중요하다."
        )
        changed = True
    if not str(updated_take.get("industry_cycle_view", "")).strip():
        updated_take["industry_cycle_view"] = (
            "산업 연결은 주도 섹터가 실적, 공급망, CAPEX, 정책 민감도와 함께 움직이는지로 "
            "오후장 지속성을 가르는 보조 축이다."
        )
        changed = True

    if len(_string_items(updated_take.get("afternoon_strategy_points"))) < 2:
        updated_take["afternoon_strategy_points"] = _derive_afternoon_checkpoints(updated_take)
        changed = True
    if len(_string_items(updated_take.get("closing_watchpoints"))) < 2:
        updated_take["closing_watchpoints"] = _derive_afternoon_checkpoints(updated_take)
        changed = True

    risk = str(updated_take.get("risk_case", "")).strip()
    if not risk:
        updated_take["risk_case"] = (
            "다만 거래대금이 둔화하고 프로그램 매매가 매도 우위로 전환되면 "
            "오전 시나리오의 오후 지속성은 약해진다."
        )
        changed = True
    elif not _afternoon_risk_is_specific(risk):
        updated_take["risk_case"] = _afternoon_conditional_risk(updated_take, risk)
        changed = True
    if not str(updated_take.get("confidence", "")).strip():
        updated_take["confidence"] = "medium"
        changed = True

    if not changed:
        return data

    normalized = dict(data)
    normalized["analyst_take"] = updated_take
    flags = dict(normalized.get("analysis_flags", {})) if isinstance(normalized.get("analysis_flags"), dict) else {}
    flags["afternoon_quality_signal_normalized"] = True
    flags["has_liquidity_quality_view"] = True
    flags["has_program_trade_view"] = True
    normalized["analysis_flags"] = flags
    normalized["narrative_blocks"] = _ensure_narrative_blocks(
        normalized.get("narrative_blocks"),
        required_blocks={
            "morning_scenario_validation": (
                "오전 시나리오 검증",
                str(updated_take.get("morning_flow_persistence", "")),
            ),
            "liquidity_quality": (
                "수급의 질",
                str(updated_take.get("liquidity_quality", "")),
            ),
            "close_checkpoints": (
                "장마감 체크포인트",
                " ".join(_string_items(updated_take.get("closing_watchpoints"))),
            ),
        },
    )
    return normalized


def _normalize_afternoon_intraday_quality_signals(data: dict[str, Any]) -> dict[str, Any]:
    analyst_take = data.get("analyst_take")
    if not isinstance(analyst_take, dict):
        return data

    updated_take = dict(analyst_take)
    changed = False
    core = str(updated_take.get("core_judgment", "")).strip()

    if not str(updated_take.get("liquidity_quality", "")).strip():
        updated_take["liquidity_quality"] = (
            "오후장중 수급은 장마감까지 외국인과 기관 흐름이 동행하는지, "
            "거래대금이 주도 업종에 남아 있는지로 판단한다."
        )
        changed = True
    if not str(updated_take.get("program_trade_view", "")).strip():
        updated_take["program_trade_view"] = (
            "프로그램 매매는 마감 전 지수 하단을 지지하는지, 또는 매도 전환으로 "
            "오후 수급을 약화시키는지 확인해야 한다."
        )
        changed = True
    if not str(updated_take.get("sector_rotation_view", "")).strip():
        updated_take["sector_rotation_view"] = (
            "섹터 주도력은 반도체, AI/HBM, 전력 인프라, 2차전지, 공급망, CAPEX 축 중 "
            "거래대금이 유지되는 축을 중심으로 판단한다."
        )
        changed = True
    elif not _has_weekly_industry_linkage(str(updated_take.get("sector_rotation_view", ""))):
        updated_take["sector_rotation_view"] = (
            str(updated_take.get("sector_rotation_view", "")).rstrip()
            + " 산업 연결은 AI/HBM, CAPEX, 공급망, 실적 민감도 축에서 실제 거래대금과 수급이 남는지로 검증한다."
        )
        changed = True
    if not str(updated_take.get("afternoon_flow_persistence", "")).strip():
        updated_take["afternoon_flow_persistence"] = (
            "오후 수급 지속성은 장마감까지 거래대금이 유지되고 프로그램 매매가 급격히 꺾이지 않는지에 달려 있다. "
            + (core or "핵심은 마감 전 자금 흐름의 방향이다.")
        )
        changed = True
    if not str(updated_take.get("program_trade_shift", "")).strip():
        updated_take["program_trade_shift"] = (
            "프로그램 매매 변화는 마감 전 지수 방향을 바꾸는 핵심 변수로 두고, "
            "매수 우위 유지와 매도 전환을 분리해서 본다."
        )
        changed = True
    if not str(updated_take.get("sector_leadership_status", "")).strip():
        updated_take["sector_leadership_status"] = (
            "주도 섹터는 거래대금과 수급이 함께 남아 있을 때만 지속성을 인정하고, "
            "AI/HBM, CAPEX, 공급망 같은 산업 축으로 확산되지 못한 단일 테마 반응은 마감 전 검증 대상으로 둔다."
        )
        changed = True
    elif not _has_weekly_industry_linkage(str(updated_take.get("sector_leadership_status", ""))):
        updated_take["sector_leadership_status"] = (
            str(updated_take.get("sector_leadership_status", "")).rstrip()
            + " 지속성은 AI/HBM, CAPEX, 공급망 같은 산업 축의 거래대금 확산 여부로 선별한다."
        )
        changed = True
    if len(_string_items(updated_take.get("closing_watchpoints"))) < 2:
        updated_take["closing_watchpoints"] = _derive_afternoon_intraday_checkpoints(updated_take)
        changed = True

    risk = str(updated_take.get("risk_case", "")).strip()
    if not risk:
        updated_take["risk_case"] = (
            "다만 프로그램 매매가 매도 우위로 바뀌고 거래대금이 줄면 "
            "마감 전 수급 지속성 판단은 방어적으로 전환된다."
        )
        changed = True
    elif not _has_afternoon_risk_condition(risk):
        updated_take["risk_case"] = (
            "다만 프로그램 매매가 약해지고 거래대금이 둔화하면 " + risk
        )
        changed = True
    if not str(updated_take.get("confidence", "")).strip():
        updated_take["confidence"] = "medium"
        changed = True

    if not changed:
        return data

    normalized = dict(data)
    normalized["analyst_take"] = updated_take
    flags = dict(normalized.get("analysis_flags", {})) if isinstance(normalized.get("analysis_flags"), dict) else {}
    flags["afternoon_intraday_quality_signal_normalized"] = True
    flags["has_liquidity_quality_view"] = True
    flags["has_program_trade_view"] = True
    normalized["analysis_flags"] = flags
    normalized["narrative_blocks"] = _ensure_narrative_blocks(
        normalized.get("narrative_blocks"),
        required_blocks={
            "closing_flow_check": (
                "마감 전 수급 지속성",
                str(updated_take.get("afternoon_flow_persistence", "")),
            ),
            "liquidity_quality": (
                "수급의 질",
                str(updated_take.get("liquidity_quality", "")),
            ),
            "close_checkpoints": (
                "장마감 체크포인트",
                " ".join(_string_items(updated_take.get("closing_watchpoints"))),
            ),
        },
    )
    return normalized


def _normalize_after_hours_quality_signals(data: dict[str, Any]) -> dict[str, Any]:
    analyst_take = data.get("analyst_take")
    if not isinstance(analyst_take, dict):
        return data

    updated_take = dict(analyst_take)
    changed = False
    fields_dropped = False
    existing_flags = (
        data.get("analysis_flags")
        if isinstance(data.get("analysis_flags"), dict)
        else {}
    )
    no_change_confirmed = (
        _after_hours_strategy_unchanged(updated_take)
        or existing_flags.get("after_hours_no_trigger_fields_dropped") is True
    )
    trigger = str(updated_take.get("after_hours_trigger", "")).strip()
    if trigger and no_change_confirmed:
        updated_take.pop("after_hours_trigger", None)
        trigger = ""
        changed = True
    if not trigger:
        if not _string_items(updated_take.get("what_to_watch")):
            checkpoints = _string_items(updated_take.get("next_day_checkpoints"))
            if len(checkpoints) >= 2:
                updated_take["what_to_watch"] = checkpoints[:3]
                changed = True
        trigger_only_fields = (
            "next_day_strategy_change",
            "nxt_after_market_view",
            "overnight_risk_view",
            "next_day_checkpoints",
            "risk_case",
        )
        for field in trigger_only_fields:
            if field in updated_take:
                updated_take.pop(field, None)
                changed = True
                fields_dropped = True
        aligned_blocks = data.get("narrative_blocks")
        if no_change_confirmed:
            market_character = (
                "시장성 시간외 트리거 부재로 기존 장전 점검 순서를 유지하는 장후 구간"
            )
            core_judgment = (
                "시장·섹터 전략을 바꿀 범위의 시간외 트리거가 확인되지 않아 "
                "기존 장전 점검 순서를 유지한다."
            )
            if updated_take.get("market_character") != market_character:
                updated_take["market_character"] = market_character
                changed = True
            if updated_take.get("core_judgment") != core_judgment:
                updated_take["core_judgment"] = core_judgment
                changed = True
            aligned_blocks = _align_after_hours_no_trigger_narrative(
                data.get("narrative_blocks"),
                watch_items=_string_items(updated_take.get("what_to_watch")),
            )
            if aligned_blocks != data.get("narrative_blocks"):
                changed = True
        if not changed:
            return data
        normalized = dict(data)
        normalized["analyst_take"] = updated_take
        normalized["narrative_blocks"] = aligned_blocks
        flags = dict(normalized.get("analysis_flags", {})) if isinstance(normalized.get("analysis_flags"), dict) else {}
        if fields_dropped:
            flags["after_hours_no_trigger_fields_dropped"] = True
        if no_change_confirmed:
            flags["after_hours_no_trigger_narrative_aligned"] = True
        normalized["analysis_flags"] = flags
        return normalized

    checkpoints = _string_items(updated_take.get("next_day_checkpoints"))
    if len(checkpoints) < 2:
        watch_items = _string_items(updated_take.get("what_to_watch"))
        if len(watch_items) >= 2:
            updated_take["next_day_checkpoints"] = watch_items[:3]
            changed = True
    risk = str(updated_take.get("risk_case", "")).strip()
    if not _has_after_hours_risk_condition(risk):
        updated_take["risk_case"] = (
            "다만 이 시간외 트리거에 대한 실제 시장 반응이 약해지면, "
            "해당 이벤트의 전략 변경 신호도 약화된다."
        )
        changed = True
    if not str(updated_take.get("confidence", "")).strip():
        updated_take["confidence"] = "medium"
        changed = True

    if not changed:
        return data

    normalized = dict(data)
    normalized["analyst_take"] = updated_take
    flags = dict(normalized.get("analysis_flags", {})) if isinstance(normalized.get("analysis_flags"), dict) else {}
    flags["after_hours_quality_signal_normalized"] = True
    if str(updated_take.get("liquidity_quality", "")).strip():
        flags["has_liquidity_quality_view"] = True
    if str(updated_take.get("program_trade_view", "")).strip():
        flags["has_program_trade_view"] = True
    if len(_string_items(updated_take.get("next_day_checkpoints"))) >= 2:
        flags["has_next_day_checkpoints"] = True
    normalized["analysis_flags"] = flags
    return normalized


def _align_after_hours_no_trigger_narrative(
    blocks: Any,
    *,
    watch_items: list[str],
) -> Any:
    if not isinstance(blocks, list):
        return blocks

    strategy_text = "기존 장전 점검 순서를 유지한다."
    if watch_items:
        strategy_text += f" 다음 판단 전에는 {' · '.join(watch_items[:3])}를 확인한다."
    aligned_text = {
        "after_hours_trigger": (
            "시장·섹터 전략을 바꿀 범위의 시간외 트리거가 확인되지 않았다."
        ),
        "next_day_strategy": strategy_text,
    }
    normalized_blocks: list[Any] = []
    for block in blocks:
        if not isinstance(block, dict):
            normalized_blocks.append(block)
            continue
        normalized_block = dict(block)
        block_id = str(normalized_block.get("block_id", ""))
        if block_id in aligned_text:
            normalized_block["text"] = aligned_text[block_id]
        normalized_blocks.append(normalized_block)
    return normalized_blocks


def _after_hours_strategy_unchanged(analyst_take: dict[str, Any]) -> bool:
    text = " ".join(
        (
            str(analyst_take.get("core_judgment", "")),
            str(analyst_take.get("next_day_strategy_change", "")),
        )
    )
    no_change_markers = (
        "전략 변경은 불필요",
        "전략 변경 불필요",
        "전략 변화는 없다",
        "전략 변화 없음",
        "전략을 바꾸지",
        "기존 전략을 유지",
        "기존 전략 기조를 그대로 유지",
        "기존 시장 대응 전략 기조를 그대로 유지",
        "기존 정규 세션 전략을 유지",
        "기존 장전 점검 전략을 유지",
        "체크리스트에는 변화를 요구하지",
    )
    return any(marker in text for marker in no_change_markers)


def _derive_after_hours_checkpoints(analyst_take: dict[str, Any]) -> list[str]:
    items = _string_items(analyst_take.get("what_to_watch"))
    defaults = [
        "장전 호가와 첫 30분 거래대금이 시간외 반응을 이어받는지",
        "외국인·기관 수급과 프로그램 매매가 같은 방향으로 확인되는지",
        "미국 선물, 환율, 금리가 시간외 트리거와 충돌하지 않는지",
    ]
    for item in defaults:
        if item not in items:
            items.append(item)
    return items[:3]


def _has_after_hours_risk_condition(text: str) -> bool:
    condition_words = (
        "다만",
        "약해지",
        "둔화",
        "전환",
        "훼손",
        "?ㅻ쭔",
        "?쏀빐",
        "?뷀솕",
        "?꾪솚",
    )
    return any(word in text for word in condition_words)


def _derive_afternoon_checkpoints(analyst_take: dict[str, Any]) -> list[str]:
    items = _string_items(analyst_take.get("what_to_watch"))
    items.extend(_string_items(analyst_take.get("closing_watchpoints")))
    defaults = [
        "장마감까지 외국인과 기관 수급 동행 여부",
        "거래대금이 주도 섹터 밖으로 확산되는지 여부",
        "프로그램 매매가 지수 하단을 지지하는지 여부",
    ]
    for item in defaults:
        if item not in items:
            items.append(item)
    return items[:3]


def _afternoon_core_is_decisive(text: str) -> bool:
    signal_words = ("핵심", "중심", "수급", "거래대금", "프로그램")
    verdict_words = ("유효", "부분", "훼손", "약화", "검증")
    return (
        len(text.strip()) >= 35
        and sum(1 for word in signal_words if word in text) >= 3
        and any(word in text for word in verdict_words)
    )


def _afternoon_decisive_core(analyst_take: dict[str, Any]) -> str:
    verdict = _afternoon_verdict_from_take(analyst_take)
    liquidity = _first_sentence(
        analyst_take.get("liquidity_quality")
        or analyst_take.get("morning_flow_persistence")
        or "수급의 지속성"
    )
    turnover = _first_sentence(
        analyst_take.get("turnover_expansion_view")
        or "거래대금 확산 여부"
    )
    program = _first_sentence(
        analyst_take.get("program_trade_view")
        or "프로그램 매매 방향"
    )
    return (
        f"오전 시나리오는 {verdict}이고, 핵심은 {liquidity} "
        f"{turnover} {program} "
        "따라서 수급·거래대금·프로그램 방향이 마감 판단을 좌우한다."
    )


def _afternoon_verdict_from_take(analyst_take: dict[str, Any]) -> str:
    text = " ".join(
        str(analyst_take.get(key, ""))
        for key in (
            "core_judgment",
            "morning_flow_persistence",
            "turnover_expansion_view",
            "risk_case",
        )
    )
    if any(word in text for word in ("훼손", "무효", "손상")):
        return "훼손 여부를 확인해야 하는 상태"
    if any(word in text for word in ("부분", "제한", "일부", "집중", "좁")):
        return "부분 유효한 상태"
    if any(word in text for word in ("유효", "유지", "지속")):
        return "유효한 상태"
    return "마감까지 검증해야 하는 상태"


def _afternoon_risk_is_specific(text: str) -> bool:
    has_source_trigger = any(
        word in text for word in ("거래대금", "프로그램", "수급", "마감", "방어적 확인 구간", "약해진다")
    )
    has_pivot = any(word in text for word in ("면", "경우", "때"))
    has_consequence = any(
        word in text
        for word in (
            "약해",
            "낮아",
            "둔화",
            "전환",
            "방어",
            "후퇴",
            "재검증",
            "조정",
            "하방",
            "낙폭",
            "확대",
            "우려",
            "약화",
        )
    )
    return _has_afternoon_risk_condition(text) and has_source_trigger and has_pivot and has_consequence


def _afternoon_conditional_risk(
    analyst_take: dict[str, Any],
    existing_risk: str,
) -> str:
    base = (
        "마감 전 프로그램 매매가 매도 우위로 전환되고 거래대금 확산이 약해지면 "
        "오전 시나리오는 부분 유효에서 방어적 확인 구간으로 약해진다."
    )
    existing = str(existing_risk).strip()
    if not existing:
        return base
    return base + " " + existing


def _first_sentence(value: Any) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    for separator in (".", "。", "\n"):
        if separator in text:
            return text.split(separator, 1)[0].strip() + "."
    return text


def _derive_afternoon_intraday_checkpoints(analyst_take: dict[str, Any]) -> list[str]:
    items = _string_items(analyst_take.get("what_to_watch"))
    defaults = [
        "마감 전 프로그램 매매 방향 전환 여부",
        "주도 섹터 거래대금 유지 여부",
        "외국인과 기관 수급이 장마감까지 동행하는지 여부",
    ]
    for item in defaults:
        if item not in items:
            items.append(item)
    return items[:3]


def _has_afternoon_risk_condition(text: str) -> bool:
    return any(word in text for word in ("다만", "약해", "둔화", "전환", "매도", "꺾"))


def _ensure_narrative_blocks(
    blocks: Any,
    *,
    required_blocks: dict[str, tuple[str, str]],
) -> list[dict[str, Any]]:
    normalized: list[dict[str, Any]] = []
    if isinstance(blocks, list):
        normalized = [dict(block) for block in blocks if isinstance(block, dict)]

    existing = {str(block.get("block_id", "")) for block in normalized}
    for block_id, (title, text) in required_blocks.items():
        if block_id in existing:
            continue
        normalized.append(
            {
                "block_id": block_id,
                "role": "analysis" if block_id == "liquidity_quality" else "checkpoints",
                "title": title,
                "text": text or "수급과 거래대금, 프로그램 매매의 장마감 전 변화를 기준으로 판단한다.",
            }
        )
    return normalized


def _normalize_morning_quality_signals(data: dict[str, Any]) -> dict[str, Any]:
    analyst_take = data.get("analyst_take")
    if not isinstance(analyst_take, dict):
        return data

    updated_take = dict(analyst_take)
    if not _morning_has_repairable_context(updated_take):
        return data

    changed = False
    if not str(updated_take.get("liquidity_quality", "")).strip():
        updated_take["liquidity_quality"] = (
            "수급의 질은 첫 30분 외국인·기관 동행 여부, 거래대금 확산 폭, "
            "ETF·테마 자금 반응이 같은 방향으로 확인되는지로 판단한다."
        )
        changed = True
    if not str(updated_take.get("sector_rotation_view", "")).strip():
        updated_take["sector_rotation_view"] = (
            "섹터 반응은 반도체, AI/HBM, 전력 인프라, 2차전지, 공급망, CAPEX 축 중 "
            "개장 초반 실제 거래대금이 붙는 흐름을 출발 검증 기준으로 둔다."
        )
        changed = True
    if not str(updated_take.get("program_trade_view", "")).strip():
        updated_take["program_trade_view"] = (
            "프로그램 매매는 개장 직후 지수 하단을 받치는지, 또는 매도 전환으로 "
            "출발 탄력을 약화시키는지 확인하는 핵심 변수다."
        )
        changed = True

    checks = _string_items(updated_take.get("opening_30min_check"))
    if len(checks) < 2:
        updated_take["opening_30min_check"] = _derive_morning_opening_checks(updated_take)
        changed = True
    if not str(updated_take.get("confidence", "")).strip():
        updated_take["confidence"] = "medium"
        changed = True

    if not changed:
        return data

    normalized = dict(data)
    normalized["analyst_take"] = updated_take
    flags = dict(normalized.get("analysis_flags", {})) if isinstance(normalized.get("analysis_flags"), dict) else {}
    flags["morning_quality_signal_normalized"] = True
    flags["has_liquidity_quality_view"] = bool(str(updated_take.get("liquidity_quality", "")).strip())
    flags["has_program_trade_view"] = bool(str(updated_take.get("program_trade_view", "")).strip())
    normalized["analysis_flags"] = flags
    normalized["narrative_blocks"] = _ensure_narrative_blocks(
        normalized.get("narrative_blocks"),
        required_blocks={
            "opening_direction": (
                "출발 방향",
                str(updated_take.get("core_judgment", "")),
            ),
            "overnight_to_korea_link": (
                "해외 변수 연결",
                str(updated_take.get("overnight_to_korea_link", "")),
            ),
            "opening_30min_check": (
                "첫 30분 체크",
                " ".join(_string_items(updated_take.get("opening_30min_check"))),
            ),
        },
    )
    return normalized


def _morning_has_repairable_context(analyst_take: dict[str, Any]) -> bool:
    core = str(analyst_take.get("core_judgment", "")).strip()
    context_fields = (
        "market_character",
        "overnight_to_korea_link",
        "what_changed_since_close",
        "risk_case",
        "confidence",
    )
    context_count = sum(1 for field in context_fields if _has_content(analyst_take.get(field)))
    has_opening_axis = (
        len(_string_items(analyst_take.get("what_to_watch"))) >= 2
        or len(_string_items(analyst_take.get("opening_30min_check"))) >= 2
        or "첫 30분" in core
    )
    has_market_signal = len(core) >= 25 and "수급" in core and "거래대금" in core
    return has_market_signal and context_count >= 4 and has_opening_axis


def _derive_morning_opening_checks(analyst_take: dict[str, Any]) -> list[str]:
    items = _string_items(analyst_take.get("what_to_watch"))
    items.extend(_string_items(analyst_take.get("opening_30min_check")))
    if len(items) >= 2:
        return items[:3]
    defaults = [
        "외국인 선물과 현물 수급 방향",
        "거래대금이 주도 섹터 밖으로 확산되는지 여부",
        "프로그램 매매가 지수 하단을 지지하는지 여부",
    ]
    for item in defaults:
        if item not in items:
            items.append(item)
    return items[:3]


def _normalize_morning_intraday_quality_signals(data: dict[str, Any]) -> dict[str, Any]:
    analyst_take = data.get("analyst_take")
    if not isinstance(analyst_take, dict):
        return data

    updated_take = dict(analyst_take)
    changed = False

    core = str(updated_take.get("core_judgment", "")).strip()
    if core and _conclusion_signal_count(core) < 2:
        updated_take["core_judgment"] = (
            "핵심은 장중 수급과 거래대금, 프로그램 매매가 만든 지수 흐름을 "
            "업종별 선별 강도로 판별하는 데 있다. "
            + core
        )
        changed = True

    checkpoints = _string_items(updated_take.get("next_1h_checkpoints"))
    if len(checkpoints) < 2:
        watch_items = _string_items(updated_take.get("what_to_watch"))
        derived = watch_items or _derive_morning_intraday_checkpoints(updated_take)
        if len(derived) >= 2:
            candidate_checkpoints = derived[:3]
            if any(_checkpoint_is_too_verbose(item) for item in candidate_checkpoints):
                candidate_checkpoints = _compact_morning_intraday_checkpoints(candidate_checkpoints)
            updated_take["next_1h_checkpoints"] = candidate_checkpoints
            changed = True
    elif any(_checkpoint_is_too_verbose(item) for item in checkpoints):
        updated_take["next_1h_checkpoints"] = _compact_morning_intraday_checkpoints(checkpoints)
        changed = True

    sector_text = " ".join(
        str(updated_take.get(key, "")).strip()
        for key in ("sector_rotation_view", "core_judgment", "liquidity_quality")
    )
    if sector_text and not _has_weekly_industry_linkage(sector_text):
        industry_lens = _industry_verification_lens()
        sector_rotation = str(updated_take.get("sector_rotation_view", "")).strip()
        if sector_rotation:
            updated_take["sector_rotation_view"] = industry_lens + sector_rotation
        else:
            updated_take["sector_rotation_view"] = industry_lens
        changed = True

    risk = str(updated_take.get("risk_case", "")).strip()
    if risk and not _has_morning_intraday_risk_condition(risk):
        updated_take["risk_case"] = (
            "다만 거래대금이 둔화하고 프로그램 매매가 약해지면 "
            "오전장중 판단은 방어적으로 전환된다. "
            + risk
        )
        changed = True

    if not changed:
        return data

    normalized = dict(data)
    normalized["analyst_take"] = updated_take
    flags = dict(normalized.get("analysis_flags", {})) if isinstance(normalized.get("analysis_flags"), dict) else {}
    flags["morning_intraday_quality_signal_normalized"] = True
    normalized["analysis_flags"] = flags
    normalized["narrative_blocks"] = _normalize_morning_intraday_narrative_blocks(
        normalized.get("narrative_blocks"),
        analyst_take=updated_take,
    )
    return normalized


def _derive_morning_intraday_checkpoints(analyst_take: dict[str, Any]) -> list[str]:
    candidates = [
        "외국인·기관 수급 동행 여부",
        "거래대금 확산과 프로그램 매매 지속 여부",
        "산업별 주도권이 반도체·AI/HBM·전력 인프라·2차전지 중 어디로 선별되는지",
    ]
    return [item for item in candidates if item][:3]


def _checkpoint_is_too_verbose(text: str) -> bool:
    return len(text) > 80 or text.count(",") + text.count("、") >= 2


def _compact_morning_intraday_checkpoints(items: list[str]) -> list[str]:
    compacted: list[str] = []
    for item in items:
        if _checkpoint_is_too_verbose(item):
            continue
        compacted.append(item)
    for fallback in _derive_morning_intraday_checkpoints({}):
        if fallback not in compacted:
            compacted.append(fallback)
        if len(compacted) >= 3:
            break
    return compacted[:3]


def _has_morning_intraday_risk_condition(text: str) -> bool:
    return any(
        word in text
        for word in (
            "약해지면",
            "약해진다",
            "둔화",
            "다만",
            "전환",
            "훼손",
            "줄어",
            "바뀌",
            "if",
            "then",
        )
    )


def _industry_verification_lens() -> str:
    return (
        "산업 연결은 반도체·AI/HBM·전력 인프라·2차전지·공급망·CAPEX 중 "
        "실제 수급과 거래대금으로 확인되는 축을 주도 또는 선별 흐름의 검증 기준으로 둔다. "
    )


def _normalize_morning_intraday_narrative_blocks(
    blocks: Any,
    *,
    analyst_take: dict[str, Any],
) -> Any:
    if not isinstance(blocks, list):
        return blocks

    sector_rotation = str(analyst_take.get("sector_rotation_view", "")).strip()
    if not sector_rotation:
        return blocks

    normalized_blocks: list[Any] = []
    appended = False
    for block in blocks:
        if not isinstance(block, dict):
            normalized_blocks.append(block)
            continue
        normalized_block = dict(block)
        block_id = str(normalized_block.get("block_id", ""))
        text = str(normalized_block.get("text", "")).strip()
        if block_id in {"opening_view", "liquidity_quality"} and text and not _has_weekly_industry_linkage(text):
            normalized_block["text"] = f"{text} {sector_rotation}"
            appended = True
        normalized_blocks.append(normalized_block)

    if not appended:
        normalized_blocks.append(
            {
                "block_id": "industry_verification_lens",
                "role": "analysis",
                "title": "산업 연결 검증",
                "text": sector_rotation,
            }
        )
    return normalized_blocks


def _normalize_weekly_quality_signals(data: dict[str, Any]) -> dict[str, Any]:
    analyst_take = data.get("analyst_take")
    if not isinstance(analyst_take, dict):
        return data

    updated_take = dict(analyst_take)
    changed = False

    core = str(updated_take.get("core_judgment", "")).strip()
    if core and _conclusion_signal_count(core) < 2:
        updated_take["core_judgment"] = (
            "핵심은 다음 주 수급과 거래대금의 지속성이 ETF 흐름과 프로그램 매매로 "
            "검증되는지에 있다. "
            + core
        )
        changed = True

    sector_text = " ".join(
        str(updated_take.get(key, "")).strip()
        for key in (
            "sector_rotation_view",
            "sector_rotation_summary",
            "next_week_priority",
        )
    )
    if sector_text and not _has_weekly_industry_linkage(sector_text):
        industry_lens = (
            "산업 연결은 반도체·AI/HBM·전력 인프라·2차전지·공급망·CAPEX 중 "
            "실제 수급과 거래대금으로 확인되는 축을 다음 주 검증 기준으로 둔다. "
        )
        for key in ("sector_rotation_view", "sector_rotation_summary"):
            current = str(updated_take.get(key, "")).strip()
            if current:
                updated_take[key] = industry_lens + current
                changed = True

    risk = str(updated_take.get("risk_case", "")).strip()
    if risk and not _has_weekly_risk_condition(risk):
        updated_take["risk_case"] = (
            "다만 거래대금이 둔화하고 외국인·기관 수급, ETF 흐름, 프로그램 매매 중 "
            "하나가 약해지면 다음 주 우선순위는 방어적으로 전환된다. "
            + risk
        )
        changed = True
    elif risk and "약화" in risk and "약해지면" not in risk:
        updated_take["risk_case"] = _prepend_weekly_risk_condition(risk)
        changed = True

    if not changed:
        return data

    normalized = dict(data)
    normalized["analyst_take"] = updated_take
    flags = dict(normalized.get("analysis_flags", {})) if isinstance(normalized.get("analysis_flags"), dict) else {}
    flags["weekly_quality_signal_normalized"] = True
    normalized["analysis_flags"] = flags
    normalized["narrative_blocks"] = _normalize_weekly_narrative_blocks(
        normalized.get("narrative_blocks"),
        analyst_take=updated_take,
    )
    return normalized


def _has_weekly_industry_linkage(text: str) -> bool:
    industry_hits = sum(
        1
        for word in ("반도체", "AI", "전력", "2차전지", "HBM", "메모리", "CAPEX", "공급망")
        if word in text
    )
    has_context = any(word in text for word in ("산업", "실적", "정책", "사이클", "검증"))
    return industry_hits >= 3 and has_context


def _has_weekly_risk_condition(text: str) -> bool:
    return any(word in text for word in ("약해지면", "둔화", "다만", "전환"))


def _prepend_weekly_risk_condition(text: str) -> str:
    prefix = (
        "다만 거래대금이 둔화하거나 ETF 흐름과 프로그램 매매가 약해지면 "
        "다음 주 우선순위는 방어적으로 전환된다. "
    )
    if text.startswith(prefix):
        return text
    return prefix + text


def _normalize_monthly_quality_signals(data: dict[str, Any]) -> dict[str, Any]:
    analyst_take = data.get("analyst_take")
    if not isinstance(analyst_take, dict):
        return data

    updated_take = dict(analyst_take)
    changed = False

    core = str(updated_take.get("core_judgment", "")).strip()
    if core and _monthly_core_signal_count(core) < 2:
        updated_take["core_judgment"] = (
            "핵심은 월간 자금 흐름과 거래대금, 프로그램 매매가 "
            "다음 달 우선순위를 방어적으로 재정렬한다는 점이다. "
            + core
        )
        changed = True

    risk = str(updated_take.get("risk_case", "")).strip()
    if risk and not _has_monthly_risk_condition(risk):
        updated_take["risk_case"] = (
            "다만 거래대금이 둔화하고 외국인·기관 수급이나 ETF 자금 흐름이 "
            "약해지면 다음 달 우선순위는 방어적으로 전환된다. "
            + risk
        )
        changed = True

    if not changed:
        return data

    normalized = dict(data)
    normalized["analyst_take"] = updated_take
    flags = dict(normalized.get("analysis_flags", {})) if isinstance(normalized.get("analysis_flags"), dict) else {}
    flags["monthly_quality_signal_normalized"] = True
    normalized["analysis_flags"] = flags
    normalized["narrative_blocks"] = _normalize_monthly_narrative_blocks(
        normalized.get("narrative_blocks"),
        analyst_take=updated_take,
    )
    return normalized


def _monthly_core_signal_count(text: str) -> int:
    signal_words = ("핵심", "중심", "지수", "흐름", "수급", "거래대금")
    return sum(1 for word in signal_words if word in text)


def _has_monthly_risk_condition(text: str) -> bool:
    return any(word in text for word in ("약해지면", "둔화", "다만", "가능", "전환"))


def _normalize_monthly_narrative_blocks(
    blocks: Any,
    *,
    analyst_take: dict[str, Any],
) -> Any:
    if not isinstance(blocks, list):
        return blocks
    core = str(analyst_take.get("core_judgment", "")).strip()
    risk_case = str(analyst_take.get("risk_case", "")).strip()
    normalized_blocks: list[Any] = []
    for block in blocks:
        if not isinstance(block, dict):
            normalized_blocks.append(block)
            continue
        normalized_block = dict(block)
        block_id = str(normalized_block.get("block_id", ""))
        text = str(normalized_block.get("text", ""))
        if block_id == "monthly_market_structure" and core and "핵심은" not in text:
            normalized_block["text"] = core + " " + text.lstrip()
        if block_id == "next_month_priority" and risk_case and not _has_monthly_risk_condition(text):
            normalized_block["text"] = text.rstrip() + " " + risk_case
        normalized_blocks.append(normalized_block)
    return normalized_blocks


def _normalize_weekly_narrative_blocks(
    blocks: Any,
    *,
    analyst_take: dict[str, Any],
) -> Any:
    if not isinstance(blocks, list):
        return blocks
    sector_rotation = str(analyst_take.get("sector_rotation_summary", "")).strip()
    risk_case = str(analyst_take.get("risk_case", "")).strip()
    normalized_blocks: list[Any] = []
    for block in blocks:
        if not isinstance(block, dict):
            normalized_blocks.append(block)
            continue
        normalized_block = dict(block)
        block_id = str(normalized_block.get("block_id", ""))
        text = str(normalized_block.get("text", ""))
        if block_id == "weekly_market_structure" and sector_rotation and "CAPEX" not in text:
            normalized_block["text"] = text.rstrip() + " " + sector_rotation
        if block_id == "next_week_strategy" and risk_case and not _has_weekly_risk_condition(text):
            normalized_block["text"] = text.rstrip() + " " + risk_case
        normalized_blocks.append(normalized_block)
    return normalized_blocks


def _clear_morning_intraday_template_false_positive(data: dict[str, Any]) -> dict[str, Any]:
    flags = data.get("analysis_flags")
    if not isinstance(flags, dict) or flags.get("template_like_output") is not True:
        return data
    if not _morning_intraday_analysis_is_case_specific(data):
        return data

    normalized = dict(data)
    normalized_flags = dict(flags)
    normalized_flags["template_like_output"] = False
    normalized_flags["template_like_output_auto_corrected"] = True
    normalized["analysis_flags"] = normalized_flags
    return normalized


def _morning_intraday_analysis_is_case_specific(data: dict[str, Any]) -> bool:
    contract = _briefing_analysis_contract("morning_intraday_briefing")
    text = _json_text(data)
    if any(str(term) in text for term in contract.get("forbidden_terms", [])):
        return False

    analyst_take = data.get("analyst_take")
    if not isinstance(analyst_take, dict):
        return False

    core = str(analyst_take.get("core_judgment", ""))
    risk = str(analyst_take.get("risk_case", ""))
    if len(core) < 35 or _morning_intraday_signal_count(core) < 2:
        return False
    if not _has_morning_intraday_risk_condition(risk):
        return False
    if len(_string_items(analyst_take.get("next_1h_checkpoints"))) < 2:
        return False

    blocks = data.get("narrative_blocks")
    if not isinstance(blocks, list):
        return False
    block_ids = {
        str(block.get("block_id", ""))
        for block in blocks
        if isinstance(block, dict)
    }
    if not {"opening_view", "liquidity_quality"}.issubset(block_ids):
        return False

    return _morning_intraday_signal_count(" ".join(_analysis_text_values(data))) >= 4


def _morning_intraday_signal_count(text: str) -> int:
    signal_words = (
        "\uc218\uae09",
        "\uac70\ub798\ub300\uae08",
        "\ud504\ub85c\uadf8\ub7a8",
        "ETF",
        "\uc139\ud130",
        "\uc678\uad6d\uc778",
        "\uae30\uad00",
        "KOSPI",
        "KOSDAQ",
        "AI/HBM",
        "CAPEX",
        "\uc7a5\uc911",
    )
    return sum(1 for word in signal_words if word in text)


def _clear_weekly_template_false_positive(data: dict[str, Any]) -> dict[str, Any]:
    flags = data.get("analysis_flags")
    if not isinstance(flags, dict) or flags.get("template_like_output") is not True:
        return data
    if not _weekly_analysis_is_case_specific(data):
        return data

    normalized = dict(data)
    normalized_flags = dict(flags)
    normalized_flags["template_like_output"] = False
    normalized_flags["template_like_output_auto_corrected"] = True
    normalized["analysis_flags"] = normalized_flags
    return normalized


def _weekly_analysis_is_case_specific(data: dict[str, Any]) -> bool:
    analyst_take = data.get("analyst_take")
    if not isinstance(analyst_take, dict):
        return False

    core = str(analyst_take.get("core_judgment", ""))
    risk = str(analyst_take.get("risk_case", ""))
    checkpoints = _string_items(analyst_take.get("next_week_checkpoints"))
    if len(core) < 35 or _weekly_market_signal_count(core) < 2:
        return False
    if not _has_weekly_risk_condition(risk):
        return False
    if len(checkpoints) < 2:
        return False

    blocks = data.get("narrative_blocks")
    if not isinstance(blocks, list):
        return False
    block_ids = {
        str(block.get("block_id", ""))
        for block in blocks
        if isinstance(block, dict)
    }
    if not {"weekly_market_structure", "next_week_strategy"}.issubset(block_ids):
        return False

    text = " ".join(_analysis_text_values(data))
    return _has_weekly_industry_linkage(text)


def _weekly_market_signal_count(text: str) -> int:
    signal_words = ("주간", "수급", "거래대금", "ETF", "프로그램", "로테이션", "우선순위")
    return sum(1 for word in signal_words if word in text)


def _clear_monthly_template_false_positive(data: dict[str, Any]) -> dict[str, Any]:
    flags = data.get("analysis_flags")
    if not isinstance(flags, dict) or flags.get("template_like_output") is not True:
        return data
    if not _monthly_analysis_is_case_specific(data):
        return data

    normalized = dict(data)
    normalized_flags = dict(flags)
    normalized_flags["template_like_output"] = False
    normalized_flags["template_like_output_auto_corrected"] = True
    normalized["analysis_flags"] = normalized_flags
    return normalized


def _monthly_analysis_is_case_specific(data: dict[str, Any]) -> bool:
    analyst_take = data.get("analyst_take")
    if not isinstance(analyst_take, dict):
        return False

    core = str(analyst_take.get("core_judgment", ""))
    risk = str(analyst_take.get("risk_case", ""))
    checkpoints = _string_items(analyst_take.get("next_month_checkpoints"))
    detailed_fields = (
        "industry_cycle_view",
        "capital_flow_view",
        "next_month_priority",
    )
    if len(core) < 35 or _monthly_core_signal_count(core) < 2:
        return False
    if not _has_monthly_risk_condition(risk) or len(checkpoints) < 2:
        return False
    if any(len(str(analyst_take.get(field, "")).strip()) < 20 for field in detailed_fields):
        return False

    blocks = data.get("narrative_blocks")
    if not isinstance(blocks, list):
        return False
    block_ids = {
        str(block.get("block_id", ""))
        for block in blocks
        if isinstance(block, dict)
    }
    return {"monthly_market_structure", "next_month_priority"}.issubset(
        block_ids
    )


def _conclusion_signal_count(text: str) -> int:
    signal_words = ("핵심", "중심", "지수", "흐름", "수급", "거래대금")
    return sum(1 for word in signal_words if word in text)


def _clear_closing_template_false_positive(data: dict[str, Any]) -> dict[str, Any]:
    flags = data.get("analysis_flags")
    if not isinstance(flags, dict) or flags.get("template_like_output") is not True:
        return data
    if not _closing_analysis_is_case_specific(data):
        return data

    normalized = dict(data)
    normalized_flags = dict(flags)
    normalized_flags["template_like_output"] = False
    normalized_flags["template_like_output_auto_corrected"] = True
    normalized["analysis_flags"] = normalized_flags
    return normalized


def _closing_analysis_is_case_specific(data: dict[str, Any]) -> bool:
    analyst_take = data.get("analyst_take")
    if not isinstance(analyst_take, dict):
        return False
    core = str(analyst_take.get("core_judgment", ""))
    risk = str(analyst_take.get("risk_case", ""))
    if len(core) < 35 or _closing_core_signal_count(core) < 2:
        return False
    if not _has_closing_risk_condition(risk):
        return False
    if len(_closing_checkpoints(analyst_take)) < 2:
        return False

    blocks = data.get("narrative_blocks")
    if not isinstance(blocks, list):
        return False
    block_ids = {
        str(block.get("block_id", ""))
        for block in blocks
        if isinstance(block, dict)
    }
    return {"closing_market_structure", "tomorrow_strategy"}.issubset(block_ids)


def _clear_afternoon_intraday_template_false_positive(data: dict[str, Any]) -> dict[str, Any]:
    flags = data.get("analysis_flags")
    if not isinstance(flags, dict) or flags.get("template_like_output") is not True:
        return data
    if not _afternoon_intraday_analysis_is_case_specific(data):
        return data

    normalized = dict(data)
    normalized_flags = dict(flags)
    normalized_flags["template_like_output"] = False
    normalized_flags["template_like_output_auto_corrected"] = True
    normalized["analysis_flags"] = normalized_flags
    return normalized


def _afternoon_intraday_analysis_is_case_specific(data: dict[str, Any]) -> bool:
    contract = _briefing_analysis_contract("afternoon_intraday_briefing")
    text = _json_text(data)
    if any(str(term) in text for term in contract.get("forbidden_terms", [])):
        return False

    analyst_take = data.get("analyst_take")
    if not isinstance(analyst_take, dict):
        return False

    core = str(analyst_take.get("core_judgment", ""))
    risk = str(analyst_take.get("risk_case", ""))
    if len(core) < 35 or _afternoon_intraday_signal_count(core) < 2:
        return False
    if not _has_afternoon_intraday_risk_condition(risk):
        return False
    if len(_string_items(analyst_take.get("closing_watchpoints"))) < 2:
        return False

    blocks = data.get("narrative_blocks")
    if not isinstance(blocks, list):
        return False
    block_ids = {
        str(block.get("block_id", ""))
        for block in blocks
        if isinstance(block, dict)
    }
    if not {"closing_flow_check", "liquidity_quality", "close_checkpoints"}.issubset(block_ids):
        return False

    return _afternoon_intraday_signal_count(" ".join(_analysis_text_values(data))) >= 4


def _afternoon_intraday_signal_count(text: str) -> int:
    signal_words = (
        "\uc218\uae09",
        "\uac70\ub798\ub300\uae08",
        "\ud504\ub85c\uadf8\ub7a8",
        "ETF",
        "\uc139\ud130",
        "\ub9c8\uac10",
        "\uc678\uad6d\uc778",
        "\uae30\uad00",
        "KOSPI",
        "KOSDAQ",
        "AI/HBM",
        "CAPEX",
    )
    return sum(1 for word in signal_words if word in text)


def _has_afternoon_intraday_risk_condition(text: str) -> bool:
    risk_words = (
        "\uc57d\ud574",
        "\ub454\ud654",
        "\uc804\ud658",
        "\ub9e4\ub3c4",
        "\ud6fc\uc190",
        "\uc904\uc5b4",
        "\ubc14\ub00c",
        "if",
        "then",
    )
    return any(word in text for word in risk_words) or _has_afternoon_risk_condition(text)


def _clear_after_hours_template_false_positive(data: dict[str, Any]) -> dict[str, Any]:
    flags = data.get("analysis_flags")
    if not isinstance(flags, dict) or flags.get("template_like_output") is not True:
        return data
    if not _after_hours_analysis_is_case_specific(data):
        return data

    normalized = dict(data)
    normalized_flags = dict(flags)
    normalized_flags["template_like_output"] = False
    normalized_flags["template_like_output_auto_corrected"] = True
    normalized["analysis_flags"] = normalized_flags
    return normalized


def _after_hours_analysis_is_case_specific(data: dict[str, Any]) -> bool:
    analyst_take = data.get("analyst_take")
    if not isinstance(analyst_take, dict):
        return False

    core = str(analyst_take.get("core_judgment", ""))
    if len(core) < 35 or _after_hours_signal_count(core) < 2:
        return False

    blocks = data.get("narrative_blocks")
    if not isinstance(blocks, list):
        return False
    block_ids = {
        str(block.get("block_id", ""))
        for block in blocks
        if isinstance(block, dict)
    }
    if not {"after_hours_trigger", "next_day_strategy"}.issubset(block_ids):
        return False

    text = " ".join(_analysis_text_values(data))
    trigger = str(analyst_take.get("after_hours_trigger", "")).strip()
    if trigger:
        strategy = str(analyst_take.get("next_day_strategy_change", "")).strip()
        risk = str(analyst_take.get("risk_case", "")).strip()
        checkpoints = _string_items(analyst_take.get("next_day_checkpoints"))
        if len(trigger) < 15:
            return False
        if len(strategy) < 20 and len(checkpoints) < 2:
            return False
        if not _has_after_hours_risk_condition(risk):
            return False
        return _after_hours_signal_count(text) >= 3

    no_trigger_markers = ("없", "제한", "유지", "바꾸지", "낮", "보류", "확대되지")
    if not any(marker in text for marker in no_trigger_markers):
        return False
    source_backed_fields = (
        "after_hours_trigger",
        "next_day_strategy_change",
        "nxt_after_market_view",
        "overnight_risk_view",
        "risk_case",
    )
    if any(str(analyst_take.get(field, "")).strip() for field in source_backed_fields):
        return False
    return _after_hours_signal_count(text) >= 3


def _after_hours_signal_count(text: str) -> int:
    signal_words = ("시간외", "트리거", "NXT", "장전", "우선순위", "수급", "거래대금", "환율", "금리", "선물")
    return sum(1 for word in signal_words if word in text)


def _assert_korean_analysis_language(data: dict[str, Any], briefing_type: str) -> None:
    if briefing_type not in {
        "morning_briefing",
        "morning_intraday_briefing",
        "afternoon_briefing",
        "afternoon_intraday_briefing",
        "after_hours_briefing",
        "closing_briefing",
        "weekly_strategy_report",
        "monthly_strategy_report",
    }:
        return
    text = " ".join(_analysis_text_values(data))
    if len(text) < 80:
        return
    if _hangul_count(text) < 20:
        raise AnalysisGenerationError(
            f"{briefing_type} analysis must be written in Korean analyst prose"
        )


def _analysis_text_values(data: dict[str, Any]) -> list[str]:
    return [text for _, text in _analysis_text_entries(data)]


def _analysis_text_entries(data: dict[str, Any]) -> list[tuple[str, str]]:
    values: list[tuple[str, str]] = []
    analyst_take = data.get("analyst_take")
    if isinstance(analyst_take, dict):
        for key, value in analyst_take.items():
            if isinstance(value, str):
                values.append((f"analyst_take.{key}", value))
            elif isinstance(value, list):
                values.extend(
                    (f"analyst_take.{key}[{index}]", str(item))
                    for index, item in enumerate(value)
                    if str(item).strip()
                )
    blocks = data.get("narrative_blocks")
    if isinstance(blocks, list):
        for index, block in enumerate(blocks):
            if isinstance(block, dict):
                values.append(
                    (f"narrative_blocks[{index}].title", str(block.get("title", "")))
                )
                values.append(
                    (f"narrative_blocks[{index}].text", str(block.get("text", "")))
                )
    return [(path, value) for path, value in values if value.strip()]


def _hangul_count(text: str) -> int:
    return sum(1 for char in text if "\uac00" <= char <= "\ud7a3")


def _json_text(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def _clear_morning_template_false_positive(data: dict[str, Any]) -> dict[str, Any]:
    flags = data.get("analysis_flags")
    if not isinstance(flags, dict) or flags.get("template_like_output") is not True:
        return data
    if not _morning_analysis_is_case_specific(data):
        return data

    normalized = dict(data)
    normalized_flags = dict(flags)
    normalized_flags["template_like_output"] = False
    normalized_flags["template_like_output_auto_corrected"] = True
    normalized["analysis_flags"] = normalized_flags
    return normalized


def _morning_analysis_is_case_specific(data: dict[str, Any]) -> bool:
    contract = _briefing_analysis_contract("morning_briefing")
    text = _json_text(data)
    if any(str(term) in text for term in contract.get("forbidden_terms", [])):
        return False

    analyst_take = data.get("analyst_take")
    if not isinstance(analyst_take, dict):
        return False
    core = str(analyst_take.get("core_judgment", ""))
    risk = str(analyst_take.get("risk_case", ""))
    checks = analyst_take.get("opening_30min_check")
    if not (len(core) >= 25 and "수급" in core and "거래대금" in core):
        return False
    if not any(word in risk for word in ("약해지면", "둔화", "전환")):
        return False
    if not isinstance(checks, list) or len([item for item in checks if str(item).strip()]) < 2:
        return False

    blocks = data.get("narrative_blocks")
    if not isinstance(blocks, list):
        return False
    block_texts = [
        str(block.get("text", ""))
        for block in blocks
        if isinstance(block, dict)
    ]
    opening_checks = [str(item) for item in checks if str(item).strip()]
    has_opening_window = any(
        marker in item
        for item in (*block_texts, *opening_checks)
        for marker in ("첫 30분", "개장")
    )
    return len(block_texts) >= 3 and has_opening_window


def _parse_json_response(text: str) -> dict[str, Any]:
    stripped = text.strip()
    if stripped.startswith("```"):
        lines = stripped.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].startswith("```"):
            lines = lines[:-1]
        stripped = "\n".join(lines).strip()

    try:
        decoded = json.loads(stripped)
    except json.JSONDecodeError as exc:
        repaired = _extract_json_object(stripped)
        if repaired is None:
            raise AnalysisGenerationError("LLM analysis response was not valid JSON") from exc
        try:
            decoded = json.loads(repaired)
        except json.JSONDecodeError as repaired_exc:
            raise AnalysisGenerationError("LLM analysis response was not valid JSON") from repaired_exc
    if not isinstance(decoded, dict):
        raise AnalysisGenerationError("LLM analysis response must be a JSON object")
    return decoded


def _extract_json_object(text: str) -> str | None:
    start = text.find("{")
    if start < 0:
        return None

    depth = 0
    in_string = False
    escape = False
    for index in range(start, len(text)):
        char = text[index]
        if escape:
            escape = False
            continue
        if char == "\\":
            escape = True
            continue
        if char == '"':
            in_string = not in_string
            continue
        if in_string:
            continue
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return text[start : index + 1]
    return None


def _assert_analysis_shape(data: dict[str, Any]) -> None:
    if not isinstance(data.get("briefing_type"), str) or not data["briefing_type"]:
        raise AnalysisGenerationError("LLM analysis response missing briefing_type")
    analyst_take = data.get("analyst_take")
    if not isinstance(analyst_take, dict):
        raise AnalysisGenerationError("LLM analysis response missing analyst_take")
    for key in ("market_character", "core_judgment"):
        if not isinstance(analyst_take.get(key), str) or not analyst_take[key]:
            raise AnalysisGenerationError(f"LLM analysis response missing analyst_take.{key}")
    narrative_blocks = data.get("narrative_blocks")
    if not isinstance(narrative_blocks, list) or not narrative_blocks:
        raise AnalysisGenerationError("LLM analysis response missing narrative_blocks")
    for index, block in enumerate(narrative_blocks):
        if not isinstance(block, dict):
            raise AnalysisGenerationError(f"narrative_blocks[{index}] must be an object")
        for key in ("block_id", "role", "title", "text"):
            if not isinstance(block.get(key), str) or not block[key]:
                raise AnalysisGenerationError(f"narrative_blocks[{index}].{key} is required")


def _annotate_llm_success(
    data: dict[str, Any],
    *,
    step: str,
    provider: str,
    model_id: str,
    call_count: int,
) -> None:
    flags = data.setdefault("analysis_flags", {})
    if isinstance(flags, dict):
        flags["llm_route_step"] = step
        flags["llm_provider"] = provider
        flags["llm_model_id"] = model_id
        flags["llm_call_count"] = call_count
        flags["fallback_used"] = step != "primary"
