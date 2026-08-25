from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from tests.dashboard_publications_preview_app import exercise_release_queue


class _ReleaseQueueEvidence(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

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
    static_scan_status: str


class DashboardReleaseQueueEndToEndTests(unittest.TestCase):
    def test_release_queue_preserves_assets_and_external_boundaries(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            evidence_path = Path(temp_dir) / "verification.json"

            result = exercise_release_queue(evidence_path)
            evidence = _ReleaseQueueEvidence.model_validate_json(
                evidence_path.read_bytes()
            )

        self.assertEqual(
            result.states,
            ("NEEDS_REVIEW", "APPROVED", "REVIEW_RESET"),
        )
        self.assertTrue(result.asset_checksums_unchanged)
        self.assertEqual(result.external_channel_call_count, 0)
        self.assertEqual(result.scheduler_mutation_count, 0)
        self.assertTrue(result.audit_sensitive_values_absent)
        self.assertEqual(
            set(type(evidence).model_fields),
            {
                "schema_version",
                "result_status",
                "release_states",
                "http_status_counts",
                "package_asset_count",
                "asset_checksums_unchanged",
                "release_record_count",
                "audit_event_count",
                "audit_sensitive_field_count",
                "external_channel_call_count",
                "scheduler_mutation_count",
                "static_scan_exit_code",
                "static_scan_match_count",
                "static_scan_status",
            },
        )
        self.assertEqual(evidence.static_scan_exit_code, 1)
        self.assertEqual(evidence.static_scan_match_count, 0)
        self.assertEqual(evidence.static_scan_status, "EXPECTED_NO_MATCH")
        self.assertNotRegex(
            json.dumps(evidence.model_dump(mode="json"), sort_keys=True),
            r"(?i)token|note|raw|payload|assertion|actor|email|secret",
        )


if __name__ == "__main__":
    _ = unittest.main()
