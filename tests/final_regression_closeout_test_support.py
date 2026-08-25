from __future__ import annotations

from pathlib import Path
from typing import final

from market_briefing.final_completion_current_evidence import (
    current_completion_evidence,
)
from market_briefing.final_regression_models import (
    RegressionCheck,
    RegressionCommandResult,
)
from tests.final_completion_v3_test_data import write_v3_evidence


@final
class RegressionRunner:
    def __init__(
        self,
        results: dict[RegressionCheck, RegressionCommandResult],
    ) -> None:
        self._results = results
        self.calls: list[RegressionCheck] = []

    def run(
        self,
        check: RegressionCheck,
        *,
        project_root: Path,
    ) -> RegressionCommandResult:
        del project_root
        self.calls.append(check)
        return self._results[check]


def passing_results() -> dict[RegressionCheck, RegressionCommandResult]:
    return {
        RegressionCheck.UNITTEST: RegressionCommandResult(
            return_code=0,
            stdout="",
            stderr="Ran 1246 tests in 20.0s\nOK",
        ),
        RegressionCheck.TELEGRAM_PARTIAL_RECOVERY: RegressionCommandResult(
            return_code=0,
            stdout=(
                "TELEGRAM_RECOVERY_BOOTSTRAP "
                '{"accepted":true,"bootstrap_order":'
                '"sentinel_before_fixtures","schema_version":'
                '"telegram_recovery_bootstrap.v1"}\n'
                "NO_LIVE_CALL_SENTINEL armed=true exercised=true"
            ),
            stderr="Ran 140 tests in 0.8s\nOK",
        ),
        RegressionCheck.SAMPLE_VALIDATION: RegressionCommandResult(
            return_code=0,
            stdout="OK: schemas/evidence-pack.schema.json",
            stderr="",
        ),
        RegressionCheck.EVAL_REPORT: RegressionCommandResult(
            return_code=0,
            stdout="passed: 70/70\nfailed: 0",
            stderr="",
        ),
        RegressionCheck.COLLECTOR_READINESS: RegressionCommandResult(
            return_code=0,
            stdout="ready_count: 21\nmissing_count: 0",
            stderr="",
        ),
    }


def write_docs(
    root: Path,
    *,
    revision: str = "market-briefing-dashboard-00012-xcp",
) -> None:
    revision_fragment = "-".join(revision.rsplit("-", maxsplit=2)[-2:])
    docs = root / "docs"
    docs.mkdir()
    payloads = {
        "CURRENT_OPERATIONAL_STATUS.md": (
            "# Current Operational Status\n\n"
            "## Snapshot - 2026-08-23 KST\n"
            f"Dashboard revision: {revision}\n"
            "9개 Scheduler\nFinal state: REVIEW_RESET\nstrict `3/3`\n"
            "final_completion_report.v3\n\n"
            "## Historical Snapshot\n2026-07-25\n"
        ),
        "FINAL_COMPLETION_CHECKLIST.md": (
            "# Final Completion Checklist\n\n"
            "## Current Operational Gate - 2026-08-23\n"
            f"Dashboard revision {revision_fragment}\n"
            "Final state: REVIEW_RESET\nfinal_completion_report.v3\n"
            "CURRENT_OPERATIONAL_STATUS.md\n\n"
            "## Historical Gate\n2026-07-25\n"
        ),
        "PROJECT_HANDOFF.md": (
            "# Project Handoff\n\n## Current Status - 2026-08-23\n"
            "CURRENT_OPERATIONAL_STATUS.md\n\n"
            "## Historical Handoff\n2026-07-25\n"
        ),
        "RUNBOOK.md": (
            "# Production Runbook\n\n"
            "## 2. Current Runtime State - 2026-08-23 KST\n"
            f"Dashboard revision: {revision}\n"
            "Scheduler Jobs: 9\nFinal state: REVIEW_RESET\n\n"
            "## Historical Runtime State\n2026-07-25\n"
        ),
        "ROADMAP.md": (
            "# Roadmap\n\n## Current Completion Track - 2026-08-23\n"
            f"Channel release: Dashboard revision {revision_fragment}\n"
            "Final audit: final_completion_report.v3\n"
            "CURRENT_OPERATIONAL_STATUS.md\n\n"
            "## Historical Completion\n2026-07-25\n"
        ),
    }
    for name, content in payloads.items():
        _ = (docs / name).write_text(content, encoding="utf-8")
    readme = "".join(
        (
            "# Market Briefing\n\n## 현재 상태\n",
            f"Date: 2026-08-23\nDashboard revision: {revision}\n",
            "Legacy briefing Schedulers: 9개\nFinal state: REVIEW_RESET\n",
            "CURRENT_OPERATIONAL_STATUS.md\n\n",
            "## 빠른 검증\nfinal-regression-closeout\n\n",
            "## Historical Status\n2026-07-25\n",
        )
    )
    _ = (root / "README.md").write_text(readme, encoding="utf-8")
    write_current_evidence(root, revision=revision)


def write_current_evidence(root: Path, *, revision: str) -> None:
    fixture_root = root / "fixtures"
    fixture_root.mkdir()
    fixtures = write_v3_evidence(fixture_root)
    current = current_completion_evidence(root, date_kst="2026-08-23")
    targets = {
        "phase19_window_report": current.phase19_window_report,
        "phase19_security_report": current.phase19_security_report,
        "subscriber_freshness_closeout": current.subscriber_freshness_closeout,
        "channel_release_deployment": current.channel_release_deployment,
        "channel_release_acceptance": current.channel_release_acceptance,
    }
    for name, target in targets.items():
        if target is None:
            raise AssertionError(f"Missing current evidence target: {name}")
        target.parent.mkdir(parents=True, exist_ok=True)
        content = fixtures[name].read_text(encoding="utf-8")
        if name in {"channel_release_deployment", "channel_release_acceptance"}:
            content = content.replace(
                "market-briefing-dashboard-00012-xcp",
                revision,
            )
        _ = target.write_text(content, encoding="utf-8")


def write_legacy_docs(root: Path) -> None:
    docs = root / "docs"
    docs.mkdir()
    payloads = {
        "FINAL_COMPLETION_CHECKLIST.md": (
            "Final Report V2 Gate\nfinal_completion_report.v2\n"
        ),
        "PROJECT_HANDOFF.md": "Phase 17A\nPhase 18\nPhase 19 Day 1 Armed\n",
        "PLANS.md": "Phase 17A\nPhase 18\nPhase 19 Core-3 Rollout\n",
        "ROADMAP.md": "Phase 17A\nPhase 18\nPhase 19\nFinal completion closeout\n",
    }
    for name, content in payloads.items():
        _ = (docs / name).write_text(content, encoding="utf-8")
