from __future__ import annotations

import unittest

from fastapi import FastAPI
from fastapi.routing import APIRoute

from market_briefing.dashboard_iap import DashboardIapError
from market_briefing.dashboard_telegram_recovery_api import (
    ReconciliationConfirmResponse,
    ReconciliationEvidenceResponse,
    ReconciliationPreviewResponse,
    RecoveryCaseListResponse,
    RecoveryCaseResponse,
    RecoveryConfirmResponse,
    RecoveryMetricsResponse,
    RecoveryPreviewResponse,
)
from market_briefing.dashboard_telegram_recovery_routes import (
    DashboardTelegramRecoveryRouteContext,
    register_dashboard_telegram_recovery_routes,
)
from tests.dashboard_telegram_recovery_adversarial_route_cases import (
    DashboardTelegramRecoveryAdversarialRouteTests,
)
from tests.dashboard_telegram_recovery_http_types import recovery_test_client
from tests.dashboard_telegram_recovery_raw_path_cases import (
    DashboardTelegramRecoveryRawPathTests,
)
from tests.dashboard_telegram_recovery_route_support import (
    CASE_ID,
    IAP_HEADERS,
    NOW,
    PREFIX,
    RECONCILE_TOKEN,
    STALE_TOKEN,
    VALID_TOKEN,
    RouteHarness,
)

ADVERSARIAL_ROUTE_TEST_CASES = (
    DashboardTelegramRecoveryAdversarialRouteTests,
    DashboardTelegramRecoveryRawPathTests,
)


class DashboardTelegramRecoveryRouteTests(unittest.TestCase):
    def test_routes_register_the_exact_disabled_by_default_surface(self) -> None:
        # Given
        app = FastAPI()

        # When
        register_dashboard_telegram_recovery_routes(
            app, DashboardTelegramRecoveryRouteContext.disabled()
        )

        # Then
        methods = {
            route.path: route.methods
            for route in app.routes
            if isinstance(route, APIRoute) and route.path.startswith(PREFIX)
        }
        self.assertEqual(len(methods), 11)
        self.assertEqual(methods[PREFIX + "/{case_id}/audit-repair"], {"GET"})
        self.assertEqual(methods[PREFIX + "/{case_id}/audit-repair/preview"], {"POST"})
        self.assertEqual(methods[PREFIX + "/{case_id}/audit-repair/confirm"], {"POST"})
        response = recovery_test_client(app).get(
            PREFIX, headers={"Accept": "application/json"}
        )
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.headers["cache-control"], "no-store")

    def test_authenticated_gets_use_only_redacted_reader_and_zero_transport(
        self,
    ) -> None:
        # Given
        harness = RouteHarness()

        # When
        listed = harness.client.get(PREFIX, headers=IAP_HEADERS)
        aggregate = harness.client.get(PREFIX + "/status", headers=IAP_HEADERS)
        detail = harness.client.get(PREFIX + f"/{CASE_ID}", headers=IAP_HEADERS)

        # Then
        self.assertEqual(
            (listed.status_code, aggregate.status_code, detail.status_code),
            (200, 200, 200),
        )
        listed_body = RecoveryCaseListResponse.model_validate_json(listed.content)
        aggregate_body = RecoveryMetricsResponse.model_validate_json(aggregate.content)
        detail_body = RecoveryCaseResponse.model_validate_json(detail.content)
        self.assertEqual(listed_body.cases[0].case_id, str(CASE_ID))
        self.assertEqual(aggregate_body.action_required, 1)
        self.assertEqual(detail_body.message_ids, (101,))
        self.assertEqual(harness.coordinator.telegram_calls, 0)
        self.assertEqual(harness.reader.list_calls, 2)
        self.assertEqual(harness.reader.read_calls, [CASE_ID])
        for response in (listed, aggregate, detail):
            self.assertEqual(response.headers["cache-control"], "no-store")
            self.assertEqual(response.headers["x-content-type-options"], "nosniff")
            self.assertNotIn("operator-subject", response.text)

    def test_iap_is_required_before_any_recovery_read_and_duplicate_assertions_fail(
        self,
    ) -> None:
        # Given
        harness = RouteHarness()

        # When
        missing = harness.client.get(PREFIX, headers={"Accept": "application/json"})
        duplicate = harness.client.get(
            PREFIX,
            headers=[
                ("Accept", "application/json"),
                ("X-Goog-IAP-JWT-Assertion", "one"),
                ("X-Goog-IAP-JWT-Assertion", "two"),
            ],
        )
        harness.verifier.error = DashboardIapError("secret-provider-marker")
        invalid = harness.client.get(PREFIX, headers=IAP_HEADERS)

        # Then
        self.assertEqual(
            (missing.status_code, duplicate.status_code, invalid.status_code),
            (401, 400, 403),
        )
        self.assertEqual(harness.reader.list_calls, 0)
        self.assertNotIn("secret-provider-marker", invalid.text)

    def test_csrf_precedes_body_parse_and_all_recovery_state_reads(self) -> None:
        # Given
        harness = RouteHarness()
        headers = {**IAP_HEADERS, "Content-Type": "application/json"}

        # When
        response = harness.post(
            PREFIX + f"/{CASE_ID}/confirm", "{malformed", headers=headers
        )

        # Then
        self.assertEqual(response.status_code, 403)
        self.assertEqual(harness.preview.calls, [])
        self.assertEqual(harness.coordinator.requests, [])
        self.assertEqual(harness.reader.read_calls, [])

    def test_preview_issues_one_actor_bound_next_part_token_without_transport(
        self,
    ) -> None:
        # Given
        harness = RouteHarness()

        # When
        response = harness.post(PREFIX + f"/{CASE_ID}/request", "{}")

        # Then
        self.assertEqual(response.status_code, 200)
        body = RecoveryPreviewResponse.model_validate_json(response.content)
        self.assertEqual(body.authorized_part_index, 2)
        self.assertEqual(body.suffix_part_indexes, (2,))
        self.assertEqual(body.confirmation_token, VALID_TOKEN)
        self.assertEqual(body.max_api_calls, 1)
        self.assertEqual(harness.preview.calls, [(CASE_ID, "operator-subject", NOW)])
        self.assertEqual(harness.coordinator.telegram_calls, 0)
        self.assertNotIn("payload", response.text.lower())

    def test_stale_duplicate_and_valid_confirm_delegate_once_to_coordinator(
        self,
    ) -> None:
        # Given
        harness = RouteHarness()

        # When
        stale = harness.post(
            PREFIX + f"/{CASE_ID}/confirm",
            '{"confirmation_token":"' + STALE_TOKEN + '"}',
        )
        valid = harness.post(
            PREFIX + f"/{CASE_ID}/confirm",
            '{"confirmation_token":"' + VALID_TOKEN + '"}',
        )
        duplicate = harness.post(
            PREFIX + f"/{CASE_ID}/confirm",
            '{"confirmation_token":"' + VALID_TOKEN + '"}',
        )

        # Then
        self.assertEqual(
            (stale.status_code, valid.status_code, duplicate.status_code),
            (410, 200, 410),
        )
        valid_body = RecoveryConfirmResponse.model_validate_json(valid.content)
        self.assertTrue(valid_body.telegram_call_performed)
        self.assertEqual(harness.coordinator.telegram_calls, 1)
        self.assertNotIn(VALID_TOKEN, duplicate.text)

    def test_point_evidence_control_is_iap_protected_and_redacted(self) -> None:
        # Given
        harness = RouteHarness()
        path = PREFIX + f"/{CASE_ID}/reconciliation/evidence"

        # When
        denied = harness.client.get(path, headers={"Accept": "application/json"})
        accepted = harness.client.get(path, headers=IAP_HEADERS)

        # Then
        self.assertEqual((denied.status_code, accepted.status_code), (401, 200))
        body = ReconciliationEvidenceResponse.model_validate_json(accepted.content)
        self.assertEqual(body.status, "CANDIDATE")
        self.assertEqual(body.telegram_message_id, 202)
        self.assertIsNotNone(body.evidence_reference)
        self.assertNotIn("target", accepted.text)
        self.assertEqual(harness.reconciliation_candidate.calls, [(CASE_ID, NOW)])

    def test_positive_reconciliation_preview_and_confirm_never_call_transport(
        self,
    ) -> None:
        # Given
        harness = RouteHarness()
        preview_path = PREFIX + f"/{CASE_ID}/reconciliation/preview"
        confirm_path = PREFIX + f"/{CASE_ID}/reconciliation/confirm"

        # When
        reference = harness.evidence_reference_json()
        preview = harness.post(
            preview_path,
            '{"evidence_reference":' + reference + "}",
        )
        confirmed = harness.post(
            confirm_path,
            '{"confirmation_token":"'
            + RECONCILE_TOKEN
            + '","evidence_reference":'
            + reference
            + "}",
        )

        # Then
        self.assertEqual((preview.status_code, confirmed.status_code), (200, 200))
        preview_body = ReconciliationPreviewResponse.model_validate_json(
            preview.content
        )
        confirmed_body = ReconciliationConfirmResponse.model_validate_json(
            confirmed.content
        )
        self.assertEqual(preview_body.confirmation_token, RECONCILE_TOKEN)
        self.assertEqual(confirmed_body.status, "RECONCILED")
        self.assertEqual(harness.coordinator.telegram_calls, 0)
        self.assertEqual(len(harness.reconciliation.requests), 1)


if __name__ == "__main__":
    _ = unittest.main()
