from __future__ import annotations

from copy import deepcopy
from datetime import date
import hashlib
import json
import unittest

from market_briefing.dashboard_publications import (
    DashboardPublicationError,
    DashboardPublicationIdentity,
    DashboardPublicationRepository,
)
from market_briefing.publication_models import canonical_content_hash
from tests.test_publication_models import _publication_payload


class FakePublicationStore:
    def __init__(self, objects: dict[str, bytes]) -> None:
        self.objects = objects
        self.read_keys: list[str] = []

    def list_keys(self, prefix: str) -> tuple[str, ...]:
        return tuple(key for key in self.objects if key.startswith(prefix))

    def read_text(self, key: str) -> str:
        return self.read_bytes(key).decode("utf-8")

    def read_bytes(self, key: str) -> bytes:
        self.read_keys.append(key)
        return self.objects[key]


class DashboardPublicationTests(unittest.TestCase):
    def test_load_date_lists_only_manifest_complete_publications(self) -> None:
        complete = _publication_objects()
        incomplete_prefix = _prefix(namespace="incomplete-run")
        complete[f"{incomplete_prefix}/publication_package.json"] = b"{}"
        repository = DashboardPublicationRepository(
            FakePublicationStore(complete),
            "publications",
        )

        snapshot = repository.load_date(date(2026, 8, 3))

        self.assertEqual(len(snapshot.publications), 1)
        publication = snapshot.publications[0]
        self.assertEqual(publication.status, "QA_PASS")
        self.assertEqual(publication.identity.namespace, _namespace())
        self.assertEqual(publication.title, _publication_payload()["editorial"]["title"])
        self.assertEqual(snapshot.issues, ())

    def test_load_date_turns_malformed_keys_into_safe_issues(self) -> None:
        objects = _publication_objects()
        objects[
            "publications/2026-08-03/bad-key/publication_manifest.json"
        ] = b"{}"
        snapshot = DashboardPublicationRepository(
            FakePublicationStore(objects),
            "publications",
        ).load_date(date(2026, 8, 3))

        self.assertEqual(len(snapshot.publications), 1)
        self.assertEqual(snapshot.issues[0].code, "invalid_publication_key")
        self.assertNotIn("bad-key", str(snapshot.issues[0]))

    def test_invalid_manifest_contract_is_not_listed(self) -> None:
        objects = _publication_objects()
        manifest_key = next(
            key for key in objects if key.endswith("publication_manifest.json")
        )
        payload = json.loads(objects[manifest_key])
        payload["identity"]["namespace"] = "different-run"
        objects[manifest_key] = _json_bytes(payload)

        snapshot = DashboardPublicationRepository(
            FakePublicationStore(objects),
            "publications",
        ).load_date(date(2026, 8, 3))

        self.assertEqual(snapshot.publications, ())
        self.assertEqual(snapshot.issues[0].code, "invalid_publication_contract")

    def test_needs_review_is_visible_but_download_is_disabled(self) -> None:
        objects = _publication_objects(
            status="NEEDS_REVIEW",
            facts_locked=False,
            publish_eligible=False,
            asset_qa_status="NEEDS_REVIEW",
        )
        repository = DashboardPublicationRepository(
            FakePublicationStore(objects),
            "publications",
        )
        publication = repository.load_date(date(2026, 8, 3)).publications[0]

        self.assertEqual(publication.status, "NEEDS_REVIEW")
        self.assertFalse(publication.download_enabled)
        with self.assertRaisesRegex(
            DashboardPublicationError,
            "asset_not_downloadable",
        ):
            repository.read_asset(publication.identity, "html")

    def test_qa_pass_rejects_unsafe_package_and_nonpass_asset(self) -> None:
        cases = (
            {
                "facts_locked": False,
                "publish_eligible": False,
                "asset_qa_status": "QA_PASS",
            },
            {
                "facts_locked": True,
                "publish_eligible": True,
                "asset_qa_status": "NEEDS_REVIEW",
            },
        )
        for case in cases:
            with self.subTest(case=case):
                snapshot = DashboardPublicationRepository(
                    FakePublicationStore(_publication_objects(**case)),
                    "publications",
                ).load_date(date(2026, 8, 3))

                self.assertEqual(snapshot.publications, ())
                self.assertEqual(
                    snapshot.issues[0].code,
                    "invalid_publication_contract",
                )

    def test_read_asset_maps_allowlisted_id_and_verifies_checksum(self) -> None:
        store = FakePublicationStore(_publication_objects())
        repository = DashboardPublicationRepository(store, "publications")
        identity = _identity()

        payload = repository.read_asset(identity, "html")

        self.assertEqual(payload, b"<!doctype html><main>verified</main>")
        self.assertTrue(store.read_keys[-1].endswith("/report.html"))
        with self.assertRaisesRegex(
            DashboardPublicationError,
            "invalid_asset_id",
        ):
            repository.read_asset(identity, "../../secret")  # type: ignore[arg-type]

    def test_read_asset_rejects_checksum_mismatch(self) -> None:
        objects = _publication_objects()
        html_key = next(key for key in objects if key.endswith("/report.html"))
        objects[html_key] = b"tampered"
        repository = DashboardPublicationRepository(
            FakePublicationStore(objects),
            "publications",
        )

        with self.assertRaisesRegex(
            DashboardPublicationError,
            "asset_checksum_mismatch",
        ):
            repository.read_asset(_identity(), "html")

    def test_repository_has_no_write_surface(self) -> None:
        public_methods = {
            name
            for name in dir(DashboardPublicationRepository)
            if not name.startswith("_")
        }

        self.assertEqual(
            public_methods,
            {
                "load_date",
                "load_detail",
                "read_asset",
                "load_instagram",
                "read_instagram_asset",
                "load_youtube",
                "read_youtube_asset",
                "read_youtube_asset_from_bundle",
            },
        )


def _namespace() -> str:
    return "market-briefing-weekly-strategy-report-abc12"


def _prefix(
    *,
    namespace: str | None = None,
    content_hash: str | None = None,
) -> str:
    return (
        "publications/2026-08-03/weekly_strategy_report/"
        f"{namespace or _namespace()}/" + (content_hash or _content_hash())
    )


def _identity() -> DashboardPublicationIdentity:
    return DashboardPublicationIdentity(
        date_kst=date(2026, 8, 3),
        briefing_type="weekly_strategy_report",
        namespace=_namespace(),
        content_hash=_content_hash(),
    )


def _publication_objects(
    *,
    status: str = "QA_PASS",
    facts_locked: bool = True,
    publish_eligible: bool = True,
    asset_qa_status: str = "QA_PASS",
) -> dict[str, bytes]:
    html = b"<!doctype html><main>verified</main>"
    package = deepcopy(_publication_payload())
    package["safety"]["facts_locked"] = facts_locked
    package["safety"]["publish_eligible"] = publish_eligible
    package["channel_assets"] = []
    content_hash = canonical_content_hash(package)
    package["identity"]["content_hash"] = content_hash
    prefix = _prefix(content_hash=content_hash)
    asset = {
        "channel": "html",
        "asset_id": "report_html",
        "format": "html",
        "object_key": f"{prefix}/report.html",
        "mime_type": "text/html; charset=utf-8",
        "checksum": hashlib.sha256(html).hexdigest(),
        "generation_status": "GENERATED",
        "qa_status": asset_qa_status,
    }
    package["channel_assets"] = [asset]
    package_bytes = _json_bytes(package)
    manifest = {
        "schema_version": "publication_manifest.v1",
        "identity": package["identity"],
        "status": status,
        "immutable_prefix": prefix,
        "package_checksum": hashlib.sha256(package_bytes).hexdigest(),
        "assets": [asset],
    }
    return {
        f"{prefix}/publication_package.json": package_bytes,
        f"{prefix}/publication_manifest.json": _json_bytes(manifest),
        f"{prefix}/report.html": html,
    }


def _json_bytes(payload: object) -> bytes:
    return json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


def _content_hash() -> str:
    package = deepcopy(_publication_payload())
    package["channel_assets"] = []
    return canonical_content_hash(package)


if __name__ == "__main__":
    unittest.main()
