from __future__ import annotations

from pathlib import Path
from typing import Any

from .errors import MarketBriefingError
from .jsonio import load_json_file, write_json_file


PHASE15H_REPORT_SCHEMA_VERSION = "phase15h_first_window_verification.v1"
PHASE15H_DEFAULT_OUTPUT_DIR = Path("outputs") / "phase15h_first_window_verification"
PHASE15H_STAGE = "phase15h_first_scheduled_dry_run_verification"
SCHEDULED_MANIFEST_SCHEMA = "scheduled_briefing_job_run.v1"
DURABLE_MANIFEST_SCHEMA = "durable_output_manifest.v1"


class Phase15HFirstWindowVerificationError(MarketBriefingError):
    """Raised when Phase 15H verification cannot be prepared."""


def generate_phase15h_first_window_verification_report(
    *,
    phase15g_report_path: Path,
    manifest_dir: Path,
    output_dir: Path,
    strict_after_window: bool = False,
) -> dict[str, Any]:
    phase15g_report = load_json_file(phase15g_report_path)
    date_kst = str(phase15g_report.get("date_kst", ""))
    if not date_kst:
        raise Phase15HFirstWindowVerificationError("Phase 15G report is missing date_kst.")

    due_jobs = _due_jobs(phase15g_report)
    manifests = _load_downloaded_manifests(manifest_dir)
    job_results = [
        _verify_job(
            job=job,
            manifests=manifests,
            manifest_dir=manifest_dir,
            strict_after_window=strict_after_window,
        )
        for job in due_jobs
    ]
    summary = _summary(job_results)
    report_dir = output_dir / date_kst
    report = {
        "schema_version": PHASE15H_REPORT_SCHEMA_VERSION,
        "phase": PHASE15H_STAGE,
        "date_kst": date_kst,
        "phase15g_report": str(phase15g_report_path),
        "manifest_dir": str(manifest_dir),
        "network_execution": False,
        "gcp_execution": False,
        "telegram_api_execution": False,
        "strict_after_window": strict_after_window,
        "summary": summary,
        "job_results": job_results,
        "acceptance_policy": {
            "pass": "All due jobs have completed scheduled manifests, completed durable output manifests, Telegram dry_run, and api_call_performed=false.",
            "needs_review": "A due job ran but produced repair/skipped/partial state or the post-window artifacts are not present yet.",
            "fail": "A due job failed, required manifests are absent after the window, durable output failed, or Telegram API was called.",
        },
        "artifacts": {
            "report_json": str(report_dir / "phase15h_first_window_verification_report.json"),
            "report_md": str(report_dir / "phase15h_first_window_verification_report.md"),
        },
    }
    _write_artifacts(report_dir=report_dir, report=report)
    return report


def _due_jobs(phase15g_report: dict[str, Any]) -> list[dict[str, Any]]:
    jobs = phase15g_report.get("due_jobs", [])
    if not isinstance(jobs, list):
        raise Phase15HFirstWindowVerificationError("Phase 15G report due_jobs must be a list.")
    return [job for job in jobs if isinstance(job, dict)]


def _load_downloaded_manifests(manifest_dir: Path) -> list[dict[str, Any]]:
    if not manifest_dir.exists():
        return []
    manifests: list[dict[str, Any]] = []
    for path in sorted(manifest_dir.rglob("*.json")):
        try:
            data = load_json_file(path)
        except Exception as exc:
            manifests.append(
                {
                    "schema_version": "invalid_json",
                    "path": str(path),
                    "errors": [{"category": "invalid_json", "message": str(exc)}],
                }
            )
            continue
        data["_local_path"] = str(path)
        data["_downloaded_namespace"] = _downloaded_namespace(data, path)
        manifests.append(data)
    return manifests


def _verify_job(
    *,
    job: dict[str, Any],
    manifests: list[dict[str, Any]],
    manifest_dir: Path,
    strict_after_window: bool = False,
) -> dict[str, Any]:
    briefing_type = str(job.get("briefing_type", ""))
    scheduled, durable = _latest_manifest_pair(
        manifests=manifests,
        briefing_type=briefing_type,
    )
    issues: list[dict[str, str]] = []

    if scheduled is None:
        issues.append(
            {
                "severity": "fail" if strict_after_window else "needs_review",
                "category": "missing_scheduled_manifest",
                "message": f"No scheduled_job_run_manifest.json found for {briefing_type}.",
            }
        )
    if durable is None:
        issues.append(
            {
                "severity": "fail" if strict_after_window else "needs_review",
                "category": "missing_durable_manifest",
                "message": f"No durable_output_manifest.json found for {briefing_type}.",
            }
        )

    scheduled_status = str(scheduled.get("status", "")) if scheduled else ""
    telegram_mode = str(scheduled.get("telegram_mode", "")) if scheduled else ""
    send_step = _send_step(scheduled) if scheduled else None
    api_call_performed = bool(send_step.get("api_call_performed")) if send_step else None
    dispatch_decision = str(send_step.get("dispatch_decision", "")) if send_step else ""
    send_status = str(send_step.get("status", "")) if send_step else ""
    durable_status = str(durable.get("status", "")) if durable else ""
    manifest_namespace = _manifest_namespace(scheduled) if scheduled else ""

    if scheduled:
        if telegram_mode != "dry_run":
            issues.append(
                {
                    "severity": "fail",
                    "category": "telegram_mode_not_dry_run",
                    "message": f"Expected telegram_mode=dry_run, got {telegram_mode or '<empty>'}.",
                }
            )
        provider_limit_categories = _provider_limit_categories(scheduled)
        if scheduled_status == "failed" and provider_limit_categories:
            issues.append(
                {
                    "severity": "needs_review",
                    "category": "provider_limit_blocked",
                    "message": (
                        "scheduled_job_run_manifest.status is failed because live "
                        "LLM provider limits, transport errors, or run call budget blocked generation: "
                        + ", ".join(provider_limit_categories)
                    ),
                }
            )
        elif scheduled_status == "failed":
            issues.append(
                {
                    "severity": "fail",
                    "category": "scheduled_job_failed",
                    "message": "scheduled_job_run_manifest.status is failed.",
                }
            )
        elif scheduled_status != "completed" and not _is_expected_after_hours_do_not_send(
            briefing_type=briefing_type,
            scheduled_status=scheduled_status,
            send_step=send_step,
            api_call_performed=api_call_performed,
        ):
            issues.append(
                {
                    "severity": "needs_review",
                    "category": "scheduled_job_not_completed",
                    "message": f"scheduled_job_run_manifest.status is {scheduled_status or '<empty>'}.",
                }
            )
        if send_step is None:
            issues.append(
                {
                    "severity": "needs_review",
                    "category": "missing_send_telegram_step",
                    "message": "send_telegram step is not present in scheduled_job_run_manifest.",
                }
            )
        elif api_call_performed is True:
            issues.append(
                {
                    "severity": "fail",
                    "category": "telegram_api_call_performed",
                    "message": "Telegram API call was performed during scheduled dry-run.",
                }
            )
    if durable:
        if durable_status != "completed":
            issues.append(
                {
                    "severity": "fail",
                    "category": "durable_output_not_completed",
                    "message": f"durable_output_manifest.status is {durable_status or '<empty>'}.",
                }
            )

    status = _status_from_issues(issues)
    return {
        "briefing_type": briefing_type,
        "send_time_kst": str(job.get("send_time_kst", "")),
        "expected_telegram_mode": "dry_run",
        "expected_api_call_performed": False,
        "status": status,
        "scheduled_manifest_found": scheduled is not None,
        "durable_manifest_found": durable is not None,
        "scheduled_status": scheduled_status,
        "telegram_mode": telegram_mode,
        "send_telegram_status": send_status,
        "dispatch_decision": dispatch_decision,
        "api_call_performed": api_call_performed,
        "durable_output_status": durable_status,
        "manifest_namespace": manifest_namespace,
        "provider_limit_categories": _provider_limit_categories(scheduled) if scheduled else [],
        "scheduled_manifest_path": str(scheduled.get("_local_path", "")) if scheduled else "",
        "durable_manifest_path": str(durable.get("_local_path", "")) if durable else "",
        "manifest_dir": str(manifest_dir),
        "strict_after_window": strict_after_window,
        "issues": issues,
    }


def _latest_manifest_pair(
    *,
    manifests: list[dict[str, Any]],
    briefing_type: str,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    scheduled_candidates = [
        manifest
        for manifest in manifests
        if manifest.get("schema_version") == SCHEDULED_MANIFEST_SCHEMA
        and str(manifest.get("briefing_type", "")) == briefing_type
    ]
    durable_candidates = [
        manifest
        for manifest in manifests
        if manifest.get("schema_version") == DURABLE_MANIFEST_SCHEMA
        and str(manifest.get("briefing_type", "")) == briefing_type
    ]
    scheduled = _latest_manifest(scheduled_candidates)
    if scheduled is None:
        return None, _latest_manifest(durable_candidates)

    scheduled_namespace = _manifest_namespace(scheduled)
    durable = None
    if scheduled_namespace:
        durable = _latest_manifest(
            [
                manifest
                for manifest in durable_candidates
                if _manifest_namespace(manifest) == scheduled_namespace
            ]
        )
    if durable is None:
        durable = _latest_manifest(durable_candidates)
    return scheduled, durable


def _latest_manifest(candidates: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not candidates:
        return None
    return sorted(candidates, key=_manifest_sort_key)[-1]


def _manifest_sort_key(value: dict[str, Any]) -> tuple[str, str, str, str, str]:
    return (
        str(value.get("as_of_kst", "")),
        str(value.get("completed_at_utc", "")),
        str(value.get("started_at_utc", "")),
        _manifest_namespace(value),
        str(value.get("_local_path", "")),
    )


def _manifest_namespace(manifest: dict[str, Any] | None) -> str:
    if not manifest:
        return ""
    for key in ("durable_output_namespace", "namespace", "_downloaded_namespace"):
        value = str(manifest.get(key, "")).strip()
        if value:
            return value
    return ""


def _downloaded_namespace(manifest: dict[str, Any], path: Path) -> str:
    date_kst = str(manifest.get("date_kst", "")).strip()
    briefing_type = str(manifest.get("briefing_type", "")).strip()
    if not date_kst or not briefing_type:
        return ""
    suffix = ""
    name = path.name
    marker = f"scheduled_outputs_{date_kst}_{briefing_type}_"
    if marker in name:
        suffix = name.split(marker, 1)[1]
    if suffix.endswith("_scheduled_job_run_manifest.json"):
        suffix = suffix[: -len("_scheduled_job_run_manifest.json")]
    elif suffix.endswith("_durable_output_manifest.json"):
        suffix = suffix[: -len("_durable_output_manifest.json")]
    if not suffix:
        return ""
    return f"{date_kst}/{briefing_type}/{suffix}"


def _send_step(scheduled_manifest: dict[str, Any]) -> dict[str, Any] | None:
    steps = scheduled_manifest.get("steps", [])
    if not isinstance(steps, list):
        return None
    for step in steps:
        if isinstance(step, dict) and step.get("name") == "send_telegram":
            return step
    return None


def _is_expected_after_hours_do_not_send(
    *,
    briefing_type: str,
    scheduled_status: str,
    send_step: dict[str, Any] | None,
    api_call_performed: bool | None,
) -> bool:
    if briefing_type != "after_hours_briefing":
        return False
    if scheduled_status != "skipped":
        return False
    if not isinstance(send_step, dict):
        return False
    return (
        str(send_step.get("status", "")) == "skipped"
        and str(send_step.get("dispatch_decision", "")) == "do_not_send"
        and api_call_performed is False
    )


def _provider_limit_categories(scheduled_manifest: dict[str, Any]) -> list[str]:
    text = _scheduled_error_text(scheduled_manifest).lower()
    categories: list[str] = []
    if (
        "quota_exhausted" in text
        or "resource_exhausted" in text
        or "quota exceeded" in text
        or "free_tier" in text
    ):
        categories.append("quota_exhausted")
    if "rate_limited" in text or "too many requests" in text:
        categories.append("rate_limited")
    if "prompt_too_large" in text or "tokens_limit_reached" in text:
        categories.append("prompt_too_large")
    if (
        "network_error" in text
        or "incompleteread" in text
        or "incomplete read" in text
        or "connection reset" in text
        or "connection aborted" in text
        or "remote end closed connection" in text
    ):
        categories.append("network_error")
    if "llm_budget_exceeded" in text or "llm run call budget exceeded" in text:
        categories.append("llm_budget_exceeded")
    return categories


def _scheduled_error_text(scheduled_manifest: dict[str, Any]) -> str:
    items: list[str] = []
    errors = scheduled_manifest.get("errors", [])
    if isinstance(errors, list):
        for error in errors:
            if isinstance(error, dict):
                items.append(str(error.get("category", "")))
                items.append(str(error.get("message", "")))
            else:
                items.append(str(error))
    steps = scheduled_manifest.get("steps", [])
    if isinstance(steps, list):
        for step in steps:
            if isinstance(step, dict):
                items.append(str(step.get("error", "")))
                items.append(str(step.get("message", "")))
    return "\n".join(item for item in items if item)


def _status_from_issues(issues: list[dict[str, str]]) -> str:
    if any(issue.get("severity") == "fail" for issue in issues):
        return "FAIL"
    if issues:
        return "NEEDS_REVIEW"
    return "PASS"


def _summary(job_results: list[dict[str, Any]]) -> dict[str, Any]:
    counts = {"PASS": 0, "NEEDS_REVIEW": 0, "FAIL": 0}
    for result in job_results:
        counts[str(result["status"])] += 1
    if counts["FAIL"]:
        overall = "FAIL"
    elif counts["NEEDS_REVIEW"]:
        overall = "NEEDS_REVIEW"
    else:
        overall = "PASS"
    return {
        "overall_status": overall,
        "job_count": len(job_results),
        "status_counts": counts,
        "pass_count": counts["PASS"],
        "needs_review_count": counts["NEEDS_REVIEW"],
        "fail_count": counts["FAIL"],
        "telegram_api_call_performed_count": sum(
            1 for result in job_results if result.get("api_call_performed") is True
        ),
        "missing_scheduled_manifest_count": sum(
            1 for result in job_results if not result.get("scheduled_manifest_found")
        ),
        "missing_durable_manifest_count": sum(
            1 for result in job_results if not result.get("durable_manifest_found")
        ),
        "provider_limit_blocked_count": sum(
            1 for result in job_results if result.get("provider_limit_categories")
        ),
    }


def _write_artifacts(*, report_dir: Path, report: dict[str, Any]) -> None:
    write_json_file(report_dir / "phase15h_first_window_verification_report.json", report)
    (report_dir / "phase15h_first_window_verification_report.md").write_text(
        _render_markdown(report),
        encoding="utf-8",
    )


def _render_markdown(report: dict[str, Any]) -> str:
    summary = report["summary"]
    lines = [
        "# Phase 15H First Scheduled Dry-run Verification",
        "",
        f"- date_kst: `{report['date_kst']}`",
        f"- overall_status: **{summary['overall_status']}**",
        f"- job_count: `{summary['job_count']}`",
        f"- PASS/NEEDS_REVIEW/FAIL: `{summary['pass_count']}/{summary['needs_review_count']}/{summary['fail_count']}`",
        f"- telegram_api_call_performed_count: `{summary['telegram_api_call_performed_count']}`",
        f"- provider_limit_blocked_count: `{summary.get('provider_limit_blocked_count', 0)}`",
        "",
        "## Job Results",
        "",
        "| Briefing | Status | Scheduled | Durable | Telegram | API Call | Issues |",
        "|---|---|---|---|---|---:|---|",
    ]
    for result in report["job_results"]:
        issue_codes = ", ".join(issue["category"] for issue in result["issues"])
        lines.append(
            f"| {result['briefing_type']} | {result['status']} | "
            f"{result['scheduled_status'] or '-'} | {result['durable_output_status'] or '-'} | "
            f"{result['telegram_mode'] or '-'} | {result['api_call_performed']} | "
            f"{issue_codes or '-'} |"
        )
    lines.extend(["", "## Artifacts", ""])
    for key, value in report["artifacts"].items():
        lines.append(f"- {key}: `{value}`")
    return "\n".join(lines) + "\n"
