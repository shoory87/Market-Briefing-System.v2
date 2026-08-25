from __future__ import annotations

import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from tests.dashboard_telegram_recovery_http_types import recovery_test_client
from tests.dashboard_telegram_recovery_route_support import (
    CASE_ID,
    CSRF,
    IAP_HEADERS,
    PREFIX,
    RECONCILE_TOKEN,
    VALID_TOKEN,
    RouteHarness,
)


class DashboardTelegramRecoveryAdversarialRouteTests(unittest.TestCase):
    def test_strict_json_boundary_rejects_media_accept_extra_malformed_and_oversize(
        self,
    ) -> None:
        # Given
        harness = RouteHarness()
        valid = harness.authorize()
        cases = (
            ({**valid, "Content-Type": "text/plain"}, "{}", 415),
            ({**valid, "Accept": "text/html"}, "{}", 415),
            (valid, '{"part":2}', 422),
            (valid, "{bad", 400),
            (valid, '{"confirmation_token":"' + "x" * 3000 + '"}', 413),
        )

        # When / Then
        for headers, body, expected in cases:
            with self.subTest(expected=expected, body_size=len(body)):
                response = harness.post(
                    PREFIX + f"/{CASE_ID}/request", body, headers=headers
                )
                self.assertEqual(response.status_code, expected)
        self.assertEqual(harness.preview.calls, [])
        self.assertEqual(harness.coordinator.telegram_calls, 0)

    def test_duplicate_confirmation_key_is_rejected_before_coordinator(self) -> None:
        # Given
        harness = RouteHarness()

        # When
        response = harness.post(
            PREFIX + f"/{CASE_ID}/confirm",
            '{"confirmation_token":"stale-recovery-token-123",'
            + '"confirmation_token":"valid-recovery-token-123"}',
        )

        # Then
        self.assertEqual(response.status_code, 400)
        self.assertEqual(harness.coordinator.requests, [])
        self.assertEqual(harness.coordinator.telegram_calls, 0)
        self.assertNotIn(VALID_TOKEN, response.text)

    def test_nested_duplicate_key_is_rejected_before_pydantic_boundary(self) -> None:
        # Given
        harness = RouteHarness()

        # When
        response = harness.post(
            PREFIX + f"/{CASE_ID}/confirm",
            '{"confirmation_token":"valid-recovery-token-123",'
            + '"metadata":{"nested":1,"nested":2}}',
        )

        # Then
        self.assertEqual(response.status_code, 400)
        self.assertEqual(harness.coordinator.requests, [])
        self.assertEqual(harness.coordinator.telegram_calls, 0)
        self.assertEqual(response.text, '{"error":"invalid_json"}')

    def test_trailing_slash_get_is_not_redirected_or_dispatched(self) -> None:
        # Given
        harness = RouteHarness()

        # When
        response = harness.client.get(
            PREFIX + "/",
            headers=IAP_HEADERS,
            follow_redirects=False,
        )

        # Then
        self.assertEqual(response.status_code, 404)
        self.assertNotIn("location", response.headers)
        self.assertEqual(harness.reader.list_calls, 0)
        self.assertEqual(harness.coordinator.telegram_calls, 0)

    def test_trailing_slash_post_is_not_redirected_or_dispatched(self) -> None:
        # Given
        harness = RouteHarness()
        headers = harness.authorize()
        harness.reader.list_calls = 0

        # When
        response = harness.client.post(
            PREFIX + f"/{CASE_ID}/confirm/",
            content='{"confirmation_token":"valid-recovery-token-123"}',
            headers=headers,
            follow_redirects=False,
        )

        # Then
        self.assertEqual(response.status_code, 404)
        self.assertNotIn("location", response.headers)
        self.assertEqual(harness.reader.list_calls, 0)
        self.assertEqual(harness.coordinator.requests, [])
        self.assertEqual(harness.coordinator.telegram_calls, 0)

    def test_double_slash_path_is_not_redirected_or_dispatched(self) -> None:
        # Given
        harness = RouteHarness()

        # When
        response = harness.client.get(
            PREFIX + "//status",
            headers=IAP_HEADERS,
            follow_redirects=False,
        )

        # Then
        self.assertIn(response.status_code, {400, 404})
        self.assertNotIn("location", response.headers)
        self.assertEqual(harness.reader.list_calls, 0)
        self.assertEqual(harness.coordinator.telegram_calls, 0)

    def test_wrong_method_duplicate_media_and_non_integer_message_id_fail_closed(
        self,
    ) -> None:
        # Given
        harness = RouteHarness()
        headers = harness.authorize()

        # When
        wrong_method = harness.client.put(
            PREFIX + f"/{CASE_ID}/confirm", headers=headers
        )
        duplicate_media = harness.client.post(
            PREFIX + f"/{CASE_ID}/request",
            content="{}",
            headers=[*headers.items(), ("Content-Type", "text/plain")],
        )
        boolean_id = harness.post(
            PREFIX + f"/{CASE_ID}/reconciliation/confirm",
            '{"confirmation_token":"'
            + RECONCILE_TOKEN
            + '","telegram_message_id":true}',
        )

        # Then
        self.assertEqual(
            (
                wrong_method.status_code,
                duplicate_media.status_code,
                boolean_id.status_code,
            ),
            (405, 415, 422),
        )
        self.assertEqual(wrong_method.headers["cache-control"], "no-store")
        self.assertEqual(harness.coordinator.telegram_calls, 0)
        self.assertEqual(harness.preview.calls, [])
        self.assertEqual(harness.reconciliation.requests, [])

    def test_query_parameters_cannot_override_exact_path_or_server_plan(self) -> None:
        # Given
        harness = RouteHarness()
        headers = harness.authorize()

        # When
        get_response = harness.client.get(
            PREFIX + "?case_id=other-case",
            headers=IAP_HEADERS,
        )
        post_response = harness.client.post(
            PREFIX + f"/{CASE_ID}/request?part=3",
            content="{}",
            headers=headers,
        )

        # Then
        self.assertEqual(
            (get_response.status_code, post_response.status_code), (400, 400)
        )
        self.assertEqual(harness.reader.list_calls, 1)
        self.assertEqual(harness.preview.calls, [])
        self.assertEqual(harness.coordinator.telegram_calls, 0)

    def test_exact_ascii_case_ids_and_safe_outage_mapping_fail_closed(self) -> None:
        # Given
        harness = RouteHarness()
        attacks = (
            "../case-exact-1",
            "case-%E2%98%83",
            "case-%00-control",
            "CASE-EXACT-1",
        )

        # When
        responses = tuple(
            harness.client.get(PREFIX + "/" + value, headers=IAP_HEADERS)
            for value in attacks
        )
        harness.reader.error = OSError(
            "BOT_TOKEN=secret payload=secret exception=secret"
        )
        outage = harness.client.get(PREFIX, headers=IAP_HEADERS)

        # Then
        self.assertTrue(
            all(response.status_code in {400, 404, 422} for response in responses)
        )
        self.assertEqual(outage.status_code, 503)
        self.assertNotIn("BOT_TOKEN", outage.text)
        self.assertEqual(harness.coordinator.telegram_calls, 0)

    def test_concurrent_duplicate_confirms_have_one_transport_call_maximum(
        self,
    ) -> None:
        # Given
        harness = RouteHarness()
        barrier = Barrier(2)

        def confirm_once() -> int:
            client = recovery_test_client(harness.app)
            client.cookies.set("msn_telegram_recovery_csrf", CSRF)
            _ = barrier.wait()
            response = client.post(
                PREFIX + f"/{CASE_ID}/confirm",
                content='{"confirmation_token":"' + VALID_TOKEN + '"}',
                headers={
                    **IAP_HEADERS,
                    "Content-Type": "application/json",
                    "X-CSRF-Token": CSRF,
                },
            )
            return response.status_code

        # When
        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(confirm_once)
            second = pool.submit(confirm_once)
            statuses = (first.result(), second.result())

        # Then
        self.assertEqual(sorted(statuses), [200, 410])
        self.assertEqual(harness.coordinator.telegram_calls, 1)
