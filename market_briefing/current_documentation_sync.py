from __future__ import annotations

from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from .final_completion_current_evidence import current_completion_evidence
from .final_completion_v3_checks import (
    channel_acceptance_complete,
    channel_deployment_complete,
    phase19_complete,
    subscriber_freshness_complete,
)
from .final_completion_v3_models import (
    ChannelReleaseAcceptance,
    ChannelReleaseDeployment,
    Phase19SecurityReport,
    Phase19WindowReport,
    SubscriberFreshnessCloseout,
)


ModelT = TypeVar("ModelT", bound=BaseModel)


def current_documentation_sync(project_root: Path) -> bool:
    paths = current_completion_evidence(project_root, date_kst="unused")
    try:
        phase19_window = _read(
            paths.phase19_window_report,
            Phase19WindowReport,
        )
        phase19_security = _read(
            paths.phase19_security_report,
            Phase19SecurityReport,
        )
        freshness = _read(
            paths.subscriber_freshness_closeout,
            SubscriberFreshnessCloseout,
        )
        deployment = _read(
            paths.channel_release_deployment,
            ChannelReleaseDeployment,
        )
        acceptance = _read(
            paths.channel_release_acceptance,
            ChannelReleaseAcceptance,
        )
    except (OSError, UnicodeError, ValidationError):
        return False
    if not (
        phase19_complete(phase19_window, phase19_security)
        and subscriber_freshness_complete(freshness)
        and channel_deployment_complete(deployment)
        and channel_acceptance_complete(acceptance)
    ):
        return False
    return _documents_match(
        project_root=project_root,
        deployment=deployment,
        acceptance=acceptance,
        phase19_window=phase19_window,
    )


def _documents_match(
    *,
    project_root: Path,
    deployment: ChannelReleaseDeployment,
    acceptance: ChannelReleaseAcceptance,
    phase19_window: Phase19WindowReport,
) -> bool:
    scheduler_count = acceptance.side_effect_boundaries.scheduler_count_after
    strict_result = (
        f"strict `{phase19_window.summary.pass_count}/"
        f"{phase19_window.summary.job_count}`"
    )
    requirements = {
        "README.md": (
            deployment.date_kst,
            deployment.cloud_run.revision,
            f"Legacy briefing Schedulers: {scheduler_count}개",
            acceptance.browser_flow.final_state,
            "final-regression-closeout",
            "CURRENT_OPERATIONAL_STATUS.md",
        ),
        "CURRENT_OPERATIONAL_STATUS.md": (
            deployment.date_kst,
            deployment.cloud_run.revision,
            f"{scheduler_count}개 Scheduler",
            acceptance.browser_flow.final_state,
            strict_result,
            "final_completion_report.v3",
        ),
        "FINAL_COMPLETION_CHECKLIST.md": (
            deployment.date_kst,
            "revision 00012-xcp",
            acceptance.browser_flow.final_state,
            "final_completion_report.v3",
            "CURRENT_OPERATIONAL_STATUS.md",
        ),
        "PROJECT_HANDOFF.md": (
            deployment.date_kst,
            "CURRENT_OPERATIONAL_STATUS.md",
        ),
        "RUNBOOK.md": (
            deployment.date_kst,
            deployment.cloud_run.revision,
            f"Scheduler Jobs: {scheduler_count}",
            acceptance.browser_flow.final_state,
        ),
        "ROADMAP.md": (
            deployment.date_kst,
            "final_completion_report.v3",
            "CURRENT_OPERATIONAL_STATUS.md",
        ),
    }
    for relative, fragments in requirements.items():
        path = (
            project_root / relative
            if relative == "README.md"
            else project_root / "docs" / relative
        )
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            return False
        if any(fragment not in text for fragment in fragments):
            return False
        if "\ufffd" in text or any(
            marker in text for marker in ("<<<<<<<", "=======", ">>>>>>>")
        ):
            return False
    return True


def _read(
    path: Path | None,
    model_type: type[ModelT],
) -> ModelT:
    if path is None:
        raise OSError("Required current evidence path is absent.")
    return model_type.model_validate_json(path.read_text(encoding="utf-8"))
