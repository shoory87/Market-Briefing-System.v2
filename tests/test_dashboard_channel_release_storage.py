from __future__ import annotations

import json
from typing import assert_never
import unittest
from uuid import UUID

from google.api_core.exceptions import PreconditionFailed

from market_briefing.dashboard_channel_release_confirmation import (
    ChannelReleaseConfirmationStore,
    ChannelReleaseTransitionDependencies,
    ChannelReleaseTransitionService,
)
from market_briefing.dashboard_channel_releases import (
    ChannelRelease,
    ChannelReleaseState,
    ChannelReleaseTransition,
    DashboardChannelReleaseRepository,
    GcsChannelReleaseStore,
    channel_release_object_key,
)
from tests.test_dashboard_channel_release_confirmation import (
    ACTOR,
    NOW,
    FakeAuditStore,
    FakePublicationReader,
    _intent,
)
from tests.test_dashboard_channel_releases import _weekly_publication


class MemoryReleaseBlob:
    def __init__(self, name: str, objects: dict[str, str]) -> None:
        self.name = name
        self._objects = objects

    def download_as_text(self) -> str:
        return self._objects[self.name]

    def upload_from_string(
        self,
        data: str,
        *,
        content_type: str,
        if_generation_match: int,
    ) -> None:
        if content_type != "application/json" or if_generation_match != 0:
            raise AssertionError("unexpected release upload contract")
        if self.name in self._objects:
            raise PreconditionFailed("release object exists")
        self._objects[self.name] = data


class MemoryReleaseBucket:
    def __init__(self) -> None:
        self.objects: dict[str, str] = {}

    def blob(self, key: str) -> MemoryReleaseBlob:
        return MemoryReleaseBlob(key, self.objects)

    def list_blobs(self, *, prefix: str) -> tuple[MemoryReleaseBlob, ...]:
        return tuple(
            MemoryReleaseBlob(key, self.objects)
            for key in sorted(self.objects)
            if key.startswith(prefix)
        )


class MemoryReleaseClient:
    def __init__(self, bucket: MemoryReleaseBucket) -> None:
        self._bucket = bucket

    def bucket(self, bucket_name: str) -> MemoryReleaseBucket:
        del bucket_name
        return self._bucket


class DashboardChannelReleaseStorageTests(unittest.TestCase):
    def test_miskeyed_duplicate_payload_does_not_hide_valid_gcs_history(self) -> None:
        log: list[str] = []
        bucket = MemoryReleaseBucket()
        store = GcsChannelReleaseStore(
            MemoryReleaseClient(bucket),
            "dashboard-audit-bucket",
        )
        tokens = iter(("token-1", "token-2", "token-3"))
        service = ChannelReleaseTransitionService(
            ChannelReleaseTransitionDependencies(
                publication_reader=FakePublicationReader(log),
                release_store=store,
                confirmation_store=ChannelReleaseConfirmationStore(
                    token_factory=lambda: next(tokens)
                ),
                audit_store=FakeAuditStore(log),
            )
        )

        needs = self._transition(service, "REQUEST_REVIEW", None, "keyed-1")
        approved = self._transition(service, "APPROVE", needs.release_id, "keyed-2")
        reset = self._transition(service, "RESET", approved.release_id, "keyed-3")
        root_key = channel_release_object_key(
            _weekly_publication().identity,
            needs.release_id,
        )
        copied_root = json.loads(bucket.objects[root_key])
        copied_root.update(
            requested_by="different-actor",
            review_note="mis-keyed duplicate",
        )
        wrong_key = channel_release_object_key(
            _weekly_publication().identity,
            UUID("ffffffff-ffff-ffff-ffff-ffffffffffff"),
        )
        bucket.objects[wrong_key] = json.dumps(copied_root)

        snapshot = DashboardChannelReleaseRepository(store).load_latest(
            _weekly_publication()
        )

        self.assertEqual(snapshot.current.release_id, reset.release_id)
        self.assertIs(snapshot.current.state, ChannelReleaseState.REVIEW_RESET)
        self.assertEqual(len(snapshot.records), 3)
        self.assertEqual(
            tuple(issue.code for issue in snapshot.issues),
            ("invalid_release_record",),
        )

    @staticmethod
    def _transition(
        service: ChannelReleaseTransitionService,
        transition: ChannelReleaseTransition,
        predecessor: UUID | None,
        request_id: str,
    ) -> ChannelRelease:
        token = service.issue(_intent(transition, predecessor, request_id), now=NOW)
        match transition:
            case "REQUEST_REVIEW":
                return service.request_review(token, expected_identity=_weekly_publication().identity, actor=ACTOR, now=NOW)
            case "APPROVE":
                return service.approve(token, expected_identity=_weekly_publication().identity, actor=ACTOR, now=NOW)
            case "RESET":
                return service.reset(token, expected_identity=_weekly_publication().identity, actor=ACTOR, now=NOW)
            case unreachable:
                assert_never(unreachable)


if __name__ == "__main__":
    unittest.main()
