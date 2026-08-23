from __future__ import annotations

from copy import deepcopy
from datetime import date, datetime, timezone
import hashlib
import json
import threading
import unittest

from market_briefing.dashboard_publications import (
    DashboardPublicationIdentity,
    DashboardPublicationRepository,
)
from market_briefing.publication_models import (
    PublicationManifest,
    PublicationPackage,
    canonical_content_hash,
)
from market_briefing.subscriber_publication import (
    SubscriberPublicationError,
    SubscriberReleaseCoordinator,
    DashboardSubscriberPublicationSource,
    VerifiedPackage,
)
from market_briefing.subscriber_publication_storage import (
    InMemorySubscriberPublicationStorage,
)
from tests.test_publication_models import _publication_payload


UTC = timezone.utc


class FakeVerifiedSource:
    def __init__(self, verified: VerifiedPackage, assets: dict[str, bytes], manifest_bytes: bytes) -> None:
        self.verified = verified
        self.assets = assets
        self.manifest_bytes = manifest_bytes
        self.asset_reads: list[str] = []

    def load_verified_package(
        self, identity: DashboardPublicationIdentity
    ) -> VerifiedPackage:
        return self.verified

    def read_verified_asset(
        self, identity: DashboardPublicationIdentity, asset_id: str
    ) -> bytes:
        self.asset_reads.append(asset_id)
        return self.assets[asset_id]


class ByteStore:
    def __init__(self, objects: dict[str, bytes]) -> None:
        self.objects = objects

    def list_keys(self, prefix: str) -> tuple[str, ...]:
        return tuple(key for key in self.objects if key.startswith(prefix))

    def read_text(self, key: str) -> str:
        return self.objects[key].decode("utf-8")

    def read_bytes(self, key: str) -> bytes:
        return self.objects[key]


class SubscriberPublicationTests(unittest.TestCase):
    def test_approval_rejects_source_package_checksum_mismatch(self) -> None:
        source, identity = _source()
        source.verified = source.verified._replace(package_checksum="f" * 64)

        with self.assertRaises(SubscriberPublicationError) as captured:
            _coordinator(source).approve(actor="iap-admin", identity=identity)

        self.assertEqual(captured.exception.code, "package_checksum_mismatch")

    def test_approval_rejects_immutable_prefix_mismatch_and_asset_read_failure(self) -> None:
        source, identity = _source()
        source.verified = source.verified._replace(
            manifest=source.verified.manifest.model_copy(update={"immutable_prefix": "publications/other"})
        )
        with self.assertRaises(SubscriberPublicationError) as captured:
            _coordinator(source).approve(actor="iap-admin", identity=identity)
        self.assertEqual(captured.exception.code, "immutable_prefix_mismatch")

        source, identity = _source()
        del source.assets["pdf"]
        with self.assertRaises(SubscriberPublicationError) as captured:
            _coordinator(source).approve(actor="iap-admin", identity=identity)
        self.assertEqual(captured.exception.code, "asset_read_failed")

    def test_approval_persists_exact_manifest_byte_checksum(self) -> None:
        source, identity = _source()
        approval = _coordinator(source).approve(actor="iap-admin", identity=identity)

        self.assertEqual(approval.manifest_checksum, source.verified.manifest_checksum)
        self.assertNotEqual(approval.manifest_checksum, "0" * 64)

    def test_dashboard_adapter_reuses_verified_bytes_and_preserves_source_models(self) -> None:
        source, identity = _source()
        prefix = source.verified.manifest.immutable_prefix
        package_bytes = source.verified.package.model_dump_json(by_alias=True, exclude_none=False).encode()
        adapter = DashboardSubscriberPublicationSource(DashboardPublicationRepository(
            ByteStore({
                f"{prefix}/publication_manifest.json": source.manifest_bytes,
                f"{prefix}/publication_package.json": package_bytes,
                f"{prefix}/report.html": source.assets["html"],
                f"{prefix}/report.pdf": source.assets["pdf"],
            }), "publications"
        ))
        before_package = source.verified.package.model_dump(mode="json")
        before_manifest = source.verified.manifest.model_dump(mode="json")

        approval = SubscriberReleaseCoordinator(
            source=adapter, storage=InMemorySubscriberPublicationStorage()
        ).approve(actor="iap-admin", identity=identity)

        self.assertEqual(approval.manifest_checksum, _sha(source.manifest_bytes))
        self.assertEqual(source.verified.package.model_dump(mode="json"), before_package)
        self.assertEqual(source.verified.manifest.model_dump(mode="json"), before_manifest)

    def test_approval_records_verified_eligible_html_and_pdf_without_bytes(self) -> None:
        source, identity = _source()
        before_package = source.verified.package.model_dump(mode="json")
        before_manifest = source.verified.manifest.model_dump(mode="json")
        storage = InMemorySubscriberPublicationStorage()
        coordinator = SubscriberReleaseCoordinator(
            source=source,
            storage=storage,
            now=lambda: datetime(2026, 8, 3, 12, tzinfo=UTC),
        )

        approval = coordinator.approve(actor="iap-admin", identity=identity)

        self.assertEqual(approval.schema_version, "subscriber_web_approval.v1")
        self.assertEqual(approval.content_hash, identity.content_hash)
        self.assertEqual(approval.html_checksum, _sha(b"<main>report</main>"))
        self.assertEqual(approval.pdf_checksum, _sha(b"%PDF-report"))
        self.assertEqual(source.asset_reads, ["html", "pdf"])
        self.assertFalse(hasattr(storage, "artifact_bytes"))
        self.assertEqual(source.verified.package.model_dump(mode="json"), before_package)
        self.assertEqual(source.verified.manifest.model_dump(mode="json"), before_manifest)

    def test_approval_rejects_unsupported_type_and_preserves_source_models(self) -> None:
        source, identity = _source(briefing_type="closing_briefing")
        before_package = source.verified.package.model_dump(mode="json")
        before_manifest = source.verified.manifest.model_dump(mode="json")
        coordinator = _coordinator(source)

        with self.assertRaises(SubscriberPublicationError) as captured:
            coordinator.approve(actor="iap-admin", identity=identity)

        self.assertEqual(captured.exception.code, "unsupported_briefing_type")
        self.assertEqual(source.verified.package.model_dump(mode="json"), before_package)
        self.assertEqual(source.verified.manifest.model_dump(mode="json"), before_manifest)

    def test_approval_fails_closed_for_manifest_asset_and_payload_contract_failures(self) -> None:
        cases = (
            ("manifest_not_qa_pass", {"status": "APPROVED"}, {}, "manifest_not_qa_pass"),
            ("missing_pdf", {}, {"remove_pdf": True}, "required_asset_missing"),
            ("asset_not_qa", {}, {"pdf_qa": "NEEDS_REVIEW"}, "asset_not_qa_pass"),
            ("unsafe_package", {}, {"publish_eligible": False}, "package_not_safe"),
            ("asset_checksum", {}, {"pdf_bytes": b"wrong", "manifest_pdf_bytes": b"%PDF-report"}, "asset_checksum_mismatch"),
        )
        for name, manifest_changes, options, expected in cases:
            with self.subTest(name=name):
                source, identity = _source(
                    manifest_changes=manifest_changes, **options
                )
                with self.assertRaises(SubscriberPublicationError) as captured:
                    _coordinator(source).approve(actor="iap-admin", identity=identity)
                self.assertEqual(captured.exception.code, expected)

    def test_approval_rejects_identity_and_content_hash_mismatch(self) -> None:
        source, identity = _source()
        wrong = identity.model_copy(update={"content_hash": "a" * 64})
        with self.assertRaises(SubscriberPublicationError) as captured:
            _coordinator(source).approve(actor="iap-admin", identity=wrong)
        self.assertEqual(captured.exception.code, "identity_mismatch")

    def test_approval_is_idempotent_but_rejects_storage_content_conflict(self) -> None:
        source, identity = _source()
        storage = InMemorySubscriberPublicationStorage()
        coordinator = SubscriberReleaseCoordinator(source=source, storage=storage)
        first = coordinator.approve(actor="iap-admin", identity=identity)
        second = coordinator.approve(actor="iap-admin", identity=identity)
        self.assertEqual(second, first)

        storage.approvals[first.approval_id] = first.model_copy(
            update={"html_checksum": "f" * 64}
        )
        with self.assertRaises(SubscriberPublicationError) as captured:
            coordinator.approve(actor="iap-admin", identity=identity)
        self.assertEqual(captured.exception.code, "approval_conflict")

    def test_publish_idempotency_pointer_conflict_withdrawal_and_correction(self) -> None:
        source, identity = _source()
        storage = InMemorySubscriberPublicationStorage()
        coordinator = SubscriberReleaseCoordinator(
            source=source,
            storage=storage,
            now=lambda: datetime(2026, 8, 3, 12, tzinfo=UTC),
        )
        approval = coordinator.approve(actor="iap-admin", identity=identity)
        release = coordinator.publish(
            actor="iap-admin", approval_id=approval.approval_id, idempotency_key="publish-1"
        )
        self.assertEqual(release.state, "PUBLISHED")
        self.assertEqual(
            coordinator.publish(
                actor="iap-admin", approval_id=approval.approval_id, idempotency_key="publish-1"
            ),
            release,
        )
        self.assertEqual(
            coordinator.publish(
                actor="iap-admin", approval_id=approval.approval_id, idempotency_key="different-key"
            ),
            release,
        )

        corrected_source, corrected_identity = _source(summary="corrected")
        corrected = SubscriberReleaseCoordinator(
            source=corrected_source, storage=storage,
            now=lambda: datetime(2026, 8, 4, 12, tzinfo=UTC),
        )
        corrected_approval = corrected.approve(actor="iap-admin", identity=corrected_identity)
        correction = corrected.publish(
            actor="iap-admin", approval_id=corrected_approval.approval_id, idempotency_key="publish-2"
        )
        self.assertNotEqual(correction.public_version_id, release.public_version_id)
        self.assertEqual(correction.state, "PUBLISHED")
        self.assertEqual(storage.get_release(release.public_version_id).state, "SUPERSEDED")
        withdrawn = corrected.withdraw(
            actor="iap-admin", public_version_id=correction.public_version_id, reason_code="content_correction"
        )
        self.assertEqual(withdrawn.state, "WITHDRAWN")
        self.assertIsNone(corrected.resolve_current(release.issue_id, now=date(2026, 8, 4)))

    def test_resolve_current_excludes_stale_release_using_kst_issue_date(self) -> None:
        source, identity = _source(issue_date=date(2025, 8, 1))
        coordinator = _coordinator(source)
        approval = coordinator.approve(actor="iap-admin", identity=identity)
        release = coordinator.publish(actor="iap-admin", approval_id=approval.approval_id, idempotency_key="old")

        self.assertIsNone(coordinator.resolve_current(release.issue_id, now=date(2026, 8, 2)))
        self.assertEqual(coordinator.resolve_current(release.issue_id, now=date(2026, 8, 1)), release)

    def test_failed_correction_idempotency_does_not_supersede_current_release(self) -> None:
        source, identity = _source()
        storage = InMemorySubscriberPublicationStorage()
        coordinator = SubscriberReleaseCoordinator(source=source, storage=storage)
        approval = coordinator.approve(actor="iap-admin", identity=identity)
        original = coordinator.publish(actor="iap-admin", approval_id=approval.approval_id, idempotency_key="used-key")
        corrected_source, corrected_identity = _source(summary="corrected")
        corrected = SubscriberReleaseCoordinator(source=corrected_source, storage=storage)
        corrected_approval = corrected.approve(actor="iap-admin", identity=corrected_identity)

        with self.assertRaises(SubscriberPublicationError) as captured:
            corrected.publish(actor="iap-admin", approval_id=corrected_approval.approval_id, idempotency_key="used-key")

        self.assertEqual(captured.exception.code, "idempotency_conflict")
        self.assertEqual(storage.get_release(original.public_version_id).state, "PUBLISHED")

    def test_atomic_publish_failure_and_second_withdrawal_preserve_release_state(self) -> None:
        source, identity = _source()
        storage = InMemorySubscriberPublicationStorage()
        coordinator = SubscriberReleaseCoordinator(source=source, storage=storage)
        approval = coordinator.approve(actor="iap-admin", identity=identity)
        original = coordinator.publish(actor="iap-admin", approval_id=approval.approval_id, idempotency_key="original")
        corrected_source, corrected_identity = _source(summary="corrected")
        corrected = SubscriberReleaseCoordinator(source=corrected_source, storage=storage)
        corrected_approval = corrected.approve(actor="iap-admin", identity=corrected_identity)
        storage.fail_next_publish = True

        with self.assertRaises(SubscriberPublicationError) as captured:
            corrected.publish(actor="iap-admin", approval_id=corrected_approval.approval_id, idempotency_key="correction")
        self.assertEqual(captured.exception.code, "publish_failed")
        self.assertEqual(storage.get_release(original.public_version_id).state, "PUBLISHED")

        coordinator.withdraw(actor="iap-admin", public_version_id=original.public_version_id, reason_code="withdrawal")
        with self.assertRaises(SubscriberPublicationError) as captured:
            coordinator.withdraw(actor="iap-admin", public_version_id=original.public_version_id, reason_code="withdrawal")
        self.assertEqual(captured.exception.code, "invalid_release_transition")

    def test_concurrent_corrections_leave_exactly_one_current_release(self) -> None:
        source, identity = _source()
        storage = InMemorySubscriberPublicationStorage()
        original_coordinator = SubscriberReleaseCoordinator(source=source, storage=storage)
        approval = original_coordinator.approve(actor="iap-admin", identity=identity)
        original_coordinator.publish(actor="iap-admin", approval_id=approval.approval_id, idempotency_key="original")
        barrier = threading.Barrier(2)
        results: list[str] = []

        def publish_correction(summary: str) -> None:
            corrected_source, corrected_identity = _source(summary=summary)
            coordinator = SubscriberReleaseCoordinator(source=corrected_source, storage=storage)
            approval = coordinator.approve(actor="iap-admin", identity=corrected_identity)
            barrier.wait()
            results.append(coordinator.publish(actor="iap-admin", approval_id=approval.approval_id, idempotency_key=summary).state)

        threads = [threading.Thread(target=publish_correction, args=(summary,)) for summary in ("corrected-a", "corrected-b")]
        for thread in threads: thread.start()
        for thread in threads: thread.join()
        current = [item for item in storage.list_releases("weekly_strategy_report-2026-08-03") if item.state == "PUBLISHED"]
        self.assertEqual(results, ["PUBLISHED", "PUBLISHED"])
        self.assertEqual(len(current), 1)

    def test_injected_current_pointer_conflict_rejects_publish_without_overwrite(self) -> None:
        source, identity = _source()
        storage = InMemorySubscriberPublicationStorage()
        coordinator = SubscriberReleaseCoordinator(source=source, storage=storage)
        approval = coordinator.approve(actor="iap-admin", identity=identity)
        original = coordinator.publish(actor="iap-admin", approval_id=approval.approval_id, idempotency_key="original")
        duplicate = original.model_copy(update={"public_version_id": "release-injected", "approval_id": "approval-injected"})
        storage.releases[duplicate.public_version_id] = duplicate
        corrected_source, corrected_identity = _source(summary="corrected")
        corrected = SubscriberReleaseCoordinator(source=corrected_source, storage=storage)
        corrected_approval = corrected.approve(actor="iap-admin", identity=corrected_identity)

        with self.assertRaises(SubscriberPublicationError) as captured:
            corrected.publish(actor="iap-admin", approval_id=corrected_approval.approval_id, idempotency_key="corrected")

        self.assertEqual(captured.exception.code, "current_release_conflict")
        self.assertEqual(storage.get_release(original.public_version_id), original)
        self.assertEqual(len(storage.list_releases(original.issue_id)), 2)


def _coordinator(source: FakeVerifiedSource) -> SubscriberReleaseCoordinator:
    return SubscriberReleaseCoordinator(
        source=source,
        storage=InMemorySubscriberPublicationStorage(),
        now=lambda: datetime(2026, 8, 3, 12, tzinfo=UTC),
    )


def _source(
    *,
    briefing_type: str = "weekly_strategy_report",
    issue_date: date = date(2026, 8, 3),
    summary: str = "verified report",
    manifest_changes: dict[str, object] | None = None,
    remove_pdf: bool = False,
    pdf_qa: str = "QA_PASS",
    publish_eligible: bool = True,
    pdf_bytes: bytes = b"%PDF-report",
    manifest_pdf_bytes: bytes | None = None,
) -> tuple[FakeVerifiedSource, DashboardPublicationIdentity]:
    payload = deepcopy(_publication_payload())
    payload["identity"]["date_kst"] = issue_date.isoformat()
    payload["identity"]["briefing_type"] = briefing_type
    payload["identity"]["namespace"] = "weekly-run"
    payload["editorial"]["summary"] = summary
    payload["safety"]["publish_eligible"] = publish_eligible
    payload["channel_assets"] = []
    content_hash = canonical_content_hash(payload)
    payload["identity"]["content_hash"] = content_hash
    prefix = f"publications/{issue_date.isoformat()}/{briefing_type}/weekly-run/{content_hash}"
    html = b"<main>report</main>"
    assets = [
        _asset("html", "report_html", "html", f"{prefix}/report.html", "text/html; charset=utf-8", html),
        _asset("pdf", "report_pdf", "pdf", f"{prefix}/report.pdf", "application/pdf", manifest_pdf_bytes or pdf_bytes, qa_status=pdf_qa),
    ]
    if remove_pdf:
        assets.pop()
    payload["channel_assets"] = assets
    package = PublicationPackage.model_validate(payload)
    package_bytes = package.model_dump_json(by_alias=True, exclude_none=False).encode()
    manifest_payload: dict[str, object] = {
        "schema_version": "publication_manifest.v1", "identity": package.identity.model_dump(mode="json"),
        "status": "QA_PASS", "immutable_prefix": prefix,
        "package_checksum": _sha(package_bytes), "assets": assets,
    }
    manifest_payload.update(manifest_changes or {})
    manifest = PublicationManifest.model_validate(manifest_payload)
    identity = DashboardPublicationIdentity(
        date_kst=issue_date, briefing_type=briefing_type, namespace="weekly-run", content_hash=content_hash
    )
    manifest_bytes = json.dumps(
        manifest_payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return FakeVerifiedSource(
        VerifiedPackage(
            package, manifest, identity, _sha(manifest_bytes), _sha(package_bytes)
        ),
        {"html": html, "pdf": pdf_bytes}, manifest_bytes,
    ), identity


def _asset(channel: str, asset_id: str, format: str, key: str, mime: str, body: bytes, *, qa_status: str = "QA_PASS") -> dict[str, object]:
    return {"channel": channel, "asset_id": asset_id, "format": format, "object_key": key, "mime_type": mime,
            "checksum": _sha(body), "generation_status": "GENERATED", "qa_status": qa_status}


def _sha(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()
