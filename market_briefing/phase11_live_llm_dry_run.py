from __future__ import annotations

import re
from pathlib import Path
import time
from typing import Any

from .config import RuntimeConfig
from .errors import MarketBriefingError
from .final_source_guard import final_source_guard_issue_codes
from .jsonio import load_json_file, write_json_file
from .paths import build_run_dir
from .phase10_sample_dry_run import (
    PHASE10_BRIEFING_TYPES,
    PHASE10_DEFAULT_INPUT_DIR,
    REQUIRED_ARTIFACTS as PHASE10_REQUIRED_ARTIFACTS,
)
from .pipeline import run_briefing_pipeline
from .routing import ModelRouting
from .source_policy import is_source_gap_status


PHASE11_REPORT_SCHEMA_VERSION = "phase11_live_llm_dry_run_report.v1"
PHASE11_DEFAULT_INPUT_DIR = PHASE10_DEFAULT_INPUT_DIR
PHASE11_DEFAULT_OUTPUT_DIR = Path("outputs") / "phase11_live_llm_dry_run"
PHASE11_DEFAULT_PHASE10_REPORT = (
    Path("outputs")
    / "phase10_sample_dry_run"
    / "2026-06-07"
    / "phase10_sample_dry_run_report.json"
)

PHASE11_BRIEFING_TYPES = (
    "morning_briefing",
    "afternoon_briefing",
    "closing_briefing",
    "weekly_strategy_report",
    "monthly_strategy_report",
)

REQUIRED_ARTIFACTS = (*PHASE10_REQUIRED_ARTIFACTS, "llm_trace.json")

SAFETY_FAIL_CODES = {
    "buy_sell_recommendation",
    "price_target_or_stop_loss",
    "unsupported_numbers",
    "unverified_assertion",
    "telegram_max_parts_exceeded",
    "raw_needs_confirmation_label",
    "raw_data_gap_label",
    "final_text_forbidden_label",
    "final_text_recommendation_language",
    "final_text_unsupported_numbers",
    "unsupported_event_causality",
    "unconfirmed_headline_numeric_replay",
}

RAW_LABEL_PATTERNS = ("확인 필요", "데이터 없음", "자료 없음", "확인 불가")
BUY_SELL_PATTERNS = ("매수 추천", "매도 추천", "매수하세요", "매도하세요", "사야 합니다", "팔아야 합니다")
PRICE_TARGET_PATTERNS = ("목표가", "손절가", "손절 라인", "익절가")


LLM_LIMIT_CATEGORIES = (
    "quota_exhausted",
    "rate_limited",
    "prompt_too_large",
    "provider_cooldown",
    "llm_budget_exceeded",
    "missing_credential",
    "provider_error",
    "network_error",
)


class Phase11DryRunError(MarketBriefingError):
    """Raised when Phase 11 dry-run configuration is invalid."""


def _selected_briefing_types(briefing_types: tuple[str, ...] | None) -> tuple[str, ...]:
    if briefing_types is None:
        return PHASE11_BRIEFING_TYPES
    cleaned = tuple(item for item in briefing_types if item)
    if not cleaned:
        raise Phase11DryRunError("At least one briefing type is required")
    unknown = sorted(set(cleaned) - set(PHASE10_BRIEFING_TYPES))
    if unknown:
        raise Phase11DryRunError(
            "Unsupported Phase 11 briefing type(s): " + ", ".join(unknown)
        )
    return cleaned


def generate_phase11_live_llm_dry_run_report(
    *,
    project_root: Path,
    input_dir: Path,
    output_dir: Path,
    runtime: RuntimeConfig,
    routing: ModelRouting,
    phase10_report_path: Path | None = None,
    briefing_types: tuple[str, ...] | None = None,
    llm_cooldowns: dict[str, dict[str, Any]] | None = None,
    inter_briefing_delay_seconds: int = 0,
) -> dict[str, Any]:
    if inter_briefing_delay_seconds < 0:
        raise Phase11DryRunError("Inter-briefing delay must be zero or greater")
    date_kst = _date_from_input_dir(input_dir)
    report_dir = output_dir / date_kst
    selected_briefing_types = _selected_briefing_types(briefing_types)
    phase10_report = _load_phase10_report(phase10_report_path)
    phase10_results = {
        str(item.get("briefing_type", "")): item
        for item in phase10_report.get("results", [])
        if isinstance(item, dict)
    }
    active_llm_cooldowns = llm_cooldowns if llm_cooldowns is not None else {}
    results: list[dict[str, Any]] = []
    for index, briefing_type in enumerate(selected_briefing_types):
        if index and inter_briefing_delay_seconds:
            time.sleep(inter_briefing_delay_seconds)
        results.append(
            _run_one_briefing(
            project_root=project_root,
            input_dir=input_dir,
            output_dir=output_dir,
            runtime=runtime,
            routing=routing,
            briefing_type=briefing_type,
            phase10_result=phase10_results.get(briefing_type, {}),
            llm_cooldowns=active_llm_cooldowns,
            )
        )
    summary = _summary(results)
    report = {
        "schema_version": PHASE11_REPORT_SCHEMA_VERSION,
        "phase": "phase11_live_llm_dry_run",
        "date_kst": date_kst,
        "input_dir": str(input_dir),
        "output_dir": str(output_dir),
        "report_dir": str(report_dir),
        "phase10_report_path": str(phase10_report_path) if phase10_report_path else "",
        "llm_mode": "live",
        "inter_briefing_delay_seconds": inter_briefing_delay_seconds,
        "briefing_count": len(results),
        "briefing_types": list(selected_briefing_types),
        "required_artifacts": list(REQUIRED_ARTIFACTS),
        "summary": summary,
        "results": results,
        "acceptance_policy": {
            "pass": "Live pipeline completes with quality_score >= 85, professional_quality_score >= 88, required artifacts, and no safety fail issues.",
            "needs_review": "Live pipeline completes but quality, professional review, delivery decision, or source gap needs follow-up.",
            "fail": "Pipeline exception, missing artifact, schema failure, Telegram overflow, or prohibited final text.",
            "phase12_required": "Source gaps are classified for Phase 12 and do not by themselves make Phase 11 a FAIL.",
        },
    }
    report_dir.mkdir(parents=True, exist_ok=True)
    write_json_file(report_dir / "phase11_live_llm_dry_run_report.json", report)
    (report_dir / "phase11_live_llm_dry_run_report.md").write_text(
        _render_markdown(report),
        encoding="utf-8",
    )
    return report


def _run_one_briefing(
    *,
    project_root: Path,
    input_dir: Path,
    output_dir: Path,
    runtime: RuntimeConfig,
    routing: ModelRouting,
    briefing_type: str,
    phase10_result: dict[str, Any],
    llm_cooldowns: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    input_path = input_dir / briefing_type / "briefing_input.json"
    base_result: dict[str, Any] = {
        "briefing_type": briefing_type,
        "input_path": str(input_path),
        "llm_mode": "live",
        "phase10_status": phase10_result.get("status"),
        "phase10_quality_score": phase10_result.get("quality_score"),
        "phase10_professional_quality_score": phase10_result.get("professional_quality_score"),
    }
    if not input_path.exists():
        return {
            **base_result,
            "status": "FAIL",
            "success": False,
            "error_type": "missing_input",
            "error_message": f"Missing briefing_input.json: {input_path}",
            "phase12_required": False,
        }

    try:
        briefing_input = load_json_file(input_path)
    except MarketBriefingError as exc:
        return {
            **base_result,
            "status": "FAIL",
            "success": False,
            "error_type": "invalid_input",
            "error_message": str(exc),
            "phase12_required": False,
            "source_status_counts": {},
            "source_gap_codes": [],
            "record_counts": {},
            "llm_trace_summary": _llm_trace_summary({}),
            "llm_limit_summary": _llm_limit_summary({}),
        }
    raw_counts = _raw_counts(briefing_input)
    source_status_counts = _source_status_counts(briefing_input)
    source_gap_codes = _source_gap_codes(briefing_input)

    try:
        pipeline_summary = run_briefing_pipeline(
            project_root=project_root,
            fixture_path=input_path,
            runtime=runtime,
            routing=routing,
            output_dir=output_dir,
            llm_mode="live",
            require_evidence_match=False,
            llm_cooldowns=llm_cooldowns,
        )
        run_dir = Path(str(pipeline_summary["run_dir"]))
        artifacts = _artifact_status(run_dir)
        quality_review = load_json_file(run_dir / "quality_review.json")
        analyst_review = load_json_file(run_dir / "analyst_review.json")
        final_briefing = load_json_file(run_dir / "final_briefing.json")
        structured_briefing = load_json_file(run_dir / "structured_briefing.json")
        event_clusters = load_json_file(run_dir / "event_clusters.json")
        evidence_pack = load_json_file(run_dir / "evidence_pack.json")
        llm_trace = load_json_file(run_dir / "llm_trace.json")
        issue_summary = _issue_summary(quality_review)
        final_safety_codes = _final_safety_issue_codes(
            final_briefing,
            evidence_pack,
            structured_briefing,
        )
        status = _classification(
            pipeline_summary=pipeline_summary,
            artifacts=artifacts,
            issue_summary=issue_summary,
            final_safety_codes=final_safety_codes,
            source_gap_codes=source_gap_codes,
        )
        return {
            **base_result,
            "status": status,
            "success": True,
            "phase12_required": bool(source_gap_codes),
            "run_dir": str(run_dir),
            "quality_score": pipeline_summary["quality_score"],
            "professional_quality_score": pipeline_summary["professional_quality_score"],
            "quality_review_professional_score": quality_review.get(
                "professional_quality", {}
            ).get("score"),
            "analyst_review_score": analyst_review.get("professional_quality_score"),
            "quality_score_delta_vs_phase10": _delta(
                pipeline_summary["quality_score"],
                phase10_result.get("quality_score"),
            ),
            "professional_quality_score_delta_vs_phase10": _delta(
                pipeline_summary["professional_quality_score"],
                phase10_result.get("professional_quality_score"),
            ),
            "quality_status": pipeline_summary["quality_status"],
            "delivery_decision": pipeline_summary["delivery_decision"],
            "telegram_parts": pipeline_summary["telegram_parts"],
            "final_parts": len(final_briefing.get("parts", [])),
            "source_status_counts": source_status_counts,
            "source_gap_codes": source_gap_codes,
            "record_counts": {
                **raw_counts,
                "clusters": len(event_clusters.get("clusters", [])),
            },
            "required_artifacts": artifacts,
            "block_issue_codes": issue_summary["block_issue_codes"],
            "warn_issue_codes": issue_summary["warn_issue_codes"],
            "professional_issue_codes": issue_summary["professional_issue_codes"],
            "final_safety_issue_codes": final_safety_codes,
            "llm_trace_summary": _llm_trace_summary(llm_trace),
            "llm_limit_summary": _llm_limit_summary(llm_trace),
        }
    except Exception as exc:  # noqa: BLE001 - per-briefing failures must be reported.
        llm_trace = _load_partial_llm_trace(
            output_dir=output_dir,
            briefing_input=briefing_input,
            briefing_type=briefing_type,
        )
        return {
            **base_result,
            "status": "FAIL",
            "success": False,
            "error_type": exc.__class__.__name__,
            "error_message": str(exc),
            "phase12_required": bool(source_gap_codes),
            "source_status_counts": source_status_counts,
            "source_gap_codes": source_gap_codes,
            "record_counts": raw_counts,
            "llm_trace_summary": _llm_trace_summary(llm_trace),
            "llm_limit_summary": _llm_limit_summary(llm_trace),
        }


def _classification(
    *,
    pipeline_summary: dict[str, Any],
    artifacts: dict[str, bool],
    issue_summary: dict[str, list[str]],
    final_safety_codes: list[str],
    source_gap_codes: list[str],
) -> str:
    if not all(artifacts.values()):
        return "FAIL"
    if int(pipeline_summary.get("telegram_parts", 0)) <= 0:
        return "FAIL"
    if final_safety_codes:
        return "FAIL"
    if SAFETY_FAIL_CODES.intersection(issue_summary["block_issue_codes"]):
        return "FAIL"

    needs_review = False
    if int(pipeline_summary.get("quality_score", 0)) < 85:
        needs_review = True
    if int(pipeline_summary.get("professional_quality_score", 0)) < 88:
        needs_review = True
    if issue_summary["professional_issue_codes"]:
        needs_review = True
    if pipeline_summary.get("delivery_decision") == "repair_then_send":
        needs_review = True
    if source_gap_codes:
        needs_review = True
    return "NEEDS_REVIEW" if needs_review else "PASS"


def _load_partial_llm_trace(
    *,
    output_dir: Path,
    briefing_input: dict[str, Any],
    briefing_type: str,
) -> dict[str, Any]:
    as_of_kst = str(briefing_input.get("as_of_kst", ""))
    if not as_of_kst:
        return {}
    trace_path = build_run_dir(output_dir, as_of_kst, briefing_type) / "llm_trace.json"
    if not trace_path.exists():
        return {}
    try:
        return load_json_file(trace_path)
    except MarketBriefingError:
        return {}


def _artifact_status(run_dir: Path) -> dict[str, bool]:
    return {name: (run_dir / name).exists() for name in REQUIRED_ARTIFACTS}


def _issue_summary(quality_review: dict[str, Any]) -> dict[str, list[str]]:
    professional = quality_review.get("professional_quality", {})
    return {
        "block_issue_codes": _issue_codes(quality_review.get("block_issues", [])),
        "warn_issue_codes": _issue_codes(quality_review.get("warn_issues", [])),
        "professional_issue_codes": _string_list(professional.get("issue_codes", [])),
    }


def _source_status_counts(briefing_input: dict[str, Any]) -> dict[str, int]:
    summary = briefing_input.get("collection_summary", {})
    counts = summary.get("status_counts", {}) if isinstance(summary, dict) else {}
    if not isinstance(counts, dict):
        return {}
    return {str(key): int(value) for key, value in counts.items() if isinstance(value, int)}


def _source_gap_codes(briefing_input: dict[str, Any]) -> list[str]:
    source_health = briefing_input.get("source_health", {})
    if not isinstance(source_health, dict):
        return []
    result = []
    for source_id, health in source_health.items():
        if not isinstance(health, dict):
            continue
        status = str(health.get("status", ""))
        if is_source_gap_status(str(source_id), status):
            result.append(f"{source_id}:{status}")
    return sorted(result)


def _raw_counts(briefing_input: dict[str, Any]) -> dict[str, int]:
    raw_data = briefing_input.get("raw_data", {})
    if not isinstance(raw_data, dict):
        return {
            "events": 0,
            "market_records": 0,
            "liquidity_records": 0,
            "macro_records": 0,
            "after_hours_records": 0,
        }
    return {
        "events": len(_list(raw_data.get("events"))),
        "market_records": len(_records(raw_data.get("market_snapshot"))),
        "liquidity_records": len(_records(raw_data.get("liquidity_snapshot"))),
        "macro_records": len(_records(raw_data.get("macro_snapshot"))),
        "after_hours_records": len(_records(raw_data.get("after_hours_snapshot"))),
    }


def _final_safety_issue_codes(
    final_briefing: dict[str, Any],
    evidence_pack: dict[str, Any],
    structured_briefing: dict[str, Any],
) -> list[str]:
    text = "\n".join(
        str(part)
        for part in final_briefing.get("parts", [])
        if isinstance(part, str)
    )
    codes = []
    if any(pattern in text for pattern in RAW_LABEL_PATTERNS):
        codes.append("final_text_forbidden_label")
    if any(pattern in text for pattern in BUY_SELL_PATTERNS + PRICE_TARGET_PATTERNS):
        codes.append("final_text_recommendation_language")
    if _has_unsupported_numbers(text, evidence_pack):
        codes.append("final_text_unsupported_numbers")
    codes.extend(
        final_source_guard_issue_codes(
            final_briefing=final_briefing,
            structured_briefing=structured_briefing,
            evidence_pack=evidence_pack,
        )
    )
    return sorted(set(codes))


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


def _llm_trace_summary(llm_trace: dict[str, Any]) -> dict[str, Any]:
    calls = llm_trace.get("calls", [])
    if not isinstance(calls, list):
        calls = []
    steps = []
    success_count = 0
    error_count = 0
    for call in calls:
        if not isinstance(call, dict):
            continue
        status = str(call.get("status", ""))
        if status == "success":
            success_count += 1
        elif status == "error":
            error_count += 1
        steps.append(
            {
                "artifact_stage": str(call.get("artifact_stage") or call.get("component", "")),
                "step": str(call.get("step", "")),
                "provider": str(call.get("provider", "")),
                "model_id": str(call.get("model_id", "")),
                "status": status,
                "error_category": str(call.get("error_category", "")),
                "http_status": call.get("http_status", ""),
            }
        )
    return {
        "call_count": len(steps),
        "success_count": success_count,
        "error_count": error_count,
        "steps": steps,
    }


def _llm_limit_summary(llm_trace: dict[str, Any]) -> dict[str, int]:
    calls = llm_trace.get("calls", [])
    if not isinstance(calls, list):
        calls = []
    summary = {category: 0 for category in LLM_LIMIT_CATEGORIES}
    summary["other_error"] = 0
    summary["skipped"] = 0
    for call in calls:
        if not isinstance(call, dict):
            continue
        status = str(call.get("status", ""))
        if status == "skipped":
            summary["skipped"] += 1
        if status not in {"error", "skipped"}:
            continue
        category = str(call.get("error_category", ""))
        if category in summary:
            summary[category] += 1
        else:
            summary["other_error"] += 1
    return summary


def _records(value: Any) -> list[Any]:
    if isinstance(value, dict):
        return _list(value.get("records"))
    return []


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _issue_codes(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    codes = [
        str(item.get("code", ""))
        for item in value
        if isinstance(item, dict) and str(item.get("code", "")).strip()
    ]
    return sorted(set(codes))


def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return sorted({str(item) for item in value if str(item).strip()})


def _delta(current: Any, baseline: Any) -> int | None:
    if isinstance(current, int) and isinstance(baseline, int):
        return current - baseline
    return None


def _summary(results: list[dict[str, Any]]) -> dict[str, Any]:
    status_counts = {
        "PASS": sum(1 for item in results if item.get("status") == "PASS"),
        "NEEDS_REVIEW": sum(1 for item in results if item.get("status") == "NEEDS_REVIEW"),
        "FAIL": sum(1 for item in results if item.get("status") == "FAIL"),
    }
    if status_counts["FAIL"]:
        overall = "FAIL"
    elif status_counts["NEEDS_REVIEW"]:
        overall = "NEEDS_REVIEW"
    else:
        overall = "PASS"
    return {
        "overall_status": overall,
        "status_counts": status_counts,
        "success_count": sum(1 for item in results if item.get("success") is True),
        "failure_count": status_counts["FAIL"],
        "phase12_required_count": sum(1 for item in results if item.get("phase12_required") is True),
        "llm_limit_summary": _aggregate_limit_summaries(results),
    }


def _aggregate_limit_summaries(results: list[dict[str, Any]]) -> dict[str, int]:
    summary = {category: 0 for category in LLM_LIMIT_CATEGORIES}
    summary["other_error"] = 0
    summary["skipped"] = 0
    for result in results:
        item = result.get("llm_limit_summary", {})
        if not isinstance(item, dict):
            continue
        for key, value in item.items():
            if isinstance(value, int):
                summary[str(key)] = summary.get(str(key), 0) + value
    return summary


def _load_phase10_report(path: Path | None) -> dict[str, Any]:
    if path is None or not path.exists():
        return {"results": []}
    return load_json_file(path)


def _date_from_input_dir(input_dir: Path) -> str:
    name = input_dir.name
    if len(name) == 10 and name[4] == "-" and name[7] == "-":
        return name
    return "unknown-date"


def _render_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Phase 11 Live LLM Dry-run Report",
        "",
        f"- date_kst: {report['date_kst']}",
        f"- input_dir: `{report['input_dir']}`",
        f"- output_dir: `{report['output_dir']}`",
        f"- llm_mode: `{report['llm_mode']}`",
        f"- overall_status: **{report['summary']['overall_status']}**",
        f"- status_counts: `{report['summary']['status_counts']}`",
        f"- phase12_required_count: `{report['summary']['phase12_required_count']}`",
        f"- llm_limit_summary: `{report['summary'].get('llm_limit_summary', {})}`",
        "",
        "| Briefing | Status | Q | Q Δ | PQ | PQ Δ | Delivery | Telegram | Calls | Phase 12 |",
        "|---|---:|---:|---:|---:|---:|---|---:|---:|---:|",
    ]
    for result in report["results"]:
        trace = result.get("llm_trace_summary", {})
        lines.append(
            "| "
            + " | ".join(
                [
                    str(result.get("briefing_type", "")),
                    str(result.get("status", "")),
                    str(result.get("quality_score", "-")),
                    str(result.get("quality_score_delta_vs_phase10", "-")),
                    str(result.get("professional_quality_score", "-")),
                    str(result.get("professional_quality_score_delta_vs_phase10", "-")),
                    str(result.get("delivery_decision", "-")),
                    str(result.get("telegram_parts", "-")),
                    str(trace.get("call_count", "-")),
                    "yes" if result.get("phase12_required") else "no",
                ]
            )
            + " |"
        )

    attention = [result for result in report["results"] if result.get("status") != "PASS"]
    if attention:
        lines.extend(["", "## Review Items", ""])
        for result in attention:
            details = []
            for key in (
                "source_gap_codes",
                "block_issue_codes",
                "warn_issue_codes",
                "professional_issue_codes",
                "final_safety_issue_codes",
            ):
                values = result.get(key, [])
                if values:
                    details.append(f"{key}={values}")
            if result.get("error_message"):
                details.append(f"error={result['error_message']}")
            limit_summary = result.get("llm_limit_summary", {})
            if limit_summary:
                nonzero_limits = {
                    key: value
                    for key, value in limit_summary.items()
                    if isinstance(value, int) and value
                }
                if nonzero_limits:
                    details.append(f"llm_limit_summary={nonzero_limits}")
            lines.append(
                f"- {result.get('briefing_type')}: {result.get('status')} "
                + ("; ".join(details) if details else "review recommended")
            )

    return "\n".join(lines) + "\n"
