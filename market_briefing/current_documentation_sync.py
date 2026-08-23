from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
from typing import Final, TypeVar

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

_LEVEL_TWO_HEADING: Final = re.compile(r"^## (?!#).+$", re.MULTILINE)
_REVISION_VALUE: Final = re.compile(
    r"\brevision\s*:?\s*`?([a-z0-9][a-z0-9-]*)", re.IGNORECASE
)
_SCHEDULER_VALUES: Final = (
    re.compile(r"Legacy briefing Schedulers:\s*(\d+)개"),
    re.compile(r"\b(\d+)개 Scheduler\b"),
    re.compile(r"\bScheduler(?: Jobs)?\s*:\s*(\d+)"),
    re.compile(r"\bScheduler\s+(\d+)개"),
)
_FINAL_STATE_VALUES: Final = (
    re.compile(r"\bfinal state\s*:?\s*`?([A-Z][A-Z_]*)", re.IGNORECASE),
    re.compile(r"최종 상태(?:는|:)\s*`?([A-Z][A-Z_]*)"),
)
_STRICT_VALUE: Final = re.compile(r"\bstrict\s+`?(\d+/\d+)`?", re.IGNORECASE)
_REPORT_VERSION: Final = re.compile(r"\bfinal_completion_report\.v(\d+)\b")
_INVALID_DOCUMENT_MARKERS: Final = ("<<<<<<<", "=======", ">>>>>>>", "\ufffd")


@dataclass(frozen=True, slots=True)
class _ExpectedDocumentation:
    date_kst: str
    revision: str
    revision_fragment: str
    scheduler_count: int
    final_state: str
    strict_result: str


@dataclass(frozen=True, slots=True)
class _DocumentContract:
    relative_path: Path
    required_headings: tuple[str, ...]
    optional_headings: tuple[str, ...]
    fragments: tuple[str, ...]
    alternative_heading: str | None = None
    preamble_marker: str | None = None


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
    revision = deployment.cloud_run.revision
    expected = _ExpectedDocumentation(
        date_kst=deployment.date_kst,
        revision=revision,
        revision_fragment="-".join(revision.rsplit("-", maxsplit=2)[-2:]),
        scheduler_count=acceptance.side_effect_boundaries.scheduler_count_after,
        final_state=acceptance.browser_flow.final_state,
        strict_result=(
            f"{phase19_window.summary.pass_count}/"
            f"{phase19_window.summary.job_count}"
        ),
    )
    return _documents_match(project_root, expected)


def _documents_match(
    project_root: Path,
    expected: _ExpectedDocumentation,
) -> bool:
    for contract in _document_contracts(expected):
        try:
            text = (project_root / contract.relative_path).read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            return False
        if any(marker in text for marker in _INVALID_DOCUMENT_MARKERS):
            return False
        current_text = _authoritative_text(text, contract)
        if current_text is None:
            return False
        if any(fragment not in current_text for fragment in contract.fragments):
            return False
        if _has_contradiction(current_text, expected):
            return False
    return True


def _document_contracts(
    expected: _ExpectedDocumentation,
) -> tuple[_DocumentContract, ...]:
    date_kst = expected.date_kst
    revision = expected.revision
    revision_fragment = expected.revision_fragment
    scheduler_count = expected.scheduler_count
    final_state = expected.final_state
    return (
        _DocumentContract(
            Path("README.md"),
            ("## 현재 상태", "## 빠른 검증"),
            ("## 배포 상태", f"## 현재 진행 기준 - {date_kst}"),
            (
                date_kst, revision, f"Legacy briefing Schedulers: {scheduler_count}개",
                final_state, "final-regression-closeout",
                "CURRENT_OPERATIONAL_STATUS.md",
            ),
        ),
        _DocumentContract(
            Path("docs/CURRENT_OPERATIONAL_STATUS.md"),
            (f"## Snapshot - {date_kst} KST",),
            (),
            (
                date_kst, revision, f"{scheduler_count}개 Scheduler", final_state,
                expected.strict_result, "final_completion_report.v3",
            ),
        ),
        _DocumentContract(
            Path("docs/FINAL_COMPLETION_CHECKLIST.md"),
            (f"## Current Operational Gate - {date_kst}",),
            (),
            (
                date_kst, revision_fragment, final_state,
                "final_completion_report.v3", "CURRENT_OPERATIONAL_STATUS.md",
            ),
        ),
        _DocumentContract(
            Path("docs/PROJECT_HANDOFF.md"), (), (),
            (date_kst, "CURRENT_OPERATIONAL_STATUS.md"),
            alternative_heading=f"## Current Status - {date_kst}",
            preamble_marker=f"> Current-state notice ({date_kst}):",
        ),
        _DocumentContract(
            Path("docs/RUNBOOK.md"),
            (f"## 2. Current Runtime State - {date_kst} KST",),
            (),
            (date_kst, revision, f"Scheduler Jobs: {scheduler_count}", final_state),
        ),
        _DocumentContract(
            Path("docs/ROADMAP.md"),
            (f"## Current Completion Track - {date_kst}",),
            (),
            (
                date_kst, revision_fragment, "final_completion_report.v3",
                "CURRENT_OPERATIONAL_STATUS.md",
            ),
        ),
    )


def _authoritative_text(
    text: str,
    contract: _DocumentContract,
) -> str | None:
    sections: list[str] = []
    for heading in contract.required_headings:
        matches = _heading_sections(text, heading)
        if len(matches) != 1:
            return None
        sections.extend(matches)
    for heading in contract.optional_headings:
        matches = _heading_sections(text, heading)
        if len(matches) > 1:
            return None
        sections.extend(matches)
    if contract.alternative_heading is not None:
        heading_sections = _heading_sections(text, contract.alternative_heading)
        marker = contract.preamble_marker
        marker_count = 0 if marker is None else text.count(marker)
        if len(heading_sections) + marker_count != 1:
            return None
        if heading_sections:
            sections.extend(heading_sections)
        elif marker is not None:
            start = text.index(marker)
            next_heading = _LEVEL_TWO_HEADING.search(text, start)
            end = len(text) if next_heading is None else next_heading.start()
            sections.append(text[start:end])
    return "\n".join(sections)


def _heading_sections(text: str, heading: str) -> tuple[str, ...]:
    pattern = re.compile(rf"^{re.escape(heading)}$", re.MULTILINE)
    sections: list[str] = []
    for match in pattern.finditer(text):
        next_heading = _LEVEL_TWO_HEADING.search(text, match.end())
        end = len(text) if next_heading is None else next_heading.start()
        sections.append(text[match.start() : end])
    return tuple(sections)


def _has_contradiction(
    text: str,
    expected: _ExpectedDocumentation,
) -> bool:
    allowed_revisions = {expected.revision, expected.revision_fragment}
    if any(value not in allowed_revisions for value in _REVISION_VALUE.findall(text)):
        return True
    expected_scheduler = str(expected.scheduler_count)
    if any(
        value != expected_scheduler
        for pattern in _SCHEDULER_VALUES
        for value in pattern.findall(text)
    ):
        return True
    if any(
        value.upper() != expected.final_state
        for pattern in _FINAL_STATE_VALUES
        for value in pattern.findall(text)
    ):
        return True
    if any(value != expected.strict_result for value in _STRICT_VALUE.findall(text)):
        return True
    return any(value != "3" for value in _REPORT_VERSION.findall(text))


def _read(
    path: Path | None,
    model_type: type[ModelT],
) -> ModelT:
    if path is None:
        raise OSError("Required current evidence path is absent.")
    return model_type.model_validate_json(path.read_text(encoding="utf-8"))
