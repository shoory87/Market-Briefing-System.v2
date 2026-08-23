from __future__ import annotations

import json
from typing import Any, Protocol

from .analysis import (
    ANALYSIS_OUTPUT_RESPONSE_SCHEMA,
    AnalysisGenerationError,
    SYSTEM_PROMPT,
    _assert_briefing_analysis_contract,
    _normalize_live_analysis,
    _parse_json_response,
)
from .closing_liquidity_grounding import ground_closing_liquidity_direction
from .editorial_repair import (
    clean_analysis_editorial_content,
    repair_content_is_effective,
)
from .errors import MarketBriefingError
from .llm.base import LlmResponse
from .llm.router import LlmRouteSelection
from .liquidity_source_lock import has_unsupported_liquidity_direction
from .regular_repair_policy import (
    analyst_review_ready as _analyst_review_ready,
    build_regular_repair_prompt as _repair_prompt,
    quality_review_ready as _quality_review_ready,
)


REPAIR_GENERATION_STEPS = ("review", "fallback", "primary")


class RegularRepairRouter(Protocol):
    def select(
        self,
        briefing_type: str,
        step: str = "primary",
    ) -> LlmRouteSelection: ...

    def generate(
        self,
        briefing_type: str,
        prompt: str,
        *,
        step: str = "primary",
        artifact_stage: str = "",
        system_prompt: str = "",
        response_json_schema: dict[str, Any] | None = None,
        max_tokens: int = 1200,
    ) -> LlmResponse: ...


def regular_repair_required(
    *,
    briefing_type: str,
    llm_mode: str,
    quality_review: dict[str, Any],
    analyst_review: dict[str, Any],
) -> bool:
    if llm_mode != "live":
        return False
    if briefing_type == "after_hours_briefing":
        return False
    if str(quality_review.get("schedule_type", "")) != "regular":
        return False
    return not (
        _quality_review_ready(quality_review)
        and _analyst_review_ready(analyst_review)
    )


def generate_regular_analysis_repair(
    *,
    briefing_type: str,
    analysis_output: dict[str, Any],
    structured_briefing: dict[str, Any],
    evidence_pack: dict[str, Any],
    quality_review: dict[str, Any],
    analyst_review: dict[str, Any],
    llm_router: RegularRepairRouter,
) -> dict[str, Any]:
    prompt = _repair_prompt(
        briefing_type=briefing_type,
        analysis_output=analysis_output,
        structured_briefing=structured_briefing,
        evidence_pack=evidence_pack,
        quality_review=quality_review,
        analyst_review=analyst_review,
    )
    errors: list[str] = []
    seen_routes: set[tuple[str, str, str]] = set()
    call_count = 0

    for step in REPAIR_GENERATION_STEPS:
        try:
            selection = llm_router.select(briefing_type, step)
        except MarketBriefingError as exc:
            errors.append(f"{step}: route unavailable ({exc})")
            continue

        route_key = (
            selection.provider,
            selection.model_id,
            selection.credential_env,
        )
        if route_key in seen_routes:
            errors.append(
                f"{step}: duplicate route skipped "
                f"({selection.provider}/{selection.model_id})"
            )
            continue
        seen_routes.add(route_key)

        if selection.credential_status != "present":
            errors.append(f"{step}: {selection.credential_env} is missing")
            continue

        call_count += 1
        try:
            response = llm_router.generate(
                briefing_type,
                prompt,
                step=step,
                artifact_stage="regular_briefing_repair",
                system_prompt=SYSTEM_PROMPT,
                response_json_schema=ANALYSIS_OUTPUT_RESPONSE_SCHEMA,
                max_tokens=4096,
            )
            parsed = _parse_json_response(response.text)
            parsed = _merge_repair_output(analysis_output, parsed)
            normalized = _normalize_live_analysis(parsed, briefing_type)
            if briefing_type == "closing_briefing":
                grounded = ground_closing_liquidity_direction(
                    normalized,
                    evidence_pack,
                )
                if _has_block_issue(
                    quality_review,
                    "unsupported_liquidity_direction",
                ):
                    normalized = (
                        grounded
                        if grounded is not None
                        else _neutralize_closing_liquidity_direction(normalized)
                    )
                elif grounded is not None and has_unsupported_liquidity_direction(
                    json.dumps(normalized, ensure_ascii=False),
                    evidence_pack,
                ):
                    normalized = grounded
            normalized = clean_analysis_editorial_content(normalized)
            if not repair_content_is_effective(
                analyst_review, analysis_output, normalized
            ) or not _market_character_repair_is_effective(
                analyst_review, analysis_output, normalized
            ):
                errors.append(f"{step}: repair response did not change analysis content")
                continue
            _assert_briefing_analysis_contract(normalized, briefing_type)
            flags = dict(normalized.get("analysis_flags", {}))
            flags["regular_repair_applied"] = True
            normalized["analysis_flags"] = flags
            return normalized
        except MarketBriefingError as exc:
            errors.append(f"{step}: {exc}")

    if call_count == 0:
        raise AnalysisGenerationError(
            "No configured live LLM credential is present for regular repair"
        )
    raise AnalysisGenerationError(
        "LLM regular repair generation failed after review/fallback flow: "
        + " | ".join(errors[-6:])
    )


def _merge_repair_output(
    original: dict[str, Any],
    repaired: dict[str, Any],
) -> dict[str, Any]:
    merged = dict(original)
    merged.update(repaired)
    original_take = original.get("analyst_take")
    repaired_take = repaired.get("analyst_take")
    if isinstance(original_take, dict) and isinstance(repaired_take, dict):
        merged_take = dict(original_take)
        merged_take.update(repaired_take)
        merged["analyst_take"] = merged_take
    return merged


def _market_character_repair_is_effective(
    analyst_review: dict[str, Any],
    original: dict[str, Any],
    repaired: dict[str, Any],
) -> bool:
    """Require a targeted change when the review rejects market characterization."""
    issue_codes = {
        str(code).strip().lower() for code in analyst_review.get("issue_codes", [])
    }
    if "no_market_character" not in issue_codes:
        return True
    return _market_character_value(original) != _market_character_value(repaired)


def _market_character_value(analysis_output: dict[str, Any]) -> str:
    analyst_take = analysis_output.get("analyst_take")
    if isinstance(analyst_take, dict):
        value = analyst_take.get("market_character")
        if isinstance(value, str):
            return value.strip()
    value = analysis_output.get("market_character")
    return value.strip() if isinstance(value, str) else ""


def _has_block_issue(quality_review: dict[str, Any], issue_code: str) -> bool:
    return any(
        isinstance(issue, dict) and str(issue.get("code", "")) == issue_code
        for issue in quality_review.get("block_issues", [])
    )


def _neutralize_closing_liquidity_direction(
    analysis_output: dict[str, Any],
) -> dict[str, Any]:
    analyst_take = analysis_output.get("analyst_take")
    if not isinstance(analyst_take, dict):
        return analysis_output

    updated_take = dict(analyst_take)
    updated_take.update(
        {
            "market_character": "장마감 가격 반응과 다음 거래일 수급 검증을 우선하는 선택 장세",
            "core_judgment": (
                "오늘 마감의 핵심은 확인 가능한 가격 반응과 공시·이벤트 영향을 "
                "분리해 보고, 다음 거래일 첫 30분 수급과 프로그램 매매가 시장 "
                "확산으로 이어지는지 검증하는 것이다."
            ),
            "liquidity_quality": (
                "수급의 질은 현재 방향을 단정하지 않고 다음 거래일 첫 30분 "
                "외국인·기관 동행 여부와 시장 폭의 변화를 함께 확인해 판단한다."
            ),
            "program_trade_view": (
                "프로그램 매매는 현재 결론의 방향 근거로 사용하지 않고 다음 거래일 "
                "지수 반응과 함께 변곡 확인 변수로 둔다."
            ),
            "sector_rotation_view": (
                "반도체·AI 관련 이벤트는 관심 후보로 두되, 주도력은 다음 거래일 "
                "가격과 거래대금 반응으로 구분한다."
            ),
            "what_matters_tomorrow": (
                "다음 거래일 핵심은 첫 30분 가격과 거래대금 반응이 개별 이벤트를 "
                "시장 흐름으로 확장시키는지다."
            ),
            "base_case": (
                "기본 시나리오는 개별 이벤트 반응과 시장 전체 흐름을 분리해 보고, "
                "첫 30분 수급과 거래대금으로 확산 여부를 확인하는 선택 장세다."
            ),
            "tomorrow_checkpoints": [
                "첫 30분 외국인·기관 동행 여부와 시장 폭의 변화",
                "프로그램 매매 방향과 가격·거래대금 반응의 일치 여부",
            ],
            "risk_case": (
                "반대로 첫 30분 거래대금이 약해지고 주도 후보의 가격 반응이 "
                "이어지지 않으면, 시장 확산보다 개별 이벤트 변동성이 커질 수 있다."
            ),
            "confidence": "medium",
        }
    )
    normalized = dict(analysis_output)
    normalized["analyst_take"] = updated_take
    if "market_character" in normalized:
        normalized["market_character"] = updated_take["market_character"]
    normalized["narrative_blocks"] = [
        {
            "block_id": "closing_market_structure",
            "role": "analyst",
            "title": "마감 구조",
            "text": (
                "오늘 마감은 확인 가능한 가격 반응과 공시·이벤트 영향을 분리해 "
                "해석한다. 시장 전체 판단은 다음 거래일 첫 30분 수급과 거래대금이 "
                "같은 방향으로 움직이는지로 검증한다."
            ),
        },
        {
            "block_id": "tomorrow_strategy",
            "role": "analyst",
            "title": "다음 거래일 검증 포인트",
            "text": (
                "다음 거래일에는 외국인·기관 동행 여부, 프로그램 매매 방향, 가격과 "
                "거래대금의 확산 여부를 순서대로 본다. 첫 30분 반응이 이어지지 않으면 "
                "개별 이벤트 장세로 좁혀 해석한다."
            ),
        },
    ]
    flags = dict(normalized.get("analysis_flags", {}))
    flags["unsupported_liquidity_direction_neutralized"] = True
    normalized["analysis_flags"] = flags
    return normalized
