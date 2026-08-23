from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from .errors import MarketBriefingError
from .final_completion_models import CompletionEvidencePaths
from .final_completion_v3_checks import (
    channel_acceptance_complete,
    channel_deployment_complete,
    channel_evidence_identities_match,
    instagram_complete,
    phase19_complete,
    publication_complete,
    subscriber_freshness_complete,
    subscriber_web_complete,
    youtube_complete,
)
from .final_completion_v3_models import (
    ChannelReleaseAcceptance,
    ChannelReleaseDeployment,
    InstagramSmokeReport,
    Phase19SecurityReport,
    Phase19WindowReport,
    PublicationSmokeReport,
    SubscriberFreshnessCloseout,
    SubscriberWebPilotGate,
    SubscriberWebSummary,
    YouTubeSmokeReport,
)


ModelT = TypeVar("ModelT", bound=BaseModel)
ModelU = TypeVar("ModelU", bound=BaseModel)


class FinalCompletionV3EvidenceError(MarketBriefingError):
    """Raised when current-scope completion evidence cannot be parsed."""


def classify_v3_scope(
    evidence: CompletionEvidencePaths,
    *,
    date_kst: str,
) -> tuple[list[str], list[str]]:
    completed: list[str] = []
    pending: list[str] = []
    _classify_pair(
        first=evidence.phase19_window_report,
        second=evidence.phase19_security_report,
        gate="phase19_core3_scheduled_dry_run_closeout",
        first_type=Phase19WindowReport,
        second_type=Phase19SecurityReport,
        predicate=phase19_complete,
        completed=completed,
        pending=pending,
    )
    _classify(
        evidence.publication_smoke_report,
        "phase20_publication_package",
        PublicationSmokeReport,
        publication_complete,
        completed,
        pending,
    )
    _classify(
        evidence.instagram_smoke_report,
        "phase21_instagram_package",
        InstagramSmokeReport,
        instagram_complete,
        completed,
        pending,
    )
    _classify(
        evidence.youtube_smoke_report,
        "phase22_youtube_package",
        YouTubeSmokeReport,
        youtube_complete,
        completed,
        pending,
    )
    _classify_pair(
        first=evidence.subscriber_web_summary,
        second=evidence.subscriber_web_pilot_gate,
        gate="phase23_subscriber_web_runapp_pilot",
        first_type=SubscriberWebSummary,
        second_type=SubscriberWebPilotGate,
        predicate=subscriber_web_complete,
        completed=completed,
        pending=pending,
    )
    _classify(
        evidence.subscriber_freshness_closeout,
        "subscriber_freshness_pilot_closeout",
        SubscriberFreshnessCloseout,
        subscriber_freshness_complete,
        completed,
        pending,
    )
    deployment = (
        _read(evidence.channel_release_deployment, ChannelReleaseDeployment)
        if evidence.channel_release_deployment is not None
        else None
    )
    acceptance = (
        _read(evidence.channel_release_acceptance, ChannelReleaseAcceptance)
        if evidence.channel_release_acceptance is not None
        else None
    )
    deployment_complete = deployment is not None and channel_deployment_complete(
        deployment,
        date_kst=date_kst,
    )
    acceptance_complete = (
        deployment is not None
        and acceptance is not None
        and channel_acceptance_complete(acceptance, date_kst=date_kst)
        and channel_evidence_identities_match(deployment, acceptance)
    )
    (completed if deployment_complete else pending).append(
        "channel_release_queue_deployment"
    )
    (completed if acceptance_complete else pending).append(
        "channel_release_queue_production_acceptance"
    )
    return completed, pending


def _classify(
    path: Path | None,
    gate: str,
    model_type: type[ModelT],
    predicate: Callable[[ModelT], bool],
    completed: list[str],
    pending: list[str],
) -> None:
    if path is None:
        pending.append(gate)
        return
    evidence = _read(path, model_type)
    (completed if predicate(evidence) else pending).append(gate)


def _classify_pair(
    *,
    first: Path | None,
    second: Path | None,
    gate: str,
    first_type: type[ModelT],
    second_type: type[ModelU],
    predicate: Callable[[ModelT, ModelU], bool],
    completed: list[str],
    pending: list[str],
) -> None:
    if first is None or second is None:
        pending.append(gate)
        return
    first_evidence = _read(first, first_type)
    second_evidence = _read(second, second_type)
    (
        completed
        if predicate(first_evidence, second_evidence)
        else pending
    ).append(gate)


def _read(path: Path, model_type: type[ModelT]) -> ModelT:
    try:
        return model_type.model_validate_json(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise FinalCompletionV3EvidenceError(
            f"Current completion evidence is not readable: {path}"
        ) from exc
    except ValidationError as exc:
        raise FinalCompletionV3EvidenceError(
            f"Current completion evidence is malformed: {path}"
        ) from exc
