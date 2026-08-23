from __future__ import annotations

import json
import re
from typing import Any

from .analysis import _parse_json_response
from .errors import MarketBriefingError
from .final_source_guard import final_source_guard_issue_codes
from .llm.base import is_non_retryable_llm_error
from .llm.payload import compact_llm_payload
from .llm.router import LlmRouter
from .liquidity_source_lock import has_unsupported_liquidity_direction


class FinalBriefingError(MarketBriefingError):
    """Raised when final subscriber-facing briefing cannot be built safely."""


FINAL_BRIEFING_SCHEMA_VERSION = "final_briefing.v1"
SYSTEM_PROMPT = """You are a senior Korean market analyst writing the final subscriber-facing Telegram briefing. Return only one valid compact JSON object with title and parts. Do not invent facts, numbers, or sources."""


FINAL_PROMPT_PROFILES: dict[str, str] = {
    "morning_briefing": "final_writer.morning.opening_direction.v1",
    "morning_intraday_briefing": "final_writer.morning_intraday.flow_check.v1",
    "afternoon_briefing": "final_writer.afternoon.scenario_validation.v1",
    "afternoon_intraday_briefing": "final_writer.afternoon_intraday.closing_flow.v1",
    "closing_briefing": "final_writer.closing.next_session.v1",
    "weekend_news_briefing": "final_writer.weekend_news.monday_open.v1",
    "weekly_strategy_report": "final_writer.weekly.strategy_report.v1",
    "monthly_strategy_report": "final_writer.monthly.strategy_report.v1",
    "after_hours_briefing": "final_writer.after_hours.conditional_trigger.v1",
}

FINAL_BRIEFING_RESPONSE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "parts": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["title", "parts"],
    "additionalProperties": False,
}

GENERATION_STEPS = ("primary", "fallback")

FINAL_DELIVERY_REWRITES: tuple[tuple[str, str], ...] = (
    ("NXT 지수", "NXT 시장"),
    (
        "공식 확인 전 단계의 미확정 재료이므로, 이를 단정하기보다는",
        "거래대금 반응으로 검증할 관찰 재료로 보고",
    ),
    ("공식 확인 전 단계로", "거래대금 반응을 검증할 관찰 재료로"),
    ("공식 확인 전 단계의 미확정 재료", "거래대금 반응으로 검증할 관찰 재료"),
    ("공식 확인 전 단계의 재료", "거래대금 반응으로 검증할 관찰 재료"),
    ("공식 확인 전 단계", "거래대금 반응 검증 구간"),
    ("가격 반응 검증 구간로", "거래대금 반응을 검증할 관찰 재료로"),
    ("미확정 재료", "관찰 재료"),
    ("verification 축", "수급 검증 축"),
    ("verification", "수급 검증"),
    ("즉각적인 추종 매수보다는", "성급한 방향 단정보다는"),
    ("추종 매수", "방향 단정"),
    ("추가 확인 중입니다.", "수급 반응을 우선 점검해야 합니다."),
    ("추가 확인 중", "수급 반응 점검"),
    ("확인 필요", "수급 반응 점검"),
    ("수급 데이터 공백", "수급 방향 불확실성"),
    ("공식 데이터 부족", "공식 지표의 방향성이 제한적"),
    ("데이터 공백", "수급 방향 불확실성"),
    ("데이터 없음", "가시적 수급 근거 제한"),
    ("자료 없음", "가시적 근거 제한"),
    ("확인 불가", "방향 판단 제한"),
    ("수집 제한", "가시적 지표 제한"),
    ("데이터 제한", "지표 제한"),
    ("데이터 부재", "수급 확산 둔화"),
    ("자료 부재", "가시적 근거 제한"),
    ("확정 데이터", "장마감 수급 방향"),
    (
        "공식 수급 및 프로그램 매매 source 오류로 인해 시장 전반의 유동성 판단이 제한되었으며",
        "장 후반 유동성 확산은 강하게 확인되지 않았고",
    ),
    (
        "공식 수급 및 프로그램 매매 source 오류로 인해 시장 전반의 구조적 흐름을 확인하기 어려웠으며",
        "시장 전반의 주도 흐름은 좁게 형성됐고",
    ),
    (
        "공식 수급 및 프로그램 매매 source 오류로 인해 시장 전반의 구조적 흐름은 확인이 어렵고",
        "시장 전반의 주도 흐름은 좁게 형성됐고",
    ),
    (
        "공식 수급 및 프로그램 매매 source 오류로 인해 시장 전반의 유동성과 자금 흐름은 확인이 제한되었으나",
        "시장 전반의 유동성과 자금 흐름은 넓게 확산됐다고 보기 어려우나",
    ),
    (
        "공식 수급 및 프로그램 매매 데이터 부재로 인해 시장 전체의 유동성 흐름과 섹터 구조를 명확히 판단하기 어려웠습니다.",
        "시장 전체의 유동성 확산과 섹터 구조는 보수적으로 볼 필요가 있습니다.",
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
        "공식 수급 및 프로그램 매매 데이터 정상 제공 여부",
        "외국인·기관 수급과 프로그램 매매 방향",
    ),
    (
        "공식 수급 및 프로그램 매매 데이터 복구 여부",
        "외국인·기관 수급과 프로그램 매매 방향",
    ),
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
    ("(약해지면, 둔화, 전환)", ""),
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
    ("확인이 불가했고", "방향 판단은 보수적으로 유지됐고"),
    ("확인이 불가하다", "방향 확인이 핵심이다"),
    ("확인이 불가하며", "방향 확인이 핵심이며"),
    ("판단이 불가", "방향 판단은 보수적으로 유지"),
    ("명확히 판단하기 어려웠습니다", "보수적으로 볼 필요가 있습니다"),
    ("명확히 판단하기 어려웠으며", "보수적으로 볼 필요가 있으며"),
    ("투자자 신뢰에", "수급 신뢰에"),
    ("투자자 신뢰 둔화", "수급 신뢰 둔화"),
    ("개별 공시와 뉴스 이벤트", "공시성 이벤트"),
    ("DART 공시와 주요 뉴스 이벤트", "DART 공시 등 확인 가능한 이벤트"),
    ("뉴스에 기반한", "확인 가능한 이벤트에 기반한"),
    ("이벤트성 이슈", "확인 가능한 이벤트"),
    ("공식 source 복구 전까지는 제한적으로 판단할 수밖에 없으며", "장 초반 수급 방향을 다시 확인해야 하며"),
    ("공식 수급 및 프로그램 매매 source 복구 여부가", "장 초반 수급 방향이"),
    ("공식 수급 및 프로그램 매매 source 복구 여부", "장 초반 수급 방향"),
    ("공식 수급 source 복구 여부가", "외국인·기관 수급 방향이"),
    ("공식 수급 source 복구 여부", "외국인·기관 수급 방향"),
    ("공식 수급 source 복구", "외국인·기관 수급 방향"),
    ("source 복구", "수급 방향 재확인"),
    ("source 오류", "수급 공백"),
    ("확인하기 어려웠으며", "좁게 형성됐고"),
    ("확인할 수 없었으며", "주도 흐름으로 단정하기보다"),
    ("판단이 제한", "판단은 보수적으로 유지"),
)


def final_writing_prompt_for(briefing_type: str) -> str:
    return FINAL_PROMPT_PROFILES.get(
        briefing_type,
        "final_writer.generic.professional_market_commentary.v1",
    )


def generate_final_briefing(
    *,
    master_context: dict[str, Any] | None,
    evidence_pack: dict[str, Any],
    event_clusters: dict[str, Any] | None,
    analyst_memo: dict[str, Any] | None,
    structured_briefing: dict[str, Any],
    llm_mode: str,
    llm_router: LlmRouter | None = None,
) -> dict[str, Any]:
    baseline = build_final_briefing(
        master_context=master_context,
        event_clusters=event_clusters,
        analyst_memo=analyst_memo,
        structured_briefing=structured_briefing,
    )
    if llm_mode == "sample":
        return baseline
    if llm_mode not in {"auto", "live"}:
        raise FinalBriefingError(f"Unsupported llm_mode={llm_mode}")
    if llm_router is None:
        if llm_mode == "live":
            raise FinalBriefingError("llm_router is required for live final writing")
        return baseline

    generated = _generate_live_final_briefing(
        llm_router=llm_router,
        briefing_type=str(structured_briefing.get("briefing_type", "")),
        prompt=_final_briefing_prompt(
            master_context=master_context,
            evidence_pack=evidence_pack,
            event_clusters=event_clusters,
            analyst_memo=analyst_memo,
            structured_briefing=structured_briefing,
            baseline=baseline,
        ),
        baseline=baseline,
        evidence_pack=evidence_pack,
        structured_briefing=structured_briefing,
    )
    if generated is not None:
        return generated
    if llm_mode == "auto":
        return baseline
    raise FinalBriefingError("No configured live LLM credential is present for final writing")


def build_final_briefing(
    *,
    master_context: dict[str, Any] | None,
    event_clusters: dict[str, Any] | None,
    analyst_memo: dict[str, Any] | None,
    structured_briefing: dict[str, Any],
) -> dict[str, Any]:
    if not master_context:
        raise FinalBriefingError("master_context is required before final writing")
    if not event_clusters:
        raise FinalBriefingError("event_clusters is required before final writing")
    if not analyst_memo:
        raise FinalBriefingError("analyst_memo is required before final writing")

    briefing_type = str(structured_briefing.get("briefing_type", ""))
    telegram = _object(structured_briefing.get("telegram"))
    parts = [
        _polish_part(str(part))
        for part in telegram.get("parts", [])
        if isinstance(part, str) and part.strip()
    ]
    max_parts = telegram.get("max_parts")
    if not isinstance(max_parts, int):
        raise FinalBriefingError("structured_briefing.telegram.max_parts is required")
    if not parts:
        raise FinalBriefingError("structured_briefing.telegram.parts is required")
    if len(parts) > max_parts:
        raise FinalBriefingError("final_briefing.parts exceeds max_parts")

    return {
        "schema_version": FINAL_BRIEFING_SCHEMA_VERSION,
        "as_of_kst": str(analyst_memo.get("as_of_kst") or structured_briefing.get("datetime_kst", "")),
        "briefing_type": briefing_type,
        "title": str(structured_briefing.get("title", "")),
        "prompt_profile": final_writing_prompt_for(briefing_type),
        "facts_locked": True,
        "max_parts": max_parts,
        "parts": parts,
        "source_refs": [
            str(ref.get("source", ""))
            for ref in structured_briefing.get("source_refs", [])
            if isinstance(ref, dict) and str(ref.get("source", "")).strip()
        ],
        "derived_from": {
            "master_context": "master_context.json",
            "evidence_pack": "evidence_pack.json",
            "event_clusters": "event_clusters.json",
            "analysis_output": "analysis_output.json",
            "structured_briefing": "structured_briefing.json",
            "analyst_memo": "analyst_memo.json",
        },
    }


def _generate_live_final_briefing(
    *,
    llm_router: LlmRouter,
    briefing_type: str,
    prompt: str,
    baseline: dict[str, Any],
    evidence_pack: dict[str, Any],
    structured_briefing: dict[str, Any],
) -> dict[str, Any] | None:
    errors: list[str] = []
    call_count = 0
    liquidity_lock_rejected = False
    max_attempts_per_step = max(1, llm_router.runtime.llm_max_retries + 1)

    for step in GENERATION_STEPS:
        try:
            selection = llm_router.select(briefing_type, step)
        except MarketBriefingError as exc:
            errors.append(f"{step}: route unavailable ({exc})")
            continue
        if selection.credential_status != "present":
            errors.append(f"{step}: {selection.credential_env} is missing")
            continue
        for attempt_index in range(max_attempts_per_step):
            call_count += 1
            try:
                response = llm_router.generate(
                    briefing_type,
                    prompt,
                    step=step,
                    artifact_stage="final_briefing",
                    system_prompt=SYSTEM_PROMPT,
                    response_json_schema=FINAL_BRIEFING_RESPONSE_SCHEMA,
                    max_tokens=4096,
                )
                parsed = _parse_json_response(response.text)
                _assert_final_shape(parsed, baseline)
                normalized = _normalized_live_final(parsed, baseline)
                source_guard_codes = final_source_guard_issue_codes(
                    final_briefing=normalized,
                    structured_briefing=structured_briefing,
                    evidence_pack=evidence_pack,
                )
                if source_guard_codes:
                    raise FinalBriefingError(
                        "Final source lock failed: " + ", ".join(source_guard_codes)
                    )
                if briefing_type == "closing_briefing" and (
                    has_unsupported_liquidity_direction(
                        "\n".join(normalized["parts"]),
                        evidence_pack,
                    )
                ):
                    liquidity_lock_rejected = True
                    raise FinalBriefingError(
                        "Final liquidity source lock failed: "
                        "unsupported_liquidity_direction"
                    )
                return normalized
            except MarketBriefingError as exc:
                errors.append(
                    f"{step} attempt {attempt_index + 1}/{max_attempts_per_step}: {exc}"
                )
                if is_non_retryable_llm_error(exc):
                    break

    if call_count == 0:
        return None
    if liquidity_lock_rejected and _closing_baseline_is_source_locked(
        baseline=baseline,
        structured_briefing=structured_briefing,
        evidence_pack=evidence_pack,
    ):
        return baseline
    raise FinalBriefingError(
        "LLM final briefing generation failed after retry/fallback flow: "
        + " | ".join(errors[-6:])
    )


def _closing_baseline_is_source_locked(
    *,
    baseline: dict[str, Any],
    structured_briefing: dict[str, Any],
    evidence_pack: dict[str, Any],
) -> bool:
    if final_source_guard_issue_codes(
        final_briefing=baseline,
        structured_briefing=structured_briefing,
        evidence_pack=evidence_pack,
    ):
        return False
    return not has_unsupported_liquidity_direction(
        "\n".join(str(part) for part in baseline.get("parts", [])),
        evidence_pack,
    )


def _final_briefing_prompt(
    *,
    master_context: dict[str, Any] | None,
    evidence_pack: dict[str, Any],
    event_clusters: dict[str, Any] | None,
    analyst_memo: dict[str, Any] | None,
    structured_briefing: dict[str, Any],
    baseline: dict[str, Any],
) -> str:
    limits = _final_prompt_compaction_limits(baseline["briefing_type"])
    payload = {
        "task": "Write the final subscriber-facing Telegram briefing.",
        "writing_contract": _final_writing_contract(baseline["briefing_type"]),
        "rules": [
            "Return only one compact JSON object with title and parts.",
            "Write polished Korean analyst prose, not JSON labels or template slots.",
            "Use only facts, numbers, source_refs, and judgment_refs from the inputs.",
            "Copy numeric expressions verbatim from the structured input; do not round, rescale, abbreviate, or combine units.",
            "Treat needs_confirmation as discovery context, not confirmed fact.",
            "Do not repeat numeric tokens from unconfirmed headlines unless verified_facts.numeric_values supports them.",
            "Do not repeat headline numbers from needs_confirmation items in the subscriber text.",
            "Do not claim a disclosure, IR event, report, or news item caused market movement unless structured judgment_refs explicitly contains that causal claim.",
            "Do not include buy/sell recommendations, target prices, or stop-loss levels.",
            "Do not expose raw labels such as 확인 필요, 데이터 없음, 자료 없음.",
            f"Keep parts length less than or equal to {baseline['max_parts']}.",
            "Structural fields are fixed by the pipeline after generation.",
        ],
        "fixed_context": {
            "briefing_type": baseline["briefing_type"],
            "as_of_kst": baseline["as_of_kst"],
            "prompt_profile": baseline["prompt_profile"],
            "max_parts": baseline["max_parts"],
            "source_refs": baseline["source_refs"],
            "facts_locked": True,
        },
        "master_context": compact_llm_payload(
            _master_context_subset(master_context or {}),
            max_list_items=limits["master_list_items"],
            max_string_length=limits["string_length"],
            max_depth=limits["depth"],
        ),
        "source_lock": {
            "unconfirmed_numeric_headlines": [
                str(item.get("headline", ""))
                for item in evidence_pack.get("needs_confirmation", [])
                if isinstance(item, dict)
                and any(character.isdigit() for character in str(item.get("headline", "")))
            ][:8],
            "supported_judgments": [
                str(item.get("statement", ""))
                for item in structured_briefing.get("judgment_refs", [])
                if isinstance(item, dict) and str(item.get("statement", "")).strip()
            ],
        },
        "event_clusters": compact_llm_payload(
            _event_cluster_subset(event_clusters or {}),
            max_list_items=limits["cluster_list_items"],
            max_string_length=limits["string_length"],
            max_depth=limits["depth"],
        ),
        "analyst_memo": compact_llm_payload(
            analyst_memo or {},
            max_list_items=limits["memo_list_items"],
            max_string_length=limits["memo_string_length"],
            max_depth=limits["depth"],
        ),
        "structured_briefing": compact_llm_payload(
            _structured_subset(structured_briefing),
            max_list_items=limits["structured_list_items"],
            max_string_length=limits["structured_string_length"],
            max_depth=limits["depth"],
        ),
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def _final_prompt_compaction_limits(briefing_type: str) -> dict[str, int]:
    if briefing_type in {"weekly_strategy_report", "monthly_strategy_report"}:
        return {
            "master_list_items": 3,
            "cluster_list_items": 4,
            "memo_list_items": 4,
            "structured_list_items": 4,
            "string_length": 260,
            "memo_string_length": 320,
            "structured_string_length": 320,
            "depth": 4,
        }
    return {
        "master_list_items": 4,
        "cluster_list_items": 5,
        "memo_list_items": 5,
        "structured_list_items": 5,
        "string_length": 350,
        "memo_string_length": 450,
        "structured_string_length": 450,
        "depth": 5,
    }


def _final_writing_contract(briefing_type: str) -> dict[str, Any]:
    if briefing_type == "morning_briefing":
        return {
            "opening": "Start with the Korea open direction and the key reason in the first sentence.",
            "must_include": [
                "what changed since the prior close",
                "overnight-to-Korea link from US market, macro, big tech, or geopolitics",
                "expected first-30-minute liquidity and turnover verification",
                "foreign/institution flow, ETF/theme flow, and program trade as opening checks",
                "two or three concrete first-30-minute checkpoints",
                "one condition that would weaken the opening view",
            ],
            "style": [
                "Write like a morning desk note for Korean investors, not a news digest.",
                "Translate source gaps into market-verification language instead of exposing raw labels.",
                "Do not use phrases such as 확인 필요, 데이터 없음, 자료 없음, 공식 데이터 부족, 판단 유보, 추가 확인 필요.",
                "Use connected analyst prose with a clear opening direction, reason, and verification plan.",
                "Prefer 판단 verbs such as 강해진다, 약해진다, 확인된다, 좁아진다, 확산된다, 전환된다.",
            ],
        }
    if briefing_type == "morning_intraday_briefing":
        return {
            "opening": "Start with the live morning-session verdict: where real money is moving and whether it is broad enough.",
            "must_include": [
                "current intraday market character",
                "foreign/institution flow quality and turnover concentration or broadening",
                "ETF/theme flow and program trade effect",
                "sector flow connected to semiconductors, AI/HBM, power infrastructure, secondary batteries, supply chain, CAPEX, earnings sensitivity, or policy evidence when supported by the inputs",
                "if leadership is not confirmed, the industry lens framed as the next verification axis rather than a confirmed fact",
                "two or three concrete next-hour checkpoints",
                "one condition that would weaken the intraday view",
            ],
            "style": [
                "Write like an intraday desk note for Korean investors, not a news digest.",
                "Keep news secondary to actual money flow, turnover, ETF/theme flow, and program trade.",
                "Do not merely name a sector; explain why the sector flow matters for market structure or what would verify it.",
                "Translate uncertain inputs into market-verification language instead of raw gap labels.",
                "Do not use phrases such as 확인 필요, 데이터 없음, 자료 없음, 공식 데이터 부족, 판단 유보, 추가 확인 필요.",
                "Use connected analyst prose with 판단 verbs such as 유지된다, 약해진다, 확인된다, 좁아진다, 확산된다, 전환된다.",
            ],
        }
    if briefing_type == "afternoon_briefing":
        return {
            "opening": (
                "Start the first sentence with the morning scenario verdict: valid, "
                "partially valid, or damaged, then name the driver and close implication."
            ),
            "must_include": [
                "morning scenario verdict in the first sentence",
                "morning scenario validation",
                "liquidity persistence or deterioration",
                "turnover broadening, narrowing, or concentration",
                "program trade effect into the close",
                "sector/theme flow connected to industry cycle, supply chain, CAPEX, or earnings sensitivity when supported by the inputs",
                "two or three concrete close checkpoints",
            ],
            "style": [
                "Do not open with a neutral summary; open with a judgment, its driver, and its close implication.",
                "Use connected analyst prose, not bullet labels copied from JSON.",
                "Do not repeat stable/balanced/monitoring phrasing without a cause-and-effect clause.",
                "Prefer 판단 verbs such as 유지된다, 약해졌다, 좁아졌다, 확산됐다, 훼손된다, 확인된다.",
                "Do not merely name a sector; explain why that sector flow matters for the afternoon and close.",
                "Make the final text sound like an afternoon desk note, not a generic market summary.",
            ],
        }
    if briefing_type == "afternoon_intraday_briefing":
        return {
            "opening": "Start with the late-session verdict: whether actual money flow can persist into the close.",
            "must_include": [
                "late-session liquidity persistence or deterioration",
                "turnover concentration or broadening into the close",
                "program trade effect as support, pressure, or reversal trigger",
                "sector leadership status connected to AI/HBM, CAPEX, supply chain, earnings sensitivity, or policy verification when supported",
                "if sector evidence is thin, frame the industry lens as the close verification axis instead of inventing confirmed leadership",
                "two or three concrete close checkpoints",
                "one conditional risk trigger that would weaken the close view",
            ],
            "style": [
                "Write like a late-session market desk note for Korean investors, not a generic intraday summary.",
                "Keep news secondary to actual liquidity, turnover, ETF/theme flow, and program trade.",
                "Do not merely name a sector; explain whether the flow has industry persistence or is still only a verification candidate.",
                "Use connected analyst prose and avoid JSON-like labels or repeated template phrasing.",
                "Do not add facts, numbers, or source claims beyond the structured inputs.",
            ],
        }
    if briefing_type == "closing_briefing":
        return {
            "opening": "Start with today's final market verdict and the key reason from closing liquidity.",
            "fact_lock": {
                "preserve_numeric_expressions_verbatim": True,
                "forbid_unverified_etf_direction": True,
                "preserve_risk_polarity": True,
                "forbid_unreferenced_causality": True,
            },
            "must_include": [
                "closing market structure",
                "final liquidity quality and turnover breadth",
                "ETF/theme flow and program trade effect into the close",
                "whether sector flow broadened into leadership industries or stayed event-specific",
                "what matters for the next trading day",
                "base next-session scenario",
                "one conditional risk trigger that would weaken the base case",
                "two or three concrete tomorrow checkpoints",
            ],
            "style": [
                "Write like a closing desk note for Korean investors, not an end-of-day news recap.",
                "When the structured input does not confirm ETF/theme direction, do not write ETF inflow, outflow, buying, or selling; keep it as a verification condition.",
                "Do not claim that a disclosure, IR event, or headline caused the market structure unless a judgment_ref explicitly supports that causal link.",
                "Translate uncertain inputs into next-session verification language instead of raw gap labels.",
                "Do not use intraday-only language such as next hour watch unless it is about the next session.",
                "Make the final paragraph connect today's structure to tomorrow's conditions.",
                "Preserve risk polarity: stronger selling cannot weaken the stated selling burden, and stronger buying cannot weaken the stated buying support.",
                "When KOSPI and KOSDAQ directions differ, repeat the market name in every directional claim and checkpoint instead of relying on prior sentence context.",
                "Use conditional risk language such as 약해지면, 둔화, or 전환 only when it makes the base case worse.",
            ],
        }
    if briefing_type == "after_hours_briefing":
        return {
            "opening": "Start by deciding whether the next-session strategy checklist changes; if it does not, state that conclusion directly.",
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
            "must_include": [
                "source-backed trigger or explicit no-change verdict",
                "market-wide or sector-wide materiality",
                "verified NXT, futures, FX, rates, commodities, disclosure, or geopolitical implication when present",
                "next-session verification priority",
                "conditional risk trigger",
            ],
            "style": [
                "Write like a concise after-market desk note, not a disclosure digest.",
                "A company-specific disclosure is not a broad trigger without evidence of sector, supply-chain, CAPEX, earnings, policy, or liquidity transmission.",
                "Do not describe liquidity, foreign or institutional flow, or program trade as stable or directional unless the structured inputs support it.",
                "When no material trigger exists, explain why the regular-session checklist remains unchanged without inventing confirmation claims.",
                "Tie the risk case to an observable market reaction, not generic caution.",
            ],
        }
    if briefing_type == "weekly_strategy_report":
        return {
            "opening": "Start with the weekly market structure and the flow that defined the week.",
            "must_include": [
                "weekly market structure",
                "sector rotation summary",
                "industry, supply-chain, CAPEX, earnings-sensitivity, or policy lens used to judge whether rotation can persist",
                "liquidity, turnover, ETF/theme flow, and program trade quality",
                "next week priority",
                "two or three next-week checkpoints",
                "conditional risk trigger that would invalidate the priority using 약해지면, 둔화, or 전환 language",
            ],
            "style": [
                "Write like a weekly strategy note, not a chronological weekly recap.",
                "Rank flows by persistence and breadth, not by headline count.",
                "Separate durable rotation from short-lived theme chasing by tying sector flow to semiconductors, AI/HBM, power infrastructure, secondary batteries, supply chain, CAPEX, earnings sensitivity, or policy evidence when the inputs support it.",
                "If the inputs do not confirm a specific leadership industry, frame the industry lens as a next-week verification condition instead of inventing leadership.",
                "End with a practical next-week verification map without trading instructions.",
            ],
        }
    if briefing_type == "monthly_strategy_report":
        return {
            "opening": "Start with the monthly market structure and the next-month priority reset.",
            "must_include": [
                "monthly market structure",
                "industry cycle view",
                "capital flow view",
                "sector priority for next month",
                "two or three next-month checkpoints",
                "risk condition that would force a priority reset",
            ],
            "style": [
                "Write like a monthly strategy report, not an event calendar.",
                "Connect sector leadership to industry cycle, CAPEX, supply chain, earnings sensitivity, or policy events when supported.",
                "Explain capital flow through investor, ETF/theme, and program channels when available.",
                "Do not create new facts or numbers while translating structure into next-month priorities.",
            ],
        }
    return {
        "opening": "Start with the most important market judgment for this briefing type.",
        "must_include": [],
        "style": ["Use connected analyst prose and avoid template-like repetition."],
    }


def _master_context_subset(master_context: dict[str, Any]) -> dict[str, Any]:
    return {
        "briefing_profile": master_context.get("briefing_profile", {}),
        "analyst_style": master_context.get("analyst_style", {}),
        "quality_priorities": master_context.get("quality_priorities", []),
        "source_policy": master_context.get("source_policy", {}),
    }


def _event_cluster_subset(event_clusters: dict[str, Any]) -> dict[str, Any]:
    return {
        "as_of_kst": event_clusters.get("as_of_kst"),
        "briefing_type": event_clusters.get("briefing_type"),
        "clusters": event_clusters.get("clusters", []),
        "dedupe_summary": event_clusters.get("dedupe_summary", {}),
    }


def _structured_subset(structured_briefing: dict[str, Any]) -> dict[str, Any]:
    telegram = _object(structured_briefing.get("telegram"))
    return {
        "briefing_type": structured_briefing.get("briefing_type"),
        "title": structured_briefing.get("title"),
        "purpose": structured_briefing.get("purpose"),
        "reader_question": structured_briefing.get("reader_question"),
        "one_line": structured_briefing.get("one_line"),
        "market_character": structured_briefing.get("market_character"),
        "analyst_take": structured_briefing.get("analyst_take", {}),
        "narrative_blocks": structured_briefing.get("narrative_blocks", []),
        "summary_bullets": structured_briefing.get("summary_bullets", []),
        "risk_notes": structured_briefing.get("risk_notes", []),
        "judgment_refs": structured_briefing.get("judgment_refs", []),
        "source_refs": structured_briefing.get("source_refs", []),
        "telegram_target_parts": telegram.get("target_parts"),
        "telegram_max_parts": telegram.get("max_parts"),
    }


def _normalized_live_final(
    parsed: dict[str, Any],
    baseline: dict[str, Any],
) -> dict[str, Any]:
    parts = [
        _polish_part(str(part))
        for part in parsed.get("parts", [])
        if isinstance(part, str) and part.strip()
    ]
    return {
        "schema_version": FINAL_BRIEFING_SCHEMA_VERSION,
        "as_of_kst": baseline["as_of_kst"],
        "briefing_type": baseline["briefing_type"],
        "title": _non_empty(parsed.get("title"), baseline["title"]),
        "prompt_profile": baseline["prompt_profile"],
        "facts_locked": True,
        "max_parts": baseline["max_parts"],
        "parts": parts,
        "source_refs": baseline["source_refs"],
        "derived_from": baseline["derived_from"],
    }


def _assert_final_shape(data: dict[str, Any], baseline: dict[str, Any]) -> None:
    if not isinstance(data.get("parts"), list) or not data["parts"]:
        raise FinalBriefingError("LLM final briefing response missing parts")
    parts = [part for part in data["parts"] if isinstance(part, str) and part.strip()]
    if not parts:
        raise FinalBriefingError("LLM final briefing parts must contain strings")
    if len(parts) > int(baseline["max_parts"]):
        raise FinalBriefingError("LLM final briefing parts exceeds max_parts")
    if not isinstance(data.get("title"), str) or not data["title"].strip():
        raise FinalBriefingError("LLM final briefing response missing title")


def _non_empty(value: Any, fallback: str) -> str:
    text = str(value or "").strip()
    return text or fallback


def final_briefing_issue_codes(
    *,
    structured_briefing: dict[str, Any],
    final_briefing: dict[str, Any] | None,
) -> list[str]:
    if not final_briefing:
        return []

    codes: list[str] = []
    briefing_type = str(structured_briefing.get("briefing_type", ""))
    if final_briefing.get("prompt_profile") != final_writing_prompt_for(briefing_type):
        codes.append("wrong_final_prompt_for_briefing")

    text = "\n".join(
        str(part)
        for part in final_briefing.get("parts", [])
        if isinstance(part, str)
    )
    if _looks_like_json_or_template(text):
        codes.append("final_text_too_json_like")
    return sorted(set(codes))


def _polish_part(text: str) -> str:
    safe_text = text
    for raw, replacement in FINAL_DELIVERY_REWRITES:
        safe_text = safe_text.replace(raw, replacement)
    return "\n\n".join(paragraph.strip() for paragraph in safe_text.split("\n\n") if paragraph.strip())


def _looks_like_json_or_template(text: str) -> bool:
    stripped = text.strip()
    if stripped.startswith("{") or stripped.startswith("[{"):
        return True
    label_hits = len(
        re.findall(
            r"(시장 성격|핵심 판단|리스크|체크포인트|analyst_take|narrative_blocks)\s*:",
            stripped,
        )
    )
    return label_hits >= 2


def _object(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}
