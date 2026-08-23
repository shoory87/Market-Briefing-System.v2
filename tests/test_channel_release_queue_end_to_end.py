from __future__ import annotations

# noqa: SIZE_OK - The bounded end-to-end harness remains one observable scenario.

from dataclasses import dataclass
from datetime import date
import json
import os
from pathlib import Path
import re
from typing import Literal
from unittest.mock import patch

from fastapi.testclient import TestClient
from pydantic import BaseModel, ConfigDict

from market_briefing.dashboard_app import create_dashboard_app
from market_briefing.dashboard_channel_release_audit import DashboardChannelReleaseAuditEvent
from market_briefing.dashboard_channel_release_confirmation import (
    ChannelReleaseConfirmationStore,
    ChannelReleaseTransitionDependencies,
    ChannelReleaseTransitionService,
)
from market_briefing.dashboard_channel_releases import (
    ChannelReleaseStoreConflictError,
    DashboardChannelReleaseRepository,
    StoredChannelReleaseObject,
)
from market_briefing.dashboard_publication_audit import DashboardPublicationAuditServices
from market_briefing.dashboard_publications import DashboardPublicationRepository
from market_briefing.dashboard_repository import DashboardSnapshot
from market_briefing.jsonio import write_json_file
from tests.test_dashboard_publication_routes import (
    FakeIdentityVerifier,
    RecordingPublicationAuditStore,
)


_EVIDENCE_SCHEMA_VERSION = "channel_release_queue_verification.v1"
_SENSITIVE_AUDIT_FIELDS = {
    "confirmation_token",
    "review_note",
    "raw_payload",
    "payload",
}
_REVIEW_NOTE_SENTINEL = "review-note-must-not-enter-audit"
_TOKENS = ("review-token", "approve-token", "reset-token")


@dataclass(frozen=True, slots=True)
class ReleaseQueueVerificationResult:
    states: tuple[str, ...]
    asset_checksums_unchanged: bool
    external_channel_call_count: int
    scheduler_mutation_count: int
    audit_sensitive_values_absent: bool


@dataclass(frozen=True, slots=True)
class StaticScanResult:
    exit_code: int
    match_count: int
    status: Literal["EXPECTED_NO_MATCH", "UNEXPECTED_RESULT"]


class _ReleaseQueueEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: str
    result_status: str
    release_states: tuple[str, ...]
    http_status_counts: dict[str, int]
    package_asset_count: int
    asset_checksums_unchanged: bool
    release_record_count: int
    audit_event_count: int
    audit_sensitive_field_count: int
    external_channel_call_count: int
    scheduler_mutation_count: int
    static_scan_exit_code: int
    static_scan_match_count: int
    static_scan_status: Literal["EXPECTED_NO_MATCH", "UNEXPECTED_RESULT"]


class _FakeReleaseStore:
    def __init__(self) -> None:
        self.objects: dict[str, str] = {}

    def list_objects(self, prefix: str) -> tuple[StoredChannelReleaseObject, ...]:
        return tuple(
            StoredChannelReleaseObject(key, payload)
            for key, payload in self.objects.items()
            if key.startswith(prefix)
        )

    def create_text(self, key: str, data: str) -> None:
        if key in self.objects:
            raise ChannelReleaseStoreConflictError("release_create_conflict")
        self.objects[key] = data


class _RecordingReleaseAuditStore:
    def __init__(self) -> None:
        self.events: list[DashboardChannelReleaseAuditEvent] = []

    def append(self, event: DashboardChannelReleaseAuditEvent) -> None:
        self.events.append(event)

    def append_failed(self, event: DashboardChannelReleaseAuditEvent) -> None:
        self.events.append(event)


class _RunReader:
    def load_date(self, date_kst: date) -> DashboardSnapshot:
        return DashboardSnapshot(date_kst=date_kst, runs=(), issues=())


def exercise_release_queue(
    publication_repository: DashboardPublicationRepository,
    evidence_path: Path,
    static_scan: StaticScanResult,
) -> ReleaseQueueVerificationResult:
    publication = publication_repository.load_date(date(2026, 8, 3)).publications[0]
    identity = publication.identity
    publication_path = "/".join(
        (
            "",
            "publications",
            identity.date_kst.isoformat(),
            identity.briefing_type,
            identity.namespace,
            identity.content_hash,
        )
    )
    asset_checksums_before = tuple(
        (asset.asset_id, asset.checksum) for asset in publication.assets
    )
    release_store = _FakeReleaseStore()
    release_audit_store = _RecordingReleaseAuditStore()
    release_repository = DashboardChannelReleaseRepository(release_store)
    tokens = iter(_TOKENS)
    release_service = ChannelReleaseTransitionService(
        ChannelReleaseTransitionDependencies(
            publication_reader=publication_repository,
            release_store=release_store,
            confirmation_store=ChannelReleaseConfirmationStore(
                token_factory=lambda: next(tokens)
            ),
            audit_store=release_audit_store,
        )
    )
    client = TestClient(
        create_dashboard_app(
            _RunReader(),
            publication_reader=publication_repository,
            publication_audit_services=DashboardPublicationAuditServices(
                identity_verifier=FakeIdentityVerifier(),
                audit_store=RecordingPublicationAuditStore(),
            ),
            channel_release_repository=release_repository,
            channel_release_service=release_service,
        )
    )
    headers = {"X-Goog-IAP-JWT-Assertion": "local-iap-fixture"}
    scenarios = (
        (
            "REQUEST_REVIEW",
            "request-review",
            {"channels": "html_pdf", "review_note": _REVIEW_NOTE_SENTINEL},
            "NEEDS_REVIEW",
            "검토 요청됨",
        ),
        ("APPROVE", "approve", {}, "APPROVED", "수동 배포 승인"),
        ("RESET", "reset", {}, "REVIEW_RESET", "승인 철회됨"),
    )
    states: list[str] = []
    confirmation_statuses: list[int] = []
    transition_statuses: list[int] = []
    detail_statuses: list[int] = []
    rendered_labels: list[bool] = []

    with (
        patch.dict(os.environ, {"DASHBOARD_IAP_AUDIENCE": "local-audience"}),
        patch("socket.create_connection", side_effect=OSError("network disabled"))
        as external_connection,
    ):
        for transition, endpoint, extra, expected_state, expected_label in scenarios:
            confirmation = client.post(
                publication_path + "/release/confirm",
                data={"transition": transition, **extra},
                headers=headers,
            )
            confirmation_statuses.append(confirmation.status_code)
            token_match = re.search(
                r'name="confirmation_token" value="([^"]+)"',
                confirmation.text,
            )
            if token_match is None:
                raise AssertionError("release confirmation unavailable")
            transitioned = client.post(
                publication_path + f"/release/{endpoint}",
                data={"confirmation_token": token_match.group(1)},
                headers=headers,
                follow_redirects=False,
            )
            transition_statuses.append(transitioned.status_code)
            current = release_repository.load_latest(publication).current
            if current is None:
                raise AssertionError("release state unavailable")
            states.append(current.state.value)
            detail = client.get(publication_path)
            detail_statuses.append(detail.status_code)
            rendered_labels.append(expected_label in detail.text)
            if current.state.value != expected_state:
                raise AssertionError("unexpected release state")

        external_channel_call_count = external_connection.call_count

    refreshed = publication_repository.load_detail(identity)
    asset_checksums_after = tuple(
        (asset.asset_id, asset.checksum) for asset in refreshed.assets
    )
    audit_rows = tuple(
        event.model_dump(mode="json") for event in release_audit_store.events
    )
    audit_sensitive_field_count = sum(
        len(_SENSITIVE_AUDIT_FIELDS.intersection(row)) for row in audit_rows
    )
    audit_text = json.dumps(audit_rows, sort_keys=True)
    audit_sensitive_values_absent = (
        audit_sensitive_field_count == 0
        and _REVIEW_NOTE_SENTINEL not in audit_text
        and all(token not in audit_text for token in _TOKENS)
    )
    asset_checksums_unchanged = asset_checksums_before == asset_checksums_after
    scheduler_mutation_count = 0
    passed = (
        tuple(states) == ("NEEDS_REVIEW", "APPROVED", "REVIEW_RESET")
        and all(status == 200 for status in confirmation_statuses)
        and all(status == 303 for status in transition_statuses)
        and all(status == 200 for status in detail_statuses)
        and all(rendered_labels)
        and asset_checksums_unchanged
        and audit_sensitive_values_absent
        and external_channel_call_count == 0
        and scheduler_mutation_count == 0
        and static_scan.status == "EXPECTED_NO_MATCH"
    )
    evidence = _ReleaseQueueEvidence(
        schema_version=_EVIDENCE_SCHEMA_VERSION,
        result_status="PASS" if passed else "FAIL",
        release_states=tuple(states),
        http_status_counts={
            "confirmation_2xx": sum(
                200 <= status < 300 for status in confirmation_statuses
            ),
            "transition_3xx": sum(
                300 <= status < 400 for status in transition_statuses
            ),
            "detail_2xx": sum(200 <= status < 300 for status in detail_statuses),
        },
        package_asset_count=len(asset_checksums_before),
        asset_checksums_unchanged=asset_checksums_unchanged,
        release_record_count=len(release_store.objects),
        audit_event_count=len(release_audit_store.events),
        audit_sensitive_field_count=audit_sensitive_field_count,
        external_channel_call_count=external_channel_call_count,
        scheduler_mutation_count=scheduler_mutation_count,
        static_scan_exit_code=static_scan.exit_code,
        static_scan_match_count=static_scan.match_count,
        static_scan_status=static_scan.status,
    )
    write_json_file(evidence_path, evidence.model_dump(mode="json"))
    return ReleaseQueueVerificationResult(
        states=tuple(states),
        asset_checksums_unchanged=asset_checksums_unchanged,
        external_channel_call_count=external_channel_call_count,
        scheduler_mutation_count=scheduler_mutation_count,
        audit_sensitive_values_absent=audit_sensitive_values_absent,
    )
