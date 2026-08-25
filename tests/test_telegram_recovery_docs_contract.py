from __future__ import annotations

import re
import unittest
from pathlib import Path

from fastapi import FastAPI
from fastapi.routing import APIRoute

from market_briefing.dashboard_telegram_recovery_api import (
    ReconciliationConfirmBody,
    ReconciliationPreviewBody,
    ReconciliationPreviewResponse,
)
from market_briefing.dashboard_telegram_recovery_audit_repair_routes import (
    AuditRepairConfirmBody,
    AuditRepairPreviewBody,
    AuditRepairPreviewResponse,
)
from market_briefing.dashboard_telegram_recovery_routes import (
    DashboardTelegramRecoveryRouteContext,
    register_dashboard_telegram_recovery_routes,
)
from market_briefing.schema_validation import validate_expected_samples
from market_briefing.telegram_recovery_audit_documents import AuditFailureCode
from market_briefing.telegram_recovery_audit_repair_models import (
    AuditRepairBinding,
    AuditRepairCandidateStatus,
    AuditRepairResultStatus,
)
from market_briefing.telegram_recovery_identities import CaseId
from market_briefing.telegram_recovery_reconciliation_candidate import (
    ReconciliationCandidateStatus,
)
from market_briefing.telegram_recovery_store import StorageGeneration

_SCOPED_DOCS = (
    "TELEGRAM_DELIVERY_CONTRACT.md",
    "RUNBOOK.md",
    "INCIDENT_ACTION_CATALOG.md",
    "PHASE18_DASHBOARD_OPERATIONS.md",
    "CURRENT_OPERATIONAL_STATUS.md",
    "CHANGELOG.md",
)
_LINK_PATTERN = re.compile(r"\[[^]]+\]\((?!https?://|mailto:|#)([^)#]+)(?:#[^)]+)?\)")
_PREFIX = "/operations/telegram-recovery"


class TelegramRecoveryDocsContractTests(unittest.TestCase):
    def test_validate_samples_indexes_recovery_schema_and_sample(self) -> None:
        root = Path(__file__).resolve().parents[1]

        report = validate_expected_samples(root)

        self.assertIn("schemas/telegram-partial-recovery.schema.json", report)
        self.assertIn(
            "samples/expected/telegram_partial_recovery.sample.json",
            report,
        )
        self.assertEqual(
            report["schemas/telegram-partial-recovery.schema.json"],
            [],
        )
        self.assertEqual(
            report["samples/expected/telegram_partial_recovery.sample.json"],
            [],
        )
        self.assertEqual(
            report["schemas/incident-action-catalog.schema.json"],
            [],
        )
        self.assertEqual(
            report["configs/incident_action_catalog.example.json"],
            [],
        )

    def test_shipped_routes_models_and_enums_match_machine_contract(self) -> None:
        app = FastAPI()
        register_dashboard_telegram_recovery_routes(
            app,
            DashboardTelegramRecoveryRouteContext.disabled(),
        )
        methods = {
            route.path: route.methods
            for route in app.routes
            if isinstance(route, APIRoute) and route.path.startswith(_PREFIX)
        }

        self.assertEqual(len(methods), 11)
        self.assertEqual(
            methods[_PREFIX + "/{case_id}/reconciliation/evidence"], {"GET"}
        )
        self.assertEqual(
            methods[_PREFIX + "/{case_id}/reconciliation/preview"], {"POST"}
        )
        self.assertEqual(
            methods[_PREFIX + "/{case_id}/reconciliation/confirm"], {"POST"}
        )
        self.assertEqual(methods[_PREFIX + "/{case_id}/audit-repair"], {"GET"})
        self.assertEqual(methods[_PREFIX + "/{case_id}/audit-repair/preview"], {"POST"})
        self.assertEqual(methods[_PREFIX + "/{case_id}/audit-repair/confirm"], {"POST"})
        self.assertEqual(
            set(AuditRepairPreviewResponse.model_fields),
            {
                "operation_kind",
                "candidate_reference",
                "repair_audit_event_id",
                "receipt_id",
                "confirmation_token",
                "telegram_call_performed",
            },
        )
        self.assertEqual(
            set(AuditRepairPreviewBody.model_fields),
            {"candidate_reference"},
        )
        self.assertEqual(
            set(AuditRepairConfirmBody.model_fields),
            {"candidate_reference", "confirmation_token"},
        )
        self.assertEqual(
            set(ReconciliationPreviewBody.model_fields),
            {"evidence_reference"},
        )
        self.assertEqual(
            set(ReconciliationConfirmBody.model_fields),
            {"confirmation_token", "evidence_reference"},
        )
        self.assertIn("operation_kind", ReconciliationPreviewResponse.model_fields)
        digest = "a" * 64
        binding = AuditRepairBinding(
            integrity_state="UNAVAILABLE",
            failure_code=AuditFailureCode.RECORD_MISSING,
            case_id=CaseId("case-1"),
            case_generation=StorageGeneration("1"),
            case_sha256=digest,
            source_audit_event_id=digest,
            source_generation=StorageGeneration("2"),
            source_sha256=digest,
            failure_id=digest,
            failure_generation=StorageGeneration("3"),
            failure_sha256=digest,
            repair_audit_event_id=digest,
            receipt_id=digest,
        )
        self.assertEqual(binding.operation_kind, "REPAIR_AUDIT_STATUS")
        self.assertEqual(binding.purpose, "complete_exact_failed_audit_append")
        self.assertEqual(binding.missing_status_kind, "AUDIT_FAILURE_REMNANT")
        self.assertEqual(
            {status.value for status in ReconciliationCandidateStatus},
            {"CANDIDATE", "ABSENT", "STALE", "INTEGRITY_FAILED", "UNAVAILABLE"},
        )
        self.assertEqual(
            {status.value for status in AuditRepairCandidateStatus},
            {
                "CANDIDATE",
                "ABSENT",
                "STALE_CONFLICT",
                "INTEGRITY_UNREPAIRABLE",
                "UNAVAILABLE",
            },
        )
        self.assertEqual(
            {status.value for status in AuditRepairResultStatus},
            {
                "REPAIRED",
                "RECEIPT_PENDING",
                "ALREADY_REPAIRED",
                "STALE",
                "REJECTED",
                "UNAVAILABLE",
            },
        )

    def test_scoped_document_local_links_resolve(self) -> None:
        root = Path(__file__).resolve().parents[1]
        docs = root / "docs"
        broken: list[str] = []

        for name in _SCOPED_DOCS:
            source = docs / name
            content = source.read_text(encoding="utf-8")
            for match in _LINK_PATTERN.finditer(content):
                target = match.group(1)
                resolved = (source.parent / target).resolve()
                if not resolved.exists():
                    broken.append(f"{source.relative_to(root)} -> {target}")

        self.assertEqual(broken, [])


if __name__ == "__main__":
    _ = unittest.main()
