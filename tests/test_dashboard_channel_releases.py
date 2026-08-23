from __future__ import annotations

# noqa: SIZE_OK - Task 1 keeps its complete repository matrix in its assigned test module.

from datetime import date
import hashlib
import json
import unittest
from uuid import UUID

from pydantic import JsonValue

from market_briefing.dashboard_channel_releases import (
    ChannelReleaseState,
    DashboardChannelReleaseError,
    DashboardChannelReleaseRepository,
    deterministic_channel_release_id,
)
from market_briefing.dashboard_channel_release_storage import (
    StoredChannelReleaseObject,
)
from market_briefing.dashboard_publications import (
    DashboardPublication,
    DashboardPublicationIdentity,
    DashboardPublicationRepository,
)
from market_briefing.instagram_worker import (
    InstagramBuildRequest,
    InstagramBuildServices,
    build_instagram_publication,
)
from tests.test_instagram_worker import DeterministicImageEngine, MemoryStore
from tests.test_dashboard_publications import (
    FakePublicationStore,
    _publication_objects,
)


class FakeChannelReleaseStore:
    def __init__(
        self,
        records: tuple[StoredChannelReleaseObject, ...] = (),
    ) -> None:
        self.records = records
        self.prefixes: list[str] = []

    @classmethod
    def with_records(cls, *records: dict[str, JsonValue]) -> FakeChannelReleaseStore:
        return cls(
            tuple(
                StoredChannelReleaseObject(
                    object_key=f"{record['release_id']}.json",
                    payload=json.dumps(record),
                )
                for record in records
            )
        )

    def list_objects(self, prefix: str) -> tuple[StoredChannelReleaseObject, ...]:
        self.prefixes.append(prefix)
        return tuple(
            StoredChannelReleaseObject(
                object_key=f"{prefix}{record.object_key}",
                payload=record.payload,
            )
            for record in self.records
        )


class DashboardChannelReleaseRepositoryTests(unittest.TestCase):
    def test_full_lineage_allows_review_after_reset(self) -> None:
        publication = _weekly_publication()
        needs_id = _deterministic_id(publication, "NEEDS_REVIEW", None)
        approved_id = _deterministic_id(publication, "APPROVED", needs_id)
        reset_id = _deterministic_id(publication, "REVIEW_RESET", approved_id)
        needs = _record(publication, release_id=needs_id)
        needs["predecessor_release_id"] = None
        approved = _record(
            publication,
            release_id=approved_id,
            state="APPROVED",
            requested_at_kst="2026-08-22T10:00:00+09:00",
        )
        approved["predecessor_release_id"] = needs_id
        reset = _record(
            publication,
            release_id=reset_id,
            state="REVIEW_RESET",
            requested_at_kst="2026-08-22T11:00:00+09:00",
        )
        reset.update(
            predecessor_release_id=approved_id,
            confirmed_at_kst="2026-08-22T11:00:00+09:00",
            confirmed_by="admin@example.com",
            supersedes_release_id=approved_id,
        )
        next_review = _record(
            publication,
            release_id=_deterministic_id(
                publication,
                "NEEDS_REVIEW",
                reset_id,
            ),
            requested_at_kst="2026-08-22T12:00:00+09:00",
            predecessor_release_id=reset_id,
        )

        snapshot = DashboardChannelReleaseRepository(
            FakeChannelReleaseStore.with_records(
                needs,
                approved,
                reset,
                next_review,
            )
        ).load_latest(publication)

        self.assertIs(snapshot.current.state, ChannelReleaseState.NEEDS_REVIEW)
        self.assertEqual(len(snapshot.records), 4)
        self.assertEqual(snapshot.issues, ())

    def test_unconfirmed_approval_is_redacted_and_keeps_review_request(self) -> None:
        publication = _weekly_publication()
        needs_id = _deterministic_id(publication, "NEEDS_REVIEW", None)
        approved_id = _deterministic_id(publication, "APPROVED", needs_id)
        needs = _record(publication, release_id=needs_id)
        broken = _record(
            publication,
            release_id=approved_id,
            state="APPROVED",
            requested_at_kst="2026-08-22T10:00:00+09:00",
            predecessor_release_id=needs_id,
        )
        broken.update(confirmed_at_kst=None, confirmed_by=None)

        snapshot = DashboardChannelReleaseRepository(
            FakeChannelReleaseStore.with_records(needs, broken)
        ).load_latest(publication)

        self.assertEqual(snapshot.current.release_id, UUID(needs_id))
        self.assertEqual(tuple(issue.code for issue in snapshot.issues), ("invalid_release_record",))

    def test_broken_reset_is_redacted_and_keeps_older_approved_chain(self) -> None:
        publication = _weekly_publication()
        needs_id = _deterministic_id(publication, "NEEDS_REVIEW", None)
        approved_id = _deterministic_id(publication, "APPROVED", needs_id)
        reset_id = _deterministic_id(publication, "REVIEW_RESET", approved_id)
        needs = _record(publication, release_id=needs_id)
        needs["predecessor_release_id"] = None
        approved = _record(
            publication,
            release_id=approved_id,
            state="APPROVED",
            requested_at_kst="2026-08-22T10:00:00+09:00",
        )
        approved["predecessor_release_id"] = needs_id
        broken = _record(
            publication,
            release_id=reset_id,
            state="REVIEW_RESET",
            requested_at_kst="2026-08-22T11:00:00+09:00",
        )
        broken.update(
            predecessor_release_id=approved_id,
            confirmed_at_kst="2026-08-22T11:00:00+09:00",
            confirmed_by="admin@example.com",
            supersedes_release_id="00000000-0000-0000-0000-000000000099",
        )

        snapshot = DashboardChannelReleaseRepository(
            FakeChannelReleaseStore.with_records(needs, approved, broken)
        ).load_latest(publication)

        self.assertEqual(snapshot.current.release_id, UUID(approved_id))
        self.assertEqual(tuple(issue.code for issue in snapshot.issues), ("invalid_release_record",))

    def test_weekly_package_loads_newest_valid_release_snapshot(self) -> None:
        publication = _weekly_publication()
        needs_id = _deterministic_id(publication, "NEEDS_REVIEW", None)
        approved_id = _deterministic_id(publication, "APPROVED", needs_id)
        store = FakeChannelReleaseStore.with_records(
            _record(
                publication,
                release_id=needs_id,
                state="NEEDS_REVIEW",
                requested_at_kst="2026-08-22T09:00:00+09:00",
            ),
            _record(
                publication,
                release_id=approved_id,
                state="APPROVED",
                requested_at_kst="2026-08-22T10:00:00+09:00",
                predecessor_release_id=needs_id,
            ),
        )

        snapshot = DashboardChannelReleaseRepository(store).load_latest(publication)

        self.assertIsNotNone(snapshot.current)
        self.assertIs(snapshot.current.state, ChannelReleaseState.APPROVED)
        self.assertEqual(snapshot.issues, ())
        self.assertEqual(
            store.prefixes,
            [
                "channel_releases/2026-08-03/weekly_strategy_report/"
                f"{publication.identity.namespace}/{publication.identity.content_hash}/"
            ],
        )

    def test_sole_non_deterministic_release_id_is_redacted(self) -> None:
        publication = _weekly_publication()
        store = FakeChannelReleaseStore.with_records(
            _record(
                publication,
                release_id="00000000-0000-0000-0000-000000000001",
            )
        )

        snapshot = DashboardChannelReleaseRepository(store).load_latest(publication)

        self.assertIsNone(snapshot.current)
        self.assertEqual(
            tuple(issue.code for issue in snapshot.issues),
            ("invalid_release_record",),
        )

    def test_equal_timestamp_uses_release_id_as_tiebreaker(self) -> None:
        publication = _weekly_publication()
        needs_id = _deterministic_id(publication, "NEEDS_REVIEW", None)
        approved_id = _deterministic_id(publication, "APPROVED", needs_id)
        store = FakeChannelReleaseStore.with_records(
            _record(
                publication,
                release_id=needs_id,
                state="NEEDS_REVIEW",
            ),
            _record(
                publication,
                release_id=approved_id,
                state="APPROVED",
                predecessor_release_id=needs_id,
            ),
        )

        snapshot = DashboardChannelReleaseRepository(store).load_latest(publication)

        self.assertEqual(
            snapshot.current.release_id,
            UUID(approved_id),
        )

    def test_malformed_newest_record_is_redacted_and_keeps_older_valid_state(
        self,
    ) -> None:
        publication = _weekly_publication()
        needs_id = _deterministic_id(publication, "NEEDS_REVIEW", None)
        approved_id = _deterministic_id(publication, "APPROVED", needs_id)
        malformed = _record(
            publication,
            release_id=approved_id,
            state="APPROVED",
            requested_at_kst="2026-08-22T11:00:00+09:00",
            predecessor_release_id=needs_id,
        )
        malformed["channels"] = ["html_pdf", "html_pdf"]
        store = FakeChannelReleaseStore.with_records(
            _record(
                publication,
                release_id=needs_id,
                state="NEEDS_REVIEW",
            ),
            malformed,
        )

        snapshot = DashboardChannelReleaseRepository(store).load_latest(publication)

        self.assertIs(snapshot.current.state, ChannelReleaseState.NEEDS_REVIEW)
        self.assertEqual(tuple(issue.code for issue in snapshot.issues), ("invalid_release_record",))
        self.assertNotIn("html_pdf", str(snapshot.issues))

    def test_record_for_another_identity_is_ignored_as_safe_load_issue(self) -> None:
        publication = _weekly_publication()
        record = _record(publication)
        record["identity"] = {
            **record["identity"],
            "namespace": "different-release-package",
        }

        snapshot = DashboardChannelReleaseRepository(
            FakeChannelReleaseStore.with_records(record)
        ).load_latest(publication)

        self.assertIsNone(snapshot.current)
        self.assertEqual(tuple(issue.code for issue in snapshot.issues), ("invalid_release_record",))

    def test_checksum_mismatch_is_redacted_and_keeps_older_valid_state(self) -> None:
        publication = _weekly_publication()
        needs_id = _deterministic_id(publication, "NEEDS_REVIEW", None)
        approved_id = _deterministic_id(publication, "APPROVED", needs_id)
        store = FakeChannelReleaseStore.with_records(
            _record(
                publication,
                release_id=needs_id,
                requested_at_kst="2026-08-22T09:00:00+09:00",
            ),
            _record(
                publication,
                release_id=approved_id,
                state="APPROVED",
                requested_at_kst="2026-08-22T10:00:00+09:00",
                package_checksum="f" * 64,
                predecessor_release_id=needs_id,
            ),
        )

        snapshot = DashboardChannelReleaseRepository(store).load_latest(publication)

        self.assertEqual(
            snapshot.current.release_id,
            UUID(needs_id),
        )
        self.assertEqual(tuple(issue.code for issue in snapshot.issues), ("invalid_release_record",))

    def test_unavailable_selected_channel_is_redacted(self) -> None:
        cases = (
            (_publication_without_pdf(), ("html_pdf",)),
            (_weekly_publication(), ("instagram",)),
            (_weekly_publication(), ("youtube",)),
        )
        for publication, channels in cases:
            with self.subTest(channels=channels):
                snapshot = DashboardChannelReleaseRepository(
                    FakeChannelReleaseStore.with_records(
                        _record(publication, channels=channels)
                    )
                ).load_latest(publication)

                self.assertIsNone(snapshot.current)
                self.assertEqual(
                    tuple(issue.code for issue in snapshot.issues),
                    ("invalid_release_record",),
                )

    def test_complete_instagram_bundle_is_release_available(self) -> None:
        from tests.test_dashboard_instagram import _completed_store

        store, _, identity = _completed_store()

        publication = DashboardPublicationRepository(
            store,
            "publications",
        ).load_detail(identity)

        self.assertIn("instagram", publication.available_release_channels)

    def test_missing_instagram_bundle_asset_is_release_unavailable(self) -> None:
        from tests.test_dashboard_instagram import _completed_store

        store, _, identity = _completed_store()
        bundle = DashboardPublicationRepository(
            store,
            "publications",
        ).load_instagram(identity)
        del store.objects[bundle.cards[0].object_key]

        publication = DashboardPublicationRepository(
            store,
            "publications",
        ).load_detail(identity)

        self.assertNotIn("instagram", publication.available_release_channels)

    def test_corrupt_instagram_bundle_asset_is_release_unavailable(self) -> None:
        from tests.test_dashboard_instagram import _completed_store

        store, _, identity = _completed_store()
        bundle = DashboardPublicationRepository(
            store,
            "publications",
        ).load_instagram(identity)
        store.objects[bundle.cards[0].object_key] = b"corrupt"

        publication = DashboardPublicationRepository(
            store,
            "publications",
        ).load_detail(identity)

        self.assertNotIn("instagram", publication.available_release_channels)

    def test_complete_youtube_bundle_is_release_available(self) -> None:
        from tests.test_dashboard_youtube import _completed_store

        store, _, identity, _ = _completed_store()

        publication = DashboardPublicationRepository(
            store,
            "publications",
        ).load_detail(identity)

        self.assertIn("youtube", publication.available_release_channels)

    def test_missing_youtube_bundle_asset_is_release_unavailable(self) -> None:
        from tests.test_dashboard_youtube import _completed_store

        store, _, identity, _ = _completed_store()
        bundle = DashboardPublicationRepository(
            store,
            "publications",
        ).load_youtube(identity)
        long_script = next(
            asset
            for asset in bundle.manifest.assets
            if asset.asset_id == "long-script"
        )
        del store.objects[long_script.object_key]

        publication = DashboardPublicationRepository(
            store,
            "publications",
        ).load_detail(identity)

        self.assertNotIn("youtube", publication.available_release_channels)

    def test_corrupt_youtube_bundle_asset_is_release_unavailable(self) -> None:
        from tests.test_dashboard_youtube import _completed_store

        store, _, identity, _ = _completed_store()
        bundle = DashboardPublicationRepository(
            store,
            "publications",
        ).load_youtube(identity)
        long_script = next(
            asset
            for asset in bundle.manifest.assets
            if asset.asset_id == "long-script"
        )
        store.objects[long_script.object_key] += b"corrupt"

        publication = DashboardPublicationRepository(
            store,
            "publications",
        ).load_detail(identity)

        self.assertNotIn("youtube", publication.available_release_channels)

    def test_valid_html_pdf_subset_is_selected(self) -> None:
        publication = _weekly_publication()
        snapshot = DashboardChannelReleaseRepository(
            FakeChannelReleaseStore.with_records(
                _record(publication, channels=("html_pdf",))
            )
        ).load_latest(publication)

        self.assertEqual(publication.available_release_channels, ("html_pdf",))
        self.assertEqual(snapshot.current.channels, ("html_pdf",))

    def test_missing_manifested_pdf_redacts_newer_record_and_keeps_older(
        self,
    ) -> None:
        publication = _instagram_publication_without_pdf_object()
        needs_id = _deterministic_id(publication, "NEEDS_REVIEW", None)
        approved_id = _deterministic_id(publication, "APPROVED", needs_id)
        store = FakeChannelReleaseStore.with_records(
            _record(
                publication,
                release_id=needs_id,
                channels=("instagram",),
            ),
            _record(
                publication,
                release_id=approved_id,
                state="APPROVED",
                requested_at_kst="2026-08-22T10:00:00+09:00",
                channels=("html_pdf",),
                predecessor_release_id=needs_id,
            ),
        )

        snapshot = DashboardChannelReleaseRepository(store).load_latest(publication)

        self.assertEqual(
            snapshot.current.release_id,
            UUID(needs_id),
        )
        self.assertEqual(publication.available_release_channels, ("instagram",))
        self.assertEqual(tuple(issue.code for issue in snapshot.issues), ("invalid_release_record",))

    def test_naive_timestamp_is_redacted_and_keeps_older_valid_state(self) -> None:
        publication = _weekly_publication()
        needs_id = _deterministic_id(publication, "NEEDS_REVIEW", None)
        approved_id = _deterministic_id(publication, "APPROVED", needs_id)
        store = FakeChannelReleaseStore.with_records(
            _record(
                publication,
                release_id=needs_id,
                requested_at_kst="2026-08-22T09:00:00+09:00",
            ),
            _record(
                publication,
                release_id=approved_id,
                state="APPROVED",
                requested_at_kst="2026-08-22T10:00:00",
                predecessor_release_id=needs_id,
            ),
        )

        snapshot = DashboardChannelReleaseRepository(store).load_latest(publication)

        self.assertEqual(
            snapshot.current.release_id,
            UUID(needs_id),
        )
        self.assertEqual(tuple(issue.code for issue in snapshot.issues), ("invalid_release_record",))

    def test_empty_store_returns_unavailable_history_without_an_issue(self) -> None:
        snapshot = DashboardChannelReleaseRepository(
            FakeChannelReleaseStore()
        ).load_latest(_weekly_publication())

        self.assertIsNone(snapshot.current)
        self.assertEqual(snapshot.records, ())
        self.assertEqual(snapshot.issues, ())

    def test_invalid_json_becomes_a_redacted_load_issue(self) -> None:
        snapshot = DashboardChannelReleaseRepository(
            FakeChannelReleaseStore(
                (
                    StoredChannelReleaseObject(
                        "00000000-0000-0000-0000-000000000001.json",
                        "not-json",
                    ),
                )
            )
        ).load_latest(_weekly_publication())

        self.assertIsNone(snapshot.current)
        self.assertEqual(tuple(issue.code for issue in snapshot.issues), ("invalid_release_record",))

    def test_monthly_package_is_release_eligible(self) -> None:
        weekly = _weekly_publication()
        monthly_identity = DashboardPublicationIdentity(
            date_kst=weekly.identity.date_kst,
            briefing_type="monthly_strategy_report",
            namespace="market-briefing-monthly-strategy-report-abc12",
            content_hash=weekly.identity.content_hash,
        )
        monthly = weekly.model_copy(update={"identity": monthly_identity})
        repository = DashboardChannelReleaseRepository(FakeChannelReleaseStore())

        eligible = repository.eligibility(monthly)

        self.assertIs(eligible, monthly)

    def test_publication_release_snapshot_defaults_to_none(self) -> None:
        publication = _weekly_publication()

        self.assertIsNone(publication.release_snapshot)

    def test_daily_package_is_not_release_eligible(self) -> None:
        weekly = _weekly_publication()
        daily_identity = DashboardPublicationIdentity(
            date_kst=weekly.identity.date_kst,
            briefing_type="morning_briefing",
            namespace="market-briefing-morning-briefing-abc12",
            content_hash=weekly.identity.content_hash,
        )
        daily = weekly.model_copy(update={"identity": daily_identity})

        with self.assertRaisesRegex(
            DashboardChannelReleaseError,
            "release_not_eligible",
        ):
            DashboardChannelReleaseRepository(
                FakeChannelReleaseStore()
            ).eligibility(daily)

    def test_unsafe_or_non_downloadable_package_is_not_release_eligible(self) -> None:
        publication = _weekly_publication()
        unsafe = publication.model_copy(
            update={
                "download_enabled": False,
                "safety": publication.safety.model_copy(
                    update={"facts_locked": False, "publish_eligible": False}
                ),
            }
        )

        with self.assertRaisesRegex(
            DashboardChannelReleaseError,
            "release_not_eligible",
        ):
            DashboardChannelReleaseRepository(
                FakeChannelReleaseStore()
            ).eligibility(unsafe)


def _weekly_publication() -> DashboardPublication:
    return DashboardPublicationRepository(
        FakePublicationStore(_complete_publication_objects()),
        "publications",
    ).load_detail(_weekly_identity())


def _publication_without_pdf() -> DashboardPublication:
    return DashboardPublicationRepository(
        FakePublicationStore(_publication_objects()),
        "publications",
    ).load_detail(_weekly_identity())


def _instagram_publication_without_pdf_object() -> DashboardPublication:
    objects = _complete_publication_objects()
    prefix = next(
        key.removesuffix("/publication_package.json")
        for key in objects
        if key.endswith("publication_package.json")
    )
    store = MemoryStore(objects)
    build_instagram_publication(
        InstagramBuildRequest(publication_prefix=prefix),
        InstagramBuildServices(
            reader=store,
            writer=store,
            image_engine=DeterministicImageEngine(),
            existing_reader=store,
        ),
    )
    del store.objects[f"{prefix}/report.pdf"]
    return DashboardPublicationRepository(store, "publications").load_detail(
        _weekly_identity()
    )


def _complete_publication_objects() -> dict[str, bytes]:
    objects = _publication_objects()
    package_key = next(
        key for key in objects if key.endswith("publication_package.json")
    )
    manifest_key = next(
        key for key in objects if key.endswith("publication_manifest.json")
    )
    package = json.loads(objects[package_key])
    manifest = json.loads(objects[manifest_key])
    prefix = package_key.removesuffix("/publication_package.json")
    pdf = b"%PDF-1.7\nverified\n%%EOF"
    pdf_asset = {
        "channel": "pdf",
        "asset_id": "report_pdf",
        "format": "pdf",
        "object_key": f"{prefix}/report.pdf",
        "mime_type": "application/pdf",
        "checksum": hashlib.sha256(pdf).hexdigest(),
        "generation_status": "GENERATED",
        "qa_status": "QA_PASS",
    }
    package["channel_assets"].append(pdf_asset)
    manifest["assets"].append(pdf_asset)
    package_bytes = _json_bytes(package)
    manifest["package_checksum"] = hashlib.sha256(package_bytes).hexdigest()
    objects[package_key] = package_bytes
    objects[manifest_key] = _json_bytes(manifest)
    objects[f"{prefix}/report.pdf"] = pdf
    return objects


def _weekly_identity() -> DashboardPublicationIdentity:
    objects = _publication_objects()
    manifest_key = next(
        key for key in objects if key.endswith("publication_manifest.json")
    )
    manifest = json.loads(objects[manifest_key])
    identity = manifest["identity"]
    return DashboardPublicationIdentity(
        date_kst=identity["date_kst"],
        briefing_type=identity["briefing_type"],
        namespace=identity["namespace"],
        content_hash=identity["content_hash"],
    )


def _record(
    publication: DashboardPublication,
    *,
    release_id: str | None = None,
    state: str = "NEEDS_REVIEW",
    requested_at_kst: str = "2026-08-22T09:00:00+09:00",
    package_checksum: str | None = None,
    channels: tuple[str, ...] = ("html_pdf",),
    predecessor_release_id: str | None = None,
) -> dict[str, JsonValue]:
    confirmed = state == "APPROVED"
    resolved_release_id = release_id or _deterministic_id(
        publication,
        state,
        predecessor_release_id,
    )
    return {
        "schema_version": "channel_release.v1",
        "release_id": resolved_release_id,
        "identity": publication.identity.model_dump(mode="json"),
        "package_checksum": package_checksum or publication.package_checksum,
        "channels": list(channels),
        "state": state,
        "requested_at_kst": requested_at_kst,
        "requested_by": "admin@example.com",
        "confirmed_at_kst": requested_at_kst if confirmed else None,
        "confirmed_by": "admin@example.com" if confirmed else None,
        "review_note": "검토 완료",
        "predecessor_release_id": predecessor_release_id,
        "supersedes_release_id": None,
    }


def _deterministic_id(
    publication: DashboardPublication,
    state: str,
    predecessor_release_id: str | None,
) -> str:
    transitions = {
        "NEEDS_REVIEW": "REQUEST_REVIEW",
        "APPROVED": "APPROVE",
        "REVIEW_RESET": "RESET",
    }
    predecessor = (
        UUID(predecessor_release_id)
        if predecessor_release_id is not None
        else None
    )
    return str(
        deterministic_channel_release_id(
            publication.identity,
            predecessor,
            transitions[state],
        )
    )


def _json_bytes(payload: JsonValue) -> bytes:
    return json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


if __name__ == "__main__":
    unittest.main()
