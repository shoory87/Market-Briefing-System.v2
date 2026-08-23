from __future__ import annotations

from dataclasses import dataclass
from typing import assert_never

from .dashboard_channel_releases import (
    ChannelRelease,
    ChannelReleaseState,
    ChannelReleaseTransition,
    deterministic_channel_release_id,
)


@dataclass(frozen=True, slots=True)
class ChannelReleaseLineage:
    records: tuple[ChannelRelease, ...]
    rejected: tuple[ChannelRelease, ...]


def resolve_channel_release_lineage(
    records: tuple[ChannelRelease, ...],
) -> ChannelReleaseLineage:
    pending = list(records)
    accepted: list[ChannelRelease] = []
    while pending:
        previous = accepted[-1] if accepted else None
        eligible = tuple(
            release
            for release in pending
            if _valid_lineage_edge(previous, release)
        )
        selected = _select_unambiguous_edge(previous, eligible)
        if selected is None:
            break
        pending.remove(selected)
        accepted.append(selected)
    return ChannelReleaseLineage(
        records=tuple(accepted),
        rejected=tuple(pending),
    )


def _select_unambiguous_edge(
    previous: ChannelRelease | None,
    eligible: tuple[ChannelRelease, ...],
) -> ChannelRelease | None:
    if not eligible:
        return None
    predecessor = previous.release_id if previous is not None else None
    bound = tuple(
        release
        for release in eligible
        if release.release_id
        == deterministic_channel_release_id(
            release.identity,
            predecessor,
            _transition_for_state(release.state),
        )
    )
    return bound[0] if len(bound) == 1 else None


def _transition_for_state(state: ChannelReleaseState) -> ChannelReleaseTransition:
    match state:
        case ChannelReleaseState.NEEDS_REVIEW:
            return "REQUEST_REVIEW"
        case ChannelReleaseState.APPROVED:
            return "APPROVE"
        case ChannelReleaseState.REVIEW_RESET:
            return "RESET"
        case unreachable:
            assert_never(unreachable)


def _valid_lineage_edge(
    previous: ChannelRelease | None,
    release: ChannelRelease,
) -> bool:
    match release.state:
        case ChannelReleaseState.NEEDS_REVIEW:
            return (
                previous is None and release.predecessor_release_id is None
            ) or (
                previous is not None
                and previous.state is ChannelReleaseState.REVIEW_RESET
                and release.predecessor_release_id == previous.release_id
                and release.channels == previous.channels
            )
        case ChannelReleaseState.APPROVED:
            expected_state = ChannelReleaseState.NEEDS_REVIEW
        case ChannelReleaseState.REVIEW_RESET:
            expected_state = ChannelReleaseState.APPROVED
        case unreachable:
            assert_never(unreachable)
    return (
        previous is not None
        and previous.state is expected_state
        and release.predecessor_release_id == previous.release_id
        and release.channels == previous.channels
    )
