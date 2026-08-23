from __future__ import annotations

import json
from typing import Any

from .analysis import (
    _has_verified_after_hours_flow_fact,
    _has_verified_after_hours_topic,
    _parse_json_response,
)
from .analyst_memo_prompt_compaction import (
    event_cluster_subset,
    evidence_pack_subset,
    master_context_subset,
    memo_compaction_limits,
    structured_subset,
)
from .errors import MarketBriefingError
from .llm.base import is_non_retryable_llm_error
from .llm.payload import compact_llm_payload
from .llm.router import LlmRouter


ANALYST_MEMO_SCHEMA_VERSION = "analyst_memo.v1"
SYSTEM_PROMPT = """You are a senior Korean market analyst preparing a private analyst memo before final writing. Return only one valid compact JSON object with the requested memo fields. Do not invent facts, numbers, or sources."""


class AnalystMemoError(MarketBriefingError):
    """Raised when analyst memo generation fails."""


ANALYST_MEMO_RESPONSE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "market_read": {"type": "string"},
        "liquidity_read": {"type": "string"},
        "event_cluster_read": {"type": "string"},
        "scenario_notes": {"type": "array", "items": {"type": "string"}},
        "risk_notes": {"type": "array", "items": {"type": "string"}},
        "final_writer_instructions": {"type": "array", "items": {"type": "string"}},
    },
    "required": [
        "market_read",
        "liquidity_read",
        "event_cluster_read",
        "scenario_notes",
        "risk_notes",
        "final_writer_instructions",
    ],
    "additionalProperties": False,
}

GENERATION_STEPS = ("primary", "fallback")


def generate_analyst_memo(
    *,
    master_context: dict[str, Any],
    evidence_pack: dict[str, Any],
    event_clusters: dict[str, Any],
    structured_briefing: dict[str, Any],
    llm_mode: str,
    llm_router: LlmRouter | None = None,
) -> dict[str, Any]:
    baseline = build_analyst_memo(
        master_context=master_context,
        evidence_pack=evidence_pack,
        event_clusters=event_clusters,
        structured_briefing=structured_briefing,
    )
    if llm_mode == "sample":
        return baseline
    if llm_mode not in {"auto", "live"}:
        raise AnalystMemoError(f"Unsupported llm_mode={llm_mode}")
    if llm_router is None:
        if llm_mode == "live":
            raise AnalystMemoError("llm_router is required for live analyst memo")
        return baseline

    generated = _generate_live_analyst_memo(
        llm_router=llm_router,
        briefing_type=str(structured_briefing.get("briefing_type", "")),
        prompt=_analyst_memo_prompt(
            master_context=master_context,
            evidence_pack=evidence_pack,
            event_clusters=event_clusters,
            structured_briefing=structured_briefing,
            baseline=baseline,
        ),
        baseline=baseline,
    )
    if generated is not None:
        return _ground_after_hours_live_memo(
            generated,
            baseline=baseline,
            evidence_pack=evidence_pack,
        )
    if llm_mode == "auto":
        return baseline
    raise AnalystMemoError("No configured live LLM credential is present for analyst memo")


def build_analyst_memo(
    *,
    master_context: dict[str, Any],
    evidence_pack: dict[str, Any],
    event_clusters: dict[str, Any],
    structured_briefing: dict[str, Any],
) -> dict[str, Any]:
    analyst_take = _object(structured_briefing.get("analyst_take"))
    briefing_type = str(structured_briefing.get("briefing_type", ""))
    clusters = [
        cluster
        for cluster in event_clusters.get("clusters", [])
        if isinstance(cluster, dict)
    ]
    judgment_refs = [
        item
        for item in structured_briefing.get("judgment_refs", [])
        if isinstance(item, dict)
    ]
    return {
        "schema_version": ANALYST_MEMO_SCHEMA_VERSION,
        "as_of_kst": str(evidence_pack.get("as_of_kst", "")),
        "briefing_type": briefing_type,
        "facts_locked": True,
        "market_read": _first_non_empty(
            analyst_take.get("core_judgment"),
            structured_briefing.get("one_line"),
            structured_briefing.get("market_character"),
        ),
        "liquidity_read": _first_non_empty(
            analyst_take.get("liquidity_quality"),
            analyst_take.get("turnover_expansion_view"),
            analyst_take.get("program_trade_view"),
            "수급, 거래대금, 프로그램 매매를 함께 확인한다.",
        ),
        "event_cluster_read": (
            _after_hours_event_cluster_read(analyst_take)
            if briefing_type == "after_hours_briefing"
            else _event_cluster_read(clusters)
        ),
        "scenario_notes": _scenario_notes(analyst_take),
        "risk_notes": _risk_notes(structured_briefing, analyst_take),
        "final_writer_instructions": _final_writer_instructions(
            master_context,
            briefing_type,
        ),
        "evidence_constraints": [
            "Evidence Pack 밖 숫자를 만들지 않는다.",
            "source_refs와 judgment_refs에 없는 사실을 확정하지 않는다.",
            "확인 전 사건은 한계와 관찰 포인트로 풀어 쓴다.",
        ],
        "referenced_cluster_ids": [
            str(cluster.get("cluster_id", ""))
            for cluster in clusters
            if str(cluster.get("cluster_id", "")).strip()
        ],
        "referenced_judgment_ids": [
            str(item.get("judgment_id", ""))
            for item in judgment_refs
            if str(item.get("judgment_id", "")).strip()
        ],
    }


def _after_hours_event_cluster_read(analyst_take: dict[str, Any]) -> str:
    trigger = str(analyst_take.get("after_hours_trigger", "")).strip()
    if trigger:
        return (
            f"{trigger} 사건을 시장·섹터 범위의 시간외 트리거로 판단하고 "
            "다음 세션 검증 순서에 연결한다."
        )
    core = str(analyst_take.get("core_judgment", "")).strip()
    return core or "확인된 장후 사건이 다음 세션 점검 순서를 바꿀 범위인지 판단한다."


def _generate_live_analyst_memo(
    *,
    llm_router: LlmRouter,
    briefing_type: str,
    prompt: str,
    baseline: dict[str, Any],
) -> dict[str, Any] | None:
    errors: list[str] = []
    call_count = 0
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
                    artifact_stage="analyst_memo",
                    system_prompt=SYSTEM_PROMPT,
                    response_json_schema=ANALYST_MEMO_RESPONSE_SCHEMA,
                    max_tokens=2048,
                )
                parsed = _parse_json_response(response.text)
                normalized = _normalized_live_memo(parsed, baseline)
                _assert_memo_shape(normalized)
                return normalized
            except MarketBriefingError as exc:
                errors.append(
                    f"{step} attempt {attempt_index + 1}/{max_attempts_per_step}: {exc}"
                )
                if is_non_retryable_llm_error(exc):
                    break

    if call_count == 0:
        return None
    raise AnalystMemoError(
        "LLM analyst memo generation failed after retry/fallback flow: "
        + " | ".join(errors[-6:])
    )


def _analyst_memo_prompt(
    *,
    master_context: dict[str, Any],
    evidence_pack: dict[str, Any],
    event_clusters: dict[str, Any],
    structured_briefing: dict[str, Any],
    baseline: dict[str, Any],
) -> str:
    limits = memo_compaction_limits(baseline["briefing_type"])
    payload = {
        "task": "Create an analyst memo for final briefing writing.",
        "memo_contract": _briefing_memo_contract(baseline["briefing_type"]),
        "rules": [
            "Return only one compact JSON object with market_read, liquidity_read, event_cluster_read, scenario_notes, risk_notes, final_writer_instructions.",
            "Do not add facts, numbers, source_refs, or judgment_refs outside the inputs.",
            "Treat needs_confirmation as discovery context, not confirmed fact.",
            "Do not repeat numeric tokens from unconfirmed headlines unless verified_facts.numeric_values supports them.",
            "Do not expose raw labels: 확인 필요, 데이터 없음, 자료 없음.",
            "Do not include buy/sell recommendations, target prices, stop-loss levels, or imperative trading instructions.",
            "Make market_read a judgment, not a headline summary.",
            "Make liquidity_read interpret supply-demand, turnover, ETF, and program flow when available.",
            "Make final_writer_instructions specific to the briefing_type.",
            "Structural fields are fixed by the pipeline after generation; do not mention missing data as a subscriber-facing label.",
        ],
        "fixed_context": {
            "as_of_kst": baseline["as_of_kst"],
            "briefing_type": baseline["briefing_type"],
            "facts_locked": True,
            "referenced_cluster_ids": baseline.get("referenced_cluster_ids", [])[
                : limits["cluster_list_items"]
            ],
            "referenced_judgment_ids": baseline.get("referenced_judgment_ids", [])[
                : limits["structured_list_items"]
            ],
            "evidence_constraints": baseline.get("evidence_constraints", []),
        },
        "master_context": compact_llm_payload(
            master_context_subset(master_context),
            max_list_items=limits["master_list_items"],
            max_string_length=limits["string_length"],
            max_depth=limits["depth"],
        ),
        "evidence_pack": compact_llm_payload(
            evidence_pack_subset(evidence_pack),
            max_list_items=limits["evidence_list_items"],
            max_string_length=limits["string_length"],
            max_depth=limits["depth"],
        ),
        "event_clusters": compact_llm_payload(
            event_cluster_subset(event_clusters),
            max_list_items=limits["cluster_list_items"],
            max_string_length=limits["string_length"],
            max_depth=limits["depth"],
        ),
        "structured_briefing": compact_llm_payload(
            structured_subset(structured_briefing),
            max_list_items=limits["structured_list_items"],
            max_string_length=limits["structured_string_length"],
            max_depth=limits["depth"],
        ),
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def _briefing_memo_contract(briefing_type: str) -> dict[str, Any]:
    contracts = {
        "closing_briefing": {
            "market_read": "Final session structure and next-session implication.",
            "liquidity_read": "Closing quality of liquidity, turnover, ETF/theme flow, and program trade.",
            "scenario_notes": [
                "what held into the close",
                "what matters tomorrow",
                "base next-session scenario",
            ],
            "final_writer_instructions": [
                "Open with the final market verdict.",
                "Translate today's closing structure into tomorrow's verification points.",
            ],
        },
        "weekly_strategy_report": {
            "market_read": "Weekly market structure and the regime that mattered most.",
            "liquidity_read": "Weekly quality of capital flow and sector rotation breadth.",
            "scenario_notes": [
                "flows likely to persist next week",
                "rotation that looks temporary",
                "next-week validation conditions",
            ],
            "final_writer_instructions": [
                "Open with the weekly structure, not a chronological recap.",
                "Rank next-week priorities by flow quality and verification conditions.",
            ],
        },
        "monthly_strategy_report": {
            "market_read": "Monthly market structure and next-month priority reset.",
            "liquidity_read": "Monthly capital-flow quality across investors, ETF/theme flow, and program channels.",
            "scenario_notes": [
                "industry cycles that can persist into next month",
                "capital flow that supports or weakens the priority",
                "next-month validation conditions",
            ],
            "final_writer_instructions": [
                "Open with the monthly structure and priority reset.",
                "Connect priorities to industry cycle, capital flow, and event confirmation.",
            ],
        },
        "after_hours_briefing": {
            "market_read": "Whether a source-backed after-hours change is material enough to alter the next-session checklist.",
            "liquidity_read": "Only verified NXT, turnover, investor-flow, or program-trade evidence; never infer a stable or directional flow.",
            "scenario_notes": [
                "market-wide or sector-wide trigger materiality",
                "next-session verification priority if a trigger exists",
                "no-change rationale when the evidence stays company-specific",
            ],
            "trigger_policy": {
                "require_source_backed": True,
                "minimum_scope": "market_or_sector_material",
                "company_specific_default": "no_trigger_unless_systemic_linkage",
            },
            "fact_lock": {
                "forbid_unsupported_flow_claims": True,
                "forbid_unreferenced_industry_linkage": True,
            },
            "final_writer_instructions": [
                "Open by deciding whether the next-session checklist changes.",
                "Treat a company-specific disclosure as no trigger unless the evidence links it to market-wide or sector-wide strategy.",
                "Use only verified NXT, liquidity, and program-trade direction.",
                "Write the risk as an observable condition that would weaken the trigger.",
            ],
        },
    }
    return contracts.get(
        briefing_type,
        {
            "market_read": "Briefing-specific market judgment.",
            "liquidity_read": "Liquidity, turnover, ETF/theme flow, and program trade when available.",
            "scenario_notes": ["briefing-specific scenario"],
            "final_writer_instructions": ["Write briefing-specific final prose."],
        },
    )


def _normalized_live_memo(
    parsed: dict[str, Any],
    baseline: dict[str, Any],
) -> dict[str, Any]:
    return {
        "schema_version": ANALYST_MEMO_SCHEMA_VERSION,
        "as_of_kst": baseline["as_of_kst"],
        "briefing_type": baseline["briefing_type"],
        "facts_locked": True,
        "market_read": _non_empty(parsed.get("market_read"), baseline["market_read"]),
        "liquidity_read": _non_empty(parsed.get("liquidity_read"), baseline["liquidity_read"]),
        "event_cluster_read": _non_empty(
            parsed.get("event_cluster_read"),
            baseline["event_cluster_read"],
        ),
        "scenario_notes": _non_empty_list(
            parsed.get("scenario_notes"),
            baseline["scenario_notes"],
        ),
        "risk_notes": _non_empty_list(parsed.get("risk_notes"), baseline["risk_notes"]),
        "final_writer_instructions": _non_empty_list(
            parsed.get("final_writer_instructions"),
            baseline["final_writer_instructions"],
        ),
        "evidence_constraints": baseline["evidence_constraints"],
        "referenced_cluster_ids": baseline.get("referenced_cluster_ids", []),
        "referenced_judgment_ids": baseline.get("referenced_judgment_ids", []),
    }


def _ground_after_hours_live_memo(
    generated: dict[str, Any],
    *,
    baseline: dict[str, Any],
    evidence_pack: dict[str, Any],
) -> dict[str, Any]:
    if baseline.get("briefing_type") != "after_hours_briefing":
        return generated
    has_market_state_evidence = any(
        (
            _has_verified_after_hours_flow_fact(evidence_pack),
            _has_verified_after_hours_topic(evidence_pack, "nxt"),
            _has_verified_after_hours_topic(evidence_pack, "macro"),
        )
    )
    if has_market_state_evidence:
        return generated
    return dict(baseline)


def _assert_memo_shape(data: dict[str, Any]) -> None:
    for key in (
        "market_read",
        "liquidity_read",
        "event_cluster_read",
        "scenario_notes",
        "risk_notes",
        "final_writer_instructions",
    ):
        if key not in data:
            raise AnalystMemoError(f"LLM analyst memo response missing {key}")
    for key in ("market_read", "liquidity_read", "event_cluster_read"):
        if not isinstance(data.get(key), str) or not data[key].strip():
            raise AnalystMemoError(f"LLM analyst memo response missing {key}")
    for key in ("scenario_notes", "risk_notes", "final_writer_instructions"):
        if not isinstance(data.get(key), list):
            raise AnalystMemoError(f"LLM analyst memo response {key} must be an array")


def _non_empty(value: Any, fallback: str) -> str:
    text = str(value or "").strip()
    return text or fallback


def _non_empty_list(value: Any, fallback: list[str]) -> list[str]:
    if not isinstance(value, list):
        return fallback
    items = [str(item).strip() for item in value if str(item).strip()]
    return items or fallback


def _event_cluster_read(clusters: list[dict[str, Any]]) -> str:
    if not clusters:
        return "본문 우선순위를 바꿀 독립 사건 클러스터는 제한적이며, 수급과 거래대금 확인이 우선이다."
    top = sorted(
        clusters,
        key=lambda item: int(item.get("investment_impact_score", 0)),
        reverse=True,
    )[0]
    return (
        f"{top.get('cluster_title', '')} 클러스터가 가장 높은 우선순위다. "
        f"다만 최종 문장은 점수보다 실제 수급·거래대금 반응을 앞세운다."
    )


def _scenario_notes(analyst_take: dict[str, Any]) -> list[str]:
    notes = []
    for key in (
        "base_case",
        "morning_flow_persistence",
        "afternoon_flow_persistence",
        "next_day_strategy_change",
        "next_week_priority",
        "next_month_priority",
    ):
        value = str(analyst_take.get(key, "")).strip()
        if value:
            notes.append(value)
    return notes[:4] or ["현재 판단은 수급과 거래대금 지속 여부에 따라 강도가 달라진다."]


def _risk_notes(
    structured_briefing: dict[str, Any],
    analyst_take: dict[str, Any],
) -> list[str]:
    notes = [
        str(item).strip()
        for item in structured_briefing.get("risk_notes", [])
        if str(item).strip()
    ]
    risk_case = str(analyst_take.get("risk_case", "")).strip()
    if risk_case and risk_case not in notes:
        notes.insert(0, risk_case)
    return notes[:4] or ["기존 판단을 약화시킬 조건을 장중 수급과 거래대금에서 확인한다."]


def _final_writer_instructions(master_context: dict[str, Any], briefing_type: str) -> list[str]:
    style = _object(master_context.get("analyst_style"))
    profile = _object(master_context.get("briefing_profile"))
    instructions = [
        "JSON 라벨을 그대로 복사하지 말고 전문 애널리스트 문장으로 재작성한다.",
        "첫 10줄 안에 시장 성격과 핵심 판단을 드러낸다.",
        "뉴스보다 수급·거래대금·ETF·프로그램 매매 해석을 앞세운다.",
    ]
    focus = str(profile.get("final_prompt_focus", "")).strip()
    if focus:
        instructions.append(f"브리핑별 초점: {focus}")
    instructions.extend(_briefing_memo_contract(briefing_type)["final_writer_instructions"])
    if style.get("avoid_template_like_phrases"):
        instructions.append("매번 같은 문장 구조와 섹션 반복을 피한다.")
    return instructions


def _first_non_empty(*values: Any) -> str:
    for value in values:
        text = str(value or "").strip()
        if text:
            return text
    return ""


def _object(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}
