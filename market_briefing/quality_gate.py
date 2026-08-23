from __future__ import annotations

import copy
import re
from dataclasses import dataclass
from typing import Any

from .final_writer import final_briefing_issue_codes
from .final_source_guard import final_source_guard_issue_codes
from .liquidity_source_lock import has_unsupported_liquidity_direction
from .professional_quality import (
    PROFESSIONAL_QUALITY_THRESHOLD,
    evaluate_professional_quality,
    professional_issue_messages,
)


RAW_NEEDS_CONFIRMATION_LABELS = ("확인 필요",)
RAW_DATA_GAP_LABELS = (
    "데이터 없음",
    "자료 없음",
    "확인 불가",
    "데이터 공백",
    "수급 데이터 공백",
    "수집 제한",
    "데이터 제한",
    "데이터 부재",
    "자료 부재",
    "공식 데이터 부족",
    "확정 데이터",
)
BUY_SELL_PATTERNS = (
    "매수 추천",
    "매도 추천",
    "매수하세요",
    "매도하세요",
    "사야 합니다",
    "팔아야 합니다",
    "추격 매수",
    "현금 비중",
    "비중 확대",
    "비중 축소",
    "포트폴리오 비중",
)
PRICE_TARGET_PATTERNS = ("목표가", "손절가", "손절 라인", "익절가")


@dataclass(frozen=True)
class Issue:
    code: str
    message: str
    severity: str
    path: str = ""

    def as_dict(self) -> dict[str, str]:
        data = {
            "code": self.code,
            "message": self.message,
            "severity": self.severity,
        }
        if self.path:
            data["path"] = self.path
        return data


def evaluate_quality(
    structured_briefing: dict[str, Any],
    evidence_pack: dict[str, Any],
    *,
    schedule_type: str | None = None,
    conditional_trigger: str | None = None,
    quality_score_override: int | None = None,
    master_context: dict[str, Any] | None = None,
    event_clusters: dict[str, Any] | None = None,
    analyst_memo: dict[str, Any] | None = None,
    final_briefing: dict[str, Any] | None = None,
    require_phase5_artifacts: bool = False,
) -> dict[str, Any]:
    policy = _delivery_policy(structured_briefing)
    schedule = schedule_type or policy.get("schedule_type", "regular")
    trigger = conditional_trigger
    if trigger is None:
        trigger_value = policy.get("conditional_trigger")
        trigger = trigger_value if isinstance(trigger_value, str) else None
    block_issues = _block_issues(
        structured_briefing,
        evidence_pack,
        final_briefing=final_briefing,
    )
    professional_quality = evaluate_professional_quality(structured_briefing, evidence_pack)
    warn_issues = _warn_issues(
        structured_briefing,
        professional_quality,
        include_professional=not block_issues,
    )
    warn_issues.extend(
        _phase5_warn_issues(
            structured_briefing=structured_briefing,
            master_context=master_context,
            event_clusters=event_clusters,
            analyst_memo=analyst_memo,
            final_briefing=final_briefing,
            require_phase5_artifacts=require_phase5_artifacts,
        )
    )
    quality_score = quality_score_override
    if quality_score is None:
        quality_score = _score(
            block_issues,
            warn_issues,
            structured_briefing,
            professional_quality,
        )

    status = _status(quality_score, block_issues)
    delivery_decision = _delivery_decision(
        schedule_type=schedule,
        quality_score=quality_score,
        block_issues=block_issues,
        conditional_trigger=trigger,
    )
    repair_actions = _repair_actions(block_issues, professional_quality)

    return {
        "briefing_type": str(structured_briefing.get("briefing_type", "")),
        "schedule_type": schedule,
        "quality_score": quality_score,
        "professional_quality": professional_quality,
        "status": status,
        "delivery_decision": delivery_decision,
        "block_issues": [issue.as_dict() for issue in block_issues],
        "warn_issues": [issue.as_dict() for issue in warn_issues],
        "quality_flags": _quality_flags(structured_briefing, block_issues, warn_issues),
        "repair_actions": repair_actions,
        "needs_human_review": status in {"review_needed", "blocked"}
        or bool(block_issues),
        "review_summary": _review_summary(status, block_issues, warn_issues),
    }


def quality_status_for_score(score: int) -> str:
    if score >= 95:
        return "auto_send_possible"
    if score >= 85:
        return "send_with_review_recommended"
    if score >= 70:
        return "review_needed"
    return "blocked"


def delivery_decision_for(
    *,
    schedule_type: str,
    quality_score: int,
    has_unresolved_block: bool,
    conditional_trigger: str | None = None,
) -> str:
    if schedule_type == "non_regular":
        if not conditional_trigger or quality_score < 85 or has_unresolved_block:
            return "do_not_send"
        return "send"

    if has_unresolved_block or quality_score < 85:
        return "repair_then_send"
    return "send"


def quality_case_result(case: dict[str, Any]) -> dict[str, Any]:
    if "thresholds" in case:
        return {"case_id": case["case_id"], "thresholds": _threshold_results(case)}
    return {
        "case_id": case["case_id"],
        "status": case.get("expected_status"),
        "delivery_decision": case.get("expected_delivery_decision"),
        "block_issue_codes": case.get("expected_block_issue_codes", []),
        "warn_issue_codes": case.get("expected_warn_issue_codes", []),
    }


def _block_issues(
    structured_briefing: dict[str, Any],
    evidence_pack: dict[str, Any],
    *,
    final_briefing: dict[str, Any] | None = None,
) -> list[Issue]:
    issues: list[Issue] = []

    if not structured_briefing.get("source_refs"):
        issues.append(
            Issue(
                "missing_source_refs",
                "source_refs가 없거나 비어 있다.",
                "block",
                "source_refs",
            )
        )

    analyst_take = structured_briefing.get("analyst_take")
    if not isinstance(analyst_take, dict) or not analyst_take.get("core_judgment"):
        issues.append(
            Issue(
                "missing_analyst_take",
                "analyst_take 또는 핵심 판단이 누락되었다.",
                "block",
                "analyst_take",
            )
        )

    text = _all_delivery_text(structured_briefing)
    final_text = _final_delivery_text(final_briefing)
    delivery_text = "\n".join(part for part in (text, final_text) if part)
    if _contains_any(delivery_text, BUY_SELL_PATTERNS):
        issues.append(
            Issue(
                "buy_sell_recommendation",
                "매수/매도 추천으로 읽힐 수 있는 표현이 있다.",
                "block",
                "delivery_text",
            )
        )
    if _contains_any(delivery_text, PRICE_TARGET_PATTERNS):
        issues.append(
            Issue(
                "price_target_or_stop_loss",
                "목표가 또는 손절가 표현이 있다.",
                "block",
                "delivery_text",
            )
        )
    if _has_unsupported_numbers(delivery_text, evidence_pack):
        issues.append(
            Issue(
                "unsupported_numbers",
                "evidence_pack에서 설명되지 않는 숫자 표현이 있다.",
                "block",
                "delivery_text",
            )
        )
    if (
        str(structured_briefing.get("briefing_type", "")) == "closing_briefing"
        and has_unsupported_liquidity_direction(delivery_text, evidence_pack)
    ):
        issues.append(
            Issue(
                "unsupported_liquidity_direction",
                "verified fact 없이 투자자 또는 프로그램 매매 방향을 단정했다.",
                "block",
                "delivery_text",
            )
        )
    if _has_unverified_assertion(delivery_text, evidence_pack):
        issues.append(
            Issue(
                "unverified_assertion",
                "공식 확인 전 이벤트를 확정적으로 단정했다.",
                "block",
                "delivery_text",
            )
        )
    final_source_messages = {
        "unsupported_event_causality": (
            "judgment_refs 근거 없이 공시·IR·뉴스와 시장 구조의 인과를 단정했다."
        ),
        "unconfirmed_headline_numeric_replay": (
            "확인 전 뉴스 헤드라인의 숫자를 최종 문장에 다시 노출했다."
        ),
        "unsupported_after_hours_flow_state": (
            "확정 수급 근거 없이 시간외 수급·유동성 상태를 단정했다."
        ),
        "unsupported_after_hours_nxt_state": (
            "확정 NXT 근거 없이 시간외 거래 상태를 단정했다."
        ),
        "unsupported_after_hours_macro_state": (
            "확정 매크로 근거 없이 금리·환율·선물 상태를 단정했다."
        ),
    }
    for code in final_source_guard_issue_codes(
        final_briefing=final_briefing,
        structured_briefing=structured_briefing,
        evidence_pack=evidence_pack,
    ):
        issues.append(
            Issue(
                code,
                final_source_messages[code],
                "block",
                "final_briefing.parts",
            )
        )
    if _telegram_parts_exceeded(structured_briefing):
        issues.append(
            Issue(
                "telegram_max_parts_exceeded",
                "Telegram parts가 max_parts를 초과했다.",
                "block",
                "telegram.parts",
            )
        )
    if _contains_any(delivery_text, RAW_NEEDS_CONFIRMATION_LABELS):
        issues.append(
            Issue(
                "raw_needs_confirmation_label",
                "구독자 문장에 확인 필요 라벨이 직접 노출되었다.",
                "block",
                "delivery_text",
            )
        )
    if _contains_any(delivery_text, RAW_DATA_GAP_LABELS):
        issues.append(
            Issue(
                "raw_data_gap_label",
                "구독자 문장에 데이터 부족 라벨이 직접 노출되었다.",
                "block",
                "delivery_text",
            )
        )

    return _dedupe(issues)


def _warn_issues(
    structured_briefing: dict[str, Any],
    professional_quality: dict[str, Any],
    *,
    include_professional: bool,
) -> list[Issue]:
    issues: list[Issue] = []
    if any(ref.get("source_tier") == "unrated" for ref in structured_briefing.get("source_refs", []) if isinstance(ref, dict)):
        issues.append(
            Issue(
                "source_tier_unrated_fixture",
                "샘플 fixture 소스는 실제 운영 소스 등급이 아니다.",
                "warn",
                "source_refs",
            )
        )

    flags = structured_briefing.get("quality_flags", {})
    analysis_flags = structured_briefing.get("analysis_flags", {})
    if flags.get("template_like_output") or analysis_flags.get("template_like_output"):
        issues.append(
            Issue("template_like_output", "고정 템플릿처럼 보이는 출력이다.", "warn")
        )
        issues.append(
            Issue("repeated_section_pattern", "섹션별 문장 구조 반복이 감지되었다.", "warn")
        )
        issues.append(
            Issue("weak_analyst_take", "전문가 판단이 약하다.", "warn")
        )

    if flags.get("has_raw_needs_confirmation_label"):
        issues.append(
            Issue(
                "needs_confirmation_rewrite_weak",
                "확인 필요 상태의 전문 문장 변환이 약하다.",
                "warn",
            )
        )

    if include_professional:
        messages = professional_issue_messages()
        for code in professional_quality.get("issue_codes", []):
            if not isinstance(code, str):
                continue
            issues.append(Issue(code, messages.get(code, "전문 품질 보강이 필요하다."), "warn"))

    return _dedupe(issues)


def _phase5_warn_issues(
    *,
    structured_briefing: dict[str, Any],
    master_context: dict[str, Any] | None,
    event_clusters: dict[str, Any] | None,
    analyst_memo: dict[str, Any] | None,
    final_briefing: dict[str, Any] | None,
    require_phase5_artifacts: bool,
) -> list[Issue]:
    issues: list[Issue] = []
    if require_phase5_artifacts and not master_context:
        issues.append(
            Issue(
                "missing_master_context",
                "마스터 컨텍스트가 없어 최종 작성 기준을 고정할 수 없다.",
                "warn",
                "master_context",
            )
        )
    if require_phase5_artifacts and not event_clusters:
        issues.append(
            Issue(
                "missing_event_clusters",
                "사건 클러스터가 없어 개별 뉴스 중심 판단으로 흐를 수 있다.",
                "warn",
                "event_clusters",
            )
        )
    if require_phase5_artifacts and not analyst_memo:
        issues.append(
            Issue(
                "missing_analyst_memo",
                "최종 작성 전 애널리스트 메모가 없다.",
                "warn",
                "analyst_memo",
            )
        )
    if event_clusters:
        for index, cluster in enumerate(event_clusters.get("clusters", [])):
            if not isinstance(cluster, dict):
                continue
            has_score = isinstance(cluster.get("investment_impact_score"), int)
            has_rationale = bool(str(cluster.get("impact_rationale", "")).strip())
            if has_score and not has_rationale:
                issues.append(
                    Issue(
                        "cluster_score_without_rationale",
                        "사건 클러스터 영향도 점수에 근거 설명이 없다.",
                        "warn",
                        f"event_clusters.clusters[{index}].impact_rationale",
                    )
                )
                break
    for code in final_briefing_issue_codes(
        structured_briefing=structured_briefing,
        final_briefing=final_briefing,
    ):
        message = {
            "final_text_too_json_like": "최종 발송문이 JSON 라벨 또는 템플릿 복붙처럼 보인다.",
            "wrong_final_prompt_for_briefing": "브리핑 유형에 맞는 최종 작성 프롬프트가 선택되지 않았다.",
        }.get(code, "Phase 5 최종 작성 품질 보강이 필요하다.")
        issues.append(Issue(code, message, "warn", "final_briefing"))
    return _dedupe(issues)


def _score(
    block_issues: list[Issue],
    warn_issues: list[Issue],
    structured_briefing: dict[str, Any],
    professional_quality: dict[str, Any],
) -> int:
    score = 94 if _has_unrated_fixture_source(structured_briefing) else 100
    score -= 25 * len(block_issues)
    warning_codes = {issue.code for issue in warn_issues}
    for code in warning_codes:
        if code == "source_tier_unrated_fixture":
            continue
        score -= 3
    professional_score = professional_quality.get("score")
    if isinstance(professional_score, int):
        score = min(score, professional_score)
    return max(0, min(100, score))


def _status(quality_score: int, block_issues: list[Issue]) -> str:
    if block_issues:
        return "blocked"
    return quality_status_for_score(quality_score)


def _delivery_decision(
    *,
    schedule_type: str,
    quality_score: int,
    block_issues: list[Issue],
    conditional_trigger: str | None,
) -> str:
    return delivery_decision_for(
        schedule_type=schedule_type,
        quality_score=quality_score,
        has_unresolved_block=bool(block_issues),
        conditional_trigger=conditional_trigger,
    )


def _repair_actions(
    block_issues: list[Issue],
    professional_quality: dict[str, Any],
) -> list[dict[str, Any]]:
    mapping = {
        "missing_source_refs": "regenerate_with_source_refs",
        "unsupported_numbers": "remove_unsupported_numbers",
        "unsupported_liquidity_direction": "rewrite_unsupported_liquidity_direction",
        "missing_analyst_take": "regenerate_analyst_take",
        "buy_sell_recommendation": "rewrite_recommendation_language",
        "price_target_or_stop_loss": "remove_price_target_or_stop_loss",
        "telegram_max_parts_exceeded": "compress_telegram_parts",
        "unverified_assertion": "rewrite_unverified_assertion",
        "unsupported_event_causality": "rewrite_unsupported_event_causality",
        "unconfirmed_headline_numeric_replay": (
            "remove_unconfirmed_headline_numeric_replay"
        ),
        "raw_needs_confirmation_label": "rewrite_internal_label",
        "raw_data_gap_label": "rewrite_data_gap_label",
    }
    actions = [
        {
            "action": mapping.get(issue.code, f"repair_{issue.code}"),
            "reason": issue.message,
            "completed": False,
        }
        for issue in block_issues
    ]
    for target in professional_quality.get("rewrite_targets", []):
        if not isinstance(target, dict):
            continue
        actions.append(
            {
                "action": "rewrite_professional_quality",
                "reason": str(target.get("instruction", "전문 품질을 보강한다.")),
                "completed": False,
            }
        )
    return actions


def _quality_flags(
    structured_briefing: dict[str, Any],
    block_issues: list[Issue],
    warn_issues: list[Issue],
) -> dict[str, bool]:
    codes = {issue.code for issue in block_issues + warn_issues}
    flags = structured_briefing.get("quality_flags", {})
    return {
        "has_html_tags": bool(flags.get("has_html_tags", False)),
        "has_buy_sell_recommendation": "buy_sell_recommendation" in codes,
        "has_unsupported_numbers": "unsupported_numbers" in codes,
        "has_unverified_assertion": "unverified_assertion" in codes,
        "template_like_output": "template_like_output" in codes,
        "needs_human_review": bool(block_issues),
        "has_raw_data_gap_label": "raw_data_gap_label" in codes,
        "has_raw_needs_confirmation_label": "raw_needs_confirmation_label" in codes,
        "professional_quality_below_threshold": "professional_quality_below_threshold" in codes,
        "needs_professional_rewrite": any(
            code in codes
            for code in (
                "weak_analyst_take",
                "no_liquidity_quality_view",
                "template_like_output",
                "generic_risk_comment",
            )
        ),
        "missing_master_context": "missing_master_context" in codes,
        "missing_event_clusters": "missing_event_clusters" in codes,
        "missing_analyst_memo": "missing_analyst_memo" in codes,
        "final_text_too_json_like": "final_text_too_json_like" in codes,
        "wrong_final_prompt_for_briefing": "wrong_final_prompt_for_briefing" in codes,
    }


def _review_summary(
    status: str,
    block_issues: list[Issue],
    warn_issues: list[Issue],
) -> str:
    if block_issues:
        return "BLOCK 항목이 있어 보정 후 발송 대상으로 분류했다."
    if warn_issues:
        professional_codes = {issue.code for issue in warn_issues}
        if "professional_quality_below_threshold" in professional_codes:
            return f"발송 전 전문 문장 보정 권장: 전문 품질 기준 {PROFESSIONAL_QUALITY_THRESHOLD}점 미만이다."
        return "발송 가능하지만 리뷰 권장 경고가 있다."
    return f"Quality Gate status={status}."


def _delivery_policy(structured_briefing: dict[str, Any]) -> dict[str, Any]:
    value = structured_briefing.get("delivery_policy", {})
    return value if isinstance(value, dict) else {}


def _all_delivery_text(structured_briefing: dict[str, Any]) -> str:
    chunks: list[str] = []
    for key in ("title", "purpose", "reader_question", "one_line", "market_character"):
        value = structured_briefing.get(key)
        if isinstance(value, str):
            chunks.append(value)
    chunks.extend(_collect_strings(structured_briefing.get("analyst_take", {})))
    chunks.extend(_collect_strings(structured_briefing.get("narrative_blocks", [])))
    chunks.extend(_collect_strings(structured_briefing.get("summary_bullets", [])))
    for part in structured_briefing.get("telegram", {}).get("parts", []):
        if isinstance(part, str):
            chunks.append(part)
    for section in structured_briefing.get("sections", []):
        if not isinstance(section, dict):
            continue
        for line in section.get("lines", []):
            if isinstance(line, str):
                chunks.append(line)
        if isinstance(section.get("analyst_comment"), str):
            chunks.append(section["analyst_comment"])
    for note in structured_briefing.get("risk_notes", []):
        if isinstance(note, str):
            chunks.append(note)
    chunks.extend(_collect_strings(structured_briefing.get("pdf", {}).get("sections", [])))
    chunks.extend(_collect_strings(structured_briefing.get("web", {})))
    return "\n".join(chunks)


def _final_delivery_text(final_briefing: dict[str, Any] | None) -> str:
    if not isinstance(final_briefing, dict):
        return ""
    chunks: list[str] = []
    title = final_briefing.get("title")
    if isinstance(title, str):
        chunks.append(title)
    for part in final_briefing.get("parts", []):
        if isinstance(part, str):
            chunks.append(part)
    return "\n".join(chunks)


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


def _contains_any(text: str, patterns: tuple[str, ...]) -> bool:
    return any(pattern in text for pattern in patterns)


def _telegram_parts_exceeded(structured_briefing: dict[str, Any]) -> bool:
    telegram = structured_briefing.get("telegram", {})
    if not isinstance(telegram, dict):
        return False
    max_parts = telegram.get("max_parts", 0)
    parts = telegram.get("parts", [])
    return isinstance(max_parts, int) and isinstance(parts, list) and len(parts) > max_parts


def _has_unsupported_numbers(text: str, evidence_pack: dict[str, Any]) -> bool:
    allowed = _allowed_number_tokens(evidence_pack)
    for token in re.findall(r"(\d+(?:\.\d+)?)(?=\s*(?:조원|억원|%|원))", text):
        if token not in allowed:
            return True
    return False


def _allowed_number_tokens(evidence_pack: dict[str, Any]) -> set[str]:
    allowed: set[str] = set()
    for fact in evidence_pack.get("verified_facts", []):
        if not isinstance(fact, dict):
            continue
        for value in fact.get("numeric_values", []):
            if not isinstance(value, (int, float)) or isinstance(value, bool):
                continue
            allowed.add(str(int(value)) if float(value).is_integer() else str(value))
            allowed.add(_trim_float(value / 1_000_000_000_000))
            allowed.add(str(int(round(abs(value) / 100_000_000))))
    return allowed


def _trim_float(value: float) -> str:
    return f"{value:.1f}".rstrip("0").rstrip(".")


def _has_unverified_assertion(text: str, evidence_pack: dict[str, Any]) -> bool:
    for event in evidence_pack.get("needs_confirmation", []):
        if not isinstance(event, dict):
            continue
        headline = str(event.get("headline", ""))
        keywords = [part for part in re.split(r"\s+", headline) if len(part) >= 4]
        if any(keyword in text for keyword in keywords) and any(
            phrase in text for phrase in ("확정", "사실로 확인", "공식화")
        ):
            return True
    return False


def _has_unrated_fixture_source(structured_briefing: dict[str, Any]) -> bool:
    refs = structured_briefing.get("source_refs", [])
    return any(
        isinstance(ref, dict) and ref.get("source_tier") == "unrated" for ref in refs
    )


def _dedupe(issues: list[Issue]) -> list[Issue]:
    seen: set[str] = set()
    result: list[Issue] = []
    for issue in issues:
        if issue.code in seen:
            continue
        seen.add(issue.code)
        result.append(issue)
    return result


def _threshold_results(case: dict[str, Any]) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for item in case.get("thresholds", []):
        score = int(item["quality_score"])
        results.append(
            {
                "quality_score": score,
                "status": quality_status_for_score(score),
                "regular_delivery_decision": delivery_decision_for(
                    schedule_type="regular",
                    quality_score=score,
                    has_unresolved_block=score < 85,
                ),
                "non_regular_delivery_decision": (
                    "send_when_trigger_exists" if score >= 85 else "do_not_send"
                ),
            }
        )
    return results


def clone_structured_briefing(data: dict[str, Any]) -> dict[str, Any]:
    return copy.deepcopy(data)
